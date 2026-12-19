import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { uploadFiles } from "../api/client";
import { fromDataTransfer, fromFileList, isHidden, type PickedFile } from "../folderFiles";
import { formatBytes, formatCount } from "../format";
import { useHealth } from "../hooks/useHealth";
import { Icon } from "./Icon";
import { ProgressBar } from "./Progress";

const ALLOWED_EXTENSIONS = [".mp3", ".flac", ".wav"];
// El servidor (Starlette) no acepta más de 1000 archivos en una misma petición
const MAX_FILES_PER_UPLOAD = 1000;
// Con carpetas grandes la lista puede tener miles de filas; mostramos solo las primeras
const MAX_LISTED_FILES = 100;

interface SelectedFile extends PickedFile {
  problem: string | null;   // motivo por el que no se puede subir, si lo hay
}

/** Selección (o arrastre) de archivos o carpetas, validación y subida con progreso. */
export function UploadPanel() {
  const health = useHealth();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);
  const [selected, setSelected] = useState<SelectedFile[]>([]);
  const [ignored, setIgnored] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  // Fracción subida (0–1); null mientras el navegador aún no sabe el tamaño total
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const maxMb = health.data?.max_upload_mb ?? 500;

  // webkitdirectory no está en los tipos de React, así que lo ponemos a mano.
  // Convierte el selector de archivos en uno de carpetas (con sus subcarpetas).
  useEffect(() => {
    folderInputRef.current?.setAttribute("webkitdirectory", "");
  }, []);

  const addFiles = (picked: PickedFile[]) => {
    // Dentro de una carpeta suele haber portadas, .cue o .log: se ignoran sin
    // avisar uno a uno. Los archivos sueltos sí se validan y se marcan.
    const fromFolder = (item: PickedFile) => item.path.includes("/");
    const skipped = picked.filter((item) => fromFolder(item) && (isHidden(item.path) || !hasAllowedExtension(item.path)));
    const kept = picked.filter((item) => !skipped.includes(item));

    setSelected((current) => {
      const known = new Set(current.map(fileKey));
      const added = kept
        .filter((item) => !known.has(fileKey(item)))
        .sort((a, b) => a.path.localeCompare(b.path, "es"))
        .map((item) => ({ ...item, problem: validate(item, maxMb) }));
      return [...current, ...added];
    });
    setIgnored((current) => current + skipped.length);
    setError(null);
  };

  const handleDrop = async (event: React.DragEvent) => {
    event.preventDefault();
    setDragging(false);
    try {
      addFiles(await fromDataTransfer(event.dataTransfer));
    } catch {
      setError("No se pudo leer lo que has arrastrado");
    }
  };

  const clearList = () => {
    setSelected([]);
    setIgnored(0);
  };

  const validFiles = selected.filter((item) => item.problem === null);
  const totalBytes = validFiles.reduce((sum, item) => sum + item.file.size, 0);
  const tooManyFiles = validFiles.length > MAX_FILES_PER_UPLOAD;

  const startUpload = async () => {
    setError(null);
    setProgress(null);
    setUploading(true);
    try {
      const job = await uploadFiles(validFiles, setProgress);
      navigate(`/jobs/${job.id}`);
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : "No se pudo subir");
      setUploading(false);
    }
  };

  return (
    <div className="card">
      <div
        className={`dropzone ${dragging ? "dragging" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <p><strong>Arrastra aquí tus archivos o carpetas</strong></p>
        <p className="small muted">
          MP3, FLAC o WAV · máximo {maxMb} MB por archivo · las carpetas se recorren con todas sus subcarpetas
        </p>
        <div className="row" style={{ justifyContent: "center" }}>
          <button disabled={uploading} onClick={() => fileInputRef.current?.click()}>
            <Icon name="music" /> Elegir archivos
          </button>
          <button disabled={uploading} onClick={() => folderInputRef.current?.click()}>
            <Icon name="folder" /> Elegir carpeta
          </button>
        </div>
        <input ref={fileInputRef} type="file" multiple accept={ALLOWED_EXTENSIONS.join(",")} hidden
          onChange={(e) => { if (e.target.files) addFiles(fromFileList(e.target.files)); e.target.value = ""; }} />
        <input ref={folderInputRef} type="file" hidden
          onChange={(e) => { if (e.target.files) addFiles(fromFileList(e.target.files)); e.target.value = ""; }} />
      </div>

      {selected.length > 0 && (
        <>
          <p className="small" style={{ marginTop: 12 }}>
            {formatCount(validFiles.length)} {validFiles.length === 1 ? "archivo de audio" : "archivos de audio"} ({formatBytes(totalBytes)})
            {ignored > 0 && <span className="muted"> · {formatCount(ignored)} ignorados porque no son audio</span>}
          </p>
          <ul className="file-list">
            {selected.slice(0, MAX_LISTED_FILES).map((item) => (
              <li key={fileKey(item)} className={item.problem ? "file-invalid" : ""}>
                <span>{item.path} <span className="muted small">({formatBytes(item.file.size)})</span></span>
                <span className="small">
                  {item.problem ?? ""}
                  {!uploading && (
                    <button className="link-button" style={{ marginLeft: 8 }} aria-label={`Quitar ${item.path}`}
                      onClick={() => setSelected((current) => current.filter((other) => other !== item))}>
                      <Icon name="x" /> Quitar
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
          {selected.length > MAX_LISTED_FILES && (
            <p className="small muted">… y {formatCount(selected.length - MAX_LISTED_FILES)} más</p>
          )}
        </>
      )}

      {tooManyFiles && (
        <div className="notice notice-error">
          Se pueden subir como máximo {formatCount(MAX_FILES_PER_UPLOAD)} archivos de una vez. Elige una carpeta
          más pequeña o, para bibliotecas grandes, móntala en el contenedor y usa la pestaña "Biblioteca".
        </div>
      )}
      {error && <div className="notice notice-error">{error}</div>}

      {uploading ? (
        <div>
          <p className="small">{uploadStatusText(progress)}</p>
          {/* Indeterminada antes de conocer el tamaño y mientras el servidor guarda los archivos */}
          <ProgressBar label="Progreso de la subida"
            value={progress === null || progress >= 1 ? undefined : progress} />
        </div>
      ) : (
        <div className="row" style={{ marginTop: 12 }}>
          <button className="button-primary" disabled={validFiles.length === 0 || tooManyFiles} onClick={startUpload}>
            Analizar {formatCount(validFiles.length)} {validFiles.length === 1 ? "archivo" : "archivos"}
          </button>
          {selected.length > 0 && <button onClick={clearList}>Vaciar lista</button>}
        </div>
      )}
    </div>
  );
}

function uploadStatusText(progress: number | null): string {
  if (progress === null) return "Preparando la subida…";
  if (progress >= 1) return "Guardando los archivos en el servidor…";
  return `Subiendo… ${Math.round(progress * 100)} %`;
}

/** Identifica un archivo para no añadirlo dos veces si se elige la misma carpeta otra vez. */
function fileKey(item: PickedFile): string {
  return `${item.path}|${item.file.size}|${item.file.lastModified}`;
}

function hasAllowedExtension(path: string): boolean {
  const extension = path.slice(path.lastIndexOf(".")).toLowerCase();
  return ALLOWED_EXTENSIONS.includes(extension);
}

function validate(item: PickedFile, maxMb: number): string | null {
  if (!hasAllowedExtension(item.path)) {
    return "Formato no soportado (solo MP3, FLAC o WAV)";
  }
  if (item.file.size > maxMb * 1024 * 1024) {
    return `Supera el máximo de ${maxMb} MB`;
  }
  return null;
}
