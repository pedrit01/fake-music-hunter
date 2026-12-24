import { useId } from "react";

import type { TracklistPreview } from "../api/types";
import { formatCount } from "../format";

interface Props {
  fileName: string;
  playlists: TracklistPreview[];
  disabled: boolean;
  isSelected: (playlist: TracklistPreview) => boolean;
  onChange: (playlists: TracklistPreview[], selected: boolean) => void;
}

/** Playlists de un archivo NML o M3U, para marcar cuáles revisar. */
export function PlaylistPicker({ fileName, playlists, disabled, isSelected, onChange }: Props) {
  const id = useId();
  const selected = playlists.filter(isSelected);
  const tracks = selected.reduce((sum, playlist) => sum + playlist.track_count, 0);
  const allSelected = selected.length === playlists.length;

  return (
    <div className="card">
      <fieldset className="folder-choice" disabled={disabled}>
        <legend><h2 style={{ margin: 0 }}>Playlists de {fileName}</h2></legend>
        <div className="row small" style={{ marginBottom: 8 }}>
          <span className="muted" role="status">
            {formatCount(selected.length)} de {formatCount(playlists.length)} elegidas · {countTracks(tracks)}
          </span>
          {playlists.length > 1 && (
            <button type="button" className="link-button" onClick={() => onChange(playlists, !allSelected)}>
              {allSelected ? "Quitar todas" : "Elegir todas"}
            </button>
          )}
        </div>
        <div className="playlist-grid">
          {playlists.map((playlist, index) => (
            <div key={playlist.sheet_name ?? ""} className="check-row">
              <input type="checkbox" id={`${id}-${index}`} checked={isSelected(playlist)}
                onChange={(event) => onChange([playlist], event.target.checked)} />
              <label htmlFor={`${id}-${index}`}>
                {playlist.sheet_name ?? playlist.name}
                <span className="muted small"> · {countTracks(playlist.track_count)}</span>
              </label>
            </div>
          ))}
        </div>
      </fieldset>
    </div>
  );
}

function countTracks(count: number): string {
  return `${formatCount(count)} ${count === 1 ? "canción" : "canciones"}`;
}
