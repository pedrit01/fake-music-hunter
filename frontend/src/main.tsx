import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import { ApiError } from "./api/client";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Si la API falla, reintentamos y mientras tanto mostramos los datos que ya teníamos.
      // Los errores 4xx (ruta no válida, carpeta inexistente…) no se arreglan
      // reintentando: se muestran en cuanto llegan.
      retry: (failureCount, error) => {
        const isClientError = error instanceof ApiError && error.status >= 400 && error.status < 500;
        return !isClientError && failureCount < 3;
      },
      refetchOnWindowFocus: false,
    },
  },
});

// Las pestañas usan el atributo focusgroup (navegación con flechas). Firefox y
// Safari aún no lo soportan: allí cargamos el polyfill, que vigila el DOM y
// también se aplica a lo que React pinte después.
if (!("focusGroup" in HTMLElement.prototype)) {
  import("@microsoft/focusgroup-polyfill/shadowless").then(({ polyfillBodyAndObserve }) => polyfillBodyAndObserve());
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
