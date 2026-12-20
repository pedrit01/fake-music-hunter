import { useState } from "react";

import { LibraryFolders } from "../components/LibraryFolders";
import { UploadPanel } from "../components/UploadPanel";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

type Tab = "library" | "upload";

const TABS: { id: Tab; label: string }[] = [
  { id: "library", label: "Biblioteca" },
  { id: "upload", label: "Subir archivos o carpetas" },
];

// focusgroup aún no está en los tipos de React; se pasa como atributo sin tipar.
// "tablist" da los roles y las flechas del teclado; "nomemory" hace que al entrar
// con Tab el foco caiga en la pestaña seleccionada y no en la última visitada.
const TABLIST_FOCUSGROUP = { focusgroup: "tablist nomemory" } as Record<string, string>;

export function NewAnalysisPage() {
  const [tab, setTab] = useState<Tab>("library");
  useDocumentTitle("Nuevo análisis");

  return (
    <>
      <h1>Nuevo análisis</h1>
      <p className="muted">
        Detecta archivos FLAC, WAV o MP3 convertidos desde formatos de menor calidad.
      </p>
      <div className="tablist" aria-label="Origen de los archivos" {...TABLIST_FOCUSGROUP}>
        {TABS.map(({ id, label }) => (
          // La selección sigue al foco: moverse con las flechas ya cambia de pestaña
          <button key={id} type="button" id={`tab-${id}`} aria-selected={tab === id}
            {...(tab === id ? { focusgroupstart: "" } : {})}
            onFocus={() => setTab(id)} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>
      {/* Los dos paneles siguen montados: así no se pierde la lista de archivos al cambiar de pestaña */}
      <div role="tabpanel" aria-labelledby="tab-library" hidden={tab !== "library"}>
        <LibraryFolders />
      </div>
      <div role="tabpanel" aria-labelledby="tab-upload" hidden={tab !== "upload"}>
        <UploadPanel />
      </div>
    </>
  );
}
