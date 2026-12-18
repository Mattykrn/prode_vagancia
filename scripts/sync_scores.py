"""
scripts/sync_scores.py
======================
CLI aislado para actualización automática de marcadores finales usando
TheSportsDB (API pública gratuita v1, clave `3`).

No depende de Streamlit ni de la app. Se conecta a Supabase/PostgreSQL
directamente con psycopg2 usando DATABASE_URL.

Diseño defensivo (no rompe nada):
  - SOLO lee partidos de `partidos` cuyo estado NO sea FINALIZADO y cuya
    fecha/hora ya haya iniciado (normalizando todo a America/Argentina/Buenos_Aires / UTC).
  - Consulta TheSportsDB (eventsday.php) por cada fecha pendiente, respetando
    el límite gratuito (pausa breve entre requests y timeouts claros).
  - Hace match contra TheSportsDB por nombre normalizado + fecha, usando un
    diccionario de alias (EQUIPOS_ALIAS_JSON) sin tocar ni escribir los nombres
    guardados en `partidos`.
  - Upsert idempotente: solo UPDATE cuando cambien goles o estado, y solo si
    hay match claro. Si intHomeScore/intAwayScore son null, NO se pisan los
    marcadores ya guardados (NO_SCORE, skipped).
  - Si la red falla parcialmente, imprime error y sigue; sale con código 0
    salvo que falle la conexión a la base de datos.
  - Soporta --dry-run para probar sin escribir nada.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import requests
import psycopg2
from psycopg2.extras import RealDictCursor

# Asegurar imports desde la raíz del repo.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


# ---------------------------------------------------------------------------
# Variables de entorno
# ---------------------------------------------------------------------------
def _cargar_env_local() -> None:
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    env_path = os.path.abspath(env_path)
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding="utf-8") as fh:
        for linea in fh:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env_local()

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

THE_SPORTS_DB_BASE = "https://www.thesportsdb.com/api/v1/json/3"
THE_SPORTS_DB_KEY = "3"  # clave pública gratuita v1 (no requiere tarjeta)

# Pausa entre requests para respetar el límite gratuito de TheSportsDB.
REQUEST_TIMEOUT_SEGUNDOS = 10
PAUSA_ENTRE_REQUESTS_SEGUNDOS = 1.2
MAX_REINTENTOS = 2

# Diccionario de alias: slug_normalizado_de_thesportsdb -> slug_normalizado_de_db.
# Se usa SOLO para hacer el match. Nunca se escriben estos valores en `partidos`.
ALIAS_ENV = os.environ.get("EQUIPOS_ALIAS_JSON", "").strip()
ALIAS_MAP: dict[str, str] = {}
if ALIAS_ENV:
    try:
        ALIAS_MAP = json.loads(ALIAS_ENV)
    except json.JSONDecodeError:
        ALIAS_MAP = {}

ESTADO_FINALIZADO = "finalizado"
ESTADO_EN_JUEGO = "en_juego"

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")
UTC = timezone.utc

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "ElPotreroProde-sync/1.0 (contact: admin@example.com)"
)


# ---------------------------------------------------------------------------
# Utilidades de texto (locales, para aislar el script)
# ---------------------------------------------------------------------------
def _quitar_acentos(texto: str) -> str:
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar_slug(texto: Optional[str]) -> str:
    if not texto:
        return ""
    texto = _quitar_acentos(str(texto).strip().lower())
    texto = re.sub(r"\s+", "_", texto)
    texto = re.sub(r"[^a-z0-9_]", "", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto


# ---------------------------------------------------------------------------
# TheSportsDB: HTTP y parseo
# ---------------------------------------------------------------------------
def _thesportsdb_get(path: str, params: dict) -> tuple[Optional[dict], Optional[str]]:
    """GET a TheSportsDB con reintentos, timeouts y headers de navegador."""
    url = f"{THE_SPORTS_DB_BASE}/{path}"
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    ultimo_error: Optional[str] = None
    for intento in range(MAX_REINTENTOS + 1):
        try:
            resp = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SEGUNDOS,
            )
            if resp.status_code == 429:
                ultimo_error = "Rate limit de TheSportsDB (HTTP 429)"
                if intento < MAX_REINTENTOS:
                    time.sleep(PAUSA_ENTRE_REQUESTS_SEGUNDOS * (intento + 1))
                    continue
                return None, ultimo_error
            if resp.status_code >= 400:
                ultimo_error = f"HTTP {resp.status_code} consultando TheSportsDB"
                return None, ultimo_error
            resp.raise_for_status()
            datos = resp.json()
            return datos, None
        except requests.Timeout as exc:
            ultimo_error = f"Timeout consultando TheSportsDB: {exc}"
            if intento < MAX_REINTENTOS:
                time.sleep(PAUSA_ENTRE_REQUESTS_SEGUNDOS * (intento + 1))
                continue
            return None, ultimo_error
        except requests.RequestException as exc:
            ultimo_error = f"Error de red consultando TheSportsDB: {exc}"
            return None, ultimo_error
        except ValueError as exc:
            ultimo_error = f"Respuesta JSON inválida de TheSportsDB: {exc}"
            return None, ultimo_error
    return None, ultimo_error or "Error desconocido consultando TheSportsDB"


def obtener_eventos_del_dia(fecha_ar_str: str) -> tuple[list[dict], list[str]]:
    """
    Devuelve (eventos, errores) de TheSportsDB para una fecha YYYY-MM-DD (hora AR).
    """
    errores: list[str] = []
    datos, error = _thesportsdb_get(
        "eventsday.php",
        {"d": fecha_ar_str, "s": "Soccer"},
    )
    if error:
        errores.append(error)
        return [], errores
    if not datos or not isinstance(datos, dict):
        errores.append("TheSportsDB no devolvió un objeto JSON válido.")
        return [], errores
    eventos = datos.get("events") or []
    if not isinstance(eventos, list):
        errores.append("El campo 'events' de TheSportsDB no es una lista.")
        return [], errores
    return eventos, errores


def _parsear_fecha_evento_thesportsdb(evento: dict) -> Optional[datetime]:
    """
    Construye un datetime aware UTC a partir de dateEvent (YYYY-MM-DD) y strTime (HH:MM)
    de TheSportsDB, interpretados en America/Argentina/Buenos_Aires.
    """
    date_event = evento.get("dateEvent")
    str_time = evento.get("strTime") or evento.get("strDate") or ""
    if not date_event:
        return None
    try:
        fecha = datetime.strptime(str(date_event), "%Y-%m-%d").date()
    except ValueError:
        return None
    hora = 0
    minuto = 0
    m = re.match(r"(\d{1,2}):(\d{2})", str(str_time))
    if m:
        hora = int(m.group(1))
        minuto = int(m.group(2))
    try:
        dt_ar = datetime(fecha.year, fecha.month, fecha.day, hora, minuto, tzinfo=TZ_AR)
    except ValueError:
        return None
    return dt_ar.astimezone(UTC)


def mapear_estado_thesportsdb(
    str_status: Optional[str],
    int_home_score: Optional[int],
    int_away_score: Optional[int],
) -> str:
    """
    Mapea strStatus de TheSportsDB a un estado canonico de la app.
    Si hay goles definidos y el estado es FT, devuelve finalizado.
    Si el partido está en curso, devuelve en_juego.
    """
    status = (str_status or "").strip().upper()
    tiene_goles = int_home_score is not None and int_away_score is not None

    if status in ("FT", "AET", "PEN", "FINISHED", "ENDED"):
        return ESTADO_FINALIZADO
    if status in ("LIVE", "1ST HALF", "2ND HALF", "HT", "ET", "IN PLAY", "IN_PLAY"):
        return ESTADO_EN_JUEGO
    if tiene_goles and status in ("", "TBD", "NS", "SCHEDULED"):
        # Algunos ligas marcan FT sin strStatus pero ya tienen goles.
        return ESTADO_FINALIZADO
    return "pendiente"


# ---------------------------------------------------------------------------
# Base de datos (psycopg2, mismo estilo que app.py)
# ---------------------------------------------------------------------------
def conectar():
    if not DATABASE_URL:
        raise RuntimeError("Falta configurar DATABASE_URL.")
    return psycopg2.connect(DATABASE_URL, connect_timeout=10)


def _escribir_meta(conn, clave: str, valor: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO meta (clave, valor)
            VALUES (%s, %s)
            ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor
            """,
            (clave, valor),
        )
    conn.commit()


