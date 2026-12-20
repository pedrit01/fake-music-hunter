import { useId } from "react";

import type { TracklistMapping, TracklistPreview } from "../api/types";
import { formatCount } from "../format";

// Valor de los desplegables para "sin columna" o "sin cabecera"
const NONE = "";
// Celdas de una fila que se muestran al elegir la cabecera
const HEADER_PREVIEW_CELLS = 4;

interface Props {
  preview: TracklistPreview;
  disabled: boolean;
  onMappingChange: (mapping: TracklistMapping) => void;
}

/**
 * Vista previa de una lista: nombre, recuentos, columnas asignadas (que se
 * pueden cambiar) y las primeras canciones tal como se van a buscar.
 */
export function TracklistPreviewCard({ preview, disabled, onMappingChange }: Props) {
  const id = useId();
  const mapping = preview.mapping;
  const source = preview.sheet_name ? `${preview.file_name} · hoja ${preview.sheet_name}` : preview.file_name;

  const change = (update: Partial<TracklistMapping>) => {
    // Una hoja sin asignación empieza sin cabecera y con la primera columna como título
    const base: TracklistMapping = mapping ?? {
      title: 0, artist: null, version: null, title_has_version: false, header_row: null,
    };
    onMappingChange({ ...base, ...update });
  };

  const columnSelect = (label: string, field: "title" | "artist" | "version", optional: boolean) => (
    <div className="field">
      <label htmlFor={`${id}-${field}`}>{label}</label>
      <select id={`${id}-${field}`} disabled={disabled}
        value={mapping?.[field] ?? NONE}
        onChange={(e) => change({ [field]: e.target.value === NONE ? null : Number(e.target.value) })}>
        {(optional || mapping === null) && <option value={NONE}>{optional ? "Sin columna" : "Elige una columna"}</option>}
        {preview.columns.map((column, index) => <option key={index} value={index}>{column}</option>)}
      </select>
    </div>
  );

  return (
    <section className="card" aria-labelledby={`${id}-heading`}>
      <div className="row" style={{ marginBottom: 8 }}>
        <h2 id={`${id}-heading`} style={{ margin: 0 }}>{preview.name}</h2>
        <span className="muted small">{source}</span>
      </div>
      <p className="small" style={{ marginTop: 0 }}>
        {formatCount(preview.track_count)} {preview.track_count === 1 ? "canción" : "canciones"}
        {preview.ignored_rows > 0 && (
          <span className="muted"> · {formatCount(preview.ignored_rows)} {preview.ignored_rows === 1 ? "fila ignorada" : "filas ignoradas"} (sin título)</span>
        )}
      </p>
      {preview.warning && <div className="notice notice-info">{preview.warning}. Asigna las columnas a mano si es una lista.</div>}

      <fieldset className="mapping">
        <legend className="small muted">Columnas</legend>
        <div className="field">
          <label htmlFor={`${id}-header`}>Fila de cabecera</label>
          <select id={`${id}-header`} disabled={disabled} value={mapping?.header_row ?? NONE}
            onChange={(e) => change({ header_row: e.target.value === NONE ? null : Number(e.target.value) })}>
            <option value={NONE}>Sin cabecera</option>
            {preview.raw_rows.map((row, index) => (
              <option key={index} value={index}>
                Fila {index + 1}: {row.filter(Boolean).slice(0, HEADER_PREVIEW_CELLS).join(" | ") || "(vacía)"}
              </option>
            ))}
          </select>
        </div>
        {columnSelect("Título", "title", false)}
        {columnSelect("Artista", "artist", true)}
        {columnSelect("Versión", "version", true)}
      </fieldset>

      {preview.sample.length > 0 && (
        <div className="table-wrap" role="region" aria-labelledby={`${id}-caption`} tabIndex={0}>
          <table>
            <caption id={`${id}-caption`} className="small muted caption-left">
              Primeras canciones tal como se van a buscar
            </caption>
            <thead>
              <tr>
                <th scope="col" className="number">N.º</th>
                <th scope="col">Artista</th>
                <th scope="col">Título</th>
                <th scope="col">Versión</th>
              </tr>
            </thead>
            <tbody>
              {preview.sample.map((track) => (
                <tr key={track.position}>
                  <td className="number">{track.position}</td>
                  <td>{track.artist || <span className="muted">—</span>}</td>
                  <th scope="row">{track.title}</th>
                  <td>{track.version || <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
