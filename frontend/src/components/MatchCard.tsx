import type { Match } from "../types";
import {
  formatDateTime,
  getOwnForecast,
  isMatchClosed,
  stateDisplay,
} from "../lib/match";
import { ChevronDownIcon } from "./icons";

interface MatchCardProps {
  match: Match;
  currentUsername: string;
}

export function MatchCard({ match, currentUsername }: MatchCardProps) {
  const closed = isMatchClosed(match);
  const state = stateDisplay(match.estado);
  const isFinal = match.estado === "finalizado";
  const own = getOwnForecast(match, currentUsername);
  const showAll = closed && match.pronosticos.length > 0;

  return (
    <article className="match-card">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-emerald-300">
            {match.fecha_matchday}
          </p>
          <p className="mt-0.5 text-xs text-slate-400">
            {formatDateTime(match.fecha_inicio_utc)}
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <span className={`badge ${state.className}`}>
            {state.live && <span aria-hidden="true" className="badge-dot" />}
            {state.label}
          </span>
          {closed && !isFinal && match.estado === "pendiente" && (
            <span className="badge badge-closed">Cerrado</span>
          )}
        </div>
      </div>

      <div className="scoreboard">
        <span className="team-name">{match.equipo_local}</span>
        <span
          className={
            "score-box" +
            (isFinal && match.resultado_90 ? " is-final" : "") +
            (match.estado === "en_juego" ? " is-live" : "")
          }
        >
          {match.resultado_90
            ? `${match.resultado_90.gol_local} - ${match.resultado_90.gol_visitante}`
            : isFinal
              ? "—"
              : "vs"}
        </span>
        <span className="team-name">{match.equipo_visitante}</span>
      </div>

      {match.resultado_90 && (
        <p className="score-note">
          <strong>90&apos; reglamentarios</strong> · sin prórroga ni penales
        </p>
      )}

      {own && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="own-forecast">
            Tu pronóstico
            <span className="forecast-score">
              {own.pred_local} - {own.pred_visitante}
            </span>
          </span>
        </div>
      )}

      {!own && !closed && match.permite_pronosticar && (
        <p className="mt-3 text-xs text-slate-400">
          Todavía no cargaste tu pronóstico para este partido.
        </p>
      )}

      {showAll && (
        <details className="forecast-details">
          <summary>
            <span>Pronósticos de todos ({match.pronosticos.length})</span>
            <ChevronDownIcon className="chev" />
          </summary>
          <ul className="forecast-list">
            {match.pronosticos.map((forecast) => {
              const isMe = forecast.username === currentUsername;
              return (
                <li
                  className={`forecast-item${isMe ? " forecast-item--me" : ""}`}
                  key={`${match.id}-${forecast.username}`}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="truncate">{forecast.username}</span>
                    {isMe && <span className="chip-me">vos</span>}
                  </span>
                  <span className="forecast-score">
                    {forecast.pred_local} - {forecast.pred_visitante}
                  </span>
                </li>
              );
            })}
          </ul>
        </details>
      )}
    </article>
  );
}
