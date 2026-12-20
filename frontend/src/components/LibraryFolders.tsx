import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { LibraryFolderEntry } from "../api/types";
import { useHealth } from "../hooks/useHealth";
import { FolderBrowser } from "./FolderBrowser";
import { FolderPickerDialog } from "./FolderPickerDialog";
import { Icon } from "./Icon";
import { Loading } from "./Progress";

// Lo que hay que añadir al docker-compose.yml si no hay nada montado
const COMPOSE_VOLUMES = `    volumes:
      - "\${FMH_DISKS_DIR:-/Volumes}:/host\${FMH_DISKS_DIR:-/Volumes}:ro"
      - "\${HOME}:/host\${HOME}:ro"`;

/**
 * Pestaña "Biblioteca": la lista de carpetas de la biblioteca, el botón para
 * añadir más desde el explorador del host y el navegador de la carpeta abierta.
 */
export function LibraryFolders() {
  const health = useHealth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [openFolderId, setOpenFolderId] = useState<string | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [removedNotice, setRemovedNotice] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const folders = useQuery({ queryKey: ["library-folders"], queryFn: api.libraryFolders });

  const analyzeFolder = useMutation({
    mutationFn: (folder: LibraryFolderEntry) =>
      api.createLibraryJob({ folder_id: folder.id, path: "", recursive: true, formats: [] }),
    onSuccess: (job) => navigate(`/jobs/${job.id}`),
  });

  const removeFolder = useMutation({
    mutationFn: (folder: LibraryFolderEntry) => api.removeLibraryFolder(folder.id),
    onSuccess: (_, folder) => {
      if (openFolderId === folder.id) setOpenFolderId(null);
      setRemovedNotice(`Se ha quitado ${folder.host_path ?? folder.name} de la biblioteca. `
        + "No se ha borrado ningún archivo.");
      queryClient.invalidateQueries({ queryKey: ["library-folders"] });
      // La fila quitada se lleva su botón "Quitar" y con él el foco: lo
      // llevamos al título de la lista, justo encima del aviso
      headingRef.current?.focus();
    },
  });

  // Los botones no se desactivan mientras esperan, porque perderían el foco y
  // el error no se oiría: se ignoran los clics repetidos
  function analyze(folder: LibraryFolderEntry) {
    if (!analyzeFolder.isPending) analyzeFolder.mutate(folder);
  }

  function remove(folder: LibraryFolderEntry) {
    if (!removeFolder.isPending) removeFolder.mutate(folder);
  }

  const hostBrowsing = health.data?.host_browsing_available ?? false;
  const list = folders.data ?? [];

  if (health.data && !health.data.library_available && list.length === 0) {
    return <NothingMountedNotice />;
  }

  const openFolder = list.find((folder) => folder.id === openFolderId && folder.available);

  return (
    <>
      <div className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <h2 style={{ margin: 0 }} ref={headingRef} tabIndex={-1}>Tus carpetas</h2>
          <span className="spacer" />
          {hostBrowsing && (
            <button type="button" className="button-primary" onClick={() => setPickerOpen(true)}>
              <Icon name="plus" /> Añadir carpeta
            </button>
          )}
        </div>

        {/* role="status" para que los avisos se anuncien sin mover el foco. El
            contenedor está siempre en la página: así se anuncia lo que aparece dentro */}
        <div role="status">
          {removedNotice && <div className="notice notice-info">{removedNotice}</div>}
          {analyzeFolder.isError && <div className="notice notice-error">{analyzeFolder.error.message}</div>}
          {removeFolder.isError && <div className="notice notice-error">{removeFolder.error.message}</div>}
        </div>
        {folders.isError && <div className="notice notice-error">{folders.error.message}</div>}
        {folders.isPending && <Loading>Cargando carpetas…</Loading>}

        {folders.data && list.length === 0 && (
          <p className="muted">
            Aún no has añadido ninguna carpeta. Pulsa "Añadir carpeta" para elegir una de tus discos o de tu
            carpeta de usuario.
          </p>
        )}

        {list.length > 0 && (
          <ul className="library-folders" aria-label="Carpetas de la biblioteca">
            {list.map((folder) => (
              // aria-current marca la carpeta que se está explorando abajo
              <li key={folder.id} className={folder.id === openFolder?.id ? "selected" : undefined}
                aria-current={folder.id === openFolder?.id || undefined}>
                <div className="library-folder-info">
                  <strong><Icon name="folder" /> {folder.name}</strong>
                  <span className="small muted">{folder.host_path ?? "Montada en /music"}</span>
                  {!folder.available && (
                    <span className="small">
                      <span className="badge badge-status">No disponible</span>{" "}
                      <span className="muted">
                        ¿Está el disco desconectado? Al volver a conectarlo, la carpeta vuelve a estar
                        disponible sin reiniciar nada.
                      </span>
                    </span>
                  )}
                </div>
                <div className="row library-folder-actions">
                  <button type="button" disabled={!folder.available} onClick={() => setOpenFolderId(folder.id)}>
                    Explorar
                  </button>
                  <button type="button" disabled={!folder.available}
                    aria-disabled={analyzeFolder.isPending || undefined} onClick={() => analyze(folder)}>
                    Analizar
                  </button>
                  {!folder.fixed && (
                    <button type="button" className="button-danger"
                      aria-disabled={removeFolder.isPending || undefined} onClick={() => remove(folder)}>
                      Quitar
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* La key reinicia la navegación al cambiar de carpeta */}
      {openFolder && <FolderBrowser key={openFolder.id} folder={openFolder} />}

      <FolderPickerDialog open={pickerOpen} onClose={() => setPickerOpen(false)}
        onAdded={(folder) => {
          setPickerOpen(false);
          setRemovedNotice(null);
          setOpenFolderId(folder.id);
        }} />
    </>
  );
}

/** Aviso cuando el contenedor no tiene ni /music ni zonas del host montadas. */
function NothingMountedNotice() {
  return (
    <div className="notice notice-info">
      <strong>No hay ninguna carpeta de música accesible.</strong>
      <p className="small">
        Para elegir carpetas desde aquí, monta tus discos y tu carpeta de usuario en el contenedor, en solo
        lectura. En el <code>docker-compose.yml</code>, añade estas líneas al servicio y reinícialo con{" "}
        <code>docker compose up -d</code>:
      </p>
      <pre className="code-block"><code>{COMPOSE_VOLUMES}</code></pre>
      <p className="small">
        Mientras tanto, puedes usar la pestaña "Subir archivos o carpetas".
      </p>
    </div>
  );
}
