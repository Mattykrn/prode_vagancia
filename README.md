# ⚽ El Potrero Prode (100% Automático)

Prode de fútbol 100% en Python con **Streamlit + SQLite + Pandas**.
Cero carga manual de partidos o resultados: todo se sincroniza automáticamente con un clic (**🔄 Sincronizar Fecha y Resultados**).

## 1. Obtener la API Key gratis (2 minutos)

1. Entrá a https://www.football-data.org/client/register
2. Ingresá tu nombre y correo electrónico y aceptá los términos.
3. Te llega un correo inmediato con tu **API Token** (una cadena alfanumérica).
4. Pegalo en `.streamlit/secrets.toml` (o directo en la barra lateral de la app):
   ```toml
   FOOTBALL_DATA_API_KEY = "tu_token_aqui"
   ```

> **¿Y la Liga Profesional Argentina?** El plan gratis de football-data.org no la incluye.
> Por eso la app trae integrada la fuente **Liga Profesional Argentina (ESPN · Sin Key)** lista para usar con un clic, y además incluye `scrapear_fixture_html()` con `requests` + `BeautifulSoup` por si querés scrapear tablas HTML estáticas.

## 2. Correrlo en local

```bash
cd prode_app
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .streamlit/secrets.toml.example .streamlit/secrets.toml
streamlit run app.py
```

Abrí http://localhost:8501 y tocá **🔄 Sincronizar Fecha y Resultados**.

## 3. Desplegarlo gratis en Streamlit Community Cloud

1. Subí esta carpeta a un repositorio en GitHub.
2. Entrá a https://share.streamlit.io → **Create app** → elegí tu repo, branch `main` y archivo `app.py`.
3. En **Advanced settings → Secrets**, pegá:
   ```toml
   FOOTBALL_DATA_API_KEY = "tu_token_aqui"
   ```
4. Hacé clic en **Deploy**. En menos de 2 minutos tenés tu URL pública `https://tu-app.streamlit.app`.
