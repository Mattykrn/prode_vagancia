from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import RLock
from typing import Literal
from urllib.parse import urlsplit

import psycopg2
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

import app as prode

SESSION_COOKIE = "prode_api_session"
SESSION_MAX_AGE_SECONDS = 12 * 60 * 60
SESSION_SECRET = os.environ.get("API_SESSION_SECRET", "").strip()
FRONTEND_ORIGINS = tuple(
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "FRONTEND_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
)

if not FRONTEND_ORIGINS or "*" in FRONTEND_ORIGINS:
    raise RuntimeError("FRONTEND_ORIGINS debe contener orígenes explícitos, sin '*'.")

for frontend_origin in FRONTEND_ORIGINS:
    parsed_origin = urlsplit(frontend_origin)
    if (
        parsed_origin.scheme not in {"http", "https"}
        or not parsed_origin.netloc
        or parsed_origin.path
        or parsed_origin.query
        or parsed_origin.fragment
    ):
        raise RuntimeError(f"Origen inválido en FRONTEND_ORIGINS: {frontend_origin}")

_legacy_db_lock = RLock()
_serializer = URLSafeTimedSerializer(SESSION_SECRET, salt="el-potrero-prode-api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if len(SESSION_SECRET) < 32:
        raise RuntimeError("API_SESSION_SECRET debe tener al menos 32 caracteres.")
    yield


app = FastAPI(
    title="El Potrero Prode API",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(FRONTEND_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


def _database_unavailable_detail() -> str:
    if not os.environ.get("DATABASE_URL", "").strip():
        return (
            "Falta configurar DATABASE_URL en el entorno de la API "
            "(.env local o variables de entorno)."
        )
    return (
        "No se pudo conectar con la base de datos. Verificá DATABASE_URL y la "
        "conectividad: la conexión directa de Supabase usa IPv6; si la red no "
        "tiene IPv6, usá la cadena del Pooler IPv4 de Supabase."
    )


@app.exception_handler(psycopg2.Error)
def handle_database_error(_: Request, __: psycopg2.Error) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": _database_unavailable_detail()},
    )


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=25)
    password: str = Field(min_length=1, max_length=1024)


class RegisterRequest(LoginRequest):
    password: str = Field(min_length=4, max_length=1024)
    group_code: str = Field(default="", max_length=256)


class PredictionRequest(BaseModel):
    pred_local: int = Field(ge=0, le=prode.MAX_GOLES)
    pred_visitante: int = Field(ge=0, le=prode.MAX_GOLES)


class ForecastResponse(BaseModel):
    username: str
    pred_local: int
    pred_visitante: int


class Result90Response(BaseModel):
    gol_local: int
    gol_visitante: int
    periodo: Literal["90_mas_descuento"] = "90_mas_descuento"


class MatchResponse(BaseModel):
    id: int
    fecha_matchday: str
    fecha_inicio_utc: datetime | None
    fecha_apertura: datetime | None
    fecha_cierre: datetime | None
    equipo_local: str
    equipo_visitante: str
    estado: str
    resultado_90: Result90Response | None
    permite_pronosticar: bool
    pronosticos: list[ForecastResponse]


class StandingResponse(BaseModel):
    pos: int
    usuario: str
    puntos: int
    exactos: int
    signos: int
    jugados: int


def _require_trusted_origin(request: Request) -> None:
    origin = request.headers.get("origin", "").rstrip("/")
    if origin not in FRONTEND_ORIGINS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origen no autorizado.",
        )


def _set_session_cookie(response: Response, username: str) -> None:
    token = _serializer.dumps({"username": username})
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )


def _current_username(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Iniciá sesión para continuar.",
        )

    try:
        payload = _serializer.loads(token, max_age=SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión venció. Iniciá sesión nuevamente.",
        ) from None

    username = payload.get("username") if isinstance(payload, dict) else None
    if not isinstance(username, str) or not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida.",
        )
    return username


def _match_is_closed(estado: str, fecha_cierre: datetime | None) -> bool:
    if estado == "finalizado":
        return True
    if fecha_cierre is None:
        return False
    cierre = fecha_cierre
    if cierre.tzinfo is None:
        cierre = cierre.replace(tzinfo=timezone.utc)
    return cierre <= datetime.now(timezone.utc)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
) -> dict[str, str]:
    _require_trusted_origin(request)
    with _legacy_db_lock:
        ok, username, error = prode.autenticar_usuario(body.username, body.password)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error or "Usuario o contraseña incorrectos.",
        )

    _set_session_cookie(response, username)
    return {"username": username}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
) -> dict[str, str]:
    _require_trusted_origin(request)
    with _legacy_db_lock:
        ok, message = prode.registrar_usuario(
            body.username,
            body.password,
            body.group_code,
        )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )

    _set_session_cookie(response, body.username.strip())
    return {"username": body.username.strip()}


