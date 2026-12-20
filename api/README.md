# Prode API

La API es un proceso independiente de Streamlit. Usa las funciones existentes de
`app.py`; no crea tablas ni modifica resultados. Los marcadores finalizados que
expone son los cargados para 90 minutos más descuento, sin prórroga ni penales.

## Variables de entorno

- `API_SESSION_SECRET`: clave aleatoria de al menos 32 caracteres, solo en el
  entorno del servidor.
- `FRONTEND_ORIGINS`: lista separada por comas de orígenes exactos. Por defecto
  permite `http://localhost:5173`; al desplegar, agregar el origen HTTPS real
  del frontend. No usar `*`.
- `DATABASE_URL`: la misma variable de entorno que usa la app actual. No
  incluirla en Vite ni en el bundle del navegador.

## Ejecución local

Desde la raíz del repositorio, con la base de desarrollo configurada por el
responsable del proyecto:

```bash
python3 -m venv .venv-api
.venv-api/bin/pip install -r api/requirements.txt
export API_SESSION_SECRET="$(openssl rand -hex 32)"
export FRONTEND_ORIGINS="http://localhost:5173"
.venv-api/bin/uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

La API no se conecta a la base hasta que se solicita una ruta que requiere datos.
`GET /api/health` no accede a Supabase.
