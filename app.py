# ============================================================================
# app.py - PRODE DE FÚTBOL CON GOOGLE OAUTH, SUPABASE Y RESULTADOS ESPN
# ============================================================================

import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import pandas as pd
import requests
import streamlit as st

from pm_style import PM_STYLE

st.markdown(PM_STYLE, unsafe_allow_html=True)


def get_secret(section, key, default=""):
    try:
        value = st.secrets.get(section, {}).get(key, default)
        return value if value not in (None, "") else default
    except Exception:
        return default


def has_google_secrets():
    return bool(get_secret("google", "client_id") and get_secret("google", "client_secret"))


DATABASE_URL = os.environ.get("DATABASE_URL") or get_secret("database", "url", "")
DEMO_MODE = not (DATABASE_URL and has_google_secrets())

if not DEMO_MODE:
    import psycopg2
    from streamlit_google_auth import Authenticate


# ============================================================================
# CONFIGURACIÓN GENERAL
# ============================================================================

st.set_page_config(
    page_title="El Potrero Prode",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ============================================================================
# CONFIGURACIÓN DEL ADMINISTRADOR
# ----------------------------------------------------------------------------
# CAMBIÁ ESTE EMAIL por el de tu cuenta de Google antes de desplegar.
# Prioridad: env var ADMIN_EMAIL → st.secrets [app].admin_email → default.
# ============================================================================
ADMIN_EMAIL = (
    os.environ.get("ADMIN_EMAIL")
    or get_secret("app", "admin_email", "admin@gmail.com")
)

GROUP_CODE = "VAGANCIA2024"
ESPAN_ENDPOINT = "https://site.api.espn.com/apis/site/v2/sports/soccer/arg.1/scoreboard"

TEAM_ALIASES = {
    "river plate": "River Plate",
    "river": "River Plate",
    "boca juniors": "Boca Juniors",
    "boca": "Boca Juniors",
    "racing club": "Racing Club",
    "independiente": "Independiente",
    "talleres": "Talleres",
    "belgrano": "Belgrano",
    "newell's": "Newell's",
    "rosario central": "Rosario Central",
    "vélez": "Vélez",
    "ferro": "Ferro",
    "arsenal": "Arsenal",
    "manchester city": "Manchester City",
    "real madrid": "Real Madrid",
    "atlético de madrid": "Atlético de Madrid",
    "juventus": "Juventus",
    "inter de milán": "Inter de Milán",
    "palmeiras": "Palmeiras",
    "santos": "Santos",
    "flamengo": "Flamengo",
    "grêmio": "Grêmio",
    "ajax": "Ajax",
    "feyenoord": "Feyenoord",
    "américa": "América",
    "chivas": "Chivas",
    "cruz azul": "Cruz Azul",
    "pumas": "Pumas",
    "atlético nacional": "Atlético Nacional",
    "deportes tolima": "Deportes Tolima",
}


def normalize_team_name(name):
    key = str(name).strip().lower()
    return TEAM_ALIASES.get(key, str(name).strip())


def build_dynamic_grid():
    """
    Grilla del prode con fechas relativas:
    5 partidos finalizados ayer y 10 pendientes desde mañana.
    """
    base = datetime.now().replace(second=0, microsecond=0)

    fixtures = [
        ("Liga Profesional", "River Plate", "Boca Juniors", -1, 18, 0, 2, 1),
        ("Liga Profesional", "Racing Club", "Independiente", -1, 20, 0, 1, 1),
        ("Liga Profesional", "Talleres", "Belgrano", -1, 21, 10, 0, 1),
        ("Copa Argentina", "Newell's", "Rosario Central", -1, 19, 0, 3, 0),
        ("Copa Argentina", "Vélez", "Ferro", -1, 21, 0, 2, 2),
        ("Premier League", "Arsenal", "Manchester City", 1, 13, 0, None, None),
        ("LaLiga", "Real Madrid", "Atlético de Madrid", 1, 15, 30, None, None),
        ("Serie A", "Juventus", "Inter de Milán", 1, 17, 45, None, None),
        ("Liga Profesional", "River Plate", "Racing Club", 1, 19, 0, None, None),
        ("Liga Profesional", "Boca Juniors", "Independiente", 1, 21, 10, None, None),
        ("Brasileirão", "Palmeiras", "Santos", 2, 18, 30, None, None),
        ("Brasileirão", "Flamengo", "Grêmio", 2, 20, 0, None, None),
        ("Eredivisie", "Ajax", "Feyenoord", 2, 14, 0, None, None),
        ("Liga MX", "América", "Chivas", 3, 17, 0, None, None),
        ("Liga Colombiana", "Atlético Nacional", "Deportes Tolima", 3, 20, 0, None, None),
    ]

    grid = []

    for competition, home, away, day_offset, hour, minute, home_score, away_score in fixtures:
        kickoff = base + timedelta(days=day_offset)
        kickoff = kickoff.replace(hour=hour, minute=minute)

        grid.append(
            {
                "competition": competition,
                "home_team": normalize_team_name(home),
                "away_team": normalize_team_name(away),
                "kickoff_iso": kickoff.isoformat(),
                "home_score": home_score,
                "away_score": away_score,
                "status": "FINISHED" if home_score is not None else "Por programar",
                "source": "demo_grid",
            }
        )

    return grid


# ============================================================================
# GOOGLE OAUTH - CONFIGURACIÓN SEGURA CON Authenticate
# En modo demo se usa un usuario falso y se omite OAuth/Supabase
# ============================================================================

class DemoAuthenticator:
    def logout(self):
        st.session_state["authentificated"] = False


if DEMO_MODE:
    authenticator = DemoAuthenticator()
    user_email = "admin@gmail.com"
    user_name = "Admin Demo"
else:
    def load_auth_config():
        try:
            redirect_uri = os.environ.get("REDIRECT_URI") or st.secrets["google"].get(
                "redirect_uri",
                "",
            )

            return {
                "google": {
                    "client_id": st.secrets["google"]["client_id"],
                    "client_secret": st.secrets["google"]["client_secret"],
                    "redirect_uri": redirect_uri,
                },
                "cookie_name": st.secrets["cookie"].get("name", "prode_vagancia_auth"),
                "cookie_key": st.secrets["cookie"]["key"],
                "cookie_expiry_days": int(st.secrets["cookie"].get("expiry_days", 30)),
            }
        except Exception as exc:
            st.error(f"No se pudo leer la configuración de Google OAuth desde st.secrets: {exc}")
            st.stop()

    AUTH_CONFIG = load_auth_config()

    @st.cache_resource
    def get_authenticator():
        return Authenticate(
            AUTH_CONFIG["google"],
            "El Potrero Prode",
            AUTH_CONFIG["cookie_name"],
            AUTH_CONFIG["cookie_key"],
            AUTH_CONFIG["cookie_expiry_days"],
        )

    authenticator = get_authenticator()
    authenticator.check_authentification()

    if not st.session_state.get("authentificated", False):
        authenticator.login()
        st.stop()

    user_email = st.session_state.get("email", "")
    user_name = st.session_state.get("name", user_email)

    if not user_email:
        st.error("Google no devolvió el email del usuario. Cerrá sesión e intentá de nuevo.")
        st.stop()


# ============================================================================
# SUPABASE POSTGRESQL - CONEXIÓN CACHEADA CON @st.cache_resource
# ============================================================================

_DB_LOCK = threading.Lock()


def ensure_sslmode_require(database_url):
    parsed = urlparse(database_url)
    query = dict(parse_qsl(parsed.query))
    query["sslmode"] = "require"
    return urlunparse(parsed._replace(query=urlencode(query)))


@st.cache_resource
def get_connection():
    if DEMO_MODE:
        return sqlite3.connect(":memory:", check_same_thread=False)

    database_url = DATABASE_URL

    if not database_url:
        st.error(
            "Falta la base de datos. Configurá la env var DATABASE_URL "
            "(o st.secrets [database].url) en Render."
        )
        st.stop()

    try:
        conn = psycopg2.connect(ensure_sslmode_require(database_url))
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        return conn
    except Exception as exc:
        st.error(f"No se pudo conectar a Supabase PostgreSQL: {exc}")
        st.stop()


conn = get_connection()


# ============================================================================
# HELPERS DE BASE DE DATOS
# ============================================================================

def execute_query(query, params=None, fetch=False, commit=False):
    with _DB_LOCK:
        try:
            final_query = query
            final_params = params or ()

            if DEMO_MODE:
                final_query = final_query.replace("%s", "?")
                final_query = final_query.replace("NOW()", "CURRENT_TIMESTAMP")
                final_query = final_query.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")

            cur = conn.cursor()
            try:
                cur.execute(final_query, final_params)

                if fetch:
                    columns = [desc[0] for desc in cur.description]
                    return cur.fetchall(), columns

                if commit:
                    conn.commit()

                return None, None
            finally:
                cur.close()
        except Exception as exc:
            conn.rollback()
            st.error(f"Error ejecutando consulta: {exc}")
            return None, None


def init_tables():
    execute_query(
        """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            group_code TEXT DEFAULT 'VAGANCIA2024',
            created_at TIMESTAMP DEFAULT NOW()
        )
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE users ADD COLUMN IF NOT EXISTS name TEXT
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE users ADD COLUMN IF NOT EXISTS group_code TEXT DEFAULT 'VAGANCIA2024'
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW()
        """,
        commit=True,
    )

    execute_query(
        """
        UPDATE users
        SET email = 'legacy_' || id
        WHERE email IS NULL OR email = ''
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email)
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE TABLE IF NOT EXISTS matches (
            id SERIAL PRIMARY KEY,
            home_team TEXT NOT NULL,
            away_team TEXT NOT NULL,
            kickoff_time TIMESTAMP NOT NULL,
            home_score INTEGER DEFAULT NULL,
            away_score INTEGER DEFAULT NULL,
            status TEXT DEFAULT 'Por programar',
            source TEXT DEFAULT 'espn_api',
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (home_team, away_team, kickoff_time)
        )
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE matches ADD COLUMN IF NOT EXISTS home_score INTEGER
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE matches ADD COLUMN IF NOT EXISTS away_score INTEGER
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE matches ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'Por programar'
        """,
        commit=True,
    )

    execute_query(
        """
        ALTER TABLE matches ADD COLUMN IF NOT EXISTS source TEXT DEFAULT 'espn_api'
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS matches_home_away_kickoff_unique
        ON matches(home_team, away_team, kickoff_time)
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE TABLE IF NOT EXISTS predictions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            match_id INTEGER NOT NULL REFERENCES matches(id),
            pred_home INTEGER NOT NULL,
            pred_away INTEGER NOT NULL,
            points_earned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, match_id)
        )
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS predictions_user_match_unique
        ON predictions(user_id, match_id)
        """,
        commit=True,
    )


def init_demo_tables():
    execute_query(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            group_code TEXT DEFAULT 'VAGANCIA2024',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            home_team TEXT NOT NULL,
            away_team TEXT NOT NULL,
            kickoff_time TIMESTAMP NOT NULL,
            home_score INTEGER DEFAULT NULL,
            away_score INTEGER DEFAULT NULL,
            status TEXT DEFAULT 'Por programar',
            source TEXT DEFAULT 'demo',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (home_team, away_team, kickoff_time)
        )
        """,
        commit=True,
    )

    execute_query(
        """
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            match_id INTEGER NOT NULL,
            pred_home INTEGER NOT NULL,
            pred_away INTEGER NOT NULL,
            points_earned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (user_id, match_id)
        )
        """,
        commit=True,
    )

    demo_users = [
        ("admin@gmail.com", "Admin Demo", GROUP_CODE),
        ("tincho@gmail.com", "Tincho", GROUP_CODE),
        ("santi@gmail.com", "Santi", GROUP_CODE),
    ]

    for email, name, group_code in demo_users:
        execute_query(
            """
            INSERT INTO users (email, name, group_code)
            VALUES (?, ?, ?)
            ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
            """,
            (email, name, group_code),
            commit=True,
        )

    demo_matches = build_dynamic_grid()

    for match in demo_matches:
        execute_query(
            """
            INSERT INTO matches
                (home_team, away_team, kickoff_time, home_score, away_score, status, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (home_team, away_team, kickoff_time) DO UPDATE
            SET home_score = EXCLUDED.home_score,
                away_score = EXCLUDED.away_score,
                status = EXCLUDED.status
            """,
            (
                match["home_team"],
                match["away_team"],
                match["kickoff_iso"],
                match["home_score"],
                match["away_score"],
                match["status"],
                match["source"],
            ),
            commit=True,
        )

    rows, _ = execute_query("SELECT id, email FROM users", fetch=True)
    user_ids = {email: uid for uid, email in rows}

    demo_predictions = [
        ("tincho@gmail.com", "River Plate", "Boca Juniors", 2, 1),
        ("santi@gmail.com", "River Plate", "Boca Juniors", 1, 0),
        ("tincho@gmail.com", "Racing Club", "Independiente", 1, 1),
        ("santi@gmail.com", "Racing Club", "Independiente", 2, 0),
    ]

    for user_email_demo, home, away, ph, pa in demo_predictions:
        match_rows, _ = execute_query(
            "SELECT id FROM matches WHERE home_team = ? AND away_team = ?",
            (home, away),
            fetch=True,
        )
        if not match_rows:
            continue

        execute_query(
            """
            INSERT INTO predictions (user_id, match_id, pred_home, pred_away, points_earned)
            VALUES (?, ?, ?, ?, 0)
            ON CONFLICT (user_id, match_id) DO UPDATE
            SET pred_home = EXCLUDED.pred_home, pred_away = EXCLUDED.pred_away
            """,
            (user_ids[user_email_demo], match_rows[0][0], ph, pa),
            commit=True,
        )


if DEMO_MODE:
    init_demo_tables()
else:
    init_tables()


# ============================================================================
# USUARIOS GOOGLE
# ============================================================================

def upsert_google_user(email, name, group_code=GROUP_CODE):
    execute_query(
        """
        INSERT INTO users (email, name, group_code)
        VALUES (%s, %s, %s)
        ON CONFLICT (email) DO UPDATE
        SET name = EXCLUDED.name,
            group_code = EXCLUDED.group_code,
            created_at = NOW()
        """,
        (email, name, group_code),
        commit=True,
    )

    rows, _ = execute_query(
        "SELECT id FROM users WHERE email = %s",
        (email,),
        fetch=True,
    )

    return rows[0][0] if rows else None


user_id = upsert_google_user(user_email, user_name)


# ============================================================================
# SCRAPER ESPN - PARTIDOS FUTUROS Y RESULTADOS REALES
# ============================================================================

def parse_espn_score(value):
    if value in (None, ""):
        return None

    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def parse_espn_datetime(raw_date):
    if not raw_date:
        return None

    try:
        return datetime.fromisoformat(raw_date.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return None


def parse_espn_status(event, competition):
    status_block = competition.get("status") or event.get("status") or {}
    status_type = status_block.get("type") or {}

    if status_type.get("completed") or status_type.get("state") == "post":
        return "FINISHED"

    if status_type.get("state") == "in":
        return "LIVE"

    return "Por programar"


@st.cache_data(ttl=900)
def get_espn_scoreboard(days_back=10, days_ahead=21):
    try:
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
        end_date = (datetime.now() + timedelta(days=days_ahead)).strftime("%Y%m%d")

        response = requests.get(
            ESPAN_ENDPOINT,
            params={"dates": f"{start_date}-{end_date}", "limit": 500},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=20,
        )

        if response.status_code != 200:
            return None, f"ESPN respondió {response.status_code}"

        payload = response.json()
        matches = []

        for event in payload.get("events", []):
            competition = (event.get("competitions") or [{}])[0]
            competitors = competition.get("competitors") or []

            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)

            if not home or not away:
                continue

            home_team = (home.get("team") or {}).get("displayName", "").strip()
            away_team = (away.get("team") or {}).get("displayName", "").strip()

            if not home_team or not away_team:
                continue

            competition_name = (event.get("league") or {}).get("name") or "Liga Profesional"

            matches.append(
                {
                    "home_team": home_team,
                    "away_team": away_team,
                    "kickoff_iso": parse_espn_datetime(competition.get("date") or event.get("date")),
                    "home_score": parse_espn_score(home.get("score")),
                    "away_score": parse_espn_score(away.get("score")),
                    "status": parse_espn_status(event, competition),
                    "competition_name": competition_name,
                    "source": "espn_api",
                }
            )

        if not matches:
            return None, "ESPN no devolvió partidos para el rango solicitado"

        return matches, None
    except Exception as exc:
        return None, f"Error consultando ESPN: {exc}"


def force_update_matches():
    matches, error = get_espn_scoreboard()

    if matches is None:
        if DEMO_MODE:
            return True, "Modo demo: los partidos de muestra ya están cargados"
        return False, error or "No se pudo actualizar desde ESPN"

    for match in matches:
        if not match["kickoff_iso"]:
            continue

        execute_query(
            """
            INSERT INTO matches
                (home_team, away_team, kickoff_time, home_score, away_score, status, source)
            VALUES
                (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (home_team, away_team, kickoff_time) DO UPDATE
            SET home_score = EXCLUDED.home_score,
                away_score = EXCLUDED.away_score,
                status = EXCLUDED.status
            """,
            (
                match["home_team"],
                match["away_team"],
                match["kickoff_iso"],
                match["home_score"],
                match["away_score"],
                match["status"],
                match["source"],
            ),
            commit=True,
        )

    return True, f"Actualizados {len(matches)} partidos desde ESPN"


_AUTO_UPDATE_LOCK = threading.Lock()
_AUTO_UPDATE_STATE = {"last": None}


@st.cache_resource
def auto_update_on_startup():
    with _AUTO_UPDATE_LOCK:
        now_ts = datetime.now().timestamp()
        last = _AUTO_UPDATE_STATE["last"]

        if last and (now_ts - last) < 900:
            return True, "Actualización automática al día"

        ok, message = force_update_matches()
        _AUTO_UPDATE_STATE["last"] = now_ts
        return ok, message


# ============================================================================
# PUNTOS - 100% PYTHON/PANDAS DESPUÉS DE fetchall()
# ============================================================================

def calculate_points(pred_home, pred_away, actual_home, actual_away):
    if pred_home == actual_home and pred_away == actual_away:
        return 3

    if (
        (pred_home > pred_away and actual_home > actual_away)
        or (pred_home < pred_away and actual_home < actual_away)
        or (pred_home == pred_away and actual_home == actual_away)
    ):
        return 1

    return 0


def compute_standings():
    rows, _ = execute_query(
        """
        SELECT u.name, u.email, p.pred_home, p.pred_away, m.home_score, m.away_score
        FROM predictions p
        JOIN users u ON p.user_id = u.id
        JOIN matches m ON p.match_id = m.id
        WHERE m.status = 'FINISHED'
          AND m.home_score IS NOT NULL
          AND m.away_score IS NOT NULL
        """,
        fetch=True,
    )

    data = []

    for name, email, pred_home, pred_away, home_score, away_score in rows:
        points = calculate_points(pred_home, pred_away, home_score, away_score)
        data.append({"usuario": name or email, "pts": points})

    if not data:
        return pd.DataFrame(columns=["Puesto", "Usuario", "Pts", "Exactos"])

    df = pd.DataFrame(data)

    standings = df.groupby("usuario").agg(
        Pts=("pts", "sum"),
        Exactos=("pts", lambda values: int((values == 3).sum())),
    ).reset_index()

    standings["Puesto"] = range(1, len(standings) + 1)
    standings = standings[["Puesto", "usuario", "Pts", "Exactos"]]
    standings = standings.rename(columns={"usuario": "Usuario"})
    standings = standings.sort_values(["Pts", "Exactos"], ascending=False).reset_index(drop=True)
    standings["Puesto"] = range(1, len(standings) + 1)

    return standings


# ============================================================================
# INTERFAZ STREAMLIT
# ============================================================================

def main():
    st.markdown('<div class="pm-badge">PRODE · QUINIELA · PENCA · PORRA</div>', unsafe_allow_html=True)
    st.title("⚽ El Potrero Prode")
    st.markdown(
        '<div class="pm-divider"></div>'
        '<p style="color:#9ca3af;font-size:1rem;margin-top:-0.6rem;">'
        'Pronosticá. Competí. Ganá. Con tus amigos, siempre gratis.'
        '</p>',
        unsafe_allow_html=True,
    )
    st.caption(f"Grupo privado: {GROUP_CODE}")

    if DEMO_MODE:
        st.info("Modo demo local: sin Google ni Supabase. Datos de prueba en memoria.")

    col_user, col_logout = st.columns([8, 2])

    with col_user:
        st.markdown(f"**{user_name}** · {user_email}")

    with col_logout:
        if st.button("Cerrar sesión", use_container_width=True):
            authenticator.logout()
            st.stop()

    auto_ok, auto_message = auto_update_on_startup()
    if not auto_ok:
        st.caption(f"Actualización automática: {auto_message}")

    st.markdown("---")

    matches_rows, _ = execute_query(
        """
        SELECT id, kickoff_time, home_team, away_team, home_score, away_score, status
        FROM matches
        ORDER BY kickoff_time ASC
        """,
        fetch=True,
    )

    matches = matches_rows or []

    if user_email == ADMIN_EMAIL:
        if st.button("🔄 Forzar Actualización de Resultados", type="primary"):
            ok, message = force_update_matches()
            if ok:
                st.success(message)
                st.rerun()
            else:
                st.error(message)

    st.markdown("### 📝 Cargar pronósticos")

    pending_matches = [
        match
        for match in matches
        if match[6] != "FINISHED" or match[4] is None or match[5] is None
    ]

    if not pending_matches:
        st.info("No hay partidos pendientes en este momento.")
    else:
        with st.form("prediction_form", clear_on_submit=False):
            prediction_data = {}

            for index, match in enumerate(pending_matches[:15]):
                match_id, kickoff, home, away, home_score, away_score, status = match

                col_match, col_home, col_away = st.columns([5, 2, 2])

                with col_match:
                    if isinstance(kickoff, str):
                        try:
                            kickoff_text = datetime.fromisoformat(kickoff).strftime("%d/%m %H:%M")
                        except ValueError:
                            kickoff_text = kickoff[:16]
                    elif kickoff:
                        kickoff_text = kickoff.strftime("%d/%m %H:%M")
                    else:
                        kickoff_text = "Sin hora"
                    st.markdown(f"**{index + 1}. {home} vs {away}**")
                    st.caption(kickoff_text)

                with col_home:
                    pred_home = st.number_input(
                        f"Goles {home}",
                        min_value=0,
                        max_value=20,
                        value=0,
                        key=f"pred_home_{match_id}",
                        label_visibility="collapsed",
                    )

                with col_away:
                    pred_away = st.number_input(
                        f"Goles {away}",
                        min_value=0,
                        max_value=20,
                        value=0,
                        key=f"pred_away_{match_id}",
                        label_visibility="collapsed",
                    )

                prediction_data[match_id] = (pred_home, pred_away)

            submitted = st.form_submit_button("Guardar pronósticos", type="primary")

            if submitted:
                for match_id, (pred_home, pred_away) in prediction_data.items():
                    execute_query(
                        """
                        INSERT INTO predictions
                            (user_id, match_id, pred_home, pred_away, points_earned, created_at)
                        VALUES
                            (%s, %s, %s, %s, 0, NOW())
                        ON CONFLICT (user_id, match_id) DO UPDATE
                        SET pred_home = EXCLUDED.pred_home,
                            pred_away = EXCLUDED.pred_away,
                            points_earned = 0,
                            created_at = NOW()
                        """,
                        (user_id, match_id, pred_home, pred_away),
                        commit=True,
                    )

                st.success(f"Guardamos {len(prediction_data)} pronósticos.")
                st.rerun()

    st.markdown("---")
    st.markdown("### 🏆 Tabla de posiciones")

    standings = compute_standings()

    if standings.empty:
        st.info("Todavía no hay partidos finalizados con resultados cargados.")
    else:
        st.dataframe(standings, hide_index=True, use_container_width=True)

    if user_email == ADMIN_EMAIL:
        st.markdown("---")
        st.markdown("### 🔧 Panel de administración")

        if st.button("Limpiar todos los pronósticos", type="secondary"):
            execute_query("DELETE FROM predictions", commit=True)
            st.warning("Pronósticos eliminados.")
            st.rerun()


main()
