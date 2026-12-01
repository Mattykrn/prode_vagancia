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

import html
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import bcrypt
import numpy as np
import pandas as pd
import psycopg2
import requests
import streamlit as st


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
GROUP_CODE = os.environ.get("GROUP_CODE", "VAGANCIA2024").strip()

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")
API_FOOTBALL_KEY = "8edf973f976ec0ac890bc8333b4dd4f3"
URL_FOOTBALL = "https://v3.football.api-sports.io/fixtures"
LEAGUE_ID = 135
SEASON = 2026
THROTTLE_MINUTOS = 15
PUNTOS_EXACTO = 3
PUNTOS_SIGNO = 1
MAX_GOLES = 20


# ---------------------------------------------------------------------------
# Estilos Futboleros (complementan .streamlit/config.toml usando .st-key-*)
# ---------------------------------------------------------------------------
def aplicar_estilos_futboleros() -> None:
    """Inyecta estilos de cancha, cards con sombra, botones verdes y marcadores."""
    st.html(
        """
        <style>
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
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    group_code    TEXT DEFAULT 'VAGANCIA2024',
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS partidos (
    id                 BIGINT PRIMARY KEY,
    fecha_matchday     TEXT   NOT NULL,
    equipo_local       TEXT   NOT NULL,
    equipo_visitante   TEXT   NOT NULL,
    gol_local_real     INTEGER,
    gol_visitante_real INTEGER,
    estado             TEXT   NOT NULL CHECK (estado IN ('pendiente', 'finalizado'))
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
    kwargs = {"connect_timeout": 10}
    if "sslmode=" not in DATABASE_URL.lower():
        kwargs["sslmode"] = "require"
    return psycopg2.connect(DATABASE_URL, **kwargs)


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


def inicializar_db() -> None:
    """Crea las tablas en Supabase si todavía no existen."""
    try:
        execute_query(SCHEMA_SQL)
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

    partidos_ejemplo = [
        {"id": 1000000001, "fecha_matchday": "Liga Argentina · 01/12 21:00", "equipo_local": "Boca Juniors", "equipo_visitante": "River Plate", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente"},
        {"id": 1000000002, "fecha_matchday": "Liga Argentina · 02/12 19:30", "equipo_local": "Racing", "equipo_visitante": "Independiente", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente"},
        {"id": 1000000003, "fecha_matchday": "Liga Argentina · 03/12 20:00", "equipo_local": "San Lorenzo", "equipo_visitante": "Huracán", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente"},
        {"id": 1000000004, "fecha_matchday": "Liga Argentina · 04/12 21:30", "equipo_local": "Vélez", "equipo_visitante": "Estudiantes", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente"},
        {"id": 1000000005, "fecha_matchday": "Liga Argentina · 05/12 18:00", "equipo_local": "Lanús", "equipo_visitante": "Banfield", "gol_local_real": None, "gol_visitante_real": None, "estado": "pendiente"},
        {"id": 1000000006, "fecha_matchday": "Liga Argentina · 28/11 21:00", "equipo_local": "Boca Juniors", "equipo_visitante": "Racing", "gol_local_real": 2, "gol_visitante_real": 1, "estado": "finalizado"},
        {"id": 1000000007, "fecha_matchday": "Liga Argentina · 27/11 19:30", "equipo_local": "River Plate", "equipo_visitante": "San Lorenzo", "gol_local_real": 3, "gol_visitante_real": 0, "estado": "finalizado"},
        {"id": 1000000008, "fecha_matchday": "Liga Argentina · 26/11 20:00", "equipo_local": "Independiente", "equipo_visitante": "Vélez", "gol_local_real": 1, "gol_visitante_real": 1, "estado": "finalizado"},
        {"id": 1000000009, "fecha_matchday": "Liga Argentina · 25/11 21:30", "equipo_local": "Huracán", "equipo_visitante": "Lanús", "gol_local_real": 0, "gol_visitante_real": 2, "estado": "finalizado"},
        {"id": 1000000010, "fecha_matchday": "Liga Argentina · 24/11 18:00", "equipo_local": "Estudiantes", "equipo_visitante": "Banfield", "gol_local_real": 2, "gol_visitante_real": 2, "estado": "finalizado"},
    ]

    for partido in partidos_ejemplo:
        execute_query(
            """
            INSERT INTO partidos (id, fecha_matchday, equipo_local, equipo_visitante, gol_local_real, gol_visitante_real, estado)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                partido["id"],
                partido["fecha_matchday"],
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

    codigo_guardado = group_code or "VAGANCIA2024"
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
        dt = datetime.fromisoformat(utc_iso.replace("Z", "+00:00"))
        return dt.astimezone(TZ_AR).strftime("%d/%m %H:%M")
    except (TypeError, ValueError):
        return ""


def upsert_partidos(registros: list[dict]) -> dict:
    if not registros:
        return {"creados": 0, "actualizados": 0, "total": 0}

    rows, _ = execute_query("SELECT id FROM partidos", fetch=True)
    existentes = {int(r[0]) for r in rows}
    creados = 0
    actualizados = 0

    for p in registros:
        pid = int(p["id"])
        execute_query(
            """
            INSERT INTO partidos (
                id, fecha_matchday, equipo_local, equipo_visitante,
                gol_local_real, gol_visitante_real, estado
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                fecha_matchday     = EXCLUDED.fecha_matchday,
                equipo_local       = EXCLUDED.equipo_local,
                equipo_visitante   = EXCLUDED.equipo_visitante,
                gol_local_real     = EXCLUDED.gol_local_real,
                gol_visitante_real = EXCLUDED.gol_visitante_real,
                estado             = EXCLUDED.estado
            """,
            (
                pid,
                str(p["fecha_matchday"]),
                str(p["equipo_local"]),
                str(p["equipo_visitante"]),
                p["gol_local_real"],
                p["gol_visitante_real"],
                str(p["estado"]),
            ),
        )
        if pid in existentes:
            actualizados += 1
        else:
            creados += 1

    return {"creados": creados, "actualizados": actualizados, "total": len(registros)}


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


def sincronizar_apifootball() -> dict:
    """Consulta partidos próximos y finalizados de API-Football y actualiza Supabase."""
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
    estados_saltar = {
        "1H", "2H", "HT", "ET", "P", "LIVE", "IN", "SUSP",
        "INT", "ABD", "AWD", "CANC", "POST", "FOU",
    }

    for fixture in fixtures.values():
        fixture_data = fixture.get("fixture") or {}
        fixture_id = fixture_data.get("id")
        status = fixture_data.get("status") or {}
        status_short = str(status.get("short") or "").strip().upper()
        if status_short in estados_saltar:
            continue

        teams = fixture.get("teams") or {}
        equipo_local = str((teams.get("home") or {}).get("name") or "").strip()
        equipo_visitante = str((teams.get("away") or {}).get("name") or "").strip()
        if fixture_id is None or not equipo_local or not equipo_visitante:
            continue

        goals = fixture.get("goals") or {}
        gol_local = goals.get("home")
        gol_visitante = goals.get("away")

        if status_short in ("FT", "AET", "PEN"):
            estado = "finalizado"
        elif status_short in ("NS", "TBD"):
            estado = "pendiente"
        else:
            continue

        fecha_utc = fixture_data.get("date")
        try:
            fecha_dt = datetime.fromisoformat(str(fecha_utc).replace("Z", "+00:00"))
            fecha_matchday = (
                f"Liga Argentina · {fecha_dt.astimezone(TZ_AR):%d/%m %H:%M}"
            )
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

        if username.lower() == ADMIN_USERNAME.lower():
            if st.button("🔄 Forzar actualización API-Football", key="btn_admin_sync", width="stretch"):
                try:
                    with st.spinner("Actualizando partidos y resultados desde API-Football..."):
                        res = sincronizar_apifootball()
                    st.success(f"⚽ {res['creados']} nuevos · {res['actualizados']} actualizados.")
                    st.rerun()
                except Exception as e:
                    st.warning(f"No se pudo sincronizar con API-Football: {e}")

        stats = leer_df("SELECT estado, COUNT(*) AS cantidad FROM partidos GROUP BY estado")
        conteo = dict(zip(stats["estado"], stats["cantidad"])) if not stats.empty else {}
        c1, c2 = st.columns(2)
        c1.metric("🥅 Pendientes", int(conteo.get("pendiente", 0)))
        c2.metric("🏆 Jugados", int(conteo.get("finalizado", 0)))


def tab_mis_pronosticos(username: str) -> None:
    pendientes = leer_df(
        """
        SELECT id, fecha_matchday, equipo_local, equipo_visitante
        FROM partidos
        WHERE estado = 'pendiente' AND gol_local_real IS NULL
        ORDER BY fecha_matchday, id
        """
    )

    if pendientes.empty:
        with st.container(border=True, key="card_sin_partidos"):
            st.info(
                "No hay partidos pendientes en este momento. La app actualiza el fixture desde API-Football automáticamente cada 15 minutos.",
                icon=":material/sports_soccer:",
            )
        return

    previos_df = leer_df(
        "SELECT partido_id, pred_local, pred_visitante FROM pronosticos WHERE username = %s",
        (username,),
    )
    previos = {
        int(r.partido_id): (int(r.pred_local), int(r.pred_visitante))
        for r in previos_df.itertuples()
    }

    st.caption(f"🎯 Cargá tu marcador para los **{len(pendientes)}** partidos abiertos:")

    with st.container(key="form_pronosticos_box"):
        with st.form("form_pronosticos"):
            for p in pendientes.itertuples():
                gl_prev, gv_prev = previos.get(int(p.id), (0, 0))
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
        for p in pendientes.itertuples():
            gl = int(st.session_state[f"pl_{p.id}"])
            gv = int(st.session_state[f"pv_{p.id}"])
            execute_query(
                """
                INSERT INTO pronosticos (username, partido_id, pred_local, pred_visitante)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (username, partido_id) DO UPDATE SET
                    pred_local     = EXCLUDED.pred_local,
                    pred_visitante = EXCLUDED.pred_visitante,
                    actualizado    = NOW()
                """,
                (username, int(p.id), gl, gv),
            )
        st.success(f"🔥 ¡Listo, **{username}**! Se guardaron {len(pendientes)} pronóstico(s).")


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
def main() -> None:
    aplicar_estilos_futboleros()
    render_header()
    validar_database_url()
    inicializar_db()
    cargar_partidos_ejemplo()

    if not st.session_state.get("logged_in"):
        pantalla_auth()
        render_footer()
        return

    username = st.session_state.get("username", "")
    if msg := st.session_state.pop("bienvenida", None):
        st.success(msg)

    auto_sincronizar_con_throttle()
    render_sidebar(username)

    tab1, tab2 = st.tabs(["🎯 Mis Pronósticos", "🏆 Tabla de Posiciones"])
    with tab1:
        tab_mis_pronosticos(username)
    with tab2:
        tab_tabla_posiciones()

    render_footer()


if __name__ == "__main__":
    main()
