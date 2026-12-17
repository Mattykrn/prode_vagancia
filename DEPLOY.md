# Despliegue en Render

El servicio se configura desde `render.yaml`. Conectá el repositorio y la rama que querés desplegar como Blueprint; la raíz del repositorio contiene `app.py`, `requirements.txt` y `render.yaml`.

## Configuración del servicio

- Runtime: Python 3.11.9.
- Build command: `pip install -r requirements.txt`.
- Start command: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`.
- Health check: `/_stcore/health` (endpoint integrado de Streamlit).

## Variables de entorno

Configurá los secretos en Render → servicio → Environment. No pegues credenciales en este archivo ni las incluyas en Git.

| Variable | Requisito | Descripción |
| --- | --- | --- |
| `DATABASE_URL` | Obligatoria | URI de conexión a PostgreSQL/Supabase. Usá el pooler recomendado por Supabase si el host directo no es accesible desde Render. Para PostgreSQL local, `sslmode=disable` es respetado; las bases remotas requieren SSL por defecto. |
| `API_FOOTBALL_KEY` | Para API-Football | Token de API-Football. Si no está configurado, la sincronización de esa fuente informa el error y no consulta la API. |
| `ADMIN_USERNAME` | Opcional | Nombre del usuario administrador; por defecto `admin`. |
| `GROUP_CODE` | Opcional | Código de invitación. Configuralo para restringir el registro; vacío permite registro sin código. |
| `CIERRE_PRONOSTICOS_MINUTOS_ANTES` | Opcional | Minutos antes del inicio para cerrar pronósticos; por defecto `0`. |
| `FLASHSCORE_URL_BASE` | Opcional | URL base de Flashscore. |
| `FLASHSCORE_THROTTLE_MINUTOS` | Opcional | Intervalo mínimo de sincronización de Flashscore; por defecto `15`. |
| `FLASHSCORE_AUTO_SYNC` | Opcional | Habilita la consulta automática de Flashscore al iniciar/refrescar; desactivada por defecto. El botón admin continúa disponible. |
| `FLASHSCORE_LIGAS` | Opcional | Ligas separadas por coma para filtrar partidos. |
| `FLASHSCORE_EQUIPOS` | Opcional | Equipos separados por coma para filtrar partidos. |

`render.yaml` marca `DATABASE_URL`, `API_FOOTBALL_KEY` y `GROUP_CODE` como variables que se configuran fuera del repositorio. No guardes sus valores en este documento.

Flashscore funciona como respaldo opcional. Si el sitio devuelve 0 partidos o falla el parseo, la base no se modifica; usá la gestión manual de partidos del panel admin.

## Antes del primer despliegue

1. Rotá cualquier credencial que haya estado escrita en código o documentación y cargá el valor nuevo únicamente en el entorno de Render.
2. Confirmá que `scraper_flashscore.py` y los cambios de `app.py` estén incluidos en el commit que vas a desplegar.
3. Tené presente que el arranque inicial ejecuta la inicialización/migración del esquema y puede insertar partidos de ejemplo si la base no tiene la marca correspondiente. Validá ese comportamiento primero en una base de desarrollo.
4. Comprobá el estado del servicio y que el health check `/_stcore/health` responda correctamente.

Para desarrollo local, consultá los pasos de configuración en [README.md](./README.md) y usá una base desechable, no la base de producción.
