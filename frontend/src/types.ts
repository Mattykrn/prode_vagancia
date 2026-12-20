export type MatchState =
  | "pendiente"
  | "finalizado"
  | "en_juego"
  | "suspendido"
  | "postergado"
  | "anulado";

export interface Forecast {
  username: string;
  pred_local: number;
  pred_visitante: number;
}

export interface Result90 {
  gol_local: number;
  gol_visitante: number;
  periodo: "90_mas_descuento";
}

export interface Match {
  id: number;
  fecha_matchday: string;
  fecha_inicio_utc: string | null;
  fecha_apertura: string | null;
  fecha_cierre: string | null;
  equipo_local: string;
  equipo_visitante: string;
  estado: MatchState;
  resultado_90: Result90 | null;
  permite_pronosticar: boolean;
  pronosticos: Forecast[];
}

export interface Standing {
  pos: number;
  usuario: string;
  puntos: number;
  exactos: number;
  signos: number;
  jugados: number;
}

export interface AuthResponse {
  username: string;
}
