import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Si la API falla, reintentamos y mientras tanto mostramos los datos que ya teníamos
      retry: 3,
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