def obtener_partidos_activos(conn, ahora_utc: datetime):
    """
    Devuelve partidos que NO estén finalizados y cuya ventana ya arrancó.

    Criterio: estado <> 'finalizado' y la fecha de inicio (o cierre/apertura
    de respaldo) ya es <= ahora en UTC. Excluye futuros y finalizados.
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT id, fecha_matchday, fecha_inicio_utc, fecha_apertura,
                   fecha_cierre, equipo_local, equipo_visitante,
                   gol_local_real, gol_visitante_real, estado
            FROM partidos
            WHERE estado <> %s
              AND COALESCE(fecha_inicio_utc, fecha_cierre, fecha_apertura) <= %s
            ORDER BY COALESCE(fecha_inicio_utc, fecha_cierre) ASC NULLS LAST, id
            """,
            ("finalizado", ahora_utc),
        )
        return cur.fetchall()


def actualizar_marcador(
    conn, partido_id: int, nuevo_estado: str,
    nuevo_gl: Optional[int], nuevo_gv: Optional[int],
) -> bool:
    """
    Actualiza estado/goles solo si cambiaron respecto al valor actual.
    Devuelve True si se escribió algo, False si no hubo cambios.
    Nunca pisa marcadores válidos si los valores nuevos son None y ya había valores.
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT estado, gol_local_real, gol_visitante_real
            FROM partidos WHERE id = %s
            """,
            (partido_id,),
        )
        fila = cur.fetchone()
        if not fila:
            return False

        # Si ya hay goles guardados y los nuevos son None, no se pisan.
        ya_tiene_goles = (
            fila["gol_local_real"] is not None
            and fila["gol_visitante_real"] is not None
        )
        if ya_tiene_goles and nuevo_gl is None and nuevo_gv is None:
            return False

        if (
            fila["estado"] == nuevo_estado
            and fila["gol_local_real"] == nuevo_gl
            and fila["gol_visitante_real"] == nuevo_gv
        ):
            return False

        cur.execute(
            """
            UPDATE partidos
               SET estado = %s,
                   gol_local_real = %s,
                   gol_visitante_real = %s,
                   actualizado_en = NOW()
             WHERE id = %s
            """,
            (nuevo_estado, nuevo_gl, nuevo_gv, partido_id),
        )
        conn.commit()
        return True


