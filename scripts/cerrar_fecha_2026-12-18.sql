BEGIN;

CREATE TEMP TABLE resultados_fecha_2026_12_18 (
    partido_id BIGINT PRIMARY KEY,
    equipo_local TEXT NOT NULL,
    equipo_visitante TEXT NOT NULL,
    gol_local_real INTEGER NOT NULL,
    gol_visitante_real INTEGER NOT NULL
) ON COMMIT DROP;

INSERT INTO resultados_fecha_2026_12_18 (
    partido_id,
    equipo_local,
    equipo_visitante,
    gol_local_real,
    gol_visitante_real
) VALUES
    (-13, 'Unión Berlín', 'Hoffenheim', 1, 5),
    (-12, 'Arsenal', 'Manchester United', 3, 2),
    (-11, 'Sunderland', 'Crystal Palace', 2, 2),
    (-10, 'Nottingham Forest', 'Everton', 2, 1),
    (-9, 'Brighton', 'Ipswich Town', 4, 0),
    (-8, 'Belgrano', 'River Plate', 0, 4),
    (-7, 'Liverpool', 'Tottenham Hotspur', 2, 1),
    (-6, 'RB Leipzig', 'Borussia Dortmund', 2, 0),
    (-5, 'Manchester City', 'Hull City', 2, 1),
    (-4, 'Leeds United', 'Fulham', 3, 0),
    (-3, 'Bournemouth', 'Coventry City', 1, 1),
    (-2, 'Brentford', 'Newcastle United', 1, 4),
    (-1, 'Bayern Múnich', 'Werder Bremen', 2, 0);

DO $$
DECLARE
    v_total INTEGER;
    v_coincidentes INTEGER;
    v_detalle TEXT;
BEGIN
    SELECT COUNT(*) INTO v_total
    FROM resultados_fecha_2026_12_18;

    IF v_total <> 13 THEN
        RAISE EXCEPTION 'Se esperaban 13 partidos y se cargaron %', v_total;
    END IF;

    SELECT COUNT(*) INTO v_coincidentes
    FROM resultados_fecha_2026_12_18 r
    JOIN partidos p ON p.id = r.partido_id
    WHERE p.equipo_local = r.equipo_local
      AND p.equipo_visitante = r.equipo_visitante;

    IF v_coincidentes <> v_total THEN
        SELECT STRING_AGG(
            FORMAT(
                '%s (esperado: %s vs %s; encontrado: %s vs %s)',
                r.partido_id,
                r.equipo_local,
                r.equipo_visitante,
                COALESCE(p.equipo_local, 'NO EXISTE'),
                COALESCE(p.equipo_visitante, '-')
            ),
            '; '
            ORDER BY r.partido_id
        ) INTO v_detalle
        FROM resultados_fecha_2026_12_18 r
        LEFT JOIN partidos p ON p.id = r.partido_id
        WHERE p.id IS NULL
           OR p.equipo_local <> r.equipo_local
           OR p.equipo_visitante <> r.equipo_visitante;

        RAISE EXCEPTION 'Los partidos no coinciden: %', v_detalle;
    END IF;

    SELECT STRING_AGG(
        FORMAT(
            '%s (%s %s-%s %s)',
            p.id,
            p.equipo_local,
            p.gol_local_real,
            p.gol_visitante_real,
            p.equipo_visitante
        ),
        '; '
        ORDER BY p.id
    ) INTO v_detalle
    FROM resultados_fecha_2026_12_18 r
    JOIN partidos p ON p.id = r.partido_id
    WHERE p.estado = 'finalizado'
      AND (
          p.gol_local_real IS DISTINCT FROM r.gol_local_real
          OR p.gol_visitante_real IS DISTINCT FROM r.gol_visitante_real
      );

    IF v_detalle IS NOT NULL THEN
        RAISE EXCEPTION 'Hay partidos finalizados con otro resultado: %', v_detalle;
    END IF;
END $$;

UPDATE partidos p
SET gol_local_real = r.gol_local_real,
    gol_visitante_real = r.gol_visitante_real,
    estado = 'finalizado',
    gestion_manual = TRUE,
    actualizado_en = NOW()
FROM resultados_fecha_2026_12_18 r
WHERE p.id = r.partido_id
  AND p.equipo_local = r.equipo_local
  AND p.equipo_visitante = r.equipo_visitante
  AND (
      p.gol_local_real IS DISTINCT FROM r.gol_local_real
      OR p.gol_visitante_real IS DISTINCT FROM r.gol_visitante_real
      OR p.estado IS DISTINCT FROM 'finalizado'
      OR p.gestion_manual IS DISTINCT FROM TRUE
  );

DO $$
DECLARE
    v_ok INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_ok
    FROM resultados_fecha_2026_12_18 r
    JOIN partidos p ON p.id = r.partido_id
    WHERE p.estado = 'finalizado'
      AND p.gol_local_real = r.gol_local_real
      AND p.gol_visitante_real = r.gol_visitante_real
      AND p.gestion_manual = TRUE;

    IF v_ok <> 13 THEN
        RAISE EXCEPTION 'Solo quedaron verificados % de 13 partidos', v_ok;
    END IF;
END $$;

COMMIT;

WITH predicciones AS (
    SELECT
        pr.username,
        pr.pred_local,
        pr.pred_visitante,
        p.gol_local_real,
        p.gol_visitante_real,
        (
            pr.pred_local = p.gol_local_real
            AND pr.pred_visitante = p.gol_visitante_real
        ) AS es_exacto,
        (
            SIGN(pr.pred_local - pr.pred_visitante)
            = SIGN(p.gol_local_real - p.gol_visitante_real)
        ) AS es_signo
    FROM pronosticos pr
    JOIN partidos p ON p.id = pr.partido_id
    WHERE p.estado = 'finalizado'
      AND p.gol_local_real IS NOT NULL
      AND p.gol_visitante_real IS NOT NULL
),
resumen AS (
    SELECT
        username,
        SUM(CASE WHEN es_exacto THEN 3 WHEN es_signo THEN 1 ELSE 0 END) AS puntos,
        SUM(CASE WHEN es_exacto THEN 1 ELSE 0 END) AS exactos,
        SUM(CASE WHEN es_signo AND NOT es_exacto THEN 1 ELSE 0 END) AS signos,
        COUNT(*) AS jugados
    FROM predicciones
    GROUP BY username
),
tabla AS (
    SELECT
        u.username,
        COALESCE(r.puntos, 0)::INTEGER AS puntos,
        COALESCE(r.exactos, 0)::INTEGER AS exactos,
        COALESCE(r.signos, 0)::INTEGER AS signos,
        COALESCE(r.jugados, 0)::INTEGER AS jugados
    FROM users u
    LEFT JOIN resumen r ON r.username = u.username
)
SELECT
    RANK() OVER (ORDER BY puntos DESC, exactos DESC)::INTEGER AS "Pos",
    username AS "Usuario",
    puntos AS "Puntos",
    exactos AS "Exactos",
    signos AS "Signos",
    jugados AS "Jugados"
FROM tabla
ORDER BY puntos DESC, exactos DESC, username ASC;
