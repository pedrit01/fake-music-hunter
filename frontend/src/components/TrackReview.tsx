import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";

import { api } from "../api/client";
import type { Track, TrackChoice } from "../api/types";
import { formatBitrate, formatDuration, formatNumber, TRACK_STATE_LABELS } from "../format";
import { ClassificationBadge } from "./Badges";
import { Loading } from "./Progress";

// Valores de los radios que no son un archivo
const AUTO = "auto";
const NONE = "none";

interface Props {
  jobId: string;
  track: Track;
  jobActive: boolean;
  /** Mensaje para la región role="status" de la tabla. */
  onAnnounce: (message: string) => void;
}

/**
 * Candidatos de una canción, del mejor al peor, y elección de la copia.
 *
 * La elección se guarda con un botón y no al mover el radio: con el teclado,
 * las flechas cambian de radio, y guardar en cada paso lanzaría peticiones y
 * anuncios por cada candidato recorrido.
 */
export function TrackReview({ jobId, track, jobActive, onAnnounce }: Props) {
  const queryClient = useQueryClient();
  const name = useId();
  const detail = useQuery({
    queryKey: ["tracks", jobId, "detail", track.list_idx, track.position],
    queryFn: () => api.track(jobId, track.list_idx, track.position),
  });
  const [selected, setSelected] = useState<string>(currentValue(track.manual_choice));

  // Si la elección cambia en el servidor (por ejemplo, al guardar), el radio la sigue
  useEffect(() => setSelected(currentValue(detail.data?.manual_choice ?? track.manual_choice)),
    [detail.data?.manual_choice, track.manual_choice]);

  const save = useMutation({
    mutationFn: (choice: TrackChoice) => api.chooseTrackCopy(jobId, track.list_idx, track.position, choice),
    onSuccess: (updated) => {
      queryClient.setQueryData(["tracks", jobId, "detail", track.list_idx, track.position], updated);
      void queryClient.invalidateQueries({ queryKey: ["tracks", jobId, "page"] });
      void queryClient.invalidateQueries({ queryKey: ["tracks", jobId, "lists"] });
      void queryClient.invalidateQueries({ queryKey: ["job", jobId] });
      const copy = updated.chosen ? `, copia ${updated.chosen.file_name}` : "";
      onAnnounce(`Elección guardada: ${TRACK_STATE_LABELS[updated.state]}${copy}`);
    },
    onError: (error: Error) => onAnnounce(`No se ha guardado la elección: ${error.message}`),
  });

  if (detail.isPending) return <Loading>Cargando los candidatos…</Loading>;
  if (detail.isError) return <div className="notice notice-error">{detail.error.message}</div>;

  const candidates = detail.data.candidates;
  const extra = Object.entries(detail.data.extra).filter(([, value]) => value);
  const unchanged = selected === currentValue(detail.data.manual_choice);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (save.isPending || jobActive || unchanged) return;
    const choice: TrackChoice = selected === AUTO ? { auto: true } : selected === NONE ? { none: true } : { host_path: selected };
    save.mutate(choice);
  };

  return (
    <div>
      {extra.length > 0 && (
        <p className="small muted" style={{ marginTop: 0 }}>
          {extra.map(([key, value]) => `${key}: ${value}`).join(" · ")}
        </p>
      )}
      {candidates.length === 0 ? (
        <p style={{ margin: 0 }}>No hay ningún archivo en las carpetas que coincida con esta canción.</p>
      ) : (
        <form onSubmit={submit}>
          <fieldset className="candidates">
            <legend>Copia para esta canción</legend>
            <div className="candidate">
              <input type="radio" id={`${name}-auto`} name={name} value={AUTO}
                checked={selected === AUTO} onChange={() => setSelected(AUTO)} />
              <label htmlFor={`${name}-auto`}>
                <strong>Automática</strong> <span className="muted small">{track.located_path
                  ? "(la de la playlist, salvo que haya una mejor que dure lo mismo)" : "(la de mejor calidad real)"}</span>
              </label>
            </div>
            {candidates.map((candidate, index) => {
              const id = `${name}-${index}`;
              // El nombre del radio es solo el archivo y sus marcas; las métricas y
              // la ruta se leen después, como descripción, para no alargar el nombre
              return (
                <div key={candidate.host_path} className="candidate">
                  <input type="radio" id={id} name={name} value={candidate.host_path}
                    aria-describedby={`${id}-info`}
                    checked={selected === candidate.host_path} onChange={() => setSelected(candidate.host_path)} />
                  <div className="candidate-body">
                    <label htmlFor={id}>
                      <span className="file-name">{candidate.file_name}</span>
                      {candidate.source && <strong className="small"> · la de la playlist</strong>}
                      {candidate.chosen && <strong className="small"> · elegida</strong>}
                      {!candidate.accepted && <span className="small muted"> · descartada por el nombre</span>}
                    </label>
                    <span id={`${id}-info`} className="candidate-info">
                    <span className="candidate-metrics small">
                      {candidate.classification ? <ClassificationBadge value={candidate.classification} /> : <span className="muted">Sin analizar</span>}
                      <span>{candidate.format.replace(".", "").toUpperCase()}</span>
                      <span>{formatBitrate(candidate.bitrate)}</span>
                      <span>Corte {formatNumber(candidate.cutoff_frequency, "Hz", 0)}</span>
                      <span>{formatDuration(candidate.duration)}</span>
                      {!candidate.source && (
                        <span className="muted">Coincidencia {formatNumber(candidate.score, "", 0).trim()}/100</span>
                      )}
                    </span>
                    <span className="small muted path">{candidate.host_path}</span>
                    </span>
                  </div>
                </div>
              );
            })}
            {/* El archivo de una playlist siempre es la canción: el usuario ya lo decidió */}
            {!track.located_path && (
              <div className="candidate">
                <input type="radio" id={`${name}-none`} name={name} value={NONE}
                  checked={selected === NONE} onChange={() => setSelected(NONE)} />
                <label htmlFor={`${name}-none`}><strong>Ninguna es esta canción</strong></label>
              </div>
            )}
          </fieldset>
          <div className="row" style={{ marginTop: 8 }}>
            <button type="submit" className="button-primary" aria-disabled={save.isPending || jobActive || unchanged}
              aria-describedby={jobActive ? `${name}-busy` : undefined}>
              {save.isPending ? "Guardando…" : "Guardar elección"}
            </button>
            {jobActive && <span id={`${name}-busy`} className="small muted">Podrás elegir cuando termine la búsqueda</span>}
          </div>
        </form>
      )}
    </div>
  );
}

function currentValue(manualChoice: string | null): string {
  if (manualChoice === null) return AUTO;
  return manualChoice === "none" ? NONE : manualChoice;
}
