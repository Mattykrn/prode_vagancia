# 📋 Prode de Fútbol 100% Python - Guía de Despliegue en Render.com

## Descripción general
Aplicación web de pronósticos de fútbol totalmente en Python/Streamlit, sin Next.js, ni React, ni configuraciones OAuth de Google. Los usuarios se loguean con un **apodo + código de grupo privado**.

---

## 📁 Estructura de archivos

```
/ (raíz del repo)
│
├── app.py              # Código completo de la aplicación Streamlit
├── requirements.txt    # Dependencias Python
├── Procfile           # Configuración para Render/Railway
├── prode.db           # Base de datos SQLite (se genera al primera ejecución)
└── README.md          # Esta guía
```

---

## 🚀 Pasos para desplegar en Render.com

### Paso 1: Subir el repositorio a GitHub

1. Crear un nuevo repositorio en GitHub (ej: `prode-vagancia`)
2. Subir los siguientes archivos al repositorio:
   - `app.py`
   - `requirements.txt`
   - `Procfile`
   - (La base de datos `prode.db` se generará automáticamente al primera ejecución)

### Paso 2: Crear el Web Service en Render.com

1. Ingresar a [render.com](https://render.com) y crear/cuenta iniciar sesión
2. Hacer clic en **New Web Service** → **Connect repository**
3. Seleccionar el repositorio de GitHub creado
4. Configurar el servicio:

| Configuración | Valor |
|--------------|-------|
| **Name** | `prode-vagancia` (o el que quieras) |
| **Environment** | `Python` |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `gunicorn --timeout 120 app:server` |
| **Root Directory** | `/` (raíz del repositorio) |

5. **Adding Environment Variables** (opcional, normalmente no necesario al quitar OAuth):
   - No se requiere ninguna variable de entorno para el funcionamiento básico
   - Si quieres cambiar el `GROUP_CODE` o `ADMIN_NICKNAME`, agrégalas aquí:
     - `GROUP_CODE=PRODE2024` (el código que usarán tus amigos)
     - `ADMIN_NICKNAME=admin` (nickname del administrador)

6. Hacer clic en **Create Web Service**

### Paso 3: Configurar disco persistente (CRÍTICO)

Para que la base de datos SQLite persista entre reinicios:

1. Una vez creado el servicio, ir a **Storage** en el menú lateral de Render
2. Hacer clic en **Add Disk**
3. Configurar:
   - **Name**: `persistent-disk`
   - **Size**: `1 GB` (o según necesidad)
   - **Mount Path**: `/opt/render/project/src` (o deja como está)
4. Guardar los cambios

**Importante**: El archivo `prode.db` se guardará en esta ruta y persistirá entre despliegues.

### Paso 4: Primera ejecución y configuración

1. Espera a que el servicio termine de construirse e inicie (puede tardar 1-2 minutos en instalar dependencias la primera vez)
2. Abrir la URL de tu servicio en Render
3. Verás la pantalla de login del Prode

#### Primeros pasos dentro de la app:

1. **Ingresar con el código del grupo**:
   - Apodo: cualquier nombre (ej: `tincho`, `mati`, `santi`)
   - Código del grupo: `PRODE2024` (o el que configuraste en las env vars)

2. **Si es la primera vez**:
   - La app te dirá que no hay partidos cargados
   - El admin debe hacer clic en **"🔄 Forzar Actualización de Resultados"**
   - Se descargarán los partidos de Flashscore (o ESPN fallback)

2. **Cargar pronósticos**:
   - Verás los partidos disponibles
   - Ingresar goles para cada partido (0-20)
   - Hacer clic en **"Guardar Pronósticos"**

3. **Ver tabla de posiciones**:
   - Solo se calcularán los puntos cuando hayan partidos finalizados
   - El sistema calculará automáticamente: 3 pts exacto, 1 pt signo

---

## 🛠️ Detalles técnicos

### Autenticación
- **Sistema**: Apodo + Código de grupo privado
- **Sin OAuth**: No se necesita configurar APIs de Google
- **Sin variables de entorno obligatorias**: El `GROUP_CODE` y `ADMIN_NICKNAME` pueden ser códigos fijos
- **Registro**: El primer usuario que ingrese con un código nuevo se registra automáticamente

### Scraping automatizado
- **Prioridad 1**: Flashscore Argentina (`https://www.flashscore.com.ar/`)
- **Prioridad 2**: ESPN JSON fallback (ligas argentinas, sin API key)
- **Prioridad 3**: Modo prueba con datos de muestra (si no hay internet)
- **Actualización automática**: Al iniciar la app y cada vez que el admin hace clic en "Forzar Actualización"
- **Programación**: El scraper se ejecuta al inicio de la app (cacheado 1 hora)

### Base de datos
- **Motor**: SQLite 3
- **Persistencia**: Almacenada en disco (`prode.db`)
- **Entorno production**: Recomendado disco persistente en Render (como se describe arriba)
- **Desarrollo local**: El archivo `prode.db` se crea en la raíz del proyecto

### Estructura de la base de datos

| Tabla | Descripción |
|-------|-------------|
| `users` | Nickname + código de grupo + fecha de creación |
| `matches | Partidos cargados (kickoff, equipos, resultados, status) |
| `predictions` | Pronósticos de los usuarios (pred_home, pred_away, puntos_ganados) |

### Cálculo de puntos
| Resultado | Puntos |
|-----------|--------|
| Predicción exacta (marcador exacto) | 3 pts |
| Acierto del signo (ganador/empate) | 1 pt |
| Fallo | 0 pts |

---

## 📦 Dependencias (`requirements.txt`)

```
streamlit>=1.35.0
pandas>=2.1.0
requests>=2.31.0
beautifulsoup4>=4.12.0
lxml>=4.9.0
gunicorn>=21.2.0
plotly>=5.18.0
plotly-express>=0.18.0
```

---

## 🔧 Solución de problemas

### La app no arranca o da error en el build
- Verificar que el **Build Command** sea `pip install -r requirements.txt`
- Verificar que el **Start Command** sea `gunicorn --timeout 120 app:server`
- Revisar la pestaña **Logs** en Render para errores específicos

### La base de datos se borra al reiniciar
- Asegurarse de haber agregado un **Disk persistente** en Render (Storage → Add Disk)
- El `prode.db` debe guardarse en la ruta montada

### No se cargan partidos
- Verificar conexión a internet del servidor
- El scraper fallará si Flashscore está caído; en ese caso intentará ESPN fallback
- Si no hay internet, usará el modo prueba con datos de muestra

### ¿Quiero cambiar el código del grupo o el admin?
- Agregar las variables de entorno en Render (Panel → Environment):
  - `GROUP_CODE=MI_CODIGO_PERSONAL`
  - `ADMIN_NICKNAME=mi_nickname_admin`

### ¿Puedo ejecutarlo localmente?
```bash
streamlit run app.py
```
O en producción con gunicorn:
```bash
gunicorn --timeout 120 app:server
```

---

## 📞 Soporte

Para dudas o problemas con el despliegue:
- Revisar la documentación de [Render.com](https://render.com/docs)
- Los archivos clave están en la raíz del repositorio: `app.py`, `requirements.txt`, `Procfile`
- El código está comentado en español para futuras modificaciones

---

**¡Éxito con tu Prode de Fútbol!** ⚽🎯