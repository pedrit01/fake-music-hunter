# Tasks

## 1. Implementación

- [x] 1.1 Tokens con `light-dark()`, `color-scheme`, `accent-color`, `scrollbar-color` y contraste del botón principal en oscuro.
- [x] 1.2 `ProgressBar` y `Loading` con `<progress>`; estados indeterminados en el trabajo y en la subida; aviso de fin con `role="status"`.
- [x] 1.3 Tablas de resultados e historial accesibles, con cabecera fija y container queries.
- [x] 1.4 Pestañas con `focusgroup` y polyfill condicional; paneles con `role="tabpanel"`.

## 2. Verificación

- [x] 2.1 `npm run build` y `pytest` en Docker.
- [x] 2.2 Playwright (Chromium y Firefox): contraste en claro y oscuro, roles y flechas en las pestañas (nativo y polyfill), `aria-sort`, cabecera fija, columnas en móvil, aviso de fin y spinner con movimiento reducido.
- [ ] 2.3 Probar a mano con VoiceOver y en Safari.
