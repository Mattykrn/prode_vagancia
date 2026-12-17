# El Potrero Prode

Aplicación de pronósticos de fútbol construida con Python y Streamlit. Usa PostgreSQL/Supabase para persistencia, API-Football y Flashscore para sincronizar partidos.

## Requisitos

- Python 3.11.9 recomendado para coincidir con Render.
- Una base PostgreSQL accesible. Para desarrollo local, usá una base desechable y no la URL de producción.
- Las dependencias de `requirements.txt`.

## Configuración

La app carga variables del entorno. En local también lee `.env` si existe; ese archivo está ignorado por Git y no debe subirse.

| Variable | Requerida | Uso |
| --- | --- | --- |
| `DATABASE_URL` | Sí | Conexión PostgreSQL/Supabase. Mantener como secreto. En local podés agregar `sslmode=disable`; para bases remotas, si no se indica un modo, la app exige SSL. |
| `API_FOOTBALL_KEY` | Para API-Football | Token de API-Football. Si falta, esa sincronización se desactiva con un aviso. |
| `ADMIN_USERNAME` | No | Usuario administrador; por defecto `admin`. |
| `GROUP_CODE` | No | Código de invitación. Si queda vacío, el registro no exige código. |
| `CIERRE_PRONOSTICOS_MINUTOS_ANTES` | No | Minutos antes del inicio para cerrar pronósticos; por defecto `0`. |
| `FLASHSCORE_URL_BASE` | No | URL base de Flashscore. |
| `FLASHSCORE_THROTTLE_MINUTOS` | No | Intervalo mínimo entre sincronizaciones; por defecto `15`. |
| `FLASHSCORE_AUTO_SYNC` | No | Habilita la consulta automática al iniciar/refrescar la app; desactivada por defecto para no bloquear el arranque. |
| `FLASHSCORE_LIGAS` | No | Ligas separadas por coma para filtrar Flashscore. |
| `FLASHSCORE_EQUIPOS` | No | Equipos separados por coma para filtrar Flashscore. |

No escribas valores reales de conexión o tokens en documentación, código o commits. Si una credencial ya se publicó, rotala.

## Ejecución local

Creá y activá un entorno con la versión de Python usada en Render:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Configurá `DATABASE_URL` para una base de desarrollo antes de iniciar la app:

```bash
streamlit run app.py
```

El arranque inicial puede crear/migrar tablas y cargar partidos de ejemplo si la base está vacía. No lo ejecutes con una base de producción sin revisar antes esos efectos.

## Pruebas unitarias

Con el entorno virtual activado:

```bash
python -m unittest discover -s tests -v
```

## Administración de partidos

El usuario definido en `ADMIN_USERNAME` tiene una pestaña para crear y editar partidos. El listado muestra inicio, apertura y cierre en hora de Buenos Aires, con acciones de edición y eliminación. El borrado pide confirmación y elimina también los pronósticos asociados por la relación `ON DELETE CASCADE`. Se pueden definir el rótulo de torneo/fecha, ambos equipos, apertura, cierre e inicio, estado y resultado final. La apertura se incluye y el cierre se excluye; fuera de esa ventana el estado visible es cerrado. Al marcar un partido como finalizado se exige el resultado y la tabla de posiciones lo recalcula con los pronósticos existentes.

Los partidos administrados quedan protegidos de sobrescrituras automáticas de API-Football y Flashscore. La app agrega de forma compatible las columnas de apertura y gestión manual al iniciar el esquema existente.

Flashscore es una fuente opcional de respaldo: si no devuelve partidos, la sincronización no ejecuta upserts ni elimina datos existentes. La carga manual del panel admin sigue disponible. Para probar el scraper desde una terminal (requiere acceso a Internet):

```bash
cd /home/mati/Projects/prode_app
python scraper_flashscore.py
```

Con el entorno aislado del proyecto podés usar `.venv-1/bin/python scraper_flashscore.py`. El comando imprime conteos y diagnóstico, o errores HTTP/timeout/parseo.

## Despliegue en Render

El Blueprint está definido en `render.yaml`: usa Python 3.11.9, instala `requirements.txt`, arranca Streamlit en el puerto asignado por Render y verifica `/_stcore/health`. Revisá [DEPLOY.md](./DEPLOY.md) antes de desplegar.
