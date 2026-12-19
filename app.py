"""
app.py — El Potrero Prode ⚽ (Auth Clásica + Supabase PostgreSQL + API-Football + UI Futbolera)
======================================================================================

Aplicación web en Streamlit lista para Render.com:
  - Registro y login clásico con usuario, contraseña (bcrypt) y código de grupo
  - Conexión a Supabase PostgreSQL (`psycopg2` + `sslmode=require` + `@st.cache_resource`)
  - Sincronización automática con API-Football (Liga Profesional Argentina) cada 15 min
  - Cálculo de puntajes con Pandas (3 pts exacto, 1 pt signo, 0 pts fallo)
  - Diseño oscuro estilo cancha de fútbol
"""

from __future__ import annotations

import hashlib
import html
import importlib
import ipaddress
import os
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable, TypeVar
from zoneinfo import ZoneInfo

import bcrypt
import numpy as np
import pandas as pd
import psycopg2
from psycopg2 import sql as psycopg2_sql
from psycopg2.extensions import cursor as PostgresCursor, parse_dsn
import requests
import streamlit as st

from scraper_flashscore import (
    FiltroRelevancia,
    PartidoFlashscore,
    ResultadoScraping,
    obtener_partidos_del_dia,
)


# ---------------------------------------------------------------------------
# Configuración de página
# ---------------------------------------------------------------------------
st.set_page_config(page_title="El Potrero Prode", page_icon="⚽", layout="centered")


