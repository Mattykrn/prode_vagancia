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
      <div aria-busy="true" aria-label="Cargando partidos" className="mt-5 grid gap-3 sm:grid-cols-2" role="status">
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
  const finished = matches.filter((match) => match.estado === "finalizado");
  const pending = matches.filter((match) => match.estado !== "finalizado");

  if (loading && matches.length === 0) {
    return <FixtureSkeleton />;
  }

  return (
    <div className="view-enter space-y-6">
      <section className="panel">
        <div className="section-head">
          <div>
            <p className="section-kicker">Marcadores oficiales</p>
            <h2 className="section-title">Finalizados</h2>
          </div>
          <span className="badge badge-final">{finished.length}</span>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          Los marcadores corresponden a los{" "}
          <strong className="text-amber-200">90&apos; reglamentarios</strong>{" "}
          (sin prórroga ni penales).
        </p>
        {finished.length ? (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {finished.map((match) => (
              <MatchCard
                currentUsername={currentUsername}
                key={match.id}
                match={match}
              />
            ))}
          </div>
        ) : (
          <p className="empty-state mt-4">Todavía no hay partidos finalizados.</p>
        )}
      </section>

      <section className="panel">
        <div className="section-head">
          <div>
            <p className="section-kicker">Próximos y en curso</p>
            <h2 className="section-title">Pendientes</h2>
          </div>
          <span className="badge badge-pending">{pending.length}</span>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          Cuando el partido cierra, los pronósticos de todos se habilitan para
          verlos acá.
        </p>
        {pending.length ? (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {pending.map((match) => (
              <MatchCard
                currentUsername={currentUsername}
                key={match.id}
                match={match}
              />
            ))}
          </div>
        ) : (
          <p className="empty-state mt-4">No hay partidos pendientes cargados.</p>
        )}
      </section>
    </div>
  );
}
