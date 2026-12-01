# 🚀 Despliegue en Render.com — El Potrero Prode

- **Repo GitHub:** `Mattykrn/prode_vagancia` (rama `main`)
- **Servicio Render:** `prode-vagancia`
- **Supabase:** proyecto `ivcxnzvuybwzjiruerod`

---

## 1. Configurar las 3 Environment Variables en Render

En **Render → servicio `prode-vagancia` → Environment → Environment Variables**, cargá únicamente estas **3 variables**:

| Key | Value |
|---|---|
| `DATABASE_URL` | `postgresql://postgres:PotreroProde2026@db.ivcxnzvuybwzjiruerod.supabase.co:5432/postgres?sslmode=require` |
| `ADMIN_USERNAME` | `admin` |
| `GROUP_CODE` | `VAGANCIA2024` |

> ⚠️ **Si Render Free muestra `Network is unreachable` al conectar a Supabase:**
> El host directo `db.ivcxnzvuybwzjiruerod.supabase.co` es solo IPv6. En ese caso, reemplazá `DATABASE_URL` por el **Pooler IPv4** que figura en Supabase → **Connect → Session/Transaction pooler**:
> `postgresql://postgres.ivcxnzvuybwzjiruerod:PotreroProde2026@aws-0-us-west-1.pooler.supabase.com:6543/postgres?sslmode=require`

---

## 2. Subir los cambios a GitHub (`git push`)

```bash
cd /home/mati/Projects/prode_app
git add .gitignore requirements.txt Procfile render.yaml app.py DEPLOY.md .streamlit/config.toml
git commit -m "Auth clasica con bcrypt y diseno futbolero"
git push origin main
```

Render detecta el push en `main`, instala `requirements.txt` y arranca con `Procfile`.
No hace falta ningún Secret File ni credenciales de Google OAuth.