# ---------------------------------------------------------------------------
# Variables de entorno (en local lee .env si existe; en Render usa Env Vars)
# ---------------------------------------------------------------------------
def _cargar_env_local() -> None:
    """Carga `.env` local en os.environ sin sobrescribir variables ya definidas."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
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
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin").strip()
GROUP_CODE = os.environ.get("GROUP_CODE", "").strip()

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")
API_FOOTBALL_KEY = os.environ.get("API_FOOTBALL_KEY", "").strip()
URL_FOOTBALL = "https://v3.football.api-sports.io/fixtures"
LEAGUE_ID = 135
SEASON = 2026
THROTTLE_MINUTOS = 15
PUNTOS_EXACTO = 3
PUNTOS_SIGNO = 1
MAX_GOLES = 20
# Minutos antes del inicio (hora AR) en que se cierran los pronósticos.
# 0 = se cierran exactamente al pitazo inicial.
CIERRE_PRONOSTICOS_MINUTOS_ANTES = int(os.environ.get("CIERRE_PRONOSTICOS_MINUTOS_ANTES", "0"))

# ---------------------------------------------------------------------------
# Configuración de Flashscore (fuente complementaria de partidos y horarios)
# ---------------------------------------------------------------------------
FLASHSCORE_URL_BASE = os.environ.get("FLASHSCORE_URL_BASE", "https://www.flashscore.com.ar/").strip()
FLASHSCORE_THROTTLE_MINUTOS = int(os.environ.get("FLASHSCORE_THROTTLE_MINUTOS", "15"))
FLASHSCORE_AUTO_SYNC = os.environ.get("FLASHSCORE_AUTO_SYNC", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
# Offset para generar ids numéricos de partidos desde Flashscore sin colisionar
# con los de API-Football (que usan 1_000_000_000 + fixture_id).
FLASHSCORE_ID_OFFSET = 2_000_000_000


# ---------------------------------------------------------------------------
# Estilos Futboleros (complementan .streamlit/config.toml usando .st-key-*)
# ---------------------------------------------------------------------------
def aplicar_estilos_futboleros() -> None:
    """Inyecta estilos de cancha, cards con sombra, botones verdes y marcadores."""
    st.html(
        """
        <!-- PWA: meta tags y manifest -->
        <link rel="manifest" href="/app/static/manifest.json">
        <meta name="theme-color" content="#2d5a27">
        <meta name="apple-mobile-web-app-capable" content="yes">
        <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
        <meta name="apple-mobile-web-app-title" content="Prode Vagancia">
        <link rel="apple-touch-icon" href="/app/static/apple-touch-icon.png">
        <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
        <style>
        html, body {
            overflow-x: hidden !important;
        }
        .block-container {
            max-width: 100% !important;
            padding: 0.5rem 0.75rem !important;
        }
        .potrero-hero {
            background: linear-gradient(135deg, #163313 0%, #2d5a27 55%, #1e4219 100%);
            border: 2px solid #d4af37;
            border-radius: 18px;
            padding: 1.4rem 1.6rem;
            margin-bottom: 1.1rem;
            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
            text-align: center;
        }
        .potrero-hero h1 {
            margin: 0;
            font-size: 2.35rem;
            font-weight: 800;
            color: #ffffff;
            letter-spacing: 0.4px;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
        }
        .potrero-hero p {
            margin: 0.45rem 0 0 0;
            color: #e8f5e6;
            font-size: 0.98rem;
        }
        .potrero-pill {
            display: inline-block;
            background: rgba(212, 175, 55, 0.18);
            border: 1px solid #d4af37;
            color: #f7dc6f;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 700;
            margin-top: 0.55rem;
        }
        [class*="st-key-card_"] {
            background: linear-gradient(180deg, #132416 0%, #0f1c12 100%);
            border: 1px solid #2d5a27 !important;
            border-radius: 16px !important;
            padding: 1.1rem 1.2rem !important;
            box-shadow: 0 8px 22px rgba(0, 0, 0, 0.4) !important;
            margin-bottom: 0.85rem !important;
        }
        [class*="st-key-btn_"] button,
        [class*="st-key-form_"] button[kind="primaryFormSubmit"],
        [class*="st-key-form_"] button[kind="secondaryFormSubmit"] {
            background: linear-gradient(135deg, #2d5a27 0%, #3b7634 100%) !important;
            color: #ffffff !important;
            border: 1px solid #529949 !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
            font-size: 1rem !important;
            padding: 0.65rem 1.2rem !important;
            box-shadow: 0 4px 14px rgba(45, 90, 39, 0.45) !important;
            transition: transform 0.15s ease, filter 0.15s ease !important;
        }
        [class*="st-key-btn_"] button:hover,
        [class*="st-key-form_"] button:hover {
            filter: brightness(1.14) !important;
            transform: translateY(-1px) !important;
        }
        [class*="st-key-pl_"] input,
        [class*="st-key-pv_"] input {
            font-size: 1.45rem !important;
            font-weight: 800 !important;
            text-align: center !important;
            color: #ffffff !important;
            background-color: #0b140d !important;
            border: 1px solid #3c7735 !important;
            border-radius: 10px !important;
        }
        .match-vs {
            text-align: center;
            font-weight: 900;
            font-size: 1.05rem;
            color: #d4af37;
            background: rgba(212, 175, 55, 0.12);
            border: 1px solid rgba(212, 175, 55, 0.45);
            border-radius: 8px;
            padding: 0.35rem 0.2rem;
        }
        .match-team-home {
            text-align: right;
            font-weight: 700;
            font-size: 1.05rem;
            color: #ffffff;
        }
        .match-team-away {
            text-align: left;
            font-weight: 700;
            font-size: 1.05rem;
            color: #ffffff;
        }
        .match-date-badge {
            display: inline-block;
            font-size: 0.8rem;
            font-weight: 700;
            color: #cfe8cc;
            background: rgba(45, 90, 39, 0.35);
            border: 1px solid #2d5a27;
            border-radius: 999px;
            padding: 0.15rem 0.7rem;
            margin-bottom: 0.5rem;
        }
        .match-pred-badge {
            display: inline-block;
            font-size: 0.86rem;
            font-weight: 700;
            color: #f7dc6f;
            background: rgba(212, 175, 55, 0.14);
            border: 1px solid rgba(212, 175, 55, 0.5);
            border-radius: 999px;
            padding: 0.22rem 0.75rem;
            margin-top: 0.45rem;
        }
        .match-pred-empty {
            display: inline-block;
            font-size: 0.84rem;
            font-weight: 600;
            color: #a9c4a6;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid #2a4d2c;
            border-radius: 999px;
            padding: 0.22rem 0.75rem;
            margin-top: 0.45rem;
        }
        .league-table {
            width: 100%;
            border-collapse: collapse;
            border-radius: 12px;
            overflow: hidden;
            font-size: 0.96rem;
        }
        .league-table thead tr {
            background: linear-gradient(90deg, #2d5a27, #22461e);
            color: #ffffff;
            text-transform: uppercase;
            font-size: 0.8rem;
            letter-spacing: 0.6px;
        }
        .league-table th, .league-table td {
            padding: 0.72rem 0.75rem;
            text-align: center;
            border-bottom: 1px solid #213c24;
        }
        .league-table th.col-left, .league-table td.col-left {
            text-align: left;
        }
        .league-table tbody tr:nth-child(odd) {
            background-color: #101e13;
        }
        .league-table tbody tr:nth-child(even) {
            background-color: #152819;
        }
        .league-table tbody tr.leader-row {
            background: linear-gradient(90deg, rgba(212, 175, 55, 0.25), rgba(45, 90, 39, 0.32)) !important;
            border-left: 4px solid #d4af37;
            font-weight: 700;
            color: #fff8dc;
        }
        .league-table td.pts-cell {
            font-weight: 800;
            color: #f7dc6f;
        }
        .potrero-footer {
            margin-top: 2rem;
            padding: 1rem 0 0.5rem 0;
            border-top: 1px solid #244427;
            text-align: center;
            color: #a9c4a6;
            font-size: 0.9rem;
        }
        </style>
        <!-- PWA: registro seguro del Service Worker (solo HTTPS o localhost) -->
        <script>
        (function () {
            var isSecure = window.isSecureContext || window.location.hostname === "localhost" ||
                window.location.hostname === "127.0.0.1";
            if (!isSecure || !("serviceWorker" in navigator)) {
                return;
            }
            window.addEventListener("load", function () {
                navigator.serviceWorker.register("/app/static/sw.js")
                    .then(function (registration) {
                        // console.log("SW registrado:", registration.scope);
                    })
                    .catch(function (error) {
                        // console.error("Fallo al registrar SW:", error);
                    });
            });
        })();
        </script>
        """
    )


def render_header() -> None:
    st.html(
        """
        <div class="potrero-hero">
            <h1>⚽ El Potrero Prode</h1>
            <p>Liga Profesional Argentina · Pronósticos en vivo con amigos</p>
            <span class="potrero-pill">🎯 3 pts exacto · 🔥 1 pt signo · 🏆 0 pts falla</span>
        </div>
        """
    )


def render_footer() -> None:
    st.html('<div class="potrero-footer">Hecho con pasión futbolera ⚽</div>')


# ---------------------------------------------------------------------------
# Base de datos (Supabase PostgreSQL con psycopg2 + @st.cache_resource)
# ---------------------------------------------------------------------------
ESTADOS_PARTIDOS = (
    "pendiente",
    "finalizado",
    "en_juego",
    "suspendido",
    "postergado",
    "anulado",
)
ESTADOS_PARTIDOS_SQL = ", ".join(f"'{estado}'" for estado in ESTADOS_PARTIDOS)
ESTADOS_ADMIN_PARTIDOS = {
    "Abierto/cerrado (según fechas)": "pendiente",
    "En juego": "en_juego",
    "Suspendido": "suspendido",
    "Postergado": "postergado",
    "Anulado": "anulado",
    "Finalizado": "finalizado",
}

SCHEMA_SQL = f"""
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    group_code    TEXT DEFAULT '',
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS partidos (
    id                 BIGINT PRIMARY KEY,
    fecha_matchday     TEXT   NOT NULL,
    fecha_inicio_utc   TIMESTAMPTZ,
    fecha_apertura     TIMESTAMPTZ,
    fecha_cierre       TIMESTAMPTZ,
    equipo_local       TEXT   NOT NULL,
    equipo_visitante   TEXT   NOT NULL,
    gol_local_real     INTEGER,
    gol_visitante_real INTEGER,
    estado             TEXT   NOT NULL,
    gestion_manual     BOOLEAN NOT NULL DEFAULT FALSE,
    actualizado_en     TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT partidos_estado_check CHECK (estado IN ({ESTADOS_PARTIDOS_SQL})),
    CONSTRAINT partidos_estado_goles_check CHECK (
        (estado = 'finalizado' AND gol_local_real IS NOT NULL AND gol_visitante_real IS NOT NULL)
        OR (estado <> 'finalizado')
    )
);

CREATE TABLE IF NOT EXISTS pronosticos (
    id             SERIAL PRIMARY KEY,
    username       TEXT   NOT NULL,
    partido_id     BIGINT NOT NULL REFERENCES partidos(id) ON DELETE CASCADE,
    pred_local     INTEGER NOT NULL,
    pred_visitante INTEGER NOT NULL,
    actualizado    TIMESTAMP DEFAULT NOW(),
    UNIQUE (username, partido_id)
);

CREATE TABLE IF NOT EXISTS meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""

_TRANSACTION_RESULT = TypeVar("_TRANSACTION_RESULT")


def _host_es_local(host: str | None) -> bool:
    if not host:
        return True

    host = host.strip().lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _nueva_conexion():
    kwargs = {"connect_timeout": 10}
    parametros = parse_dsn(DATABASE_URL)
    if "sslmode" not in parametros and not _host_es_local(parametros.get("host")):
        kwargs["sslmode"] = "require"
    return psycopg2.connect(DATABASE_URL, **kwargs)


def validar_database_url() -> None:
    """Detiene la app con un mensaje claro si DATABASE_URL no está configurada."""
    if not DATABASE_URL:
        st.error(
            "Falta configurar `DATABASE_URL`. Definila en las Environment Variables "
            "de Render o en tu archivo `.env` local antes de iniciar la app.",
            icon=":material/error:",
        )
        st.stop()


@st.cache_resource
def get_connection():
    """Mantiene una conexión cacheada a Supabase PostgreSQL con sslmode=require."""
    return _nueva_conexion()


def _obtener_conexion_activa():
    conn = get_connection()
    if conn.closed:
        get_connection.clear()
        conn = get_connection()
    return conn


def execute_query(query: str, params: tuple | None = None, fetch: bool = False):
    """
    Ejecuta una consulta SQL en PostgreSQL con manejo de errores, reconexión
    automática si la conexión cacheada cayó y rollback ante cualquier falla.
    """
    for intento in range(2):
        conn = _obtener_conexion_activa()
        try:
            with conn.cursor() as cur:
                cur.execute(query, params or ())
                resultado = None
                if fetch:
                    rows = cur.fetchall()
                    cols = [d[0] for d in cur.description] if cur.description else []
                    resultado = (rows, cols)
            conn.commit()
            return resultado
        except (psycopg2.InterfaceError, psycopg2.OperationalError):
            get_connection.clear()
            if intento == 1:
                raise
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise


def execute_transaction(
    operation: Callable[[PostgresCursor], _TRANSACTION_RESULT],
) -> _TRANSACTION_RESULT:
    """Ejecuta una operación completa y confirma o revierte todas sus escrituras."""
    conn = None
    for intento in range(2):
        try:
            conn = _nueva_conexion()
        except (psycopg2.InterfaceError, psycopg2.OperationalError):
            if intento == 1:
                raise
        else:
            break

    if conn is None:
        raise RuntimeError("No se pudo conectar para iniciar la transacción.")

    try:
        with conn:
            with conn.cursor() as cur:
                return operation(cur)
    finally:
        if not conn.closed:
            conn.close()



def _asegurar_checks_partidos() -> None:
    """Migra checks antiguos preservando la integridad de goles."""
    constraints, _ = execute_query(
        """
        SELECT conname, pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conrelid = 'partidos'::regclass
          AND contype = 'c'
        """,
        fetch=True,
    )

    def es_check_estado(definicion: str) -> bool:
        return "estado" in definicion.lower() and "'pendiente'" in definicion.lower()

    def es_check_estado_actualizado(definicion: str) -> bool:
        definicion_lower = definicion.lower()
        return es_check_estado(definicion) and all(
            f"'{estado}'" in definicion_lower for estado in ESTADOS_PARTIDOS
        )

    checks_estado = [
        (nombre, definicion)
        for nombre, definicion in constraints
        if nombre != "partidos_estado_goles_check" and es_check_estado(definicion)
    ]
    check_estado_actualizado = any(
        es_check_estado_actualizado(definicion)
        for _, definicion in checks_estado
    )
    hay_check_goles = any(
        nombre == "partidos_estado_goles_check" for nombre, _ in constraints
    )
    if (
        check_estado_actualizado
        and len(checks_estado) == 1
        and hay_check_goles
    ):
        return

    def migrar_checks(cur: PostgresCursor) -> None:
        cur.execute("LOCK TABLE partidos IN ACCESS EXCLUSIVE MODE")
        cur.execute(
            """
            SELECT conname, pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'partidos'::regclass
              AND contype = 'c'
            """
        )
        checks_actuales = cur.fetchall()
        estado_actualizado = any(
            nombre != "partidos_estado_goles_check"
            and es_check_estado_actualizado(definicion)
            for nombre, definicion in checks_actuales
        )
        checks_estado_actuales = [
            (nombre, definicion)
            for nombre, definicion in checks_actuales
            if nombre != "partidos_estado_goles_check"
            and es_check_estado(definicion)
        ]

        if not estado_actualizado or len(checks_estado_actuales) != 1:
            for nombre, definicion in checks_actuales:
                es_check_legado = (
                    nombre == "partidos_estado_check"
                    or (
                        nombre != "partidos_estado_goles_check"
                        and es_check_estado(definicion)
                    )
                )
                if es_check_legado:
                    cur.execute(
                        psycopg2_sql.SQL(
                            "ALTER TABLE partidos DROP CONSTRAINT IF EXISTS {}"
                        ).format(psycopg2_sql.Identifier(nombre))
                    )

            cur.execute(
                """
                UPDATE partidos
                SET estado = CASE estado
                    WHEN 'programado' THEN 'pendiente'
                    WHEN 'en_vivo' THEN 'en_juego'
                    WHEN 'reprogramado' THEN 'postergado'
                    ELSE estado
                END
                WHERE estado IN ('programado', 'en_vivo', 'reprogramado')
                """
            )
            cur.execute(
                "SELECT DISTINCT estado FROM partidos WHERE NOT (estado = ANY(%s))",
                (list(ESTADOS_PARTIDOS),),
            )
            estados_invalidos = [str(row[0]) for row in cur.fetchall()]
            if estados_invalidos:
                raise ValueError(
                    "Hay estados de partidos que requieren revisión manual: "
                    + ", ".join(estados_invalidos)
                )
            cur.execute(
                f"ALTER TABLE partidos ADD CONSTRAINT partidos_estado_check "
                f"CHECK (estado IN ({ESTADOS_PARTIDOS_SQL}))"
            )

        if not any(
            nombre == "partidos_estado_goles_check"
            for nombre, _ in checks_actuales
        ):
            cur.execute(
                "ALTER TABLE partidos ADD CONSTRAINT partidos_estado_goles_check CHECK ("
                "(estado = 'finalizado' AND gol_local_real IS NOT NULL AND gol_visitante_real IS NOT NULL)"
                " OR (estado <> 'finalizado'))"
            )

    execute_transaction(migrar_checks)


def inicializar_db() -> None:
    """Crea las tablas en Supabase si todavía no existen y migra las existentes."""
    try:
        execute_query(SCHEMA_SQL)

        # Migración de tablas ya creadas: agregar columnas nuevas si faltan.
        for columna, definicion in (
            ("fecha_inicio_utc", "TIMESTAMPTZ"),
            ("fecha_apertura", "TIMESTAMPTZ"),
            ("fecha_cierre", "TIMESTAMPTZ"),
            ("gestion_manual", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("actualizado_en", "TIMESTAMPTZ DEFAULT NOW()"),
        ):
            execute_query(
                f"ALTER TABLE partidos ADD COLUMN IF NOT EXISTS {columna} {definicion}"
            )

        execute_query(
            """
            UPDATE partidos
            SET fecha_apertura = COALESCE(actualizado_en, fecha_inicio_utc, fecha_cierre)
            WHERE fecha_apertura IS NULL
            """
        )
        _asegurar_checks_partidos()
    except Exception as e:
        st.error(
            f"No se pudo conectar a Supabase PostgreSQL (`{type(e).__name__}: {e}`). "
            "Revisá `DATABASE_URL` y el Pooler IPv4 si estás en Render.",
            icon=":material/database:",
        )
        st.stop()


def leer_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    """Ejecuta un SELECT y devuelve un DataFrame de Pandas."""
    rows, cols = execute_query(sql, params=params, fetch=True)
    return pd.DataFrame(rows, columns=cols)


def leer_meta(clave: str) -> str | None:
    rows, _ = execute_query("SELECT valor FROM meta WHERE clave = %s", (clave,), fetch=True)
    return rows[0][0] if rows else None


def guardar_meta(clave: str, valor: str) -> None:
    execute_query(
        """
        INSERT INTO meta (clave, valor)
        VALUES (%s, %s)
        ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor
        """,
        (clave, valor),
    )


def cargar_partidos_ejemplo() -> None:
    """Carga 10 partidos de ejemplo si la tabla está vacía."""
    if leer_meta("ejemplos_cargados"):
        return

    ahora_utc = datetime.now(timezone.utc)
    partidos_ejemplo = [
        {"id": 1000000001, "fecha_matchday": "Liga Argentina · 01/12 21:00", "equipo_local": "Boca Juniors", "equipo_visitante": "River Plate", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000002, "fecha_matchday": "Liga Argentina · 02/12 19:30", "equipo_local": "Racing", "equipo_visitante": "Independiente", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000003, "fecha_matchday": "Liga Argentina · 03/12 20:00", "equipo_local": "San Lorenzo", "equipo_visitante": "Huracán", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000004, "fecha_matchday": "Liga Argentina · 04/12 21:30", "equipo_local": "Vélez", "equipo_visitante": "Estudiantes", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000005, "fecha_matchday": "Liga Argentina · 05/12 18:00", "equipo_local": "Lanús", "equipo_visitante": "Banfield", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000006, "fecha_matchday": "Liga Argentina · 28/11 21:00", "equipo_local": "Boca Juniors", "equipo_visitante": "Racing", "gol_local_real": 2, "gol_visitante_real": 1, "estado": "finalizado", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000007, "fecha_matchday": "Liga Argentina · 27/11 19:30", "equipo_local": "River Plate", "equipo_visitante": "San Lorenzo", "gol_local_real": 3, "gol_visitante_real": 0, "estado": "finalizado", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000008, "fecha_matchday": "Liga Argentina · 26/11 20:00", "equipo_local": "Independiente", "equipo_visitante": "Vélez", "gol_local_real": 1, "gol_visitante_real": 1, "estado": "finalizado", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000009, "fecha_matchday": "Liga Argentina · 25/11 21:30", "equipo_local": "Huracán", "equipo_visitante": "Lanús", "gol_local_real": 0, "gol_visitante_real": 2, "estado": "finalizado", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
        {"id": 1000000010, "fecha_matchday": "Liga Argentina · 24/11 18:00", "equipo_local": "Estudiantes", "equipo_visitante": "Banfield", "gol_local_real": 2, "gol_visitante_real": 2, "estado": "finalizado", "fecha_inicio_utc": ahora_utc, "fecha_cierre": ahora_utc},
    ]

    for partido in partidos_ejemplo:
        execute_query(
            """
            INSERT INTO partidos (id, fecha_matchday, fecha_inicio_utc, fecha_apertura, fecha_cierre, equipo_local, equipo_visitante, gol_local_real, gol_visitante_real, estado)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                partido["id"],
                partido["fecha_matchday"],
                partido.get("fecha_inicio_utc"),
                ahora_utc,
                partido.get("fecha_cierre"),
                partido["equipo_local"],
                partido["equipo_visitante"],
                partido["gol_local_real"],
                partido["gol_visitante_real"],
                partido["estado"],
            ),
        )

    guardar_meta("ejemplos_cargados", "true")


# ---------------------------------------------------------------------------
# Autenticación clásica (usuario + contraseña bcrypt + código de grupo)
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def registrar_usuario(username: str, password: str, group_code: str) -> tuple[bool, str]:
    username = username.strip()
    group_code = group_code.strip()

    if len(username) < 3 or len(username) > 25:
        return False, "El usuario debe tener entre 3 y 25 caracteres."
    if " " in username:
        return False, "El usuario no puede contener espacios."
    if len(password) < 4:
        return False, "La contraseña debe tener al menos 4 caracteres."
    if GROUP_CODE and group_code != GROUP_CODE:
        return False, "Código de grupo incorrecto. Pedile el código al administrador del prode."

    filas, _ = execute_query(
        "SELECT id FROM users WHERE LOWER(username) = LOWER(%s)",
        (username,),
        fetch=True,
    )
    if filas:
        return False, f"El usuario **{username}** ya existe. Probá iniciando sesión."

    codigo_guardado = group_code or GROUP_CODE
    execute_query(
        "INSERT INTO users (username, password_hash, group_code) VALUES (%s, %s, %s)",
        (username, hash_password(password), codigo_guardado),
    )
    return True, f"¡Bienvenido a la cancha, **{username}**! ⚽"


def autenticar_usuario(username: str, password: str) -> tuple[bool, str, str]:
    username = username.strip()
    if not username or not password:
        return False, "", "Completá usuario y contraseña."

    filas, _ = execute_query(
        "SELECT username, password_hash FROM users WHERE LOWER(username) = LOWER(%s)",
        (username,),
        fetch=True,
    )
    if not filas:
        return False, "", "Usuario o contraseña incorrectos."

    db_username, pw_hash = filas[0]
    if not verify_password(password, pw_hash):
        return False, "", "Usuario o contraseña incorrectos."
    return True, db_username, ""


def pantalla_auth() -> None:
    """Muestra tarjetas estilizadas de Login y Registro."""
    with st.container(border=True, key="card_auth"):
        st.subheader("🥅 Vestuario · Ingresá para jugar")
        modo = st.segmented_control(
            "Acción",
            options=["⚽ Iniciar sesión", "🔥 Crear cuenta"],
            default="⚽ Iniciar sesión",
            label_visibility="collapsed",
            key="auth_modo",
        )

        if modo == "🔥 Crear cuenta":
            with st.container(key="form_register_box"):
                with st.form("form_registro"):
                    reg_user = st.text_input(
                        "Elegí tu usuario",
                        placeholder="Ej: eldiez, tincho (sin espacios)",
                        max_chars=25,
                    )
                    c1, c2 = st.columns(2)
                    reg_pw = c1.text_input("Contraseña", type="password", placeholder="Mínimo 4 caracteres")
                    reg_pw2 = c2.text_input("Repetir contraseña", type="password", placeholder="Igual a la anterior")
                    reg_code = st.text_input(
                        "🔑 Código de grupo (opcional si el grupo es abierto)",
                        placeholder="Ingresá el código del grupo",
                    )
                    crear = st.form_submit_button("🔥 Registrarme en el Prode", width="stretch")

                if crear:
                    if reg_pw != reg_pw2:
                        st.error("Las contraseñas no coinciden.")
                    else:
                        ok, msg = registrar_usuario(reg_user, reg_pw, reg_code)
                        if ok:
                            st.session_state["logged_in"] = True
                            st.session_state["username"] = reg_user.strip()
                            st.session_state["bienvenida"] = msg
                            st.rerun()
                        else:
                            st.error(msg)
        else:
            with st.container(key="form_login_box"):
                with st.form("form_login"):
                    user_in = st.text_input("Usuario", placeholder="Tu nombre de jugador")
                    pw_in = st.text_input("Contraseña", type="password", placeholder="••••••")
                    entrar = st.form_submit_button("⚽ Entrar a la cancha", width="stretch")
                if entrar:
                    ok, db_user, err = autenticar_usuario(user_in, pw_in)
                    if ok:
                        st.session_state["logged_in"] = True
                        st.session_state["username"] = db_user
                        st.rerun()
                    else:
                        st.error(err)


# ---------------------------------------------------------------------------
# Sincronización API-Football (Liga Profesional Argentina) + Throttle 15 minutos
# ---------------------------------------------------------------------------
def _utc_a_hora_ar(utc_iso: str) -> str:
    try:
        fecha_utc = _normalizar_fecha_utc(
            datetime.fromisoformat(utc_iso.replace("Z", "+00:00"))
        )
        if fecha_utc is None:
            return ""
        return fecha_utc.astimezone(TZ_AR).strftime("%d/%m %H:%M")
    except (TypeError, ValueError):
        return ""


def upsert_partidos(registros: list[dict]) -> dict:
    if not registros:
        return {"creados": 0, "actualizados": 0, "total": 0}

    por_id = {int(p["id"]): p for p in registros}
    registros_ordenados = [por_id[pid] for pid in sorted(por_id)]

    def guardar_lote(cur: PostgresCursor) -> dict:
        ids = list(por_id)
        cur.execute("SELECT id FROM partidos WHERE id = ANY(%s)", (ids,))
        existentes = {int(row[0]) for row in cur.fetchall()}
        creados = 0
        actualizados = 0
        ahora_utc = datetime.now(timezone.utc)

        for p in registros_ordenados:
            fecha_apertura = _normalizar_fecha_utc(
                p.get("fecha_apertura")
            ) or _fecha_apertura_inicial(p.get("fecha_cierre"), ahora_utc)
            cur.execute(
                """
                INSERT INTO partidos (
                    id, fecha_matchday, fecha_inicio_utc, fecha_apertura, fecha_cierre,
                    equipo_local, equipo_visitante,
                    gol_local_real, gol_visitante_real, estado
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    fecha_matchday     = EXCLUDED.fecha_matchday,
                    fecha_inicio_utc   = EXCLUDED.fecha_inicio_utc,
                    fecha_apertura     = COALESCE(partidos.fecha_apertura, EXCLUDED.fecha_apertura),
                    fecha_cierre       = EXCLUDED.fecha_cierre,
                    equipo_local       = EXCLUDED.equipo_local,
                    equipo_visitante   = EXCLUDED.equipo_visitante,
                    gol_local_real     = EXCLUDED.gol_local_real,
                    gol_visitante_real = EXCLUDED.gol_visitante_real,
                    estado             = EXCLUDED.estado,
                    actualizado_en     = NOW()
                WHERE NOT partidos.gestion_manual
                RETURNING id
                """,
                (
                    int(p["id"]),
                    str(p["fecha_matchday"]),
                    p.get("fecha_inicio_utc"),
                    fecha_apertura,
                    p.get("fecha_cierre"),
                    str(p["equipo_local"]),
                    str(p["equipo_visitante"]),
                    p["gol_local_real"],
                    p["gol_visitante_real"],
                    str(p["estado"]),
                ),
            )
            if cur.fetchone():
                if int(p["id"]) in existentes:
                    actualizados += 1
                else:
                    creados += 1

        return {
            "creados": creados,
            "actualizados": actualizados,
            "total": len(por_id),
        }

    return execute_transaction(guardar_lote)


def _obtener_fixtures_apifootball(params: dict) -> list[dict]:
    """Obtiene fixtures de API-Football con manejo controlado de errores."""
    try:
        resp = requests.get(
            URL_FOOTBALL,
            headers={"x-apisports-key": API_FOOTBALL_KEY},
            params=params,
            timeout=15,
        )
        if resp.status_code == 429:
            st.warning("Rate limit API-Football, esperá 1 min")
            return []
        if resp.status_code == 401:
            st.error("API key inválida")
            return []
        if resp.status_code in (400, 404):
            st.warning(f"API-Football respondió HTTP {resp.status_code}.")
            return []
        resp.raise_for_status()

        payload = resp.json()
        errores = payload.get("errors")
        if errores:
            st.warning(f"API-Football: {errores}")
            return []

        response = payload.get("response")
        return response if isinstance(response, list) else []
    except requests.Timeout:
        st.warning("API-Football tardó más de 15 segundos.")
        return []
    except requests.RequestException as e:
        st.warning(f"No se pudo consultar API-Football: {e}")
        return []
    except ValueError:
        st.warning("API-Football devolvió una respuesta inválida.")
        return []


def _mapear_estado_apifootball(status_short: str) -> str | None:
    """Mapea el estado corto de API-Football a un estado persistible."""
    if status_short in ("FT", "AET", "PEN"):
        return "finalizado"
    if status_short in ("NS", "TBD"):
        return "pendiente"
    if status_short in ("1H", "2H", "HT", "ET", "P", "LIVE", "IN", "INT", "FOU"):
        return "en_juego"
    if status_short == "SUSP":
        return "suspendido"
    if status_short == "POST":
        return "postergado"
    if status_short in ("CANC", "ABD", "AWD"):
        return "anulado"
    return None


def sincronizar_apifootball() -> dict:
    """Consulta partidos próximos y finalizados de API-Football y actualiza Supabase."""
    if not API_FOOTBALL_KEY:
        raise RuntimeError("Falta configurar API_FOOTBALL_KEY para sincronizar API-Football.")

    fixtures: dict[int, dict] = {}

    for params in (
        {"league": LEAGUE_ID, "season": SEASON, "next": 15},
        {"league": LEAGUE_ID, "season": SEASON, "last": 15},
    ):
        for fixture in _obtener_fixtures_apifootball(params):
            fixture_data = fixture.get("fixture") or {}
            fixture_id = fixture_data.get("id")
            if fixture_id is not None:
                fixtures[int(fixture_id)] = fixture

    registros: list[dict] = []

    for fixture in fixtures.values():
        fixture_data = fixture.get("fixture") or {}
        fixture_id = fixture_data.get("id")
        status = fixture_data.get("status") or {}
        status_short = str(status.get("short") or "").strip().upper()

        estado = _mapear_estado_apifootball(status_short)
        if estado is None:
            continue

        teams = fixture.get("teams") or {}
        equipo_local = str((teams.get("home") or {}).get("name") or "").strip()
        equipo_visitante = str((teams.get("away") or {}).get("name") or "").strip()
        if fixture_id is None or not equipo_local or not equipo_visitante:
            continue

        goals = fixture.get("goals") or {}
        gol_local = goals.get("home")
        gol_visitante = goals.get("away")

        # Se persiste el instante en UTC y se deriva la etiqueta visual en hora AR.
        fecha_inicio_utc = None
        fecha_cierre = None
        fecha_utc = fixture_data.get("date")
        try:
            fecha_dt = _normalizar_fecha_utc(
                datetime.fromisoformat(str(fecha_utc).replace("Z", "+00:00"))
            )
            if fecha_dt is None:
                raise ValueError("La fecha de inicio está vacía.")
            fecha_inicio_utc = fecha_dt
            fecha_matchday = (
                f"Liga Argentina · {fecha_dt.astimezone(TZ_AR):%d/%m %H:%M}"
            )
            fecha_cierre = fecha_dt - timedelta(minutes=CIERRE_PRONOSTICOS_MINUTOS_ANTES)
        except (TypeError, ValueError):
            fecha_matchday = "Liga Argentina"

        try:
            gol_local_real = int(gol_local) if gol_local is not None else None
        except (TypeError, ValueError):
            gol_local_real = None
        try:
            gol_visitante_real = int(gol_visitante) if gol_visitante is not None else None
        except (TypeError, ValueError):
            gol_visitante_real = None

        registros.append(
            {
                "id": 1_000_000_000 + int(fixture_id),
                "fecha_matchday": fecha_matchday,
                "fecha_inicio_utc": fecha_inicio_utc,
                "fecha_cierre": fecha_cierre,
                "equipo_local": equipo_local,
                "equipo_visitante": equipo_visitante,
                "gol_local_real": gol_local_real,
                "gol_visitante_real": gol_visitante_real,
                "estado": estado,
            }
        )

    res = upsert_partidos(registros)
    guardar_meta("last_sync_utc", datetime.now(timezone.utc).isoformat())
    return res


def auto_sincronizar_con_throttle() -> None:
    """Sincroniza desde API-Football si pasaron >= 15 min desde la última actualización."""
    try:
        ultima_str = leer_meta("last_sync_utc")
        if ultima_str:
            ultima = datetime.fromisoformat(ultima_str)
            if datetime.now(timezone.utc) - ultima < timedelta(minutes=THROTTLE_MINUTOS):
                return
        sincronizar_apifootball()
    except Exception as e:
        st.session_state["sync_warning"] = f"No se pudo sincronizar con API-Football: {e}"


def _clave_flashscore_a_id(clave_unica: str) -> int:
    """Convierte una clave_unica de Flashscore en un id numérico BIGINT estable.

    Usa los primeros 62 bits del SHA-256 y les suma un offset para mantenerse
    siempre dentro del rango positivo de BIGINT con signo de PostgreSQL (<= 2^63 - 1)
    y no colisionar con los ids de API-Football (1_000_000_000 + fixture_id).
    """
    digest = hashlib.sha256(clave_unica.encode("utf-8")).digest()
    valor_62_bits = int.from_bytes(digest[:8], "big") & ((1 << 62) - 1)
    return FLASHSCORE_ID_OFFSET + valor_62_bits


def _mapear_estado_flashscore_a_partido(estado: str) -> str:
    estados = {
        "programado": "pendiente",
        "en_vivo": "en_juego",
        "finalizado": "finalizado",
        "suspendido": "suspendido",
        "reprogramado": "postergado",
        "anulado": "anulado",
    }
    try:
        return estados[estado]
    except KeyError as exc:
        raise ValueError(f"Estado Flashscore no soportado: {estado}") from exc


def _insertar_o_actualizar_partido_flashscore(
    cur: PostgresCursor,
    p: PartidoFlashscore,
) -> bool:
    """Inserta o actualiza un partido Flashscore dentro de la transacción activa."""
    pid = _clave_flashscore_a_id(p.clave_unica)
    fecha_inicio_utc = _normalizar_fecha_utc(p.fecha_inicio_utc)
    fecha_inicio_ar = fecha_inicio_utc.astimezone(TZ_AR) if fecha_inicio_utc else None
    fecha_matchday = (
        f"Flashscore · {fecha_inicio_ar:%d/%m %H:%M}" if fecha_inicio_ar else "Flashscore"
    )
    fecha_cierre = None
    if fecha_inicio_utc is not None:
        fecha_cierre = fecha_inicio_utc - timedelta(minutes=CIERRE_PRONOSTICOS_MINUTOS_ANTES)
    fecha_apertura = _fecha_apertura_inicial(fecha_cierre)
    estado = _mapear_estado_flashscore_a_partido(p.estado)
    cur.execute(
        """
        INSERT INTO partidos (
            id, fecha_matchday, fecha_inicio_utc, fecha_apertura, fecha_cierre,
            equipo_local, equipo_visitante,
            gol_local_real, gol_visitante_real, estado
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            fecha_matchday     = EXCLUDED.fecha_matchday,
            fecha_inicio_utc   = EXCLUDED.fecha_inicio_utc,
            fecha_apertura     = COALESCE(partidos.fecha_apertura, EXCLUDED.fecha_apertura),
            fecha_cierre       = EXCLUDED.fecha_cierre,
            equipo_local       = EXCLUDED.equipo_local,
            equipo_visitante   = EXCLUDED.equipo_visitante,
            gol_local_real     = EXCLUDED.gol_local_real,
            gol_visitante_real = EXCLUDED.gol_visitante_real,
            estado             = EXCLUDED.estado,
            actualizado_en     = NOW()
        WHERE NOT partidos.gestion_manual
        RETURNING id
        """,
        (
            pid,
            fecha_matchday,
            fecha_inicio_utc,
            fecha_apertura,
            fecha_cierre,
            str(p.equipo_local),
            str(p.equipo_visitante),
            p.gol_local,
            p.gol_visitante,
            estado,
        ),
    )
    return cur.fetchone() is not None


def _upsert_partidos_flashscore(partidos: list[PartidoFlashscore]) -> dict:
    if not partidos:
        return {"creados": 0, "actualizados": 0, "omitidos": 0, "errores": 0}

    por_id = {_clave_flashscore_a_id(p.clave_unica): p for p in partidos}
    ids_ordenados = sorted(por_id)

    def guardar_lote(cur: PostgresCursor) -> dict:
        cur.execute("SELECT id FROM partidos WHERE id = ANY(%s)", (ids_ordenados,))
        existentes = {int(row[0]) for row in cur.fetchall()}
        creados = 0
        actualizados = 0

        for pid in ids_ordenados:
            if _insertar_o_actualizar_partido_flashscore(cur, por_id[pid]):
                if pid in existentes:
                    actualizados += 1
                else:
                    creados += 1

        return {
            "creados": creados,
            "actualizados": actualizados,
            "omitidos": 0,
            "errores": 0,
        }

    return execute_transaction(guardar_lote)


def sincronizar_flashscore() -> dict:
    """Obtiene partidos del día desde Flashscore y los sincroniza en Supabase.

    Devuelve un diccionario con contadores de creados/actualizados/errores y la
    lista de errores de scraping para mostrar en la UI.
    """
    filtro = FiltroRelevancia(
        ligas=frozenset(
            v.strip()
            for v in os.environ.get("FLASHSCORE_LIGAS", "liga profesional,liga argentina,primera division,copa argentina").split(",")
            if v.strip()
        ),
        equipos=frozenset(
            v.strip()
            for v in os.environ.get("FLASHSCORE_EQUIPOS", "").split(",")
            if v.strip()
        ),
        incluir_todos_si_vacio=True,
    )

    stats_vacios = {
        "creados": 0,
        "actualizados": 0,
        "errores": 0,
        "scraping_errores": [],
        "total_encontrado": 0,
        "total_valido": 0,
        "diagnostico": "",
    }
    try:
        resultado: ResultadoScraping = obtener_partidos_del_dia(
            fecha_ar=datetime.now(TZ_AR),
            filtro=filtro,
            url_base=FLASHSCORE_URL_BASE,
        )
    except Exception as e:  # pragma: no cover - defensivo
        stats_vacios["errores"] = 1
        stats_vacios["scraping_errores"] = [
            f"Fallo inesperado del scraper ({type(e).__name__}): {e}"
        ]
        stats_vacios["diagnostico"] = (
            "No se modificó la base; los partidos manuales siguen disponibles."
        )
        return stats_vacios

    stats_vacios["total_encontrado"] = resultado.total_encontrado
    stats_vacios["total_valido"] = resultado.total_valido
    stats_vacios["diagnostico"] = resultado.diagnostico
    stats_vacios["scraping_errores"] = resultado.errores
    if not resultado.partidos:
        if resultado.errores:
            stats_vacios["errores"] = len(resultado.errores)
        if not stats_vacios["diagnostico"]:
            stats_vacios["diagnostico"] = (
                "Flashscore no devolvió partidos; la base quedó intacta y "
                "podés seguir gestionándolos manualmente."
            )
        return stats_vacios

    try:
        stats = _upsert_partidos_flashscore(resultado.partidos)
    except Exception as e:
        stats_vacios["errores"] = 1
        stats_vacios["scraping_errores"].append(
            f"Error guardando partidos ({type(e).__name__}): {e}"
        )
        stats_vacios["diagnostico"] = (
            "Falló la sincronización; la transacción se revirtió y los partidos "
            "manuales permanecen intactos."
        )
        return stats_vacios

    stats["scraping_errores"] = resultado.errores
    stats["total_encontrado"] = resultado.total_encontrado
    stats["total_valido"] = resultado.total_valido
    stats["diagnostico"] = resultado.diagnostico
    return stats


def auto_sincronizar_flashscore_con_throttle() -> None:
    """Sincroniza opcionalmente desde Flashscore, desactivado por defecto."""
    if not FLASHSCORE_AUTO_SYNC:
        return
    try:
        ultima_str = leer_meta("last_sync_flashscore_utc")
        if ultima_str:
            ultima = datetime.fromisoformat(ultima_str)
            if datetime.now(timezone.utc) - ultima < timedelta(minutes=FLASHSCORE_THROTTLE_MINUTOS):
                return
        stats = sincronizar_flashscore()
        guardar_meta("last_sync_flashscore_utc", datetime.now(timezone.utc).isoformat())
        if stats.get("scraping_errores") or not stats.get("total_valido"):
            detalles = list(stats.get("scraping_errores") or [])
            if diagnostico := stats.get("diagnostico"):
                detalles.append(diagnostico)
            st.session_state["sync_warning_flashscore"] = (
                "Flashscore: " + "; ".join(detalles)
            )
    except Exception as e:  # pragma: no cover - defensivo
        st.session_state["sync_warning_flashscore"] = f"No se pudo sincronizar con Flashscore: {e}"


def _parsear_fecha_flexible(fecha: datetime | str | None) -> datetime | None:
    """Convierte datetime, pd.Timestamp o ISO string a datetime (o None si falta)."""
    if fecha is None or pd.isna(fecha):
        return None
    if isinstance(fecha, str):
        texto = fecha.strip()
        if not texto:
            return None
        try:
            fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(fecha, pd.Timestamp):
        fecha = fecha.to_pydatetime()
    return fecha


def _normalizar_fecha_utc(fecha: datetime | str | None) -> datetime | None:
    dt = _parsear_fecha_flexible(fecha)
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fecha_apertura_inicial(
    fecha_cierre: datetime | None,
    ahora_utc: datetime | None = None,
) -> datetime:
    ahora = _normalizar_fecha_utc(ahora_utc or datetime.now(timezone.utc))
    cierre = _normalizar_fecha_utc(fecha_cierre)
    if ahora is None:
        raise ValueError("No se pudo determinar la hora de apertura.")
    return min(ahora, cierre) if cierre is not None else ahora


def _normalizar_fecha_ar(fecha: datetime | str | None) -> datetime | None:
    dt = _parsear_fecha_flexible(fecha)
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ_AR)
    return dt.astimezone(TZ_AR)


def _cierre_efectivo_ar(
    fecha_cierre: datetime | None,
) -> datetime | None:
    return _normalizar_fecha_ar(fecha_cierre)


def _partido_admite_pronostico(
    estado: str,
    gol_local_real: int | None,
    gol_visitante_real: int | None,
    fecha_cierre: datetime | None,
    ahora_ar: datetime | None = None,
    fecha_apertura: datetime | None = None,
) -> bool:
    apertura_ar = _normalizar_fecha_ar(fecha_apertura)
    cierre_ar = _cierre_efectivo_ar(fecha_cierre)
    if (
        estado != "pendiente"
        or gol_local_real is not None
        or gol_visitante_real is not None
        or apertura_ar is None
        or cierre_ar is None
    ):
        return False
    ahora = _normalizar_fecha_ar(ahora_ar or datetime.now(TZ_AR))
    return (
        ahora is not None
        and ahora >= apertura_ar
        and ahora < cierre_ar
    )


def _estado_visible_partido(
    estado: str,
    fecha_apertura: datetime | None,
    fecha_cierre: datetime | None,
    ahora_ar: datetime | None = None,
) -> str:
    if estado == "finalizado":
        return "finalizado"
    if estado != "pendiente":
        return estado

    apertura_ar = _normalizar_fecha_ar(fecha_apertura)
    cierre_ar = _normalizar_fecha_ar(fecha_cierre)
    ahora = _normalizar_fecha_ar(ahora_ar or datetime.now(TZ_AR))
    if ahora is None or apertura_ar is None or cierre_ar is None:
        return "cerrado"
    if ahora < apertura_ar:
        return "cerrado"
    return "abierto" if ahora < cierre_ar else "cerrado"


def _fecha_hora_ar_a_utc(fecha: date, hora: time) -> datetime:
    return datetime.combine(fecha, hora, tzinfo=TZ_AR).astimezone(timezone.utc)


def _validar_horarios_partido(
    fecha_apertura: datetime,
    fecha_cierre: datetime,
    fecha_inicio: datetime,
) -> None:
    apertura_utc = _normalizar_fecha_utc(fecha_apertura)
    cierre_utc = _normalizar_fecha_utc(fecha_cierre)
    inicio_utc = _normalizar_fecha_utc(fecha_inicio)
    if apertura_utc is None or cierre_utc is None or inicio_utc is None:
        raise ValueError("Completá la apertura, el cierre y el inicio del partido.")
    if apertura_utc >= cierre_utc:
        raise ValueError("La apertura debe ser anterior al cierre de pronósticos.")
    if cierre_utc > inicio_utc:
        raise ValueError("El cierre de pronósticos no puede ser posterior al inicio.")


def guardar_partido_admin(
    fecha_matchday: str,
    equipo_local: str,
    equipo_visitante: str,
    fecha_apertura: datetime,
    fecha_cierre: datetime,
    fecha_inicio: datetime,
    estado_admin: str,
    gol_local_real: int | None,
    gol_visitante_real: int | None,
    partido_id: int | None = None,
) -> int:
    etiqueta = fecha_matchday.strip()
    local = equipo_local.strip()
    visitante = equipo_visitante.strip()
    if not etiqueta:
        raise ValueError("Ingresá el torneo y la fecha.")
    if not local or not visitante:
        raise ValueError("Ingresá los dos equipos.")
    if local.casefold() == visitante.casefold():
        raise ValueError("El equipo local y el visitante deben ser distintos.")
    if estado_admin not in ESTADOS_ADMIN_PARTIDOS:
        raise ValueError("El estado seleccionado no es válido.")

    _validar_horarios_partido(fecha_apertura, fecha_cierre, fecha_inicio)
    estado = ESTADOS_ADMIN_PARTIDOS[estado_admin]
    if estado == "finalizado":
        if gol_local_real is None or gol_visitante_real is None:
            raise ValueError("Un partido finalizado requiere ambos goles reales.")
        if not (0 <= gol_local_real <= MAX_GOLES and 0 <= gol_visitante_real <= MAX_GOLES):
            raise ValueError(f"Los goles deben estar entre 0 y {MAX_GOLES}.")
    else:
        gol_local_real = None
        gol_visitante_real = None

    valores = (
        etiqueta,
        _normalizar_fecha_utc(fecha_inicio),
        _normalizar_fecha_utc(fecha_apertura),
        _normalizar_fecha_utc(fecha_cierre),
        local,
        visitante,
        gol_local_real,
        gol_visitante_real,
        estado,
    )

    def guardar(cur: PostgresCursor) -> int:
        nonlocal partido_id
        if partido_id is None:
            cur.execute("SELECT pg_advisory_xact_lock(193674912, 1)")
            cur.execute("SELECT COALESCE(MIN(id), 0) - 1 FROM partidos WHERE id < 0")
            partido_id = int(cur.fetchone()[0])
            cur.execute(
                """
                INSERT INTO partidos (
                    id, fecha_matchday, fecha_inicio_utc, fecha_apertura, fecha_cierre,
                    equipo_local, equipo_visitante, gol_local_real,
                    gol_visitante_real, estado, gestion_manual, actualizado_en
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, NOW())
                """,
                (partido_id, *valores),
            )
        else:
            cur.execute("SELECT id FROM partidos WHERE id = %s FOR UPDATE", (partido_id,))
            if cur.fetchone() is None:
                raise ValueError("El partido seleccionado ya no existe.")
            cur.execute(
                """
                UPDATE partidos SET
                    fecha_matchday = %s,
                    fecha_inicio_utc = %s,
                    fecha_apertura = %s,
                    fecha_cierre = %s,
                    equipo_local = %s,
                    equipo_visitante = %s,
                    gol_local_real = %s,
                    gol_visitante_real = %s,
                    estado = %s,
                    gestion_manual = TRUE,
                    actualizado_en = NOW()
                WHERE id = %s
                """,
                (*valores, partido_id),
            )
            if cur.rowcount != 1:
                raise RuntimeError("No se pudo actualizar el partido seleccionado.")
        return partido_id

    return execute_transaction(guardar)


def eliminar_partido_admin(partido_id: int) -> int:
    def eliminar(cur: PostgresCursor) -> int:
        cur.execute("SELECT id FROM partidos WHERE id = %s FOR UPDATE", (partido_id,))
        if cur.fetchone() is None:
            raise ValueError("El partido seleccionado ya no existe.")

        cur.execute(
            "SELECT COUNT(*) FROM pronosticos WHERE partido_id = %s",
            (partido_id,),
        )
        cantidad_pronosticos = int(cur.fetchone()[0])
        cur.execute("DELETE FROM partidos WHERE id = %s", (partido_id,))
        if cur.rowcount != 1:
            raise RuntimeError("No se pudo eliminar el partido seleccionado.")
        return cantidad_pronosticos

    return execute_transaction(eliminar)


def _guardar_pronosticos_en_lote(
    username: str,
    valores: dict[int, tuple[int, int]],
    ahora_ar: datetime | None = None,
) -> tuple[int, int]:
    ahora = _normalizar_fecha_ar(ahora_ar or datetime.now(TZ_AR))

    def guardar(cur: PostgresCursor) -> tuple[int, int]:
        ids = sorted(valores)
        if not ids:
            return 0, 0

        cur.execute(
            """
            SELECT id, estado, gol_local_real, gol_visitante_real,
                   fecha_apertura, fecha_cierre
            FROM partidos
            WHERE id = ANY(%s)
            ORDER BY id
            FOR UPDATE
            """,
            (ids,),
        )
        partidos_actuales = {int(row[0]): row[1:] for row in cur.fetchall()}
        guardados = 0
        omitidos = 0

        for partido_id in ids:
            partido = partidos_actuales.get(partido_id)
            if partido is None:
                omitidos += 1
                continue

            estado, gol_local, gol_visitante, fecha_apertura, fecha_cierre = partido
            if not _partido_admite_pronostico(
                estado,
                gol_local,
                gol_visitante,
                fecha_cierre,
                ahora,
                fecha_apertura,
            ):
                omitidos += 1
                continue

            gl, gv = valores[partido_id]
            cur.execute(
                """
                INSERT INTO pronosticos (
                    username, partido_id, pred_local, pred_visitante
                )
                SELECT %s, p.id, %s, %s
                FROM partidos p
                WHERE p.id = %s
                  AND p.estado = 'pendiente'
                  AND p.gol_local_real IS NULL
                  AND p.gol_visitante_real IS NULL
                  AND p.fecha_apertura <= statement_timestamp()
                  AND p.fecha_cierre > statement_timestamp()
                ON CONFLICT (username, partido_id) DO UPDATE SET
                    pred_local     = EXCLUDED.pred_local,
                    pred_visitante = EXCLUDED.pred_visitante,
                    actualizado    = NOW()
                RETURNING partido_id
                """,
                (username, gl, gv, partido_id),
            )
            if cur.fetchone():
                guardados += 1
            else:
                omitidos += 1

        return guardados, omitidos

    return execute_transaction(guardar)


# ---------------------------------------------------------------------------
# Cálculo de Puntos y Tabla de Posiciones (Pandas)
# ---------------------------------------------------------------------------
def calcular_tabla_posiciones() -> pd.DataFrame:
    """Calcula el ranking con Pandas: 3 pts exacto, 1 pt signo, 0 pts falla."""
    usuarios = leer_df("SELECT username AS \"Jugador\" FROM users")
    if usuarios.empty:
        return pd.DataFrame(columns=["Pos", "Jugador", "Puntos", "Exactos", "Signos", "Jugados"])

    df = leer_df(
        """
        SELECT
            pr.username           AS "Jugador",
            pr.pred_local         AS pl,
            pr.pred_visitante     AS pv,
            pa.gol_local_real     AS rl,
            pa.gol_visitante_real AS rv
        FROM pronosticos pr
        JOIN partidos pa ON pa.id = pr.partido_id
        WHERE pa.estado = 'finalizado'
          AND pa.gol_local_real IS NOT NULL
          AND pa.gol_visitante_real IS NOT NULL
        """
    )

    if df.empty:
        resumen = pd.DataFrame(columns=["Jugador", "Puntos", "Exactos", "Signos", "Jugados"])
    else:
        exacto = (df["pl"] == df["rl"]) & (df["pv"] == df["rv"])
        signo = np.sign(df["pl"] - df["pv"]) == np.sign(df["rl"] - df["rv"])
        df["exacto"] = exacto.astype(int)
        df["signo"] = (signo & ~exacto).astype(int)
        df["puntos"] = np.select([exacto, signo], [PUNTOS_EXACTO, PUNTOS_SIGNO], default=0)

        resumen = (
            df.groupby("Jugador", as_index=False)
            .agg(
                Puntos=("puntos", "sum"),
                Exactos=("exacto", "sum"),
                Signos=("signo", "sum"),
                Jugados=("puntos", "size"),
            )
        )

    tabla = usuarios.merge(resumen, on="Jugador", how="left")
    for col in ("Puntos", "Exactos", "Signos", "Jugados"):
        tabla[col] = tabla[col].fillna(0).astype(int)

    tabla = tabla.sort_values(["Puntos", "Exactos", "Jugador"], ascending=[False, False, True])
    clave_empate = tabla["Puntos"] * 1000 + tabla["Exactos"]
    tabla.insert(0, "Pos", clave_empate.rank(method="min", ascending=False).astype(int))
    return tabla.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Sidebar, Pronósticos y Tabla de Liga
# ---------------------------------------------------------------------------
def render_sidebar(username: str) -> None:
    with st.sidebar:
        with st.container(border=True, key="card_sidebar_user"):
            st.markdown(f"### ⚽ {username}")
            if username.lower() == ADMIN_USERNAME.lower():
                st.caption("🏆 Administrador del Torneo")
            else:
                st.caption("🎯 Jugador habilitado")
            if st.button("Cerrar sesión", key="btn_logout", width="stretch"):
                st.session_state["logged_in"] = False
                st.session_state.pop("username", None)
                st.rerun()

        st.subheader("🔥 Torneo · Liga Argentina")
        if ultima_str := leer_meta("last_sync_utc"):
            try:
                dt_ar = datetime.fromisoformat(ultima_str).astimezone(TZ_AR)
                st.caption(f"Última actualización API-Football: {dt_ar:%d/%m %H:%M} ART")
            except ValueError:
                pass

        if warn := st.session_state.pop("sync_warning", None):
            st.warning(warn)
        if warn_fs := st.session_state.pop("sync_warning_flashscore", None):
            st.warning(warn_fs)

        if ultima_str := leer_meta("last_sync_flashscore_utc"):
            try:
                dt_ar = datetime.fromisoformat(ultima_str).astimezone(TZ_AR)
                st.caption(f"Última actualización Flashscore: {dt_ar:%d/%m %H:%M} ART")
            except ValueError:
                pass

        # Sincronización automática de marcadores (GitHub Actions + fallback manual).
        if ultima_str := leer_meta("last_score_sync_utc"):
            try:
                dt_ar = datetime.fromisoformat(ultima_str).astimezone(TZ_AR)
                st.caption(f"Último sync de marcadores: {dt_ar:%d/%m %H:%M} ART")
            except ValueError:
                pass
        status_score = leer_meta("last_score_sync_status")
        if status_score and status_score != "ok":
            st.caption("⚠️ El último sync automático de marcadores falló; usá "
                       "«Actualizar partidos» en Administración si faltan resultados.",
                       icon=":material/sports_soccer:")

        if username.lower() == ADMIN_USERNAME.lower():
            if st.button("🔄 Forzar actualización API-Football", key="btn_admin_sync", width="stretch"):
                try:
                    with st.spinner("Actualizando partidos y resultados desde API-Football..."):
                        res = sincronizar_apifootball()
                    st.success(f"⚽ {res['creados']} nuevos · {res['actualizados']} actualizados.")
                    st.rerun()
                except Exception as e:
                    st.warning(f"No se pudo sincronizar con API-Football: {e}")

            if st.button("🌐 Forzar actualización Flashscore", key="btn_admin_sync_fs", width="stretch"):
                try:
                    with st.spinner("Actualizando partidos y horarios desde Flashscore..."):
                        stats = sincronizar_flashscore()
                    guardar_meta("last_sync_flashscore_utc", datetime.now(timezone.utc).isoformat())
                    cantidad_cambiada = stats["creados"] + stats["actualizados"]
                    if cantidad_cambiada:
                        st.success(
                            f"⚽ {stats['creados']} nuevos · "
                            f"{stats['actualizados']} actualizados."
                        )
                    else:
                        st.info(
                            stats.get("diagnostico")
                            or "Flashscore no devolvió partidos; los datos existentes siguen intactos."
                        )
                    if stats.get("scraping_errores"):
                        st.warning(" | ".join(stats["scraping_errores"]))
                except Exception as e:
                    st.warning(f"No se pudo sincronizar con Flashscore: {e}")

            if st.button("🔄 Actualizar marcadores (TheSportsDB)", key="btn_admin_sync_scores", width="stretch"):
                try:
                    with st.spinner("Actualizando marcadores finales desde TheSportsDB..."):
                        ruta_sync = os.path.join(
                            os.path.dirname(os.path.abspath(__file__)), "scripts", "sync_scores.py"
                        )
                        spec = importlib.util.spec_from_file_location("sync_scores", ruta_sync)
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        conn = _nueva_conexion()
                        try:
                            resumen = mod.sincronizar(conn, dry_run=False)
                        finally:
                            conn.close()
                    st.success(
                        f"⚽ {resumen['actualizados']} actualizado(s) · "
                        f"{resumen['sin_cambios']} sin cambios · "
                        f"{resumen['not_found']} no encontrado(s) · "
                        f"{resumen['no_score']} sin score · "
                        f"{resumen['errores']} error(es)."
                    )
                    if resumen["detalle"]:
                        with st.expander("Detalle del sync de marcadores (TheSportsDB)"):
                            for linea in resumen["detalle"]:
                                st.caption(linea)
                    st.rerun()
                except Exception as e:
                    st.warning(f"No se pudieron actualizar los marcadores: {e}")

        stats = leer_df("SELECT estado, COUNT(*) AS cantidad FROM partidos GROUP BY estado")
        conteo = dict(zip(stats["estado"], stats["cantidad"])) if not stats.empty else {}
        c1, c2, c3 = st.columns(3)
        c1.metric("🥅 Pendientes", int(conteo.get("pendiente", 0)))
        c2.metric("⏱️ En juego", int(conteo.get("en_juego", 0)))
        c3.metric("🏆 Jugados", int(conteo.get("finalizado", 0)))


# ---------------------------------------------------------------------------
# Pestaña Mis Pronósticos (abiertos editables + cerrados solo lectura)
# ---------------------------------------------------------------------------
def _partido_a_pronostico_previo(partido: object) -> tuple[int, int] | None:
    pred_local = getattr(partido, "pred_local", None)
    pred_visitante = getattr(partido, "pred_visitante", None)
    if pd.isna(pred_local) or pd.isna(pred_visitante):
        return None
    return int(pred_local), int(pred_visitante)


def _render_partido_cerrado_solo_lectura(partido: object, ahora_ar: datetime) -> None:
    estado_visible = _estado_visible_partido(
        str(partido.estado),
        partido.fecha_apertura,
        partido.fecha_cierre,
        ahora_ar,
    )
    gl_real = getattr(partido, "gol_local_real", None)
    gv_real = getattr(partido, "gol_visitante_real", None)
    resultado_txt = ""
    if not pd.isna(gl_real) and not pd.isna(gv_real):
        resultado_txt = f" · Resultado: {int(gl_real)} - {int(gv_real)}"

    pronostico = _partido_a_pronostico_previo(partido)
    if pronostico is not None:
        pred_html = (
            f'<div class="match-pred-badge">'
            f'🎯 Tu pronóstico: {pronostico[0]} - {pronostico[1]}'
            f'</div>'
        )
    else:
        pred_html = '<div class="match-pred-empty">Sin pronóstico cargado</div>'

    with st.container(border=True, key=f"card_cerrado_{partido.id}"):
        st.html(
            f'<div class="match-date-badge">'
            f'🔒 {html.escape(str(partido.fecha_matchday))} · '
            f'{html.escape(estado_visible.upper())}{html.escape(resultado_txt)}'
            f'</div>'
        )
        c1, c2, c3 = st.columns([4, 1, 4], vertical_alignment="center")
        c1.html(f'<div class="match-team-home">{html.escape(str(partido.equipo_local))}</div>')
        c2.html('<div class="match-vs">VS</div>')
        c3.html(f'<div class="match-team-away">{html.escape(str(partido.equipo_visitante))}</div>')
        st.html(pred_html)


def tab_mis_pronosticos(username: str) -> None:
    partidos_df = leer_df(
        """
        SELECT
            p.id,
            p.fecha_matchday,
            p.fecha_apertura,
            p.fecha_cierre,
            p.fecha_inicio_utc,
            p.equipo_local,
            p.equipo_visitante,
            p.gol_local_real,
            p.gol_visitante_real,
            p.estado,
            pr.pred_local,
            pr.pred_visitante
        FROM partidos p
        LEFT JOIN pronosticos pr
          ON pr.partido_id = p.id
         AND pr.username = %s
        ORDER BY COALESCE(p.fecha_cierre, p.fecha_inicio_utc) ASC NULLS LAST, p.id
        """,
        (username,),
    )

    # Separar entre abiertos (se puede pronosticar) y cerrados (solo lectura).
    abiertos = []
    cerrados = []
    ahora_ar = datetime.now(TZ_AR)
    for p in partidos_df.itertuples(index=False):
        gol_local_real = None if pd.isna(p.gol_local_real) else int(p.gol_local_real)
        gol_visitante_real = None if pd.isna(p.gol_visitante_real) else int(p.gol_visitante_real)
        if _partido_admite_pronostico(
            str(p.estado),
            gol_local_real,
            gol_visitante_real,
            p.fecha_cierre,
            ahora_ar,
            p.fecha_apertura,
        ):
            abiertos.append(p)
        else:
            cerrados.append(p)

    if not abiertos and not cerrados:
        with st.container(border=True, key="card_sin_partidos"):
            st.info(
                "No hay partidos cargados en este momento. La app actualiza el fixture desde API-Football automáticamente cada 15 minutos.",
                icon=":material/sports_soccer:",
            )
        return

    total_disponibles = len(abiertos) + len(cerrados)
    st.caption(
        f"🎯 **{len(abiertos)}** partido(s) abierto(s) para pronosticar · "
        f"**{len(cerrados)}** cerrado(s) en solo lectura (total: {total_disponibles})."
    )

    if abiertos:
        with st.container(key="form_pronosticos_box"):
            with st.form("form_pronosticos"):
                for p in abiertos:
                    prev = _partido_a_pronostico_previo(p)
                    gl_prev, gv_prev = prev if prev is not None else (0, 0)
                    with st.container(border=True, key=f"card_match_{p.id}"):
                        st.html(f'<div class="match-date-badge">🥅 {html.escape(str(p.fecha_matchday))}</div>')
                        c1, c2, c3, c4, c5 = st.columns([3, 1.6, 0.8, 1.6, 3], vertical_alignment="center")
                        c1.html(f'<div class="match-team-home">{html.escape(str(p.equipo_local))}</div>')
                        c2.number_input(
                            f"Goles local {p.id}",
                            min_value=0,
                            max_value=MAX_GOLES,
                            value=gl_prev,
                            step=1,
                            key=f"pl_{p.id}",
                            label_visibility="collapsed",
                        )
                        c3.html('<div class="match-vs">VS</div>')
                        c4.number_input(
                            f"Goles visitante {p.id}",
                            min_value=0,
                            max_value=MAX_GOLES,
                            value=gv_prev,
                            step=1,
                            key=f"pv_{p.id}",
                            label_visibility="collapsed",
                        )
                        c5.html(f'<div class="match-team-away">{html.escape(str(p.equipo_visitante))}</div>')

                guardar = st.form_submit_button("⚽ Guardar mis pronósticos", width="stretch")

        if guardar:
            valores = {
                int(p.id): (
                    int(st.session_state[f"pl_{p.id}"]),
                    int(st.session_state[f"pv_{p.id}"]),
                )
                for p in abiertos
            }
            guardados, omitidos = _guardar_pronosticos_en_lote(username, valores)

            if omitidos:
                st.warning(
                    f"⚠️ Se guardaron {guardados} pronóstico(s). "
                    f"{omitidos} se omitieron porque el partido cerró o cambió de estado."
                )
            else:
                st.success(f"🔥 ¡Listo, **{username}**! Se guardaron {guardados} pronóstico(s).")
    else:
        st.info(
            "No hay partidos abiertos para pronosticar en este momento.",
            icon=":material/lock:",
        )

    if cerrados:
        st.caption("⏱️ Partidos ya cerrados (solo lectura, no se pueden editar):")
        for p in cerrados:
            _render_partido_cerrado_solo_lectura(p, ahora_ar)


def _admin_fecha_hora_input(
    etiqueta: str,
    clave: str,
    valor: datetime,
) -> datetime:
    fecha_local = _normalizar_fecha_ar(valor)
    if fecha_local is None:
        raise ValueError(f"No se pudo interpretar la fecha de {etiqueta.lower()}.")
    fecha_col, hora_col = st.columns(2)
    fecha = fecha_col.date_input(
        f"Fecha de {etiqueta.lower()}",
        value=fecha_local.date(),
        key=f"{clave}_fecha",
    )
    hora = hora_col.time_input(
        f"Hora de {etiqueta.lower()}",
        value=fecha_local.time().replace(tzinfo=None, second=0, microsecond=0),
        key=f"{clave}_hora",
    )
    return _fecha_hora_ar_a_utc(fecha, hora)


def _goles_existentes(partido: pd.Series, columna: str) -> int:
    valor = partido.get(columna)
    return 0 if pd.isna(valor) else int(valor)


def _formatear_fecha_admin(fecha: datetime | None) -> str:
    fecha_art = _normalizar_fecha_ar(fecha)
    return fecha_art.strftime("%d/%m/%Y %H:%M ART") if fecha_art else "No definida"


def _seleccionar_partido_para_editar(partido_id: int) -> None:
    st.session_state["admin_partidos_modo"] = "Editar partido"
    st.session_state["admin_partido_seleccionado"] = partido_id


def _solicitar_eliminacion_partido(partido_id: int) -> None:
    st.session_state["admin_partido_eliminar_pendiente"] = partido_id


@st.dialog("Confirmar eliminación de partido", width="small")
def _dialog_eliminar_partido(
    partido_id: int,
    descripcion: str,
    cantidad_pronosticos: int,
) -> None:
    st.warning(
        f"Se eliminará **{descripcion}** y sus {cantidad_pronosticos} pronóstico(s). "
        "Esta acción es permanente y también puede cambiar la tabla de posiciones.",
        icon=":material/delete:",
    )
    confirmar_col, cancelar_col = st.columns(2)
    if confirmar_col.button(
        "Eliminar partido y pronósticos",
        key=f"admin_confirmar_eliminar_{partido_id}",
        type="primary",
        width="stretch",
    ):
        try:
            eliminados = eliminar_partido_admin(partido_id)
        except Exception as exc:
            st.error(f"No se pudo eliminar el partido ({type(exc).__name__}: {exc}).")
        else:
            st.session_state.pop("admin_partido_eliminar_pendiente", None)
            st.session_state["admin_partido_mensaje"] = (
                f"Partido eliminado junto con {eliminados} pronóstico(s)."
            )
            st.rerun()
    if cancelar_col.button(
        "Cancelar",
        key=f"admin_cancelar_eliminar_{partido_id}",
        width="stretch",
    ):
        st.session_state.pop("admin_partido_eliminar_pendiente", None)
        st.rerun()


def tab_admin_partidos() -> None:
    st.subheader("Administrar partidos")
    if mensaje := st.session_state.pop("admin_partido_mensaje", None):
        st.success(mensaje)
    st.caption(
        "Los horarios se interpretan en America/Argentina/Buenos_Aires. "
        "El estado abierto/cerrado se calcula según la ventana de pronósticos; "
        "el cierre es exclusivo. Al guardar, los partidos quedan protegidos de "
        "sobrescrituras de API-Football y Flashscore."
    )

    modo = st.segmented_control(
        "Acción",
        ["Crear partido", "Editar partido"],
        default="Crear partido",
        key="admin_partidos_modo",
    )
    partidos = leer_df(
        """
        SELECT id, fecha_matchday, fecha_inicio_utc, fecha_apertura,
               fecha_cierre, equipo_local, equipo_visitante,
               gol_local_real, gol_visitante_real, estado
        FROM partidos
        ORDER BY COALESCE(fecha_inicio_utc, fecha_cierre) DESC NULLS LAST, id DESC
        """
    )
    por_id = {
        int(row["id"]): row
        for _, row in partidos.iterrows()
    }

    st.markdown("**Partidos cargados**")
    if partidos.empty:
        st.info("Todavía no hay partidos cargados.")
    else:
        for partido_lista in partidos.itertuples(index=False):
            pid = int(partido_lista.id)
            descripcion = (
                f"{partido_lista.fecha_matchday} · "
                f"{partido_lista.equipo_local} vs {partido_lista.equipo_visitante}"
            )
            estado_visible = _estado_visible_partido(
                str(partido_lista.estado),
                partido_lista.fecha_apertura,
                partido_lista.fecha_cierre,
            )
            with st.container(border=True, key=f"admin_partido_item_{pid}"):
                st.markdown(f"**{descripcion}**")
                st.caption(
                    f"Estado: {estado_visible} · "
                    f"Apertura: {_formatear_fecha_admin(partido_lista.fecha_apertura)} · "
                    f"Cierre: {_formatear_fecha_admin(partido_lista.fecha_cierre)} · "
                    f"Inicio: {_formatear_fecha_admin(partido_lista.fecha_inicio_utc)}"
                )
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.button(
                        "Editar",
                        key=f"admin_editar_{pid}",
                        on_click=_seleccionar_partido_para_editar,
                        args=(pid,),
                    )
                    st.button(
                        "Eliminar",
                        key=f"admin_eliminar_{pid}",
                        on_click=_solicitar_eliminacion_partido,
                        args=(pid,),
                    )

    id_eliminar = st.session_state.get("admin_partido_eliminar_pendiente")
    if id_eliminar is not None:
        partido_eliminar = por_id.get(int(id_eliminar))
        if partido_eliminar is None:
            st.session_state.pop("admin_partido_eliminar_pendiente", None)
        else:
            filas, _ = execute_query(
                "SELECT COUNT(*) FROM pronosticos WHERE partido_id = %s",
                (int(id_eliminar),),
                fetch=True,
            )
            descripcion = (
                f"{partido_eliminar['equipo_local']} vs "
                f"{partido_eliminar['equipo_visitante']}"
            )
            _dialog_eliminar_partido(
                int(id_eliminar),
                descripcion,
                int(filas[0][0]),
            )

    partido_id = None
    partido = {}
    if modo == "Editar partido":
        if partidos.empty:
            return

        seleccion_key = "admin_partido_seleccionado"
        if st.session_state.get(seleccion_key) not in por_id:
            st.session_state[seleccion_key] = next(iter(por_id))
        partido_id = st.selectbox(
            "Partido",
            options=list(por_id),
            format_func=lambda pid: (
                f"{por_id[pid]['fecha_matchday']} · "
                f"{por_id[pid]['equipo_local']} vs {por_id[pid]['equipo_visitante']} "
                f"(Apertura {_formatear_fecha_admin(por_id[pid]['fecha_apertura'])}, "
                f"cierre {_formatear_fecha_admin(por_id[pid]['fecha_cierre'])}) "
                f"(ID {pid})"
            ),
            key="admin_partido_seleccionado",
        )
        partido = por_id[int(partido_id)]
        estado_actual = _estado_visible_partido(
            str(partido["estado"]),
            partido["fecha_apertura"],
            partido["fecha_cierre"],
        )
        st.caption(f"Estado actual: **{estado_actual}**")

    ahora_ar = datetime.now(TZ_AR).replace(second=0, microsecond=0)
    fecha_inicio_default = (
        _normalizar_fecha_ar(partido.get("fecha_inicio_utc"))
        if partido_id is not None
        else None
    ) or (ahora_ar + timedelta(days=1))
    fecha_cierre_default = (
        _normalizar_fecha_ar(partido.get("fecha_cierre"))
        if partido_id is not None
        else None
    ) or (fecha_inicio_default - timedelta(minutes=30))
    fecha_apertura_default = (
        _normalizar_fecha_ar(partido.get("fecha_apertura"))
        if partido_id is not None
        else None
    )
    if fecha_apertura_default is None:
        fecha_apertura_default = min(
            ahora_ar,
            fecha_cierre_default - timedelta(minutes=1),
        )

    if partido_id is not None:
        clave_form = f"admin_partido_form_{partido_id}"
    else:
        version_form = st.session_state.get("admin_partido_form_version", 0)
        clave_form = f"admin_partido_form_nuevo_{version_form}"
    with st.form(clave_form):
        etiqueta = st.text_input(
            "Torneo / fecha",
            value=str(partido.get("fecha_matchday", "")),
            placeholder="Ej.: Liga Argentina · Fecha 1",
            key=f"{clave_form}_etiqueta",
        )
        local_col, visitante_col = st.columns(2)
        equipo_local = local_col.text_input(
            "Equipo local",
            value=str(partido.get("equipo_local", "")),
            key=f"{clave_form}_local",
        )
        equipo_visitante = visitante_col.text_input(
            "Equipo visitante",
            value=str(partido.get("equipo_visitante", "")),
            key=f"{clave_form}_visitante",
        )

        st.markdown("**Fechas y horarios (hora de Buenos Aires)**")
        fecha_inicio = _admin_fecha_hora_input(
            "inicio del partido",
            f"{clave_form}_inicio",
            fecha_inicio_default,
        )
        fecha_apertura = _admin_fecha_hora_input(
            "apertura de pronósticos",
            f"{clave_form}_apertura",
            fecha_apertura_default,
        )
        fecha_cierre = _admin_fecha_hora_input(
            "cierre de pronósticos",
            f"{clave_form}_cierre",
            fecha_cierre_default,
        )

        opciones_estado = list(ESTADOS_ADMIN_PARTIDOS)
        estado_guardado = str(partido.get("estado", "pendiente"))
        estado_default = next(
            (
                nombre
                for nombre, estado in ESTADOS_ADMIN_PARTIDOS.items()
                if estado == estado_guardado
            ),
            opciones_estado[0],
        )
        estado_admin = st.selectbox(
            "Estado",
            options=opciones_estado,
            index=opciones_estado.index(estado_default),
            key=f"{clave_form}_estado",
        )
        st.caption(
            "El marcador se guarda únicamente si el estado es «Finalizado»; "
            "los partidos en otro estado no modifican el puntaje."
        )
        goles_local_col, goles_visitante_col = st.columns(2)
        gol_local = goles_local_col.number_input(
            "Goles reales del local",
            min_value=0,
            max_value=MAX_GOLES,
            value=(
                _goles_existentes(partido, "gol_local_real")
                if partido_id is not None
                else 0
            ),
            step=1,
            key=f"{clave_form}_gol_local",
        )
        gol_visitante = goles_visitante_col.number_input(
            "Goles reales del visitante",
            min_value=0,
            max_value=MAX_GOLES,
            value=(
                _goles_existentes(partido, "gol_visitante_real")
                if partido_id is not None
                else 0
            ),
            step=1,
            key=f"{clave_form}_gol_visitante",
        )
        guardar = st.form_submit_button(
            "Guardar partido",
            type="primary",
            width="stretch",
        )

    if guardar:
        try:
            guardado_id = guardar_partido_admin(
                fecha_matchday=etiqueta,
                equipo_local=equipo_local,
                equipo_visitante=equipo_visitante,
                fecha_apertura=fecha_apertura,
                fecha_cierre=fecha_cierre,
                fecha_inicio=fecha_inicio,
                estado_admin=estado_admin,
                gol_local_real=int(gol_local),
                gol_visitante_real=int(gol_visitante),
                partido_id=int(partido_id) if partido_id is not None else None,
            )
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"No se pudo guardar el partido ({type(exc).__name__}: {exc}).")
        else:
            st.session_state["admin_partido_mensaje"] = (
                f"Partido guardado (ID {guardado_id})."
            )
            if partido_id is None:
                st.session_state["admin_partido_form_version"] = (
                    st.session_state.get("admin_partido_form_version", 0) + 1
                )
            st.rerun()


def tab_tabla_posiciones() -> None:
    tabla = calcular_tabla_posiciones()
    with st.container(border=True, key="card_tabla"):
        st.subheader("🏆 Tabla de Posiciones")
        if tabla.empty:
            st.info("Todavía no hay jugadores registrados en la tabla.")
        else:
            medallas = {1: "🥇 ", 2: "🥈 ", 3: "🥉 "}
            filas_html = []
            for row in tabla.itertuples():
                clase = ' class="leader-row"' if row.Pos == 1 else ""
                nombre = medallas.get(row.Pos, "") + html.escape(str(row.Jugador))
                filas_html.append(
                    f"<tr{clase}>"
                    f"<td>{row.Pos}°</td>"
                    f'<td class="col-left">{nombre}</td>'
                    f'<td class="pts-cell">{row.Puntos}</td>'
                    f"<td>{row.Exactos}</td>"
                    f"<td>{row.Signos}</td>"
                    f"<td>{row.Jugados}</td>"
                    f"</tr>"
                )
            st.html(
                f"""
                <table class="league-table">
                    <thead>
                        <tr>
                            <th>Pos</th>
                            <th class="col-left">Jugador</th>
                            <th>🔥 Pts</th>
                            <th>🎯 Exactos</th>
                            <th>⚽ Signos</th>
                            <th>PJ</th>
                        </tr>
                    </thead>
                    <tbody>{''.join(filas_html)}</tbody>
                </table>
                """
            )

    finalizados = leer_df(
        """
        SELECT fecha_matchday AS "Fecha",
               equipo_local || ' ' || gol_local_real || ' - ' || gol_visitante_real || ' ' || equipo_visitante AS "Resultado"
        FROM partidos
        WHERE estado = 'finalizado'
        ORDER BY id DESC
        LIMIT 25
        """
    )
    if not finalizados.empty:
        with st.container(border=True, key="card_resultados"):
            st.subheader("🥅 Últimos Resultados")
            st.dataframe(finalizados, hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
@st.cache_resource
def _asegurar_db_inicializada() -> bool:
    """Ejecuta esquema, migraciones y datos de ejemplo una sola vez por proceso."""
    inicializar_db()
    cargar_partidos_ejemplo()
    return True


def main() -> None:
    aplicar_estilos_futboleros()
    render_header()
    validar_database_url()
    _asegurar_db_inicializada()

    if not st.session_state.get("logged_in"):
        pantalla_auth()
        render_footer()
        return

    username = st.session_state.get("username", "")
    if msg := st.session_state.pop("bienvenida", None):
        st.success(msg)

    auto_sincronizar_con_throttle()
    auto_sincronizar_flashscore_con_throttle()
    render_sidebar(username)

    if username.lower() == ADMIN_USERNAME.lower():
        tab1, tab2, tab3 = st.tabs(
            ["🎯 Mis Pronósticos", "🏆 Tabla de Posiciones", "⚙️ Administración"]
        )
        with tab1:
            tab_mis_pronosticos(username)
        with tab2:
            tab_tabla_posiciones()
        with tab3:
            tab_admin_partidos()
    else:
        tab1, tab2 = st.tabs(["🎯 Mis Pronósticos", "🏆 Tabla de Posiciones"])
        with tab1:
            tab_mis_pronosticos(username)
        with tab2:
            tab_tabla_posiciones()

    render_footer()


if __name__ == "__main__":
    main()
