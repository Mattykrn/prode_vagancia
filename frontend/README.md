# Frontend

React + Vite + TypeScript + Tailwind CSS. El frontend solo consume `/api`; no
usa Supabase directamente y no contiene secretos ni datos del directorio `bd/`.

## Ejecución local

Requiere Node.js 20.19+ o 22.12+ y npm:

```bash
npm install
npm run dev
```

El proxy de Vite envía `/api` a `http://127.0.0.1:8000`. Iniciá primero la API
siguiendo [`../api/README.md`](../api/README.md). Para un API desplegada en otro
origen, definí `VITE_API_BASE_URL` al construir el frontend; es una URL pública,
nunca una credencial.

```bash
npm run typecheck
npm run build
```
