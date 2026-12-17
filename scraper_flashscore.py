"""
scraper_flashscore.py
=====================

Módulo de obtención y normalización de partidos desde Flashscore.

Extrae partidos del día para ligas, copas, selecciones o equipos configurables,
normaliza fechas/horas a America/Argentina/Buenos_Aires (UTC-3), mapea estados
(programado, en vivo, finalizado, suspendido, reprogramado, anulado) y genera
una clave única normalizada para actualizar registros existentes sin duplicados.

Diseño defensivo (no rompe la app):
  - Nunca lanza excepciones no controladas; devuelve ResultadoScraping con
    lista de errores y partidos vacíos cuando algo falla.
  - Maneja timeouts, errores de red, HTTP 429 y cambios de DOM/HTML con fallbacks.
  - No depende de BeautifulSoup (opcional); funciona solo con stdlib + requests.
  - Todo el código asume UTF-8.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import requests

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")
UTC = timezone.utc

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 8
MAX_RETRIES = 1
RETRY_BACKOFF_SEGUNDOS = 1

# Prefijo para claves únicas generadas por este módulo.
CLAVE_PREFIJO = "fs__"

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tipos y dataclasses
# ---------------------------------------------------------------------------

EstadoPartido = str  # programado | en_vivo | finalizado | suspendido | reprogramado | anulado


@dataclass(frozen=True)
class FiltroRelevancia:
    """Criterios para decidir qué partidos son relevantes.

    Si todos los conjuntos están vacíos y `incluir_todos_si_vacio` es True,
    se devuelven todos los partidos encontrados.
    """

    ligas: frozenset[str] = frozenset()
    copas: frozenset[str] = frozenset()
    selecciones: frozenset[str] = frozenset()
    equipos: frozenset[str] = frozenset()
    incluir_todos_si_vacio: bool = True


@dataclass
class PartidoFlashscore:
    """Partido normalizado, listo para persistir en la base de datos."""

    clave_unica: str
    liga: str
    torneo: str
    equipo_local: str
    equipo_visitante: str
    fecha_inicio_utc: Optional[datetime]  # aware UTC o None
    fecha_inicio_ar: Optional[datetime]   # aware AR o None
    estado: EstadoPartido
    gol_local: Optional[int] = None
    gol_visitante: Optional[int] = None
    fuente: str = "flashscore"
    raw_snippet: Optional[str] = None  # fragmento HTML para depuración


@dataclass
class ResultadoScraping:
    """Resultado de una ejecución de scraping."""

    partidos: list[PartidoFlashscore] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)
    total_encontrado: int = 0
    total_valido: int = 0
    fuente: str = "flashscore"
    diagnostico: str = ""

    @property
    def ok(self) -> bool:
        """True si se obtuvo al menos un partido válido o no hubo errores fatales."""
        return len(self.partidos) > 0 or len(self.errores) == 0
# ---------------------------------------------------------------------------
# Utilidades de texto y claves únicas
# ---------------------------------------------------------------------------

def _quitar_acentos(texto: str) -> str:
    """Elimina tildes y diacríticos de una cadena."""
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar_slug(texto: str) -> str:
    """Devuelve una versión minúscula, sin acentos y sin caracteres raros."""
    texto = _quitar_acentos(texto.strip().lower())
    texto = re.sub(r"\s+", "_", texto)
    texto = re.sub(r"[^a-z0-9_]", "", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto


def generar_clave_unica(
    liga: str,
    equipo_local: str,
    equipo_visitante: str,
    fecha_ar: Optional[datetime] = None,
) -> str:
    """Clave determinística para evitar duplicados al actualizar.

    Combina liga, equipos y fecha (hora AR). Si la fecha falta, la clave puede
    colisionar entre jornadas; se recomienda siempre pasar la fecha.
    """
    partes = [
        normalizar_slug(liga),
        normalizar_slug(equipo_local),
        normalizar_slug(equipo_visitante),
    ]
    if fecha_ar is not None:
        partes.append(fecha_ar.astimezone(TZ_AR).strftime("%Y%m%d"))
    base = "__".join(partes)
    resumen = hashlib.sha256(base.encode("utf-8")).hexdigest()[:12]
    return f"{CLAVE_PREFIJO}{resumen}"


# ---------------------------------------------------------------------------
# Mapeo de estados
# ---------------------------------------------------------------------------

_ESTADOS_FLASHSCORE: dict[str, EstadoPartido] = {
    # --- Programados / por jugar ---
    "scheduled": "programado",
    "not_started": "programado",
    "postponed": "reprogramado",
    "rescheduled": "reprogramado",
    "delayed": "reprogramado",
    # --- En vivo ---
    "live": "en_vivo",
    "in_play": "en_vivo",
    "1h": "en_vivo",
    "2h": "en_vivo",
    "ht": "en_vivo",
    "et": "en_vivo",
    "p": "en_vivo",
    # --- Finalizados ---
    "finished": "finalizado",
    "ft": "finalizado",
    "aet": "finalizado",
    "pen": "finalizado",
    "ended": "finalizado",
    # --- Suspendidos / anulados ---
    "suspended": "suspendido",
    "susp": "suspendido",
    "cancelled": "anulado",
    "canceled": "anulado",
    "abandoned": "anulado",
    "abd": "anulado",
}


def mapear_estado_flashscore(estado_raw: Optional[str]) -> EstadoPartido:
    """Mapea un estado corto de Flashscore a los estados canonicos de la app."""
    if not estado_raw:
        return "programado"
    clave = normalizar_slug(estado_raw)
    return _ESTADOS_FLASHSCORE.get(clave, "programado")
# ---------------------------------------------------------------------------
# Parseo de fechas
# ---------------------------------------------------------------------------

def parsear_fecha_flashscore(texto: Optional[str]) -> Optional[datetime]:
    """Intenta convertir una fecha de Flashscore a datetime aware UTC.

    Soporta:
      - Epoch en segundos o milisegundos (común en data-timestamp).
      - ISO 8601.
      - Formatos argentinos "DD/MM HH:MM" y "DD/MM/YYYY HH:MM" (año actual si falta).
      - Relativos "Hoy HH:MM" / "Mañana HH:MM".

    Devuelve None si no se puede parsear.
    """
    if not texto:
        return None
    texto = texto.strip()
    if not texto:
        return None

    ahora_ar = datetime.now(TZ_AR)

    # 1) Epoch (segundos o milisegundos)
    if re.fullmatch(r"\d{10,13}", texto):
        try:
            valor = int(texto)
            if valor > 1_000_000_000_000:  # milisegundos
                valor = valor / 1000
            return datetime.fromtimestamp(valor, tz=UTC)
        except (ValueError, OSError, OverflowError):
            return None

    # 2) ISO 8601
    try:
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        pass

    # 3) Formatos numéricos argentinos
    for fmt in (
        "%d/%m %H:%M",
        "%d/%m/%Y %H:%M",
        "%d.%m. %H:%M",
        "%d.%m.%Y %H:%M",
    ):
        try:
            naive = datetime.strptime(texto, fmt)
            if naive.year == 1900:
                naive = naive.replace(year=ahora_ar.year)
            dt_ar = naive.replace(tzinfo=TZ_AR)
            return dt_ar.astimezone(UTC)
        except ValueError:
            continue

    # 4) Relativos: "Hoy HH:MM", "Mañana HH:MM"
    m = re.fullmatch(r"(hoy|mañana)\s+(\d{1,2}):(\d{2})", texto, flags=re.IGNORECASE)
    if m:
        palabra = m.group(1).lower()
        hh = int(m.group(2))
        mm = int(m.group(3))
        base = ahora_ar
        if palabra == "mañana":
            base += timedelta(days=1)
        try:
            dt_ar = base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            return dt_ar.astimezone(UTC)
        except ValueError:
            return None

    return None


# ---------------------------------------------------------------------------
# Red
# ---------------------------------------------------------------------------

def obtener_html_flashscore(url: str, params: Optional[dict] = None) -> tuple[Optional[str], Optional[str]]:
    """Descarga el HTML de Flashscore con reintentos y manejo de errores.

    Devuelve (html, error). Uno de los dos es None.
    """
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    ultimo_error: Optional[str] = None

    for intento in range(MAX_RETRIES + 1):
        try:
            resp = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 429:
                ultimo_error = "Rate limit de Flashscore (HTTP 429)"
                if intento < MAX_RETRIES:
                    time.sleep(RETRY_BACKOFF_SEGUNDOS * (intento + 1))
                    continue
                return None, ultimo_error
            if resp.status_code >= 400:
                ultimo_error = f"HTTP {resp.status_code} consultando Flashscore"
                return None, ultimo_error
            resp.raise_for_status()
            return resp.text, None
        except requests.Timeout as exc:
            ultimo_error = f"Timeout conectando a Flashscore: {exc}"
            if intento < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF_SEGUNDOS * (intento + 1))
                continue
            return None, ultimo_error
        except requests.RequestException as exc:
            ultimo_error = f"Error de red consultando Flashscore: {exc}"
            return None, ultimo_error

    return None, ultimo_error or "Error desconocido consultando Flashscore"
# ---------------------------------------------------------------------------
# Extracción de partidos desde HTML
# ---------------------------------------------------------------------------

def _buscar_json_embebido(
    html: str,
    errores: Optional[list[str]] = None,
) -> list[dict]:
    """Intenta extraer objetos JSON embebidos en scripts (__NEXT_DATA__, etc.).

    Flashscore renderiza gran parte del contenido por JS, pero a veces deja
    estado inicial en scripts de tipo application/json o variables window.__*.
    """
    objetos: list[dict] = []
    patrones = [
        r'<script[^>]*type=["\']application/json["\'][^>]*>(.*?)</script>',
        r'window\.__NEXT_DATA__\s*=\s*(\{.*?\});\s*</script>',
        r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\});',
        r'window\.__PRELOADED_STATE__\s*=\s*(\{.*?\});',
    ]
    for patron in patrones:
        for match in re.finditer(patron, html, flags=re.DOTALL | re.IGNORECASE):
            bloque = match.group(1)
            try:
                datos = json.loads(bloque)
                if isinstance(datos, dict):
                    objetos.append(datos)
                elif errores is not None:
                    errores.append("El bloque JSON embebido no contiene un objeto.")
            except json.JSONDecodeError as exc:
                if errores is not None:
                    errores.append(
                        f"JSON embebido inválido en posición {exc.pos}: {exc.msg}."
                    )
                continue
    return objetos


def _extraer_partidos_desde_json(
    objetos: list[dict],
    filtro: FiltroRelevancia,
) -> list[PartidoFlashscore]:
    """Recorre objetos JSON embebidos buscando estructuras de partidos."""
    partidos: list[PartidoFlashscore] = []

    def recorrer(nodo) -> None:
        if isinstance(nodo, dict):
            claves = set(nodo.keys())
            if {"home", "away"}.issubset(claves) or {"homeTeam", "awayTeam"}.issubset(claves):
                p = _construir_partido_desde_nodo(nodo)
                if p is not None:
                    partidos.append(p)
            for valor in nodo.values():
                recorrer(valor)
        elif isinstance(nodo, list):
            for item in nodo:
                recorrer(item)

    for obj in objetos:
        recorrer(obj)

    return partidos


def _construir_partido_desde_nodo(nodo: dict) -> Optional[PartidoFlashscore]:
    """Intenta construir un PartidoFlashscore a partir de un nodo JSON."""
    try:
        local = (
            nodo.get("home")
            or nodo.get("homeTeam")
            or nodo.get("equipo_local")
            or ""
        )
        visitante = (
            nodo.get("away")
            or nodo.get("awayTeam")
            or nodo.get("equipo_visitante")
            or ""
        )
        if isinstance(local, dict):
            local = local.get("name") or local.get("nombre") or ""
        if isinstance(visitante, dict):
            visitante = visitante.get("name") or visitante.get("nombre") or ""
        local = str(local or "").strip()
        visitante = str(visitante or "").strip()
        if not local or not visitante:
            return None

        liga = str(nodo.get("league") or nodo.get("torneo") or nodo.get("liga") or "").strip()
        torneo = str(nodo.get("tournament") or nodo.get("torneo") or "").strip()

        fecha_raw = (
            nodo.get("startTimestamp")
            or nodo.get("startTime")
            or nodo.get("fecha")
            or nodo.get("date")
            or nodo.get("time")
        )
        fecha_utc = parsear_fecha_flashscore(str(fecha_raw) if fecha_raw is not None else "")

        estado_raw = str(nodo.get("status") or nodo.get("estado") or "").strip()
        estado = mapear_estado_flashscore(estado_raw)

        gol_local = nodo.get("homeScore") or nodo.get("gol_local")
        gol_visitante = nodo.get("awayScore") or nodo.get("gol_visitante")
        try:
            gol_local = int(gol_local) if gol_local is not None else None
        except (TypeError, ValueError):
            gol_local = None
        try:
            gol_visitante = int(gol_visitante) if gol_visitante is not None else None
        except (TypeError, ValueError):
            gol_visitante = None

        fecha_ar = fecha_utc.astimezone(TZ_AR) if fecha_utc else None
        clave = generar_clave_unica(liga, local, visitante, fecha_ar)

        return PartidoFlashscore(
            clave_unica=clave,
            liga=liga,
            torneo=torneo,
            equipo_local=local,
            equipo_visitante=visitante,
            fecha_inicio_utc=fecha_utc,
            fecha_inicio_ar=fecha_ar,
            estado=estado,
            gol_local=gol_local,
            gol_visitante=gol_visitante,
            raw_snippet=None,
        )
    except Exception as exc:  # pragma: no cover - nodo inesperado
        logger.warning("Nodo de partido no parseable: %s", exc)
        return None


def _extraer_partidos_regex(html: str) -> list[PartidoFlashscore]:
    """Último recurso: busca patrones de texto tipo 'Equipo A - Equipo B HH:MM'.

    Es frágil y produce falsos positivos; se usa solo si no hay JSON embebido.
    Cada resultado se marca con raw_snippet para revisión manual.
    """
    partidos: list[PartidoFlashscore] = []
    patron = re.compile(
        r"(?P<local>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ\s.'-]{2,40})\s*[-–—]\s*"
        r"(?P<visita>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ\s.'-]{2,40}).{0,200}?"
        r"(?P<hora>\d{1,2}:\d{2})",
        flags=re.IGNORECASE | re.DOTALL,
    )
    for match in patron.finditer(html):
        local = match.group("local").strip()
        visitante = match.group("visita").strip()
        hora = match.group("hora")
        if any(palabra in local.lower() for palabra in ("flashscore", "home", "about", "contact")):
            continue
        if any(palabra in visitante.lower() for palabra in ("flashscore", "home", "about", "contact")):
            continue
        try:
            hh, mm = hora.split(":")
            ahora_ar = datetime.now(TZ_AR)
            naive = ahora_ar.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
            if naive < ahora_ar:
                naive += timedelta(days=1)
            fecha_utc = naive.replace(tzinfo=TZ_AR).astimezone(UTC)
        except ValueError:
            fecha_utc = None
        fecha_ar = fecha_utc.astimezone(TZ_AR) if fecha_utc else None
        clave = generar_clave_unica("flashscore_generico", local, visitante, fecha_ar)
        partidos.append(
            PartidoFlashscore(
                clave_unica=clave,
                liga="flashscore",
                torneo="",
                equipo_local=local,
                equipo_visitante=visitante,
                fecha_inicio_utc=fecha_utc,
                fecha_inicio_ar=fecha_ar,
                estado="programado",
                raw_snippet=match.group(0)[:200],
            )
        )
    return partidos


def extraer_partidos_desde_html(
    html: str,
    filtro: FiltroRelevancia,
    diagnosticos: Optional[list[str]] = None,
) -> list[PartidoFlashscore]:
    """Extrae partidos del HTML de Flashscore usando varias estrategias."""
    if not html:
        if diagnosticos is not None:
            diagnosticos.append("La respuesta HTML está vacía.")
        return []

    partidos: list[PartidoFlashscore] = []
    errores_json: list[str] = []

    try:
        objetos_json = _buscar_json_embebido(html, errores_json)
        partidos_json = _extraer_partidos_desde_json(objetos_json, filtro)
        if partidos_json:
            logger.info("Partidos extraídos desde JSON embebido: %d", len(partidos_json))
            partidos.extend(partidos_json)
        if diagnosticos is not None:
            diagnosticos.append(
                f"JSON embebido: {len(objetos_json)} bloque(s), "
                f"{len(partidos_json)} partido(s) extraído(s)."
            )
            diagnosticos.extend(errores_json)
    except Exception as exc:  # pragma: no cover - respuesta inesperada del sitio
        logger.warning("Fallo extrayendo JSON embebido: %s", exc)
        if diagnosticos is not None:
            diagnosticos.append(f"Error leyendo JSON embebido: {type(exc).__name__}: {exc}")

    if not partidos:
        try:
            logger.info("JSON embebido no disponible; usando regex fallback sobre HTML.")
            partidos_regex = _extraer_partidos_regex(html)
            partidos.extend(partidos_regex)
            if diagnosticos is not None:
                diagnosticos.append(
                    f"Regex fallback: {len(partidos_regex)} coincidencia(s)."
                )
        except Exception as exc:  # pragma: no cover
            logger.warning("Fallo extrayendo por regex: %s", exc)
            if diagnosticos is not None:
                diagnosticos.append(
                    f"Error en regex fallback: {type(exc).__name__}: {exc}"
                )

    return partidos


# ---------------------------------------------------------------------------
# Filtrado por relevancia
# ---------------------------------------------------------------------------

def _coincide_filtro(texto: Optional[str], valores: frozenset[str]) -> bool:
    if not valores:
        return True
    if not texto:
        return False
    slug = normalizar_slug(texto)
    return any(normalizar_slug(v) in slug for v in valores)


def filtrar_por_relevancia(
    partidos: list[PartidoFlashscore],
    filtro: FiltroRelevancia,
) -> list[PartidoFlashscore]:
    """Filtra partidos según ligas, copas, selecciones o equipos configurables."""
    if filtro.incluir_todos_si_vacio and not any(
        (filtro.ligas, filtro.copas, filtro.selecciones, filtro.equipos)
    ):
        return list(partidos)

    resultado: list[PartidoFlashscore] = []
    for p in partidos:
        texto_contexto = " ".join(
            [p.liga, p.torneo, p.equipo_local, p.equipo_visitante]
        )
        if (
            _coincide_filtro(p.liga, filtro.ligas)
            or _coincide_filtro(p.torneo, filtro.copas)
            or _coincide_filtro(texto_contexto, filtro.selecciones)
            or _coincide_filtro(p.equipo_local, filtro.equipos)
            or _coincide_filtro(p.equipo_visitante, filtro.equipos)
        ):
            resultado.append(p)
    return resultado


# ---------------------------------------------------------------------------
# API principal
# ---------------------------------------------------------------------------

def obtener_partidos_del_dia(
    fecha_ar: Optional[datetime] = None,
    filtro: Optional[FiltroRelevancia] = None,
    url_base: str = "https://www.flashscore.com.ar/",
) -> ResultadoScraping:
    """Obtiene partidos del día desde Flashscore y los normaliza.

    Args:
        fecha_ar: Fecha en America/Argentina/Buenos_Aires. Default hoy.
        filtro: Criterios de relevancia. Default FiltroRelevancia() (todos).
        url_base: URL base de Flashscore (se puede sobrescribir para pruebas).

    Returns:
        ResultadoScraping con partidos normalizados, errores y contadores.
    """
    if filtro is None:
        filtro = FiltroRelevancia()
    if fecha_ar is None:
        fecha_ar = datetime.now(TZ_AR)

    resultado = ResultadoScraping(fuente="flashscore")

    # Flashscore es una SPA; la URL base puede no devolver los partidos en HTML crudo.
    # Se intenta la URL base y, si falla, se registra el error sin romper la app.
    try:
        html, error = obtener_html_flashscore(url_base)
    except Exception as exc:  # pragma: no cover - red/cliente inesperado
        error = f"Error inesperado consultando Flashscore ({type(exc).__name__}): {exc}"
        html = None
    if error:
        resultado.errores.append(error)
        resultado.diagnostico = error
        logger.error("No se pudo obtener HTML de Flashscore: %s", error)
        return resultado

    diagnosticos_parseo: list[str] = []
    try:
        partidos_crudos = extraer_partidos_desde_html(
            html or "",
            filtro,
            diagnosticos_parseo,
        )
    except Exception as exc:  # pragma: no cover - parseo defensivo
        error_parseo = (
            f"Error parseando HTML de Flashscore ({type(exc).__name__}): {exc}"
        )
        resultado.errores.append(error_parseo)
        resultado.diagnostico = error_parseo
        logger.exception("Error parseando HTML de Flashscore")
        return resultado

    resultado.total_encontrado = len(partidos_crudos)

    # Filtrar por relevancia
    partidos_filtrados = filtrar_por_relevancia(partidos_crudos, filtro)

    # Validar mínimos (clave única y equipos no vacíos)
    partidos_validos: list[PartidoFlashscore] = []
    for p in partidos_filtrados:
        if not p.equipo_local or not p.equipo_visitante:
            continue
        if not p.clave_unica:
            continue
        partidos_validos.append(p)

    resultado.partidos = partidos_validos
    resultado.total_valido = len(partidos_validos)
    resumen = (
        f"Encontrados: {resultado.total_encontrado} | "
        f"Válidos tras filtros: {resultado.total_valido}."
    )
    if resultado.total_encontrado == 0:
        resumen += (
            f" Flashscore respondió con {len(html or '')} caracteres HTML, "
            "pero no se detectaron partidos; puede ser contenido dinámico, "
            "bloqueo del sitio o un cambio de formato."
        )
    elif resultado.total_valido == 0:
        resumen += " Ningún partido extraído superó los filtros o la validación."
    if diagnosticos_parseo:
        resumen += " " + " ".join(diagnosticos_parseo)
    resultado.diagnostico = resumen
    return resultado


# ---------------------------------------------------------------------------
# Integración con base de datos (callbacks, sin acoplar a psycopg2)
# ---------------------------------------------------------------------------

def sincronizar_partidos_con_db(
    partidos: list[PartidoFlashscore],
    obtener_existente: Callable[[str], Optional[dict]],
    insertar_o_actualizar: Callable[[PartidoFlashscore], None],
) -> dict:
    """Sincroniza una lista de partidos contra una base de datos genérica.

    Args:
        partidos: partidos normalizados de Flashscore.
        obtener_existente(clave_unica): devuelve dict existente o None.
        insertar_o_actualizar(partido): ejecuta el upsert en la BD.

    Returns:
        Dict con contadores creados/actualizados/omitidos/errores.
    """
    stats = {"creados": 0, "actualizados": 0, "omitidos": 0, "errores": 0}

    for p in partidos:
        try:
            existente = obtener_existente(p.clave_unica)
            if existente is None:
                insertar_o_actualizar(p)
                stats["creados"] += 1
            else:
                insertar_o_actualizar(p)
                stats["actualizados"] += 1
        except Exception as exc:  # pragma: no cover - error de BD
            logger.error("Error sincronizando partido %s: %s", p.clave_unica, exc)
            stats["errores"] += 1

    return stats


# ---------------------------------------------------------------------------
# Prueba standalone (solo si se ejecuta directamente)
# ---------------------------------------------------------------------------

if __name__ == "__main__":  # pragma: no cover
    import sys

    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(levelname)s %(name)s: %(message)s")

    # Ejemplo de filtro: solo ligas argentinas y equipos específicos.
    filtro = FiltroRelevancia(
        ligas=frozenset({"liga profesional", "copa argentina"}),
        equipos=frozenset({"boca", "river", "racing", "independiente"}),
    )

    res = obtener_partidos_del_dia(filtro=filtro)
    if res.diagnostico and res.diagnostico not in res.errores:
        print(f"Diagnóstico: {res.diagnostico}")
    if not res.diagnostico and not res.errores:
        print(f"Encontrados: {res.total_encontrado} | Válidos: {res.total_valido}")
    for error in res.errores:
        print(f"Error: {error}")
    for p in res.partidos[:10]:
        print(
            f"[{p.clave_unica}] {p.equipo_local} vs {p.equipo_visitante} "
            f"| {p.estado} | {p.fecha_inicio_ar} AR | {p.liga}"
        )