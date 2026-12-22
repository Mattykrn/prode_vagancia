import { groupMatchesForDisplay } from "../lib/match";
import type { Match } from "../types";
import { MatchCard } from "./MatchCard";

interface FixtureProps {
  matches: Match[];
  currentUsername: string;
  loading: boolean;
}

function FixtureSkeleton() {
  return (
    <section className="panel view-enter">
      <p className="section-kicker">Fixture</p>
      <h2 className="section-title">Partidos</h2>
      <div aria-busy="true" aria-label="Cargando partidos" className="mt-5 grid gap-3 md:grid-cols-2" role="status">
        {Array.from({ length: 4 }).map((_, index) => (
          <div className="match-card" key={index}>
            <div className="skeleton h-3 w-24" />
            <div className="mt-3 h-2.5 w-32 skeleton" />
            <div className="mt-5 grid grid-cols-[1fr_auto_1fr] items-center gap-3">
              <div className="skeleton h-4 w-full" />
              <div className="skeleton h-9 w-16" />
              <div className="skeleton h-4 w-full" />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function Fixture({ matches, currentUsername, loading }: FixtureProps) {
  const groups = groupMatchesForDisplay(matches);

  if (loading && matches.length === 0) {
    return <FixtureSkeleton />;
  }

  return (
    <div className="view-enter space-y-6">
      {groups.length ? (
        groups.map((group) => {
          const hasVoided = group.matches.some(
            (match) => match.estado === "anulado",
          );
          const kicker =
            group.priority === 0
              ? "Próximos y en curso"
              : group.priority === 1
                ? "En juego"
                : hasVoided
                  ? "Resultados y anulados"
                  : "Marcadores oficiales";
          const badgeClass =
            group.priority === 0
              ? "badge-pending"
              : group.priority === 1
                ? "badge-live"
                : "badge-final";

          return (
            <section className="panel" key={group.matchday}>
              <div className="section-head">
                <div>
                  <p className="section-kicker">{kicker}</p>
                  <h2 className="section-title">{group.matchday}</h2>
                </div>
                <span className={`badge ${badgeClass}`}>
                  {group.matches.length}
                </span>
              </div>
              {group.priority === 2 && (
                <p className="mt-2 text-xs text-slate-400">
                  Los marcadores corresponden a los{" "}
                  <strong className="text-amber-200">
                    90&apos; reglamentarios
                  </strong>{" "}
                  (sin prórroga ni penales).
                </p>
              )}
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {group.matches.map((match) => (
                  <MatchCard
                    currentUsername={currentUsername}
                    key={match.id}
                    match={match}
                  />
                ))}
              </div>
            </section>
          );
        })
      ) : (
        <section className="panel">
          <p className="empty-state">No hay partidos cargados.</p>
        </section>
      )}
    </div>
  );
}
