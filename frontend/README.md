# FIRETRACE frontend

## Run locally

Start the FastAPI backend at `http://127.0.0.1:8000`, then run:

```powershell
cd frontend
npm install
npm run dev
```

Vite serves the frontend on port 3000 and proxies `/api` requests to the backend. The globe uses public NASA GIBS WMTS imagery (Blue Marble Next Generation plus date-selected MODIS Terra corrected true color); no imagery API key is required. Cesium workers and static assets are served from `/cesium/` in development and copied into the production build.

The proxy is the default API connection. To call a backend directly, set `VITE_API_BASE_URL` (for example, `http://127.0.0.1:8000`); the older `VITE_API_URL` name remains supported.

The map uses `/api/observations/spatial-grid` at global scales and the paginated `/api/observations` endpoint when zoomed in. Both requests are date- and viewport-bounded; point responses are limited to 1,000 per request. The selected UTC timestamp drives Cesium's astronomical lighting, while the observation API filters by acquisition date.

Run `npm run typecheck`, `npm run lint`, and `npm run build` from `frontend` to validate the app.

---

The remainder of this file contains the original Vite template notes.

## React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
