import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Fragment, useEffect, useId, useState } from "react";

import { api } from "../api/client";
import { TRACK_OUTCOMES, TRACK_STATES, type Track, type TrackOutcome, type TrackState, type TracklistSummary } from "../api/types";
import { formatBitrate, formatCount, TRACK_OUTCOME_LABELS, TRACK_STATE_LABELS } from "../format";
import { TrackReview } from "./TrackReview";

const PAGE_SIZE = 50;
const COLUMN_COUNT = 4;

interface Props {
  jobId: string;
  lists: TracklistSummary[];
  jobActive: boolean;
  states: TrackState[];
  onStatesChange: (states: TrackState[]) => void;
  reviewOnly: boolean;
  onReviewOnlyChange: (value: boolean) => void;
}

// Color de cada estado: el de la clasificación equivalente
export const STATE_STYLE: Record<TrackState, string> = {
  optimal: "legitimate",
  low_quality: "suspicious",
  not_found: "fake",
  pending: "error",
};

export function TrackBadge({ state }: { state: TrackState }) {
  return <span className={`badge badge-${STATE_STYLE[state]}`}>{TRACK_STATE_LABELS[state]}</span>;
}

/** Nombre de una canción para mostrar: "Artista – Título (Versión)". */
export function trackLabel(track: Pick<Track, "artist" | "title" | "version">): string {
  const title = track.version ? `${track.title} (${track.version})` : track.title;
  return track.artist ? `${track.artist} – ${title}` : title;
}

/**
 * Canciones de una búsqueda en el orden de sus listas. Los filtros y la
 * paginación se resuelven en el servidor. Cada fila despliega sus candidatos
 * para elegir otra copia.
 */
