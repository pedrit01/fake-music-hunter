import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api/client";
import { TRACK_STATES, type Job, type TrackState, type TracklistSummary } from "../api/types";
import { StatusBadge } from "../components/Badges";
import { Loading, ProgressBar } from "../components/Progress";
import { STATE_STYLE, TrackTable } from "../components/TrackTable";
import { describeSource, formatCount, formatDate, isCountingPhase, searchPhaseText, STATUS_LABELS, TRACK_STATE_LABELS } from "../format";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { isActive, useLiveJob } from "../hooks/useLiveJob";

/** Título de la pestaña: porcentaje y fase mientras busca, el estado al terminar. */
function searchTitle(job: Job | undefined): string {
  if (!job) return "Búsqueda";
  if (isActive(job)) {
    const percent = job.total > 0 ? Math.min(99, Math.floor((job.processed / job.total) * 100)) : 0;
    return `${percent} % · ${searchPhaseText(job)}…`;
  }
  return `${STATUS_LABELS[job.status]} · ${describeSource(job)}`;
}

const FINISHED_LABELS: Partial<Record<Job["status"], string>> = {
  completed: "Búsqueda completada", failed: "La búsqueda ha fallado", cancelled: "Búsqueda cancelada",
};

function finishedMessage(job: Job): string {
  if (isActive(job)) return "";
  const optimal = job.counts.optimal ?? 0;
  return `${FINISHED_LABELS[job.status]}: ${formatCount(optimal)} canciones óptimas`;
}

export function TracklistJobPage() {
  const { jobId = "" } = useParams();
  const job = useLiveJob(jobId, "tracks");
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [stateFilter, setStateFilter] = useState<TrackState[]>([]);
  const [reviewOnly, setReviewOnly] = useState(false);
  useDocumentTitle(searchTitle(job.data));

  const active = isActive(job.data);
  const lists = useQuery({
    queryKey: ["tracks", jobId, "lists"],
    queryFn: () => api.tracklists(jobId),
    enabled: job.data !== undefined,
  });

  const cancel = useMutation({
    mutationFn: () => api.cancelJob(jobId),
    onSuccess: (updated) => queryClient.setQueryData(["job", jobId], updated),
  });
  const rerun = useMutation({
    mutationFn: () => api.rerunTracklistJob(jobId),
    onSuccess: (created) => navigate(`/listas/${created.id}`),
  });

  if (job.isPending) return <Loading>Cargando la búsqueda…</Loading>;
  if (job.isError && !job.data) {
    return (
      <div className="notice notice-error">
        {job.error.message}. <Link to="/jobs">Volver al historial</Link>
      </div>
    );
  }

  const data = job.data;
  if (data.source !== "tracklist") {
    return <div className="notice notice-error">Este trabajo no es una búsqueda de listas. <Link to={`/jobs/${data.id}`}>Abrir el análisis</Link></div>;
  }
  const counts = data.counts;
  const total = TRACK_STATES.reduce((sum, state) => sum + (counts[state] ?? 0), 0);
  const indeterminate = data.status === "queued" || data.phase === "indexing" || data.phase === "matching";

  const selectState = (state: TrackState) => {
    const isSelected = stateFilter.length === 1 && stateFilter[0] === state;
    setStateFilter(isSelected ? [] : [state]);
    setReviewOnly(false);
  };

  return (
    <>
      <div className="row" style={{ marginBottom: 8 }}>
        <h1 style={{ margin: 0 }}>{describeSource(data)}</h1>
        <StatusBadge value={data.status} />
      </div>
      <p className="muted small">
        Carpetas: {(data.params.folders ?? []).map((folder) => folder.host_path).join(", ")}
        {" · "}Creada: {formatDate(data.created_at)}
        {data.finished_at && <> · Terminada: {formatDate(data.finished_at)}</>}
      </p>

      {data.status === "failed" && data.error && <div className="notice notice-error">{data.error}</div>}
      {cancel.isError && <div className="notice notice-error">{cancel.error.message}</div>}
      {rerun.isError && <div className="notice notice-error">{rerun.error.message}</div>}

      <div className="card">
        <div className="row" style={{ marginBottom: 8 }}>
          {/* Sin aria-live: cambiaría con cada archivo. El final se anuncia abajo. */}
          <strong>
            {active ? `${searchPhaseText(data)}…` : searchPhaseText(data)}
            {isCountingPhase(data) || !active
              ? ` · ${formatCount(data.processed)} de ${formatCount(data.total)} archivos analizados`
              : ""}
          </strong>
          <span className="spacer" />
          {active ? (
            <button type="button" className="button-danger" aria-disabled={cancel.isPending}
              onClick={() => { if (!cancel.isPending) cancel.mutate(); }}>
              {cancel.isPending ? "Cancelando…" : "Cancelar"}
            </button>
          ) : (
            <button type="button" aria-disabled={rerun.isPending}
              onClick={() => { if (!rerun.isPending) rerun.mutate(); }}>
              {rerun.isPending ? "Repitiendo…" : "Repetir la búsqueda"}
            </button>
          )}
        </div>
        <ProgressBar label="Progreso de la búsqueda"
          value={indeterminate ? undefined : data.processed} max={Math.max(data.total, 1)} />
        <p className="visually-hidden" role="status">{finishedMessage(data)}</p>
        {data.status === "cancelled" && (counts.pending ?? 0) > 0 && (
          <p className="small muted">
            La búsqueda se canceló: las canciones pendientes no tienen todos sus candidatos analizados.
            Repite la búsqueda para terminarlas; lo ya analizado no se vuelve a analizar.
          </p>
        )}
      </div>

      <div className="card">
        <div className="summary">
          {TRACK_STATES.map((state) => {
            const count = counts[state] ?? 0;
            const isSelected = !reviewOnly && stateFilter.length === 1 && stateFilter[0] === state;
            const classes = ["summary-item", `summary-${STATE_STYLE[state]}`];
            if (isSelected) classes.push("selected");
            if (count === 0) classes.push("empty");
            return (
              <button key={state} type="button" className={classes.join(" ")} aria-pressed={isSelected}
                onClick={() => selectState(state)}>
                {TRACK_STATE_LABELS[state]}
                <strong>{formatCount(count)}</strong>
                <span className="small">de {formatCount(total)}</span>
              </button>
            );
          })}
          <button type="button" aria-pressed={reviewOnly}
            className={["summary-item", "summary-review", reviewOnly ? "selected" : "", (counts.review ?? 0) === 0 ? "empty" : ""].join(" ")}
            onClick={() => { setReviewOnly(!reviewOnly); setStateFilter([]); }}>
            Por revisar
            <strong>{formatCount(counts.review ?? 0)}</strong>
            <span className="small">coincidencias dudosas</span>
          </button>
        </div>
      </div>

      {!active && lists.data && <Downloads jobId={jobId} lists={lists.data} />}

      <TrackTable jobId={jobId} lists={lists.data ?? []} jobActive={active}
        states={stateFilter} onStatesChange={(states) => { setStateFilter(states); setReviewOnly(false); }}
        reviewOnly={reviewOnly} onReviewOnlyChange={(value) => { setReviewOnly(value); if (value) setStateFilter([]); }} />
    </>
  );
}

