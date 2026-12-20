import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { type RefObject, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { LibraryFolder, LibraryFolderEntry } from "../api/types";
import { Icon } from "./Icon";
import { Loading } from "./Progress";

export const FORMATS = [".flac", ".wav", ".mp3"];

/** Navegación dentro de una carpeta de la biblioteca y lanzamiento del análisis. */
export function FolderBrowser({ folder }: { folder: LibraryFolderEntry }) {
  const [path, setPath] = useState("");
  const [recursive, setRecursive] = useState(true);
  const [formats, setFormats] = useState<string[]>(FORMATS);
  const navigate = useNavigate();

  const listing = useQuery({
    queryKey: ["library", folder.id, path],
    queryFn: () => api.library(folder.id, path),
    // Mantiene la lista anterior mientras carga la nueva, para que el botón
    // pulsado no desaparezca (y con él el foco) antes de tiempo
    placeholderData: keepPreviousData,
  });
  const { currentCrumbRef, navigateTo } = useFocusAfterNavigation(path, setPath, listing.isFetching);

  const startJob = useMutation({
    mutationFn: () => api.createLibraryJob({ folder_id: folder.id, path, recursive, formats }),
    onSuccess: (job) => navigate(`/jobs/${job.id}`),
  });

  // No desactivamos el botón mientras se crea el trabajo: un botón que se
  // desactiva con el foco lo pierde. En su lugar ignoramos los clics repetidos.
  function analyze() {
    if (startJob.isPending || formats.length === 0 || !listing.data) return;
    startJob.mutate();
  }

  const toggleFormat = (format: string) =>
    setFormats((current) =>
      current.includes(format) ? current.filter((f) => f !== format) : [...current, format]);

  const parts = path ? path.split("/") : [];
  const crumbs = [{ label: folder.name, path: "" },
    ...parts.map((part, index) => ({ label: part, path: parts.slice(0, index + 1).join("/") }))];

  return (
    <div className="card">
      <Breadcrumbs crumbs={crumbs} onNavigate={navigateTo} currentRef={currentCrumbRef} />

      {listing.isError && <div className="notice notice-error">{listing.error.message}</div>}
      {listing.isPending && <Loading>Cargando carpeta…</Loading>}
      {listing.data && <FolderListing folder={listing.data} onNavigate={navigateTo} busy={listing.isPlaceholderData} />}

      <div className="row" style={{ marginBottom: 16 }}>
        <label className="check">
          <input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} />
          Incluir subcarpetas
        </label>
        <fieldset className="check-group">
          <legend>Formatos</legend>
          {FORMATS.map((format) => (
            <label key={format} className="check">
              <input type="checkbox" checked={formats.includes(format)} onChange={() => toggleFormat(format)} />
              {format.slice(1).toUpperCase()}
            </label>
          ))}
        </fieldset>
      </div>

      {/* Contenedor siempre presente: así el error se anuncia aunque el foco siga en el botón */}
      <div role="status">
        {startJob.isError && <div className="notice notice-error">{startJob.error.message}</div>}
      </div>
      <button className="button-primary" disabled={formats.length === 0 || !listing.data}
        aria-disabled={startJob.isPending || undefined} onClick={analyze}>
        {startJob.isPending ? "Creando análisis…" : `Analizar "${parts.at(-1) ?? folder.name}"`}
      </button>
    </div>
  );
}

/**
 * Subcarpetas y recuento de audio de una carpeta. Lo comparten el navegador
 * de la biblioteca y el explorador del host.
 */
export function FolderListing({ folder, onNavigate, showAudioCount = true, busy = false }: {
  folder: LibraryFolder;
  onNavigate: (path: string) => void;
  /** La lista de zonas del host no tiene archivos que contar. */
  showAudioCount?: boolean;
  /** Se está cargando otra carpeta y esta lista es la anterior. */
  busy?: boolean;
}) {
  const audioCounts = folder.audio_files;
  const filesHere = FORMATS.reduce((sum, format) => sum + (audioCounts[format] ?? 0), 0);

  return (
    <>
      <ul className="folder-list" aria-label="Subcarpetas" aria-busy={busy || undefined}>
        {folder.parent !== null && (
          <li><button type="button" onClick={() => onNavigate(folder.parent ?? "")}><Icon name="arrow-up" /> Subir un nivel</button></li>
        )}
        {folder.directories.map((directory) => (
          <li key={directory.path}>
            <button type="button" onClick={() => onNavigate(directory.path)}><Icon name="folder" /> {directory.name}</button>
          </li>
        ))}
        {folder.directories.length === 0 && (
          <li className="muted" style={{ padding: "10px 14px" }}>No hay subcarpetas</li>
        )}
      </ul>
      {showAudioCount && (
        <p className="small muted">
          En esta carpeta: {filesHere} archivos de audio
          ({FORMATS.map((format) => `${audioCounts[format] ?? 0} ${format.slice(1).toUpperCase()}`).join(", ")})
        </p>
      )}
    </>
  );
}

export interface Crumb {
  label: string;
  path: string;
}

/**
 * Migas de pan: una lista ordenada en la que todas son botones menos la
 * última, que es la carpeta actual. Los separadores salen del CSS para que el
 * lector de pantalla no los lea.
 */
export function Breadcrumbs({ crumbs, onNavigate, currentRef }: {
  crumbs: Crumb[];
  onNavigate: (path: string) => void;
  /** Recibe el foco tras navegar (ver useFocusAfterNavigation). */
  currentRef?: RefObject<HTMLElement>;
}) {
  return (
    <nav aria-label="Ruta">
      <ol className="breadcrumbs">
        {crumbs.map((crumb, index) => {
          const isLast = index === crumbs.length - 1;
          return (
            <li key={crumb.path}>
              {isLast
                ? <strong aria-current="location" tabIndex={-1} ref={currentRef}>{crumb.label}</strong>
                : <button type="button" className="link-button" onClick={() => onNavigate(crumb.path)}>{crumb.label}</button>}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/**
 * Tras navegar a otra carpeta, el botón pulsado desaparece de la página. Para
 * que el foco no se pierda, lo llevamos a la miga de la carpeta actual en
 * cuanto termina de cargar: el lector de pantalla anuncia dónde estamos y el
 * siguiente Tab entra en la lista de subcarpetas.
 */
export function useFocusAfterNavigation(path: string, setPath: (path: string) => void, isFetching: boolean) {
  const currentCrumbRef = useRef<HTMLElement>(null);
  const focusPending = useRef(false);

  useEffect(() => {
    if (focusPending.current && !isFetching) {
      focusPending.current = false;
      currentCrumbRef.current?.focus();
    }
  }, [path, isFetching]);

  function navigateTo(nextPath: string) {
    focusPending.current = true;
    setPath(nextPath);
  }

  return { currentCrumbRef, navigateTo };
}
