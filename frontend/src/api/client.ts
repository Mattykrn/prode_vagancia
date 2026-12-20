import type { AuthResponse, Match, Standing } from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });
  const body: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const detail =
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
        ? body.detail
        : `Error de API (${response.status}).`;
    throw new ApiError(detail, response.status);
  }

  return body as T;
}

export const api = {
  me: () => request<AuthResponse>("/api/auth/me"),

  login: (username: string, password: string) =>
    request<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  register: (username: string, password: string, group_code: string) =>
    request<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, password, group_code }),
    }),

  logout: () =>
    request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),

  standings: () => request<Standing[]>("/api/standings"),

  matches: () => request<Match[]>("/api/matches"),

  savePrediction: (
    matchId: number,
    pred_local: number,
    pred_visitante: number,
  ) =>
    request<{ guardados: number; omitidos: number }>(
      `/api/matches/${matchId}/prediction`,
      {
        method: "PUT",
        body: JSON.stringify({ pred_local, pred_visitante }),
      },
    ),
};
