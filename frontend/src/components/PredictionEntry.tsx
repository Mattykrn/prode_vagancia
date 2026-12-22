import { useState } from "react";
import type { FormEvent } from "react";

import { ApiError, api } from "../api/client";
import {
  formatDateTime,
  getOwnForecast,
  predictionLockLabel,
} from "../lib/match";
import type { Match } from "../types";
import { CheckIcon, LockIcon, MinusIcon, PlusIcon } from "./icons";

const MAX_GOALS = 20;

interface PredictionEntryProps {
  match: Match;
  currentUsername: string;
  onSaved: () => Promise<void>;
  onNotify: (kind: "success" | "error", message: string) => void;
}

function parseGoals(value: string): number | null {
  if (!/^\d{1,2}$/.test(value.trim())) return null;
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed < 0 || parsed > MAX_GOALS) return null;
  return parsed;
}

function sanitizeGoals(value: string): string {
  return value.replace(/\D/g, "").slice(0, 2);
}

export function PredictionEntry({
  match,
  currentUsername,
  onSaved,
  onNotify,
}: PredictionEntryProps) {
  const own = getOwnForecast(match, currentUsername);
  const locked = !match.permite_pronosticar;
  const lockLabel = predictionLockLabel(match);
  const homeId = `pred-${match.id}-local`;
  const awayId = `pred-${match.id}-visitante`;

  const [home, setHome] = useState(own ? String(own.pred_local) : "");
  const [away, setAway] = useState(own ? String(own.pred_visitante) : "");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    message: string;
  } | null>(null);

  function bump(side: "home" | "away", delta: number) {
    if (locked || busy) return;
    const current = side === "home" ? home : away;
    const base = current === "" ? Number.NaN : Number.parseInt(current, 10);
    const next = Number.isNaN(base)
      ? delta > 0
        ? 1
        : 0
      : Math.min(MAX_GOALS, Math.max(0, base + delta));
    if (side === "home") setHome(String(next));
    else setAway(String(next));
  }

  function refreshAfterConflict() {
    void onSaved().catch(() => undefined);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked || busy) return;

    const homeValue = parseGoals(home);
    const awayValue = parseGoals(away);
    if (homeValue === null || awayValue === null) {
      const message = "Ingresá un marcador válido entre 0 y 20 para cada equipo.";
      setFeedback({ kind: "error", message });
      onNotify("error", message);
      return;
    }

    setFeedback(null);
    setBusy(true);
    try {
      const response = await api.savePrediction(match.id, homeValue, awayValue);
      if (response.omitidos > 0 || response.guardados === 0) {
        const message =
          "El cierre ya venció: este partido quedó cerrado y no admite cambios.";
        setFeedback({ kind: "error", message });
        onNotify("error", message);
        refreshAfterConflict();
        return;
      }
      setFeedback({ kind: "success", message: "Pronóstico guardado." });
      onNotify("success", "Pronóstico guardado correctamente.");
      await onSaved();
    } catch (caught) {
      let message = "No se pudo guardar el pronóstico. Intentá de nuevo.";
      if (caught instanceof ApiError) {
        if (caught.status === 409) {
          message =
            "El cierre ya venció: este partido quedó cerrado y no admite cambios.";
          refreshAfterConflict();
        } else if (caught.status === 401) {
          message = "Tu sesión venció. Volvé a iniciar sesión.";
        } else if (caught.message) {
          message = caught.message;
        }
      } else if (caught instanceof Error && caught.message) {
        message = caught.message;
      }
      setFeedback({ kind: "error", message });
      onNotify("error", message);
    } finally {
      setBusy(false);
    }
  }

  const missingValue = home.trim() === "" || away.trim() === "";
  const canSubmit = !locked && !busy && !missingValue;

  return (
    <article className="match-card">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-emerald-300">
            {match.fecha_matchday}
          </p>
          <h3 className="mt-1 break-words text-sm font-bold text-white">
            {match.equipo_local} <span className="text-slate-500">vs</span>{" "}
            {match.equipo_visitante}
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Cierre: {formatDateTime(match.fecha_cierre)}
          </p>
        </div>
        {locked ? (
          <span className="badge badge-closed">
            <LockIcon className="h-3 w-3" />
            {lockLabel ?? "Cerrado"}
          </span>
        ) : (
          <span className="badge badge-open">Abierto</span>
        )}
      </div>

      <form className="mt-4" onSubmit={submit}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div>
            <label className="field-label mb-1.5" htmlFor={homeId}>
              {match.equipo_local}
            </label>
            <div className="score-control">
              <button
                aria-label={`Restar un gol a ${match.equipo_local}`}
                className="stepper-btn"
                disabled={locked || busy}
                onClick={() => bump("home", -1)}
                type="button"
              >
                <MinusIcon />
              </button>
              <input
                aria-label={`Goles de ${match.equipo_local}`}
                autoComplete="off"
                className="field-input score-input"
                disabled={locked || busy}
                id={homeId}
                inputMode="numeric"
                maxLength={2}
                onChange={(event) => setHome(sanitizeGoals(event.target.value))}
                pattern="[0-9]*"
                placeholder="–"
                type="text"
                value={home}
              />
              <button
                aria-label={`Sumar un gol a ${match.equipo_local}`}
                className="stepper-btn"
                disabled={locked || busy}
                onClick={() => bump("home", 1)}
                type="button"
              >
                <PlusIcon />
              </button>
            </div>
          </div>

          <div>
            <label className="field-label mb-1.5" htmlFor={awayId}>
              {match.equipo_visitante}
            </label>
            <div className="score-control">
              <button
                aria-label={`Restar un gol a ${match.equipo_visitante}`}
                className="stepper-btn"
                disabled={locked || busy}
                onClick={() => bump("away", -1)}
                type="button"
              >
                <MinusIcon />
              </button>
              <input
                aria-label={`Goles de ${match.equipo_visitante}`}
                autoComplete="off"
                className="field-input score-input"
                disabled={locked || busy}
                id={awayId}
                inputMode="numeric"
                maxLength={2}
                onChange={(event) => setAway(sanitizeGoals(event.target.value))}
                pattern="[0-9]*"
                placeholder="–"
                type="text"
                value={away}
              />
              <button
                aria-label={`Sumar un gol a ${match.equipo_visitante}`}
                className="stepper-btn"
                disabled={locked || busy}
                onClick={() => bump("away", 1)}
                type="button"
              >
                <PlusIcon />
              </button>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p
            aria-live="polite"
            className={
              feedback?.kind === "error"
                ? "text-xs font-semibold text-red-300"
                : feedback?.kind === "success"
                  ? "inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-300"
                  : "text-xs text-slate-400"
            }
          >
            {feedback?.kind === "success" && (
              <CheckIcon className="h-4 w-4 shrink-0" />
            )}
            {feedback?.message ??
              (locked
                ? "Este partido está cerrado: solo lectura."
                : "Podés guardar o editar hasta la hora de cierre.")}
          </p>

          {!locked && (
            <button
              className="primary-button shrink-0"
              disabled={!canSubmit}
              type="submit"
            >
              {busy && <span aria-hidden="true" className="spinner" />}
              {busy
                ? "Guardando…"
                : own
                  ? "Actualizar"
                  : "Guardar pronóstico"}
            </button>
          )}
        </div>
      </form>
    </article>
  );
}