# ---------------------------------------------------------------------------
# TheSportsDB: indexado y match
# ---------------------------------------------------------------------------
def _fecha_ar_str(dt) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(TZ_AR).strftime("%Y-%m-%d")


def indexar_eventos(eventos: list[dict]) -> dict:
    """
    Indexa eventos de TheSportsDB por (slug_home, slug_away, fecha_ar).
    Devuelve dict clave -> evento (se queda con el primero).
    """
    indice: dict = {}
    for ev in eventos:
        home = normalizar_slug(ev.get("strHomeTeam"))
        away = normalizar_slug(ev.get("strAwayTeam"))
        dt_utc = _parsear_fecha_evento_thesportsdb(ev)
        fecha_ar = _fecha_ar_str(dt_utc) if dt_utc else None
        if not home or not away:
            continue
        indice.setdefault((home, away, fecha_ar), ev)
    return indice


def buscar_match(partido_db, indice, alias_map):
    """
    Busca un evento de TheSportsDB que coincida con el partido de la base.
    Match por nombre normalizado (aplicando alias al nombre de TheSportsDB)
    y misma fecha en Argentina.
    """
    slug_local_db = normalizar_slug(partido_db["equipo_local"])
    slug_visita_db = normalizar_slug(partido_db["equipo_visitante"])
    fecha_db = _fecha_ar_str(partido_db["fecha_inicio_utc"])

    for (slug_local, slug_visita, fecha), ev in indice.items():
        local_ok = (alias_map.get(slug_local, slug_local) == slug_local_db)
        visita_ok = (alias_map.get(slug_visita, slug_visita) == slug_visita_db)
        if not (local_ok and visita_ok):
            continue
        if fecha is not None and fecha_db is not None and fecha != fecha_db:
            continue
        return ev
    return None


