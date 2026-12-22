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

const DISPLAY_PRIORITY: Record<MatchState, number> = {
  pendiente: 0,
  en_juego: 1,
  suspendido: 1,
  postergado: 1,
  finalizado: 2,
  anulado: 2,
};

function displayPriority(match: Match): number {
  return DISPLAY_PRIORITY[match.estado] ?? 1;
}

function startTime(match: Match): number {
  if (!match.fecha_inicio_utc) return Number.POSITIVE_INFINITY;
  const parsed = Date.parse(match.fecha_inicio_utc);
  return Number.isNaN(parsed) ? Number.POSITIVE_INFINITY : parsed;
}

export function sortMatchesForDisplay(matches: Match[]): Match[] {
  return [...matches].sort((a, b) => {
    const byPriority = displayPriority(a) - displayPriority(b);
    if (byPriority !== 0) return byPriority;

    const aStart = startTime(a);
    const bStart = startTime(b);
    if (aStart !== bStart) return aStart < bStart ? -1 : 1;
    return a.id - b.id;
  });
}

export interface MatchGroup {
  matchday: string;
  priority: number;
  matches: Match[];
}

function groupPriority(matches: Match[]): number {
  let priority = 2;
  for (const match of matches) {
    priority = Math.min(priority, displayPriority(match));
  }
  return priority;
}

function latestStartTime(matches: Match[]): number {
  let latest = Number.NEGATIVE_INFINITY;
  for (const match of matches) {
    const start = startTime(match);
    if (Number.isFinite(start) && start > latest) latest = start;
  }
  return latest;
}

export function groupMatchesForDisplay(matches: Match[]): MatchGroup[] {
  const groups = new Map<string, Match[]>();

  for (const match of sortMatchesForDisplay(matches)) {
    const matchday = match.fecha_matchday?.trim() || "Sin fecha";
    const group = groups.get(matchday);
    if (group) group.push(match);
    else groups.set(matchday, [match]);
  }

  const result = Array.from(groups, ([matchday, groupMatches]) => ({
    matchday,
    priority: groupPriority(groupMatches),
    matches: groupMatches,
  }));

  result.sort((a, b) => {
    const byPriority = a.priority - b.priority;
    if (byPriority !== 0) return byPriority;

    const aLatest = latestStartTime(a.matches);
    const bLatest = latestStartTime(b.matches);
    if (aLatest !== bLatest) return aLatest > bLatest ? -1 : 1;

    return b.matchday.localeCompare(a.matchday, "es", {
      numeric: true,
      sensitivity: "base",
    });
  });

  return result;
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