export function TrackTable({ jobId, lists, jobActive, states, onStatesChange, reviewOnly, onReviewOnlyChange }: Props) {
  const [listIdx, setListIdx] = useState<number | undefined>(undefined);
  const [outcome, setOutcome] = useState<TrackOutcome | undefined>(undefined);
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  // Anuncios de las elecciones, en una región que no se desmonta con las filas
  const [announcement, setAnnouncement] = useState("");
  const captionId = useId();
  const reviewId = useId();
  const listFilterId = useId();
  const stateFilterId = useId();
  const outcomeFilterId = useId();

  const statesKey = states.join(",");
  useEffect(() => setOffset(0), [statesKey, reviewOnly, listIdx, outcome]);

  const filters = {
    list: listIdx,
    state: states,
    review: reviewOnly ? true : undefined,
    outcome,
    offset,
    limit: PAGE_SIZE,
  };
  const tracks = useQuery({
    queryKey: ["tracks", jobId, "page", filters],
    queryFn: () => api.tracks(jobId, filters),
    placeholderData: keepPreviousData,
  });

  const rows = tracks.data?.items ?? [];
  const total = tracks.data?.total ?? 0;
  const listNames = new Map(lists.map((list) => [list.list_idx, list.name]));

  return (
    <div className="card">
      <div className="row" style={{ marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>Canciones</h2>
        <span className="muted small">{formatCount(total)} {total === 1 ? "canción" : "canciones"}</span>
        <span className="spacer" />
        <div className="row" role="search" aria-label="Filtrar canciones">
          {lists.length > 1 && (
            <span className="inline-field">
              <label htmlFor={listFilterId} className="small muted">Lista</label>
              <select id={listFilterId} value={listIdx ?? ""}
                onChange={(e) => setListIdx(e.target.value === "" ? undefined : Number(e.target.value))}>
                <option value="">Todas</option>
                {lists.map((list) => <option key={list.list_idx} value={list.list_idx}>{list.name}</option>)}
              </select>
            </span>
          )}
          <span className="inline-field">
            <label htmlFor={stateFilterId} className="small muted">Estado</label>
            <select id={stateFilterId} value={states.length === 1 ? states[0] : ""}
              onChange={(e) => onStatesChange(e.target.value === "" ? [] : [e.target.value as TrackState])}>
              <option value="">Todos</option>
              {TRACK_STATES.map((state) => <option key={state} value={state}>{TRACK_STATE_LABELS[state]}</option>)}
            </select>
          </span>
          {lists.some((list) => list.kind === "playlist") && (
            <span className="inline-field">
              <label htmlFor={outcomeFilterId} className="small muted">Resultado</label>
              <select id={outcomeFilterId} value={outcome ?? ""}
                onChange={(e) => setOutcome(e.target.value === "" ? undefined : e.target.value as TrackOutcome)}>
                <option value="">Todos</option>
                {TRACK_OUTCOMES.map((value) => <option key={value} value={value}>{TRACK_OUTCOME_LABELS[value]}</option>)}
              </select>
            </span>
          )}
          <span className="check-row">
            <input type="checkbox" id={reviewId} checked={reviewOnly}
              onChange={(e) => onReviewOnlyChange(e.target.checked)} />
            <label htmlFor={reviewId}>Solo dudosas</label>
          </span>
        </div>
      </div>

      {tracks.isError && <div className="notice notice-error">{tracks.error.message}</div>}
      <p className="visually-hidden" role="status">{announcement}</p>

      <div className="table-wrap" role="region" aria-labelledby={captionId} tabIndex={0}>
        <table>
          <caption id={captionId} className="visually-hidden">Canciones de la búsqueda</caption>
          <thead>
            <tr>
              <th scope="col">Canción</th>
              <th scope="col">Estado</th>
              <th scope="col" className="hide-mobile">Copia elegida</th>
              <th scope="col" className="hide-mobile">Lista</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((track) => {
              const key = `${track.list_idx}-${track.position}`;
              const isExpanded = expanded === key;
              const detailId = `cancion-${key}`;
              const toggle = () => setExpanded(isExpanded ? null : key);
              return (
                <Fragment key={key}>
                  <tr className="clickable" onClick={toggle}>
                    <th scope="row">
                      <button type="button" className="row-toggle" aria-expanded={isExpanded} aria-controls={detailId}
                        onClick={(event) => {
                          // Sin esto el clic llegaría también a la fila y se alternaría dos veces
                          event.stopPropagation();
                          toggle();
                        }}>
                        <span className="muted small">{track.position}.</span> {trackLabel(track)}
                      </button>
                      {track.review && <div className="small review-mark">Coincidencia dudosa: revísala</div>}
                    </th>
                    <td>
                      <TrackBadge state={track.state} />
                      {track.outcome && <div className="small"><strong>{TRACK_OUTCOME_LABELS[track.outcome]}</strong></div>}
                      <div className="small muted">{track.reason}</div>
                    </td>
                    <td className="hide-mobile">
                      {track.chosen ? (
                        <>
                          <div className="file-name">{track.chosen.file_name}</div>
                          <div className="small muted">
                            {track.chosen.format.replace(".", "").toUpperCase()} · {formatBitrate(track.chosen.bitrate)}
                            {track.manual_choice && track.manual_choice !== "none" && " · elegida a mano"}
                          </div>
                        </>
                      ) : <span className="muted">—</span>}
                      {(track.outcome === "replace" || track.outcome === "missing") && track.source_path && (
                        <div className="small muted">En la playlist: {fileNameOf(track.source_path)}</div>
                      )}
                    </td>
                    <td className="hide-mobile small">{listNames.get(track.list_idx) ?? ""}</td>
                  </tr>
                  {isExpanded && (
                    <tr id={detailId}>
                      <td colSpan={COLUMN_COUNT} className="detail-cell">
                        <TrackReview jobId={jobId} track={track} jobActive={jobActive} onAnnounce={setAnnouncement} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            {rows.length === 0 && !tracks.isPending && (
              <tr><td colSpan={COLUMN_COUNT} className="muted">No hay canciones con estos filtros.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {total > PAGE_SIZE && (
        <div className="pagination">
          <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Anterior</button>
          <span className="small muted">{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} de {total}</span>
          <button type="button" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>Siguiente</button>
        </div>
      )}
    </div>
  );
}

function fileNameOf(path: string): string {
  return path.slice(path.lastIndexOf("/") + 1);
}
