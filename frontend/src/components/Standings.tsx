import type { Standing } from "../types";

interface StandingsProps {
  rows: Standing[];
  currentUsername: string;
  loading: boolean;
}

function posClass(pos: number): string {
  if (pos === 1) return "pos-badge pos-badge--1";
  if (pos === 2) return "pos-badge pos-badge--2";
  if (pos === 3) return "pos-badge pos-badge--3";
  return "pos-badge";
}

export function Standings({ rows, currentUsername, loading }: StandingsProps) {
  return (
    <section className="panel view-enter">
      <div className="section-head">
        <div>
          <p className="section-kicker">La tabla</p>
          <h2 className="section-title">Posiciones</h2>
        </div>
        {rows.length > 0 && (
          <span className="badge badge-pending">{rows.length} jugadores</span>
        )}
      </div>

      {loading && rows.length === 0 ? (
        <div
          aria-busy="true"
          aria-label="Cargando posiciones"
          className="mt-4 space-y-2"
          role="status"
        >
          {Array.from({ length: 5 }).map((_, index) => (
            <div className="skeleton-row" key={index}>
              <div className="skeleton h-9 w-9 shrink-0" />
              <div className="flex-1 space-y-2">
                <div className="skeleton h-3.5 w-1/2" />
                <div className="skeleton h-2.5 w-2/3" />
              </div>
              <div className="skeleton h-8 w-12" />
            </div>
          ))}
        </div>
      ) : rows.length === 0 ? (
        <p className="empty-state mt-4">Todavía no hay jugadores para mostrar.</p>
      ) : (
        <div className="mt-4" aria-label="Tabla de posiciones">
          <div className="mb-1 hidden px-3 pb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500 sm:flex sm:justify-between">
            <span>Puesto · jugador · exactos / signos / PJ</span>
            <span>Puntos</span>
          </div>
          {rows.map((row) => {
            const isMe = row.usuario === currentUsername;
            return (
              <div
                className={`standing-row${isMe ? " standing-row--me" : ""}`}
                key={row.usuario}
              >
                <span
                  aria-label={`Puesto ${row.pos}`}
                  className={posClass(row.pos)}
                >
                  {row.pos}
                </span>
                <div className="min-w-0">
                  <div className="standing-user">
                    <span className="truncate">{row.usuario}</span>
                    {isMe && <span className="chip-me">vos</span>}
                  </div>
                  <div className="standing-meta">
                    <span className="meta-gold">
                      Exactos <b>{row.exactos}</b> · 3 pts
                    </span>
                    <span className="meta-green">
                      Signos <b>{row.signos}</b> · 1 pt
                    </span>
                    <span>
                      PJ <b>{row.jugados}</b>
                    </span>
                  </div>
                </div>
                <div className="standing-points">
                  <span className="num">{row.puntos}</span>
                  <span className="label">pts</span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <p className="mt-4 text-xs text-slate-500">
        Puntaje del backend: 3 pts exacto · 1 pt signo · 0 falla.
      </p>
    </section>
  );
}