@app.get("/api/auth/me")
def current_user(username: str = Depends(_current_username)) -> dict[str, str]:
    return {"username": username}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    _require_trusted_origin(request)
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )
    return {"ok": True}


@app.get("/api/standings", response_model=list[StandingResponse])
def standings(
    _: str = Depends(_current_username),
) -> list[dict[str, int | str]]:
    with _legacy_db_lock:
        table = prode.calcular_tabla_posiciones()
    return [
        {
            "pos": int(row.Pos),
            "usuario": str(row.Jugador),
            "puntos": int(row.Puntos),
            "exactos": int(row.Exactos),
            "signos": int(row.Signos),
            "jugados": int(row.Jugados),
        }
        for row in table.itertuples(index=False)
    ]


@app.get("/api/matches", response_model=list[MatchResponse])
def matches(username: str = Depends(_current_username)) -> list[dict]:
    query = """
        SELECT
            p.id,
            p.fecha_matchday,
            p.fecha_inicio_utc,
            p.fecha_apertura,
            p.fecha_cierre,
            p.equipo_local,
            p.equipo_visitante,
            p.gol_local_real,
            p.gol_visitante_real,
            p.estado,
            pr.username AS pronostico_username,
            pr.pred_local,
            pr.pred_visitante
        FROM partidos p
        LEFT JOIN pronosticos pr
          ON pr.partido_id = p.id
         AND (
             p.estado = 'finalizado'
             OR (
                 p.fecha_cierre IS NOT NULL
                 AND p.fecha_cierre <= statement_timestamp()
             )
             OR pr.username = %s
         )
        ORDER BY COALESCE(p.fecha_inicio_utc, p.fecha_cierre) ASC NULLS LAST, p.id
    """
    with _legacy_db_lock:
        rows, columns = prode.execute_query(query, (username,), fetch=True)

    now_ar = datetime.now(prode.TZ_AR)
    by_id: dict[int, dict] = {}
    for values in rows:
        row = dict(zip(columns, values))
        match_id = int(row["id"])
        match = by_id.get(match_id)
        if match is None:
            is_final = row["estado"] == "finalizado"
            score = None
            if (
                is_final
                and row["gol_local_real"] is not None
                and row["gol_visitante_real"] is not None
            ):
                score = {
                    "gol_local": int(row["gol_local_real"]),
                    "gol_visitante": int(row["gol_visitante_real"]),
                    "periodo": "90_mas_descuento",
                }

            match = {
                "id": match_id,
                "fecha_matchday": row["fecha_matchday"],
                "fecha_inicio_utc": row["fecha_inicio_utc"],
                "fecha_apertura": row["fecha_apertura"],
                "fecha_cierre": row["fecha_cierre"],
                "equipo_local": row["equipo_local"],
                "equipo_visitante": row["equipo_visitante"],
                "estado": row["estado"],
                "resultado_90": score,
                "permite_pronosticar": prode._partido_admite_pronostico(
                    row["estado"],
                    row["gol_local_real"],
                    row["gol_visitante_real"],
                    row["fecha_cierre"],
                    now_ar,
                    row["fecha_apertura"],
                ),
                "pronosticos": [],
            }
            by_id[match_id] = match

        forecast_username = row["pronostico_username"]
        if forecast_username is not None:
            match["pronosticos"].append(
                {
                    "username": str(forecast_username),
                    "pred_local": int(row["pred_local"]),
                    "pred_visitante": int(row["pred_visitante"]),
                }
            )

    return list(by_id.values())


@app.put("/api/matches/{match_id}/prediction")
def save_prediction(
    match_id: int,
    body: PredictionRequest,
    request: Request,
    username: str = Depends(_current_username),
) -> dict[str, int]:
    _require_trusted_origin(request)
    saved, omitted = prode._guardar_pronosticos_en_lote(
        username,
        {match_id: (body.pred_local, body.pred_visitante)},
    )
    if omitted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El partido está cerrado o no admite pronósticos.",
        )
    return {"guardados": saved, "omitidos": omitted}
