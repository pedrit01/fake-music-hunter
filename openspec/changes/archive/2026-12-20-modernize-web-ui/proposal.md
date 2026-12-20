# Proposal

## Why

Repaso de la interfaz web con las guías de buenas prácticas de `modern-web-guidance` (Google Chrome). Salieron problemas concretos:

- En modo oscuro, el texto blanco del botón principal sobre `#5b8def` da 3,2:1 y no llega al mínimo de 4,5:1.
- Las barras de progreso son `div` con `role="progressbar"`. Mientras se prepara la lista de archivos o arranca la subida se ven vacías, como si no pasara nada.
- El contador de archivos analizados es una región `aria-live`, así que el lector de pantalla anuncia cada archivo.
- En la tabla de resultados, las columnas no ordenadas llevan `aria-sort="none"` y las flechas ▲▼ se leen en voz alta.
- Las pestañas Biblioteca / Subir no se manejan con las flechas del teclado, no tienen `tabpanel` y, al cambiar de pestaña, se pierde la lista de archivos elegidos.

## What Changes

- **Tema y contraste:** `color-scheme: light dark` en `:root`, tokens con `light-dark()`, `accent-color` para las casillas, `scrollbar-color` y texto oscuro en el botón principal en modo oscuro (5,8:1). En alto contraste de Windows, la barra de progreso y el indicador de carga usan colores del sistema.
- **Progreso:** `<progress>` nativo con estilo propio (`ProgressBar`), indeterminado cuando aún no hay total, y un indicador de carga accesible (`Loading`) en lugar de los textos "Cargando…". El fin del análisis se anuncia una sola vez en un `role="status"`. Con movimiento reducido, los indicadores se ralentizan en vez de pararse.
- **Tablas:** `caption` oculta, `scope`, cabeceras de fila, región desplazable con teclado, cabecera fija, `aria-sort` solo en la columna ordenada, icono de orden decorativo y un aviso "Ordenado por…" al cambiar el orden. Las columnas secundarias se ocultan con container queries según el ancho de la tabla.
- **Pestañas:** atributo `focusgroup="tablist nomemory"` (roles y flechas nativos en Chromium) con `@microsoft/focusgroup-polyfill`, que solo se carga en Firefox y Safari. Los dos paneles quedan montados y se ocultan con `hidden`.

## Impact

- `frontend/src/styles.css`, `components/Progress.tsx` (nuevo), `components/ResultsTable.tsx`, `components/UploadPanel.tsx`, `components/LibraryBrowser.tsx`, `components/Icon.tsx`, `pages/JobPage.tsx`, `pages/HistoryPage.tsx`, `pages/NewAnalysisPage.tsx`, `main.tsx`.
- Nueva dependencia del frontend: `@microsoft/focusgroup-polyfill` (MIT), en un chunk aparte de unos 4,7 KB gzip.
- Sin cambios en la API ni en la CLI.
