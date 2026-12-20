import type { Forecast, Match, MatchState } from "../types";

const AR_TZ = "America/Argentina/Buenos_Aires";

export function formatDateTime(value: string | null): string {
  if (!value) return "Horario no disponible";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Horario no disponible";
  return new Intl.DateTimeFormat("es-AR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: AR_TZ,
  }).format(date);
}

// Misma regla que la API: la API habilita los pronósticos de todos cuando el
// partido está finalizado o ya pasó fecha_cierre.
export function isMatchClosed(match: Match, now: number = Date.now()): boolean {
  if (match.estado === "finalizado") return true;
  if (!match.fecha_cierre) return false;
  return new Date(match.fecha_cierre).getTime() <= now;
}

export function getOwnForecast(
  match: Match,
  username: string,
): Forecast | undefined {
  return match.pronosticos.find((forecast) => forecast.username === username);
}

export function getOtherForecasts(
  match: Match,
  username: string,
): Forecast[] {
  return match.pronosticos.filter((forecast) => forecast.username !== username);
}

export interface StateDisplay {
  label: string;
  className: string;
  live?: boolean;
}

const STATE_DISPLAY: Record<MatchState, StateDisplay> = {
  pendiente: { label: "Pendiente", className: "badge-pending" },
  finalizado: { label: "Finalizado", className: "badge-final" },
  en_juego: { label: "En juego", className: "badge-live", live: true },
  suspendido: { label: "Suspendido", className: "badge-warn" },
  postergado: { label: "Postergado", className: "badge-warn" },
  anulado: { label: "Anulado", className: "badge-void" },
};

export function stateDisplay(estado: MatchState): StateDisplay {
  return STATE_DISPLAY[estado] ?? { label: estado, className: "badge-pending" };
}

// Etiqueta para el bloqueo de carga de pronósticos. El backend decide con
// permite_pronosticar; acá solo mostramos un motivo claro en la UI.
export function predictionLockLabel(
  match: Match,
  now: number = Date.now(),
): string | null {
  if (match.permite_pronosticar) return null;
  if (match.estado === "finalizado") return "Finalizado";
  if (isMatchClosed(match, now)) return "Cerrado";
  if (match.fecha_apertura && new Date(match.fecha_apertura).getTime() > now) {
    return "Próximamente";
  }
  return "No disponible";
}
