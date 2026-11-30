# Guía de despliegue en Render.com

App: **El Potrero Prode** (Streamlit + Supabase PostgreSQL + Google OAuth + ESPN API)
Repo: `https://github.com/Mattykrn/prode_vagancia`
Runtime: Python 3.11

---

## 1. Requisitos previos

- Cuenta en [Render.com](https://render.com) (plan Free).
- Proyecto en [Supabase](https://supabase.com) con la base PostgreSQL creada.
- Proyecto en [Google Cloud Console](https://console.cloud.google.com) con OAuth 2.0 configurado.
- Repo subido a GitHub (rama `main`).

---

## 2. Crear el servicio en Render

### Opción A — Blueprint (recomendada, usa `render.yaml`)

1. En Render: **New +** → **Blueprint**.
2. Conectá el repo `Mattykrn/prode_vagancia`.
3. Render detecta `render.yaml` y crea el servicio `prode-vagancia`.
4. Cuando pida las variables con `sync: false`, cargalas (ver paso 3).
5. **Apply**.

### Opción B — Manual

1. **New +** → **Web Service** → conectá el repo.
2. Configuración:
   - **Name**: `prode-vagancia`
   - **Region**: Oregon (o la más cercana)
   - **Branch**: `main`
   - **Runtime**: `Python 3`
   - **Build Command**:
     ```bash
     pip install --upgrade pip && pip install -r requirements.txt
     ```
   - **Start Command**:
     ```bash
     streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.enableCORS false
     ```
   - **Health Check Path**: `/_stcore/health`
   - **Instance Type**: Free

---

## 3. Environment Variables en Render

En **Dashboard del servicio → Environment → Add Environment Variable**:

| Key | Value de ejemplo | Notas |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://postgres.abcdefgh:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require` | Connection string de Supabase |
| `REDIRECT_URI` | `https://prode-vagancia.onrender.com` | URL pública exacta de Render, **sin barra final** |
| `ADMIN_EMAIL` | `tucorreo@gmail.com` | Email de Google con permisos de admin |
| `PYTHON_VERSION` | `3.11.9` | Opcional si usás Blueprint |

### Cómo obtener `DATABASE_URL` en Supabase

1. Supabase Dashboard → tu proyecto → **Project Settings** → **Database**.
2. Sección **Connection string** → pestaña **URI**.
3. Copiá la URI y reemplazá `[YOUR-PASSWORD]` por la contraseña real de la base.
4. Asegurate de que termine en `?sslmode=require`.
5. (Recomendado para Render) Usá el **Connection Pooler** (puerto `6543`) para evitar límites de conexiones.

> La app crea las tablas automáticamente al iniciar (`init_tables()`), no necesitás correr SQL a mano.

---

## 4. Secret File: `.streamlit/secrets.toml` en Render

Render no toma el archivo local (está en `.gitignore`). Hay que crearlo como **Secret File**.

1. Dashboard del servicio → **Environment** → **Secret Files** → **Add Secret File**.
2. **Filename**: `.streamlit/secrets.toml`
3. **Contents**:

```toml
[google]
client_id = "1234567890-abcdefghijklmnop.apps.googleusercontent.com"
client_secret = "GOCSPX-XXXXXXXXXXXXXXXXXXXXXXXX"
redirect_uri = "https://prode-vagancia.onrender.com"

[cookie]
name = "prode_vagancia_auth"
key = "CAMBIA_ESTO_por_una_clave_larga_aleatoria_de_32_o_mas_caracteres"
expiry_days = 30
```

4. **Save Changes**.

> El `redirect_uri` del secret debe ser **idéntico** al de la variable de entorno y al autorizado en Google.

### Generar la `cookie.key` segura

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copiá el resultado en `key`.

---

## 5. Google Cloud Console

1. **APIs & Services** → **Credentials** → tu **OAuth 2.0 Client ID** (tipo *Web application*).
2. En **Authorized JavaScript origins** agregá:
   ```
   https://prode-vagancia.onrender.com
   ```
3. En **Authorized redirect URIs** agregá **exactamente**:
   ```
   https://prode-vagancia.onrender.com
   ```
   > `streamlit-google-auth` redirige a la raíz del sitio, no a `/oauth2callback`.
   > Para desarrollo local podés dejar también `http://localhost:8501`.
4. **Save**.
5. Si la app está en modo *Testing*, en **OAuth consent screen → Test users** agregá los emails que van a entrar (incluido `ADMIN_EMAIL`).

---

## 6. Subir los cambios a GitHub

```bash
cd /home/mati/Projects/prode_vagancia

git add .gitignore requirements.txt Procfile render.yaml DEPLOY.md app.py pm_style.py .streamlit/secrets.toml.example
git status

git commit -m "Preparar despliegue en Render: Procfile, render.yaml y guía DEPLOY"
git push origin main
```

Si Render está en **Auto-Deploy**, el deploy arranca solo. Si no:

```bash
# Con Render CLI (opcional)
render deploys create <SERVICE_ID> --confirm
```

O en el dashboard: **Manual Deploy** → **Deploy latest commit**.

---

## 7. Verificación post-deploy

1. Esperá el estado **Live** en Render.
2. Abrí `https://prode-vagancia.onrender.com`.
3. Verificá:
   - Redirige al login de Google.
   - Entrás con tu cuenta y ves el header de la app.
   - La grilla muestra partidos (ESPN) y la tabla de posiciones.
   - Con `ADMIN_EMAIL` ves el panel de admin.
4. Health check:
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" https://prode-vagancia.onrender.com/_stcore/health
   ```
   Debe devolver `200`.

---

## 8. Keep-alive (plan Free)

Render Free duerme el servicio tras ~15 min sin tráfico. Para mantenerlo despierto:

- **UptimeRobot** (gratis): monitor HTTP cada 5–10 min a
  `https://prode-vagancia.onrender.com/_stcore/health`.
- O **GitHub Actions** con cron cada 10 min haciendo `curl` a esa URL.

---

## 9. Troubleshooting

| Síntoma | Causa / Solución |
| --- | --- |
| `Falta la variable de entorno DATABASE_URL` | No cargaste `DATABASE_URL` en Environment. |
| `No se pudo conectar a Supabase PostgreSQL` | Password incorrecta o falta `?sslmode=require`. |
| `redirect_uri_mismatch` | El `redirect_uri` de `secrets.toml`, la env var y Google deben ser idénticos (https, sin `/` final). |
| `No se pudo leer la configuración de Google OAuth` | Falta el Secret File `.streamlit/secrets.toml` o está mal formado. |
| La app arranca pero queda en "Please wait..." | Revisá los logs en Render → **Logs**. |
| Deploy falla en build | Confirmá que `requirements.txt` no tenga paquetes que fallen en Linux (usar `psycopg2-binary`). |
| No aparecen partidos | La API de ESPN puede no devolver datos en la ventana actual; revisá los logs de `auto_update_on_startup()`. |
