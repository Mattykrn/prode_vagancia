import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { ApiError, api } from "./api/client";
import { Fixture } from "./components/Fixture";
import { PredictionEntry } from "./components/PredictionEntry";
import { Standings } from "./components/Standings";
import {
  AlertIcon,
  BallIcon,
  CalendarIcon,
  CheckIcon,
  LogoutIcon,
  PencilIcon,
  TrophyIcon,
} from "./components/icons";
import type { Match, Standing } from "./types";

type View = "ranking" | "fixture" | "pronosticos";
type AuthMode = "login" | "register";
type ToastKind = "success" | "error";

interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

function AuthScreen({
  onAuthenticated,
}: {
  onAuthenticated: (username: string) => void;
}) {
  const [mode, setMode] = useState<AuthMode>("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [groupCode, setGroupCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const session =
        mode === "login"
          ? await api.login(username, password)
          : await api.register(username, password, groupCode);
      onAuthenticated(session.username);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "No se pudo iniciar sesión.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex min-h-screen w-full items-center justify-center px-4 py-10">
      <section className="panel w-full max-w-md">
        <div className="flex items-center gap-3">
          <span aria-hidden="true" className="brand-mark brand-mark--lg">
            <BallIcon className="h-6 w-6" />
          </span>
          <div>
            <p className="text-[11px] font-extrabold uppercase tracking-[0.22em] text-emerald-300">
              El Potrero Prode
            </p>
            <h1 className="mt-0.5 text-2xl font-black leading-tight text-white sm:text-3xl">
              {mode === "login" ? "Entrá a la cancha" : "Sumate al prode"}
            </h1>
          </div>
        </div>
        <p className="mt-3 text-sm text-slate-400">
          Pronósticos cerrados y resultados oficiales a los 90&apos;. Sin
          prórroga ni penales.
        </p>

        <form className="mt-6 space-y-4" onSubmit={submit}>
          <label className="field-label">
            Usuario
            <input
              autoComplete="username"
              className="field-input"
              maxLength={25}
              minLength={3}
              onChange={(event) => setUsername(event.target.value)}
              required
              value={username}
            />
          </label>
          <label className="field-label">
            Contraseña
            <input
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              className="field-input"
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          {mode === "register" && (
            <label className="field-label">
              Código de grupo (si corresponde)
              <input
                autoComplete="off"
                className="field-input"
                onChange={(event) => setGroupCode(event.target.value)}
                value={groupCode}
              />
            </label>
          )}

          {error && (
            <p className="error-banner" role="alert">
              <span className="flex items-center gap-2">
                <AlertIcon className="h-4 w-4 shrink-0" />
                {error}
              </span>
            </p>
          )}

          <button className="primary-button w-full" disabled={busy} type="submit">
            {busy && <span aria-hidden="true" className="spinner" />}
            {busy
              ? "Un momento…"
              : mode === "login"
                ? "Iniciar sesión"
                : "Crear cuenta"}
          </button>
        </form>

        <button
          className="secondary-button mt-4 w-full"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
          type="button"
        >
          {mode === "login" ? "Todavía no tengo cuenta" : "Ya tengo cuenta"}
        </button>
      </section>
    </main>
  );
}

