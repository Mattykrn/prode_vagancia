BEGIN;

CREATE TEMP TABLE fecha2_2026_12_26 (
    partido_id BIGINT PRIMARY KEY,
    equipo_local TEXT NOT NULL,
    equipo_visitante TEXT NOT NULL
) ON COMMIT DROP;

INSERT INTO fecha2_2026_12_26 (partido_id, equipo_local, equipo_visitante) VALUES
    (-14, 'Crystal Palace', 'AFC Bournemouth'),
    (-15, 'Coventry City', 'Brentford'),
    (-16, 'Newcastle United', 'Nottingham Forest'),
    (-17, 'Tottenham Hotspur', 'Brighton'),
    (-18, 'Hull City', 'Leeds United'),
    (-19, 'Manchester United', 'Sunderland'),
    (-20, 'Everton', 'Sunderland'),
    (-21, 'Tottenham Hotspur', 'AFC Bournemouth'),
    (-22, 'Fulham', 'Brighton'),
    (-23, 'Ipswich Town', 'Brentford'),
    (-24, 'Aston Villa', 'Leeds United'),
    (-25, 'Manchester United', 'Nottingham Forest'),
    (-26, 'Coventry City', 'Chelsea'),
    (-27, 'Crystal Palace', 'Arsenal'),
    (-28, 'Newcastle United', 'Manchester City'),
    (-29, 'Hull City', 'Liverpool'),
    (-30, 'Everton', 'Manchester City'),
    (-31, 'Fulham', 'Arsenal'),
    (-32, 'Aston Villa', 'Liverpool'),
    (-33, 'Ipswich Town', 'Chelsea');

DO $$
DECLARE
    v_total INTEGER;
    v_detalle TEXT;
BEGIN
    SELECT COUNT(*) INTO v_total
    FROM fecha2_2026_12_26;

    IF v_total <> 20 THEN
        RAISE EXCEPTION 'Se esperaban 20 partidos y se cargaron %', v_total;
    END IF;

    SELECT STRING_AGG(
        FORMAT('%s vs %s (%s veces)', d.local, d.visitante, d.cantidad),
        '; '
        ORDER BY d.local, d.visitante
    ) INTO v_detalle
    FROM (
        SELECT
            lower(equipo_local) AS local,
            lower(equipo_visitante) AS visitante,
            COUNT(*) AS cantidad
        FROM fecha2_2026_12_26
        GROUP BY lower(equipo_local), lower(equipo_visitante)
        HAVING COUNT(*) > 1
    ) d;

    IF v_detalle IS NOT NULL THEN
        RAISE EXCEPTION 'Hay cruces repetidos dentro de Fecha 2: %', v_detalle;
    END IF;

    SELECT STRING_AGG(
        FORMAT(
            '%s: existe %s vs %s',
            p.id,
            p.equipo_local,
            p.equipo_visitante
        ),
        '; '
        ORDER BY p.id
    ) INTO v_detalle
    FROM fecha2_2026_12_26 f
    JOIN partidos p ON p.id = f.partido_id
    WHERE p.equipo_local IS DISTINCT FROM f.equipo_local
       OR p.equipo_visitante IS DISTINCT FROM f.equipo_visitante;

    IF v_detalle IS NOT NULL THEN
        RAISE EXCEPTION 'Los IDs -14 a -33 ya están ocupados por otros cruces: %', v_detalle;
    END IF;

    SELECT STRING_AGG(
        FORMAT(
            '%s (%s vs %s; estado=%s, gestion_manual=%s)',
            p.id,
            p.equipo_local,
            p.equipo_visitante,
            p.estado,
            p.gestion_manual
        ),
        '; '
        ORDER BY p.id
    ) INTO v_detalle
    FROM fecha2_2026_12_26 f
    JOIN partidos p ON p.id = f.partido_id
    WHERE p.estado <> 'pendiente'
       OR p.gol_local_real IS NOT NULL
       OR p.gol_visitante_real IS NOT NULL
       OR p.gestion_manual;

    IF v_detalle IS NOT NULL THEN
        RAISE EXCEPTION 'Hay filas existentes que no se pueden reabrir: %', v_detalle;
    END IF;
END $$;

INSERT INTO partidos (
    id,
    fecha_matchday,
    fecha_inicio_utc,
    fecha_apertura,
    fecha_cierre,
    equipo_local,
    equipo_visitante,
    gol_local_real,
    gol_visitante_real,
    estado,
    gestion_manual,
    actualizado_en
)
SELECT
    f.partido_id,
    'Premier League · Fecha 2',
    '2026-12-26 03:00:00+00'::TIMESTAMPTZ,
    '2026-12-25 03:00:00+00'::TIMESTAMPTZ,
    '2026-12-26 02:59:00+00'::TIMESTAMPTZ,
    f.equipo_local,
    f.equipo_visitante,
    NULL,
    NULL,
    'pendiente',
    FALSE,
    NOW()
FROM fecha2_2026_12_26 f
ON CONFLICT (id) DO UPDATE SET
    fecha_matchday = EXCLUDED.fecha_matchday,
    fecha_inicio_utc = EXCLUDED.fecha_inicio_utc,
    fecha_apertura = EXCLUDED.fecha_apertura,
    fecha_cierre = EXCLUDED.fecha_cierre,
    equipo_local = EXCLUDED.equipo_local,
    equipo_visitante = EXCLUDED.equipo_visitante,
    gol_local_real = NULL,
    gol_visitante_real = NULL,
    estado = 'pendiente',
    gestion_manual = FALSE,
    actualizado_en = NOW();

DO $$
DECLARE
    v_ok INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_ok
    FROM fecha2_2026_12_26 f
    JOIN partidos p ON p.id = f.partido_id
    WHERE p.equipo_local = f.equipo_local
      AND p.equipo_visitante = f.equipo_visitante
      AND p.fecha_matchday = 'Premier League · Fecha 2'
      AND p.fecha_apertura = '2026-12-25 03:00:00+00'::TIMESTAMPTZ
      AND p.fecha_cierre = '2026-12-26 02:59:00+00'::TIMESTAMPTZ
      AND p.fecha_inicio_utc = '2026-12-26 03:00:00+00'::TIMESTAMPTZ
      AND p.gol_local_real IS NULL
      AND p.gol_visitante_real IS NULL
      AND p.estado = 'pendiente'
      AND p.gestion_manual = FALSE;

    IF v_ok <> 20 THEN
        RAISE EXCEPTION 'Solo quedaron verificados % de 20 partidos de Fecha 2', v_ok;
    END IF;
END $$;

COMMIT;

SELECT
    id,
    fecha_matchday,
    fecha_inicio_utc,
    fecha_apertura,
    fecha_cierre,
    equipo_local,
    equipo_visitante,
    gol_local_real,
    gol_visitante_real,
    estado,
    gestion_manual
FROM partidos
WHERE id BETWEEN -33 AND -14
ORDER BY id;
