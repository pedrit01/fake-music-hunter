import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { PlaylistSelection, TracklistMapping, TracklistMappingChoice, TracklistPreview } from "../api/types";
import { Icon } from "../components/Icon";
import { Loading } from "../components/Progress";
import { PlaylistPicker } from "../components/PlaylistPicker";
import { TracklistPreviewCard } from "../components/TracklistPreviewCard";
import { describeSource, formatCount, jobPath, searchProgressText } from "../format";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { isActive } from "../hooks/useLiveJob";

// Cada cuánto se refresca el aviso de búsquedas en marcha
const ACTIVE_SEARCHES_REFRESH_MS = 3000;

const ALLOWED_EXTENSIONS = [".xlsx", ".csv", ".nml", ".m3u", ".m3u8"];

/** Clave de una hoja o playlist: archivo y nombre (vacío en los CSV y M3U). */
export function sheetKey(sheet: PlaylistSelection): string {
  return `${sheet.file_name}|${sheet.sheet_name ?? ""}`;
}

/**
 * Subida de listas de canciones, vista previa con sus columnas, elección de
 * carpetas y lanzamiento de la búsqueda.
 *
 * El servidor no guarda nada hasta buscar: cada cambio de columna vuelve a
 * mandar los archivos para la vista previa, y "Buscar" los manda otra vez con
 * las asignaciones elegidas.
 *
 * Las playlists (NML, M3U) no tienen columnas. Si un archivo trae varias, como
 * la colección de Traktor, el usuario marca cuáles revisar.
 */
