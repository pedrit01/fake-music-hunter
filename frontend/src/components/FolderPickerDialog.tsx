import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";

import { ApiError, api } from "../api/client";
import type { LibraryFolderEntry } from "../api/types";
import { Breadcrumbs, type Crumb, FolderListing } from "./FolderBrowser";
import { Loading } from "./Progress";

// Se añade al error 400 de una ruta pegada: la API dice que no es accesible,
// y aquí explicamos qué hacer para que lo sea
const MOUNT_HINT =
  "Para analizarla, añade su disco o carpeta a los volúmenes del docker-compose.yml " +
  "(bajo /host, con la misma ruta) y reinicia el contenedor.";

/**
 * Explorador de las zonas del host en un diálogo modal, para añadir una
 * carpeta a la biblioteca.
 *
 * Usa <dialog> con showModal(): el navegador atrapa el foco, cierra con
 * Escape y devuelve el foco al botón que lo abrió.
 */
export function FolderPickerDialog({ open, onClose, onAdded }: {
  open: boolean;
  onClose: () => void;
  onAdded: (folder: LibraryFolderEntry) => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [path, setPath] = useState("");
  const [pasted, setPasted] = useState("");
  const [pastedError, setPastedError] = useState<string | null>(null);
  const [jumping, setJumping] = useState(false);
  const queryClient = useQueryClient();
  const ids = useId();
  const titleId = `${ids}-title`;
  const pastedErrorId = `${ids}-pasted-error`;

  const zones = useQuery({ queryKey: ["host", ""], queryFn: () => api.host(""), enabled: open });
  const listing = useQuery({ queryKey: ["host", path], queryFn: () => api.host(path), enabled: open });

  const addFolder = useMutation({
    mutationFn: () => api.addLibraryFolder(path),
    onSuccess: (folder) => {
      queryClient.invalidateQueries({ queryKey: ["library-folders"] });
      onAdded(folder);
    },
  });

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      // Cada vez que se abre, empieza desde las zonas de partida
      setPath("");
      setPasted("");
      setPastedError(null);
      addFolder.reset();
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
    // Solo reaccionamos a que cambie open, no a cada render de la mutación
  }, [open]);

  async function jumpToPastedPath(event: React.FormEvent) {
    event.preventDefault();
    const target = normalizeHostPath(pasted);
    if (!target) return;
    setJumping(true);
    try {
      await queryClient.fetchQuery({ queryKey: ["host", target], queryFn: () => api.host(target) });
      setPastedError(null);
      setPath(target);
    } catch (error) {
      const message = error instanceof Error ? error.message : "No se ha podido abrir la ruta";
      const isOutside = error instanceof ApiError && error.status === 400;
      setPastedError(isOutside ? `${message}. ${MOUNT_HINT}` : message);
    } finally {
      setJumping(false);
    }
  }

  const crumbs = hostCrumbs(path, zones.data?.directories.map((zone) => zone.path) ?? []);

  return (
    // El cierre con Escape lo hace el navegador; el evento close avisa al padre
    <dialog ref={dialogRef} className="folder-picker" aria-labelledby={titleId} onClose={onClose}>
      <h1 id={titleId}>Añadir carpeta</h1>
      <p className="small muted">
        Elige una carpeta de tus discos o de tu carpeta de usuario. Se analiza en su sitio, sin copiarla,
        y solo se lee.
      </p>

      <form className="paste-path" onSubmit={jumpToPastedPath}>
        <label htmlFor={`${ids}-pasted`}>Pegar ruta</label>
        <div className="row">
          <input id={`${ids}-pasted`} type="text" value={pasted} spellCheck={false}
            placeholder="/Volumes/Disco/Musica" onChange={(e) => setPasted(e.target.value)}
            aria-invalid={pastedError ? true : undefined}
            aria-describedby={pastedError ? pastedErrorId : `${ids}-pasted-help`} />
          <button type="submit" disabled={jumping || !normalizeHostPath(pasted)}>Ir</button>
        </div>
        {pastedError
          ? <p id={pastedErrorId} className="field-error small">{pastedError}</p>
          : <p id={`${ids}-pasted-help`} className="small muted">
              En el Finder, selecciona la carpeta y pulsa ⌥⌘C para copiar su ruta.
            </p>}
      </form>

      <Breadcrumbs crumbs={crumbs} onNavigate={setPath} />
      {listing.isError && <div className="notice notice-error">{listing.error.message}</div>}
      {listing.isPending && <Loading>Cargando carpeta…</Loading>}
      {listing.data && <FolderListing folder={listing.data} onNavigate={setPath} showAudioCount={path !== ""} />}

      {addFolder.isError && <div className="notice notice-error">{addFolder.error.message}</div>}
      <div className="row dialog-actions">
        <button type="button" onClick={() => dialogRef.current?.close()}>Cancelar</button>
        <button type="button" className="button-primary" disabled={path === "" || addFolder.isPending}
          onClick={() => addFolder.mutate()}>
          {addFolder.isPending ? "Añadiendo…" : "Añadir esta carpeta"}
        </button>
      </div>
    </dialog>
  );
}

/**
 * Normaliza una ruta pegada del Finder: sin espacios alrededor ni barra final.
 * Devuelve "" si no queda nada.
 */
export function normalizeHostPath(text: string): string {
  const trimmed = text.trim();
  if (trimmed === "/") return trimmed;
  return trimmed.replace(/\/+$/, "");
}

/**
 * Migas de pan de una ruta del host: "Ubicaciones", la zona que la contiene
 * (entera, porque por encima no se puede navegar) y cada subcarpeta.
 */
function hostCrumbs(path: string, zones: string[]): Crumb[] {
  const crumbs: Crumb[] = [{ label: "Ubicaciones", path: "" }];
  if (!path) return crumbs;

  const zone = zones.find((candidate) => path === candidate || path.startsWith(`${candidate}/`));
  if (!zone) return [...crumbs, { label: path, path }];

  crumbs.push({ label: zone, path: zone });
  const rest = path.slice(zone.length).split("/").filter(Boolean);
  rest.forEach((part, index) => {
    crumbs.push({ label: part, path: `${zone}/${rest.slice(0, index + 1).join("/")}` });
  });
  return crumbs;
}
