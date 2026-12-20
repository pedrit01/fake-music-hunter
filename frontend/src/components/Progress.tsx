import { useId } from "react";

interface ProgressBarProps {
  label: string;
  /** Sin valor, la barra es indeterminada: hay trabajo en marcha pero no se sabe cuánto falta. */
  value?: number;
  max?: number;
}

/** Barra de progreso nativa: los lectores de pantalla la anuncian sin ARIA extra. */
export function ProgressBar({ label, value, max = 1 }: ProgressBarProps) {
  return <progress className="progress" aria-label={label} value={value} max={max} />;
}

/** Indicador de carga con su texto visible, que también le da nombre al indicador. */
export function Loading({ children }: { children: string }) {
  const labelId = useId();
  return (
    <p className="loading muted">
      <progress className="spinner" aria-labelledby={labelId} />
      <span id={labelId}>{children}</span>
    </p>
  );
}