export function TracklistsPage() {
  useDocumentTitle("Listas");
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  // Asignaciones cambiadas a mano, por hoja; el resto usa la detectada
  const [overrides, setOverrides] = useState<Record<string, TracklistMappingChoice>>({});
  const [previews, setPreviews] = useState<TracklistPreview[]>([]);
  // Playlists marcadas o desmarcadas a mano, por clave; el resto sigue la regla de isSelected
  const [playlistChoices, setPlaylistChoices] = useState<Record<string, boolean>>({});
  const [previewing, setPreviewing] = useState(false);
  const [folderIds, setFolderIds] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Solo vale la respuesta de la última vista previa pedida
  const previewRequest = useRef(0);

  const folders = useQuery({ queryKey: ["library-folders"], queryFn: api.libraryFolders });
  // Búsquedas que siguen en marcha, para volver a ellas al regresar a esta pestaña.
  // La clave empieza por "jobs": useLiveJob la invalida cuando una termina.
  const activeSearches = useQuery({
    queryKey: ["jobs", "active-searches"],
    queryFn: () => api.jobs(0, 50),
    select: (page) => page.items.filter((job) => job.source === "tracklist" && isActive(job)),
    refetchInterval: (query) =>
      query.state.data?.items.some((job) => job.source === "tracklist" && isActive(job))
        ? ACTIVE_SEARCHES_REFRESH_MS
        : false,
  });
  const searchable = (folders.data ?? []).filter((folder) => !folder.fixed);
  const available = searchable.filter((folder) => folder.available);

  // Se vuelve a pedir la vista previa cada vez que cambian los archivos o las columnas
  useEffect(() => {
    if (files.length === 0) {
      setPreviews([]);
      return;
    }
    const request = ++previewRequest.current;
    setPreviewing(true);
    api.previewTracklists(files, Object.values(overrides))
      .then((result) => {
        if (request !== previewRequest.current) return;
        setPreviews(result);
        setError(null);
      })
      .catch((previewError: Error) => {
        if (request === previewRequest.current) setError(previewError.message);
      })
      .finally(() => {
        if (request === previewRequest.current) setPreviewing(false);
      });
  }, [files, overrides]);

  const addFiles = (picked: File[]) => {
    const wrong = picked.filter((file) => !hasAllowedExtension(file.name));
    const kept = picked.filter((file) => hasAllowedExtension(file.name));
    setFiles((current) => [...current.filter((file) => !kept.some((other) => other.name === file.name)), ...kept]);
    setError(wrong.length > 0
      ? `Solo se admiten listas .xlsx, .csv, .nml, .m3u y .m3u8: ${wrong.map((file) => file.name).join(", ")}`
      : null);
  };

  const removeFile = (name: string) => {
    setFiles((current) => current.filter((file) => file.name !== name));
    setOverrides((current) => Object.fromEntries(
      Object.entries(current).filter(([, choice]) => choice.file_name !== name)));
  };

  const changeMapping = (preview: TracklistPreview, mapping: TracklistMapping) => {
    setOverrides((current) => ({
      ...current,
      [sheetKey(preview)]: { ...mapping, file_name: preview.file_name, sheet_name: preview.sheet_name },
    }));
  };

  const tables = previews.filter((preview) => preview.kind === "table");
  const playlists = previews.filter((preview) => preview.kind === "playlist");
  const playlistFiles = [...new Set(playlists.map((playlist) => playlist.file_name))];
  // Un archivo con una sola playlist entra marcado; de una colección, ninguna
  const isSelected = (playlist: TracklistPreview) => playlistChoices[sheetKey(playlist)]
    ?? playlists.filter((other) => other.file_name === playlist.file_name).length === 1;
  const selectedPlaylists = playlists.filter(isSelected);
  const totalTracks = [...tables, ...selectedPlaylists].reduce((sum, preview) => sum + preview.track_count, 0);

  const search = async (event: React.FormEvent) => {
    event.preventDefault();
    if (searching) return;
    // No se bloquea el botón: al pulsarlo se explica qué falta
    if (totalTracks === 0) {
      setError(playlists.length > 0
        ? "Elige al menos una playlist para revisar"
        : "Añade al menos una lista con canciones");
      return;
    }
    if (folderIds.length === 0) {
      setError("Elige al menos una carpeta donde buscar");
      return;
    }
    setError(null);
    setSearching(true);
    try {
      const job = await api.createTracklistJob(files, Object.values(overrides),
        selectedPlaylists.map(({ file_name, sheet_name }) => ({ file_name, sheet_name })), folderIds);
      navigate(`/listas/${job.id}`);
    } catch (searchError) {
      setError(searchError instanceof Error ? searchError.message : "No se pudo lanzar la búsqueda");
      setSearching(false);
    }
  };

  return (
    <>
      <h1>Listas</h1>
      <p className="muted">
        Sube tus listas de canciones (XLSX o CSV) y busca la mejor copia de cada una en tus carpetas. Con las
        óptimas se genera una playlist de Traktor, y el resto queda en un listado para conseguirlas en mejor calidad.
      </p>
      <p className="muted">
        También puedes subir playlists que ya tengas (NML de Traktor o M3U): se comprueba el archivo que usa cada
        canción y, si no es bueno, se busca una copia mejor.
      </p>

      {(activeSearches.data ?? []).map((job) => (
        <div key={job.id} className="notice notice-info">
          Búsqueda en marcha: <Link to={jobPath(job)}>{describeSource(job)}</Link> · {searchProgressText(job)}
        </div>
      ))}

      <form onSubmit={search} aria-labelledby="tracklists-form-title">
        <h2 id="tracklists-form-title" className="visually-hidden">Nueva búsqueda</h2>
        <div className="card">
          <div
            className={`dropzone ${dragging ? "dragging" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              addFiles([...e.dataTransfer.files]);
            }}
          >
            <p><strong>Arrastra aquí tus listas</strong></p>
            <p className="small muted">XLSX o CSV, una lista por hoja · NML de Traktor, también la colección entera (collection.nml) · M3U y M3U8</p>
            <button type="button" disabled={searching} onClick={() => fileInputRef.current?.click()}>
              <Icon name="plus" /> Elegir listas
            </button>
            <input ref={fileInputRef} type="file" multiple accept={ALLOWED_EXTENSIONS.join(",")} hidden
              onChange={(e) => { if (e.target.files) addFiles([...e.target.files]); e.target.value = ""; }} />
          </div>

          {files.length > 0 && (
            <ul className="file-list">
              {files.map((file) => (
                <li key={file.name}>
                  <span>{file.name}</span>
                  <button type="button" className="link-button" aria-label={`Quitar ${file.name}`}
                    disabled={searching} onClick={() => removeFile(file.name)}>
                    <Icon name="x" /> Quitar
                  </button>
                </li>
              ))}
            </ul>
          )}
          {previewing && <Loading>Leyendo las listas…</Loading>}
        </div>

        {playlistFiles.map((fileName) => (
          <PlaylistPicker key={fileName} fileName={fileName} disabled={searching}
            playlists={playlists.filter((playlist) => playlist.file_name === fileName)}
            isSelected={isSelected}
            onChange={(changed, selected) => {
              setError(null);
              setPlaylistChoices((current) => ({
                ...current, ...Object.fromEntries(changed.map((playlist) => [sheetKey(playlist), selected])),
              }));
            }} />
        ))}

        {tables.map((preview) => (
          <TracklistPreviewCard key={sheetKey(preview)} preview={preview} disabled={searching}
            onMappingChange={(mapping) => changeMapping(preview, mapping)} />
        ))}

        <div className="card">
          <fieldset className="folder-choice">
            <legend><h2 style={{ margin: 0 }}>Dónde buscar</h2></legend>
            {folders.isPending && <Loading>Cargando tus carpetas…</Loading>}
            {folders.isError && <div className="notice notice-error">{folders.error.message}</div>}
            {folders.data && available.length === 0 && (
              <div className="notice notice-info">
                Para buscar listas primero tienes que añadir una carpeta del Mac a la biblioteca, desde la
                pestaña <Link to="/">Biblioteca</Link> de "Nuevo análisis". La carpeta fija /music no sirve,
                porque la playlist necesita la ruta de cada archivo en el Mac.
              </div>
            )}
            {searchable.map((folder) => (
              <div key={folder.id} className="check-row">
                <input type="checkbox" id={`folder-${folder.id}`} name="folder_ids" value={folder.id}
                  disabled={!folder.available || searching}
                  checked={folderIds.includes(folder.id)}
                  onChange={(e) => setFolderIds((current) => e.target.checked
                    ? [...current, folder.id]
                    : current.filter((id) => id !== folder.id))} />
                <label htmlFor={`folder-${folder.id}`}>
                  {folder.host_path}
                  {!folder.available && <span className="muted small"> (no disponible: ¿está el disco desconectado?)</span>}
                </label>
              </div>
            ))}
          </fieldset>

          <div role="status">{error && <div className="notice notice-error" style={{ marginTop: 12 }}>{error}</div>}</div>

          <div className="row" style={{ marginTop: 12 }}>
            <button type="submit" className="button-primary" aria-disabled={searching}>
              {searching ? "Lanzando la búsqueda…" : `Buscar ${formatCount(totalTracks)} ${totalTracks === 1 ? "canción" : "canciones"}`}
            </button>
          </div>
        </div>
      </form>
    </>
  );
}

function hasAllowedExtension(name: string): boolean {
  return ALLOWED_EXTENSIONS.includes(name.slice(name.lastIndexOf(".")).toLowerCase());
}
