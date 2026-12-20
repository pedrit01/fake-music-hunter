import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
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
  });

  const startJob = useMutation({
    mutationFn: () => api.createLibraryJob({ folder_id: folder.id, path, recursive, formats }),
    onSuccess: (job) => navigate(`/jobs/${job.id}`),
  });

  const toggleFormat = (format: string) =>
    setFormats((current) =>
      current.includes(format) ? current.filter((f) => f !== format) : [...current, format]);

  const parts = path ? path.split("/") : [];
  const crumbs = [{ label: folder.name, path: "" },
    ...parts.map((part, index) => ({ label: part, path: parts.slice(0, index + 1).join("/") }))];

  return (
    <div className="card">
      <Breadcrumbs crumbs={crumbs} onNavigate={setPath} />

      {listing.isError && <div className="notice notice-error">{listing.error.message}</div>}
      {listing.isPending && <Loading>Cargando carpeta…</Loading>}
      {listing.data && <FolderListing folder={listing.data} onNavigate={setPath} />}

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

      {startJob.isError && <div className="notice notice-error">{startJob.error.message}</div>}
      <button className="button-primary" disabled={formats.length === 0 || startJob.isPending || !listing.data}
        onClick={() => startJob.mutate()}>
        {startJob.isPending ? "Creando análisis…" : `Analizar "${parts.at(-1) ?? folder.name}"`}
      </button>
    </div>
  );
}

/**
 * Subcarpetas y recuento de audio de una carpeta. Lo comparten el navegador
 * de la biblioteca y el explorador del host.
 */
export function FolderListing({ folder, onNavigate, showAudioCount = true }: {
  folder: LibraryFolder;
  onNavigate: (path: string) => void;
  /** La lista de zonas del host no tiene archivos que contar. */
  showAudioCount?: boolean;
}) {
  const audioCounts = folder.audio_files;
  const filesHere = FORMATS.reduce((sum, format) => sum + (audioCounts[format] ?? 0), 0);

  return (
    <>
      <ul className="folder-list" aria-label="Subcarpetas">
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

/** Migas de pan: todas son botones menos la última, que es la carpeta actual. */
export function Breadcrumbs({ crumbs, onNavigate }: { crumbs: Crumb[]; onNavigate: (path: string) => void }) {
  return (
    <nav className="breadcrumbs" aria-label="Ruta">
      {crumbs.map((crumb, index) => {
        const isLast = index === crumbs.length - 1;
        return (
          <span key={crumb.path}>
            {index > 0 && <span className="muted"> / </span>}
            {isLast ? <strong aria-current="location">{crumb.label}</strong>
              : <button type="button" className="link-button" onClick={() => onNavigate(crumb.path)}>{crumb.label}</button>}
          </span>
        );
      })}
    </nav>
  );
}