function App() {
  const [username, setUsername] = useState<string | null>(null);
  const [view, setView] = useState<View>("ranking");
  const [standings, setStandings] = useState<Standing[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [booting, setBooting] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastId = useRef(0);

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback((kind: ToastKind, message: string) => {
    const id = ++toastId.current;
    setToasts((current) => [...current.slice(-2), { id, kind, message }]);
    window.setTimeout(() => {
      setToasts((current) => current.filter((toast) => toast.id !== id));
    }, 3600);
  }, []);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const [nextStandings, nextMatches] = await Promise.all([
        api.standings(),
        api.matches(),
      ]);
      setStandings(nextStandings);
      setMatches(nextMatches);
      setError("");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then(async (session) => {
        if (!active) return;
        setUsername(session.username);
        await refresh();
      })
      .catch((caught: unknown) => {
        if (caught instanceof ApiError && caught.status === 401) return;
        if (active) {
          setError(
            caught instanceof Error
              ? caught.message
              : "No se pudo cargar la sesión.",
          );
        }
      })
      .finally(() => {
        if (active) setBooting(false);
      });
    return () => {
      active = false;
    };
  }, [refresh]);

  async function afterLogin(nextUsername: string) {
    setUsername(nextUsername);
    setError("");
    try {
      await refresh();
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "No se pudieron cargar los datos.",
      );
    }
  }

  async function logout() {
    try {
      await api.logout();
      setUsername(null);
      setStandings([]);
      setMatches([]);
      setView("ranking");
      setError("");
      setToasts([]);
    } catch (caught) {
      notify(
        "error",
        caught instanceof Error ? caught.message : "No se pudo cerrar sesión.",
      );
    }
  }

  const { openMatches, lockedMatches } = useMemo(() => {
    const open: Match[] = [];
    const locked: Match[] = [];
    for (const match of matches) {
      if (match.permite_pronosticar) open.push(match);
      else locked.push(match);
    }
    return { openMatches: open, lockedMatches: locked };
  }, [matches]);

  if (booting) {
    return (
      <main className="grid min-h-screen place-items-center px-4">
        <div className="flex flex-col items-center gap-4 text-slate-300">
          <span aria-hidden="true" className="brand-mark brand-mark--lg animate-pulse">
            <BallIcon className="h-6 w-6" />
          </span>
          <p className="text-sm font-semibold">Cargando El Potrero Prode…</p>
        </div>
      </main>
    );
  }

  if (!username) {
    return <AuthScreen onAuthenticated={afterLogin} />;
  }

  const nav: { id: View; label: string; icon: ReactNode }[] = [
    { id: "ranking", label: "Tabla", icon: <TrophyIcon className="h-4 w-4" /> },
    { id: "fixture", label: "Fixture", icon: <CalendarIcon className="h-4 w-4" /> },
    {
      id: "pronosticos",
      label: "Pronósticos",
      icon: <PencilIcon className="h-4 w-4" />,
    },
  ];

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand min-w-0">
            <span aria-hidden="true" className="brand-mark">
              <BallIcon className="h-4 w-4" />
            </span>
            <span className="truncate text-sm sm:text-base">El Potrero Prode</span>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <span className="user-chip">
              <span className="name">{username}</span>
            </span>
            <button
              aria-label="Cerrar sesión"
              className="icon-button"
              onClick={() => void logout()}
              type="button"
            >
              <LogoutIcon className="h-4 w-4" />
              <span className="hidden sm:inline">Salir</span>
            </button>
          </div>
        </div>
      </header>

      <main className="app-shell">
        <div className="mb-4 hidden md:block">
          <nav aria-label="Secciones" className="pill-tabs">
            {nav.map((item) => (
              <button
                aria-current={view === item.id ? "page" : undefined}
                className="pill-tab"
                key={item.id}
                onClick={() => setView(item.id)}
                type="button"
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </nav>
        </div>

        {error && (
          <div className="error-banner mb-4" role="alert">
            <span className="flex items-center gap-2">
              <AlertIcon className="h-4 w-4 shrink-0" />
              {error}
            </span>
            <button
              className="secondary-button shrink-0"
              onClick={() => {
                void refresh().catch((caught: unknown) =>
                  setError(
                    caught instanceof Error
                      ? caught.message
                      : "No se pudieron actualizar los datos.",
                  ),
                );
              }}
              type="button"
            >
              Reintentar
            </button>
          </div>
        )}

        <div key={view} className="view-enter">
          {view === "ranking" && (
            <Standings
              currentUsername={username}
              loading={refreshing}
              rows={standings}
            />
          )}

          {view === "fixture" && (
            <Fixture
              currentUsername={username}
              loading={refreshing}
              matches={matches}
            />
          )}

          {view === "pronosticos" && (
            <section className="panel">
              <div className="section-head">
                <div>
                  <p className="section-kicker">Tu jugada</p>
                  <h2 className="section-title">Cargar pronósticos</h2>
                </div>
              </div>
              <p className="mt-2 text-sm text-slate-400">
                Cargá o editá tus resultados hasta el cierre. Cuando el partido
                cierra, queda en solo lectura.
              </p>

              <div className="mt-5 space-y-6">
                <div>
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <h3 className="text-xs font-extrabold uppercase tracking-[0.16em] text-emerald-300">
                      Abiertos
                    </h3>
                    <span className="badge badge-open">{openMatches.length}</span>
                  </div>
                  {refreshing && matches.length === 0 ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {Array.from({ length: 2 }).map((_, index) => (
                        <div className="match-card" key={index}>
                          <div className="skeleton h-3 w-24" />
                          <div className="mt-3 skeleton h-4 w-3/4" />
                          <div className="mt-4 skeleton h-14 w-full" />
                        </div>
                      ))}
                    </div>
                  ) : openMatches.length ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {openMatches.map((match) => (
                        <PredictionEntry
                          currentUsername={username}
                          key={match.id}
                          match={match}
                          onNotify={notify}
                          onSaved={refresh}
                        />
                      ))}
                    </div>
                  ) : (
                    <p className="empty-state">
                      No hay partidos abiertos para pronosticar ahora.
                    </p>
                  )}
                </div>

                {lockedMatches.length > 0 && (
                  <div>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <h3 className="text-xs font-extrabold uppercase tracking-[0.16em] text-slate-400">
                        Cerrados
                      </h3>
                      <span className="badge badge-closed">
                        {lockedMatches.length}
                      </span>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      {lockedMatches.map((match) => (
                        <PredictionEntry
                          currentUsername={username}
                          key={match.id}
                          match={match}
                          onNotify={notify}
                          onSaved={refresh}
                        />
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </section>
          )}
        </div>
      </main>

      <nav aria-label="Secciones" className="bottom-nav md:hidden">
        {nav.map((item) => (
          <button
            aria-current={view === item.id ? "page" : undefined}
            className="bottom-nav-item"
            key={item.id}
            onClick={() => setView(item.id)}
            type="button"
          >
            {item.icon}
            {item.label}
          </button>
        ))}
      </nav>

      <div aria-live="polite" className="toast-stack">
        {toasts.map((toast) => (
          <div
            className={`toast toast--${toast.kind}`}
            key={toast.id}
            role="status"
          >
            {toast.kind === "success" ? (
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span className="flex-1">{toast.message}</span>
            <button
              aria-label="Cerrar aviso"
              className="toast-close"
              onClick={() => dismissToast(toast.id)}
              type="button"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </>
  );
}

export default App;
