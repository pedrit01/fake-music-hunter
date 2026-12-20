import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";

import { ApiError, api } from "../api/client";
import type { LibraryFolderEntry } from "../api/types";
import { Breadcrumbs, type Crumb, FolderListing, useFocusAfterNavigation } from "./FolderBrowser";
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
 *
 * Los botones que lanzan peticiones no se desactivan mientras esperan: un
 * botón que se desactiva con el foco lo pierde, y dentro de un modal el foco
 * no tendría a dónde ir. En su lugar se ignoran los clics repetidos.
 */
export function FolderPickerDialog({ open, onClose, onAdded }: {
  open: boolean;
  onClose: () => void;
  onAdded: (folder: LibraryFolderEntry) => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pastedInputRef = useRef<HTMLInputElement>(null);
  const [path, setPath] = useState("");
  const [pasted, setPasted] = useState("");
  const [pastedError, setPastedError] = useState<string | null>(null);
  const [jumping, setJumping] = useState(false);
  // Texto de la región viva: anuncia el error de la ruta pegada cuando el foco ya está en el campo
  const [announcement, setAnnouncement] = useState("");
  const queryClient = useQueryClient();
  const ids = useId();
  const titleId = `${ids}-title`;
  const pastedErrorId = `${ids}-pasted-error`;

  const zones = useQuery({ queryKey: ["host", ""], queryFn: () => api.host(""), enabled: open });
  const listing = useQuery({
    queryKey: ["host", path],
    queryFn: () => api.host(path),
    enabled: open,
    // Mantiene la lista anterior mientras carga la nueva (ver FolderBrowser)
    placeholderData: keepPreviousData,
  });
  const { currentCrumbRef, navigateTo } = useFocusAfterNavigation(path, setPath, listing.isFetching);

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
      setAnnouncement("");
      addFolder.reset();
      dialog.showModal();
      // Equivale a autofocus en el campo. React no pinta el atributo autofocus
      // (lo simula al montar, y aquí el diálogo se monta cerrado), así que lo
      // enfocamos al abrir.
      pastedInputRef.current?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
    }
    // Solo reaccionamos a que cambie open, no a cada render de la mutación
  }, [open]);

  async function jumpToPastedPath(event: React.FormEvent) {
    event.preventDefault();
    const target = normalizeHostPath(pasted);
    if (!target || jumping) return;
    setJumping(true);
    try {
      await queryClient.fetchQuery({ queryKey: ["host", target], queryFn: () => api.host(target) });
      clearPastedError();
      navigateTo(target);
    } catch (error) {
      const message = error instanceof Error ? error.message : "No se ha podido abrir la ruta";
      const isOutside = error instanceof ApiError && error.status === 400;
      showPastedError(isOutside ? `${message}. ${MOUNT_HINT}` : message);
    } finally {
      setJumping(false);
    }
  }

  /**
   * Muestra el error junto al campo y se asegura de que se oiga. Si el foco
   * estaba en "Ir", lo llevamos al campo, que lee el error por su
   * aria-describedby. Si ya estaba en el campo (se pulsó Intro), moverlo no
   * anunciaría nada, así que usamos la región viva.
   */
  function showPastedError(message: string) {
    setPastedError(message);
    const input = pastedInputRef.current;
    if (input && document.activeElement === input) {
      setAnnouncement(message);
    } else {
      setAnnouncement("");
      // Tras el render, para que aria-describedby ya apunte al error
      requestAnimationFrame(() => input?.focus());
    }
  }

  function clearPastedError() {
    setPastedError(null);
    setAnnouncement("");
  }

  function addCurrentFolder() {
    if (path === "" || addFolder.isPending) return;
    addFolder.mutate();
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
            ref={pastedInputRef} placeholder="/Volumes/Disco/Musica"
            onChange={(e) => {
              setPasted(e.target.value);
              // El error era de la ruta anterior: al editarla deja de valer
              if (pastedError) clearPastedError();
            }}
            aria-invalid={pastedError ? true : undefined}
            aria-describedby={pastedError ? pastedErrorId : `${ids}-pasted-help`} />
          <button type="submit" disabled={!normalizeHostPath(pasted)} aria-disabled={jumping || undefined}>Ir</button>
        </div>
        {pastedError
          ? <p id={pastedErrorId} className="field-error small">{pastedError}</p>
          : <p id={`${ids}-pasted-help`} className="small muted">
              En el Finder, selecciona la carpeta y pulsa ⌥⌘C para copiar su ruta.
            </p>}
        <p className="visually-hidden" role="status">{announcement}</p>
      </form>

      <Breadcrumbs crumbs={crumbs} onNavigate={navigateTo} currentRef={currentCrumbRef} />
      {listing.isError && <div className="notice notice-error">{listing.error.message}</div>}
      {listing.isPending && <Loading>Cargando carpeta…</Loading>}
      {listing.data && (
        <FolderListing folder={listing.data} onNavigate={navigateTo} showAudioCount={path !== ""}
          busy={listing.isPlaceholderData} />
      )}

      {/* Contenedor siempre presente: el error se anuncia aunque el foco siga en "Añadir esta carpeta" */}
      <div role="status">
        {addFolder.isError && <div className="notice notice-error">{addFolder.error.message}</div>}
      </div>
      <div className="row dialog-actions">
        <button type="button" onClick={() => dialogRef.current?.close()}>Cancelar</button>
        <button type="button" className="button-primary" disabled={path === ""}
          aria-disabled={addFolder.isPending || undefined} onClick={addCurrentFolder}>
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