# ---------------------------------------------------------------------------
# Sincronización principal
# ---------------------------------------------------------------------------
def sincronizar(conn, dry_run: bool = False) -> dict:
    ahora_utc = datetime.now(UTC)
    ahora_ar = datetime.now(TZ_AR)

    resumen = {
        "revisados": 0,
        "matched": 0,
        "not_found": 0,
        "no_score": 0,
        "actualizados": 0,
        "sin_cambios": 0,
        "errores": 0,
        "detalle": [],
    }

    # 1) Obtener partidos activos de la base.
    try:
        partidos_db = obtener_partidos_activos(conn, ahora_utc)
    except Exception as exc:
        resumen["errores"] += 1
        resumen["detalle"].append(f"[ERROR BD] No se pudieron leer partidos: {exc}")
        return resumen

    resumen["revisados"] = len(partidos_db)
    if not partidos_db:
        resumen["detalle"].append("No hay partidos activos para sincronizar.")

    # 2) Fechas distintas (en AR) de los partidos activos a consultar.
    fechas_a_consultar = set()
    for pdb in partidos_db:
        f = _fecha_ar_str(pdb["fecha_inicio_utc"])
        if f:
            fechas_a_consultar.add(f)

    # 3) Consultar TheSportsDB por fecha e indexar eventos.
    indice_eventos: dict = {}
    for fecha in sorted(fechas_a_consultar):
        eventos, errores = obtener_eventos_del_dia(fecha)
        for err in errores:
            resumen["detalle"].append(f"[AVISO THE_SPORTS_DB {fecha}] {err}")
        indice_eventos.update(indexar_eventos(eventos))
        if len(fechas_a_consultar) > 1:
            time.sleep(PAUSA_ENTRE_REQUESTS_SEGUNDOS)

    # 4) Para cada partido de la base, buscar match y actualizar si cambió.
    for pdb in partidos_db:
        partido_id = int(pdb["id"])
        nombre = f"{pdb['equipo_local']} vs {pdb['equipo_visitante']} (ID {partido_id})"

        ev = buscar_match(pdb, indice_eventos, ALIAS_MAP)
        if ev is None:
            resumen["not_found"] += 1
            resumen["detalle"].append(
                f"[NOT_FOUND] {nombre} | sin evento en TheSportsDB"
            )
            continue

        resumen["matched"] += 1

        str_home = ev.get("strHomeTeam")
        str_away = ev.get("strAwayTeam")
        int_home_score = ev.get("intHomeScore")
        int_away_score = ev.get("intAwayScore")
        str_status = ev.get("strStatus")

        # Convertir scores a int (TheSportsDB devuelve strings o null).
        gl: Optional[int] = None
        gv: Optional[int] = None
        try:
            if int_home_score is not None:
                gl = int(int_home_score)
        except (TypeError, ValueError):
            gl = None
        try:
            if int_away_score is not None:
                gv = int(int_away_score)
        except (TypeError, ValueError):
            gv = None

        # Si no hay scores, no se pisa nada (NO_SCORE).
        if gl is None or gv is None:
            resumen["no_score"] += 1
            resumen["detalle"].append(
                f"[NO_SCORE] {nombre} | TheSportsDB: {str_home} vs {str_away} | "
                f"scores no disponibles (no se pisan marcadores guardados)"
            )
            continue

        nuevo_estado = mapear_estado_thesportsdb(str_status, gl, gv)

        if dry_run:
            resumen["detalle"].append(
                f"[DRY-RUN] {nombre} | match TheSportsDB: {str_home} vs {str_away} | "
                f"estado={nuevo_estado} goles={gl}-{gv} (no se escribe)"
            )
            resumen["sin_cambios"] += 1
            continue

        try:
            cambio = actualizar_marcador(conn, partido_id, nuevo_estado, gl, gv)
            if cambio:
                resumen["actualizados"] += 1
                resumen["detalle"].append(
                    f"[MATCHED] {nombre} | TheSportsDB: {str_home} vs {str_away} | "
                    f"estado={nuevo_estado} goles={gl}-{gv}"
                )
            else:
                resumen["sin_cambios"] += 1
                resumen["detalle"].append(
                    f"[SIN CAMBIOS] {nombre} | estado={nuevo_estado} goles={gl}-{gv}"
                )
        except Exception as exc:
            resumen["errores"] += 1
            resumen["detalle"].append(
                f"[ERROR] {nombre} | {type(exc).__name__}: {exc}"
            )

    # 5) Guardar meta de última sincronización (no toca partidos/pronosticos).
    try:
        estado_meta = "ok" if resumen["errores"] == 0 else "error_parcial"
        _escribir_meta(conn, "last_score_sync_utc", ahora_utc.isoformat())
        _escribir_meta(conn, "last_score_sync_status", estado_meta)
    except Exception as exc:
        resumen["errores"] += 1
        resumen["detalle"].append(f"[ERROR META] No se pudo guardar última sync: {exc}")

    return resumen


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Actualiza marcadores finales desde TheSportsDB (CLI aislado)."
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="No escribe en la base; solo muestra qué haría.")
    args = parser.parse_args(argv)

    if not DATABASE_URL:
        print("ERROR: DATABASE_URL no configurada.", file=sys.stderr)
        return 2

    try:
        conn = conectar()
    except Exception as exc:
        print(f"ERROR: No se pudo conectar a la base de datos: {exc}", file=sys.stderr)
        return 1

    try:
        resumen = sincronizar(conn, dry_run=args.dry_run)
    finally:
        conn.close()

    for linea in resumen["detalle"]:
        print(linea)

    print(
        "--- Resumen ---\n"
        f"Revisados: {resumen['revisados']} | "
        f"Matcheados: {resumen['matched']} | "
        f"No encontrados: {resumen['not_found']} | "
        f"Sin score: {resumen['no_score']} | "
        f"Actualizados: {resumen['actualizados']} | "
        f"Sin cambios: {resumen['sin_cambios']} | "
        f"Errores: {resumen['errores']}"
    )

    # Código 0 aunque haya fallos parciales de red (no llenar GH Actions de alertas).
    # Código 1 solo si falló totalmente la lectura de la base.
    return 1 if (resumen["errores"] > 0 and resumen["revisados"] == 0) else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