function trackCount(list: TracklistSummary): number {
  return TRACK_STATES.reduce((sum, state) => sum + list.counts[state], 0);
}

/** Descargas de playlists y del listado. Las que no tendrían contenido se explican en lugar de enlazarse. */
function Downloads({ jobId, lists }: { jobId: string; lists: TracklistSummary[] }) {
  const toImprove = lists.reduce((sum, list) => sum + list.counts.low_quality + list.counts.not_found, 0);
  const anyExported = lists.some((list) => list.exported > 0);
  const playlists = lists.filter((list) => list.kind === "playlist");
  const replaced = playlists.reduce((sum, list) => sum + list.replaced, 0);
  const left = playlists.reduce((sum, list) => sum + trackCount(list) - list.exported, 0);

  return (
    <section className="card">
      <h2 style={{ marginTop: 0 }}>Descargas</h2>
      <ul className="download-list">
        {lists.map((list) => (
          <li key={list.list_idx}>
            <span>
              <strong>{list.name}</strong>
              <span className="muted small"> · {list.kind === "playlist"
                ? `${formatCount(list.exported)} de ${formatCount(trackCount(list))} canciones, ${formatCount(list.replaced)} con otro archivo`
                : `${formatCount(list.exported)} óptimas`}</span>
            </span>
            <span className="row" style={{ gap: 8 }}>
              {list.exported > 0 ? (
                <>
                  {/* El nombre de la lista va oculto tras el texto visible, para que el
                      nombre accesible empiece por lo que se ve y distinga cada enlace */}
                  <a className="button" href={api.playlistUrl(jobId, list.list_idx, "nml")} download>
                    Traktor (.nml)<span className="visually-hidden"> de {list.name}</span>
                  </a>
                  <a className="button" href={api.playlistUrl(jobId, list.list_idx, "m3u8")} download>
                    M3U8<span className="visually-hidden"> de {list.name}</span>
                  </a>
                </>
              ) : (
                <span className="muted small">
                  {list.kind === "playlist" ? "Ninguna canción tiene archivo" : "No hay canciones en calidad óptima"}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
      {(replaced > 0 || left > 0) && (
        <div className="notice notice-info">
          {replaced > 0 && (
            <p style={{ margin: 0 }}>
              {replaced === 1 ? "1 canción cambia" : `${formatCount(replaced)} canciones cambian`} de archivo. Para
              Traktor son pistas nuevas: llegan <strong>sin tus puntos CUE ni tu rejilla</strong>.
            </p>
          )}
          {left > 0 && (
            <p style={{ margin: 0 }}>
              {left === 1 ? "1 canción se queda" : `${formatCount(left)} canciones se quedan`} fuera de la playlist
              porque falta su archivo y no hay otro seguro. Si alguna tiene candidatos, puedes elegirlo a mano.
            </p>
          )}
        </div>
      )}
      <div className="row">
        {lists.length > 1 && anyExported && (
          <>
            <a className="button" href={api.playlistsZipUrl(jobId, "nml")} download>Todas en Traktor (.zip)</a>
            <a className="button" href={api.playlistsZipUrl(jobId, "m3u8")} download>Todas en M3U8 (.zip)</a>
          </>
        )}
        {toImprove > 0 ? (
          <>
            <a className="button" href={api.tracklistReportUrl(jobId, "xlsx")} download>
              Canciones por mejorar (.xlsx)
            </a>
            <a className="button" href={api.tracklistReportUrl(jobId, "csv")} download>Canciones por mejorar (.csv)</a>
          </>
        ) : (
          <span className="muted small">No hay canciones por mejorar: todas son óptimas.</span>
        )}
      </div>
      <p className="small muted" style={{ marginBottom: 0 }}>
        En Traktor: en el navegador, clic derecho en "Playlists" → "Import Playlist" y elige el .nml.
        Las playlists se generan al descargarlas, con las elecciones que hayas hecho.
      </p>
    </section>
  );
}
