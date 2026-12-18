import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import app


class MatchTimeAndStateTests(unittest.TestCase):
    class FakeCursor:
        def __init__(self):
            self.statements = []
            self.rowcount = 1
            self._next_row = None

        def execute(self, query, params=None):
            self.statements.append((query, params))
            self._next_row = (-4,) if "MIN(id)" in query else None

        def fetchone(self):
            row = self._next_row
            self._next_row = None
            return row

    def test_connection_honors_explicit_sslmode_for_local_postgres(self):
        database_url = "postgresql://postgres:dev@127.0.0.1:5432/prode_dev?sslmode=disable"

        with (
            patch.object(app, "DATABASE_URL", database_url),
            patch.object(app.psycopg2, "connect") as connect,
        ):
            app._nueva_conexion()

        connect.assert_called_once_with(database_url, connect_timeout=10)

    def test_connection_does_not_require_ssl_for_local_postgres_by_default(self):
        database_url = "postgresql://postgres:dev@localhost:5432/prode_dev"

        with (
            patch.object(app, "DATABASE_URL", database_url),
            patch.object(app.psycopg2, "connect") as connect,
        ):
            app._nueva_conexion()

        connect.assert_called_once_with(database_url, connect_timeout=10)

    def test_connection_requires_ssl_for_remote_postgres_by_default(self):
        database_url = "postgresql://postgres:dev@db.example.com:5432/prode"

        with (
            patch.object(app, "DATABASE_URL", database_url),
            patch.object(app.psycopg2, "connect") as connect,
        ):
            app._nueva_conexion()

        connect.assert_called_once_with(
            database_url,
            connect_timeout=10,
            sslmode="require",
        )

    def test_api_football_in_play_statuses_are_explicit(self):
        for status in ("1H", "2H", "HT", "ET", "P", "LIVE", "INT"):
            with self.subTest(status=status):
                self.assertEqual(app._mapear_estado_apifootball(status), "en_juego")

    def test_api_football_sync_requires_key_without_network_or_database(self):
        with (
            patch.object(app, "API_FOOTBALL_KEY", ""),
            patch.object(app.requests, "get") as get,
            patch.object(app, "upsert_partidos") as upsert,
            patch.object(app, "guardar_meta") as guardar_meta,
        ):
            with self.assertRaisesRegex(RuntimeError, "API_FOOTBALL_KEY"):
                app.sincronizar_apifootball()

        get.assert_not_called()
        upsert.assert_not_called()
        guardar_meta.assert_not_called()

    def test_flashscore_statuses_map_to_database_states(self):
        expected = {
            "programado": "pendiente",
            "en_vivo": "en_juego",
            "finalizado": "finalizado",
            "suspendido": "suspendido",
            "reprogramado": "postergado",
            "anulado": "anulado",
        }
        for source, target in expected.items():
            with self.subTest(source=source):
                self.assertEqual(app._mapear_estado_flashscore_a_partido(source), target)

    def test_timestamp_normalization_and_visual_timezone(self):
        source = datetime(2026, 2, 1, 3, 0, tzinfo=timezone(timedelta(hours=-3)))

        self.assertEqual(
            app._normalizar_fecha_utc(source),
            datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            app._normalizar_fecha_ar(source).strftime("%d/%m %H:%M"),
            "01/02 03:00",
        )

    def test_prediction_deadline_is_exclusive_at_exact_close(self):
        cierre = datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc)
        apertura = cierre - timedelta(hours=1)
        partido = ("pendiente", None, None, cierre)

        self.assertTrue(
            app._partido_admite_pronostico(
                *partido,
                ahora_ar=cierre - timedelta(microseconds=1),
                fecha_apertura=apertura,
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                *partido, ahora_ar=cierre, fecha_apertura=apertura
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                *partido,
                ahora_ar=cierre + timedelta(microseconds=1),
                fecha_apertura=apertura,
            )
        )

    def test_prediction_window_starts_inclusively_and_closes_exclusively(self):
        apertura = datetime(2026, 2, 1, 3, 0, tzinfo=timezone.utc)
        cierre = apertura + timedelta(hours=2)

        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente",
                None,
                None,
                cierre,
                apertura - timedelta(microseconds=1),
                apertura,
            )
        )
        self.assertTrue(
            app._partido_admite_pronostico(
                "pendiente", None, None, cierre, apertura, apertura
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente", None, None, cierre, cierre, apertura
            )
        )

    def test_admin_datetime_input_is_normalized_from_argentina_time_to_utc(self):
        local = app._fecha_hora_ar_a_utc(
            datetime(2026, 2, 1).date(),
            datetime(2026, 2, 1, 3, 30).time(),
        )

        self.assertEqual(local, datetime(2026, 2, 1, 6, 30, tzinfo=timezone.utc))

    def test_admin_schedule_requires_open_before_close_before_kickoff(self):
        apertura = datetime(2026, 2, 1, 3, 0, tzinfo=timezone.utc)
        cierre = apertura + timedelta(hours=2)
        inicio = cierre + timedelta(minutes=30)

        app._validar_horarios_partido(apertura, cierre, inicio)
        with self.assertRaisesRegex(ValueError, "anterior al cierre"):
            app._validar_horarios_partido(cierre, cierre, inicio)
        with self.assertRaisesRegex(ValueError, "posterior al inicio"):
            app._validar_horarios_partido(apertura, inicio, cierre)

    def test_open_and_closed_admin_status_is_derived_from_the_time_window(self):
        apertura = datetime(2026, 2, 1, 3, 0, tzinfo=timezone.utc)
        cierre = apertura + timedelta(hours=2)

        self.assertEqual(
            app._estado_visible_partido(
                "pendiente", apertura, cierre, apertura - timedelta(seconds=1)
            ),
            "cerrado",
        )
        self.assertEqual(
            app._estado_visible_partido("pendiente", apertura, cierre, apertura),
            "abierto",
        )
        self.assertEqual(
            app._estado_visible_partido("pendiente", apertura, cierre, cierre),
            "cerrado",
        )

    def test_admin_create_uses_negative_id_and_stores_schedule_in_utc(self):
        cursor = self.FakeCursor()
        inicio = datetime(2026, 2, 1, 12, 0, tzinfo=app.TZ_AR)
        apertura = inicio - timedelta(days=1)
        cierre = inicio - timedelta(minutes=30)

        with patch.object(
            app, "execute_transaction", side_effect=lambda operation: operation(cursor)
        ):
            partido_id = app.guardar_partido_admin(
                fecha_matchday="Liga · Fecha 1",
                equipo_local="Local",
                equipo_visitante="Visitante",
                fecha_apertura=apertura,
                fecha_cierre=cierre,
                fecha_inicio=inicio,
                estado_admin="Abierto/cerrado (según fechas)",
                gol_local_real=0,
                gol_visitante_real=0,
            )

        self.assertEqual(partido_id, -4)
        insert_sql, params = cursor.statements[-1]
        self.assertIn("gestion_manual", insert_sql)
        self.assertEqual(params[0], -4)
        self.assertEqual(params[2], inicio.astimezone(timezone.utc))
        self.assertEqual(params[3], apertura.astimezone(timezone.utc))
        self.assertEqual(params[4], cierre.astimezone(timezone.utc))
        self.assertEqual(params[-3:], (None, None, "pendiente"))

    def test_finalized_admin_match_requires_both_real_goals(self):
        inicio = datetime(2026, 2, 1, 12, 0, tzinfo=app.TZ_AR)

        with patch.object(app, "execute_transaction") as execute:
            with self.assertRaisesRegex(ValueError, "requiere ambos goles"):
                app.guardar_partido_admin(
                    fecha_matchday="Liga · Fecha 1",
                    equipo_local="Local",
                    equipo_visitante="Visitante",
                    fecha_apertura=inicio - timedelta(days=1),
                    fecha_cierre=inicio - timedelta(minutes=30),
                    fecha_inicio=inicio,
                    estado_admin="Finalizado",
                    gol_local_real=None,
                    gol_visitante_real=1,
                )

        execute.assert_not_called()

    def test_admin_delete_removes_selected_match_and_reports_cascaded_predictions(self):
        cursor = Mock()
        cursor.fetchone.side_effect = [(42,), (3,)]
        cursor.rowcount = 1

        with patch.object(
            app, "execute_transaction", side_effect=lambda operation: operation(cursor)
        ):
            cantidad = app.eliminar_partido_admin(42)

        self.assertEqual(cantidad, 3)
        self.assertEqual(cursor.execute.call_args.args[1], (42,))
        self.assertEqual(
            cursor.execute.call_args.args[0],
            "DELETE FROM partidos WHERE id = %s",
        )

    def test_admin_delete_missing_match_does_not_issue_delete(self):
        cursor = Mock()
        cursor.fetchone.return_value = None

        with (
            patch.object(
                app, "execute_transaction", side_effect=lambda operation: operation(cursor)
            ),
            self.assertRaisesRegex(ValueError, "ya no existe"),
        ):
            app.eliminar_partido_admin(42)

        cursor.execute.assert_called_once_with(
            "SELECT id FROM partidos WHERE id = %s FOR UPDATE",
            (42,),
        )

    def test_non_pending_states_do_not_accept_predictions(self):
        cierre = datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc)

        for estado in ("en_juego", "suspendido", "postergado", "anulado", "finalizado"):
            with self.subTest(estado=estado):
                self.assertFalse(
                    app._partido_admite_pronostico(
                        estado,
                        None,
                        None,
                        cierre,
                        cierre - timedelta(minutes=1),
                    )
                )

    def test_missing_close_or_real_goals_block_predictions(self):
        cierre = datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc)
        ahora = cierre - timedelta(minutes=1)

        self.assertFalse(
            app._partido_admite_pronostico("pendiente", None, None, None, ahora)
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente", 1, None, cierre, ahora
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente", None, 0, cierre, ahora
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente", None, None, cierre, ahora
            )
        )

    def test_prediction_window_compares_equivalent_art_and_utc_instants(self):
        apertura_utc = datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc)
        cierre_utc = apertura_utc + timedelta(hours=1)
        ahora_art = datetime(2026, 2, 1, 3, 0, tzinfo=app.TZ_AR)

        self.assertTrue(
            app._partido_admite_pronostico(
                "pendiente",
                None,
                None,
                cierre_utc,
                ahora_art,
                apertura_utc,
            )
        )

    def test_naive_and_string_timestamps_normalize_to_art_without_crashing(self):
        ahora_naive_art = datetime(2026, 12, 18, 17, 0)
        apertura_naive_art = datetime(2026, 12, 18, 12, 0)
        cierre_utc_iso = "2026-12-18T21:00:00Z"  # 18:00 ART

        self.assertEqual(
            app._normalizar_fecha_ar(ahora_naive_art),
            datetime(2026, 12, 18, 17, 0, tzinfo=app.TZ_AR),
        )
        self.assertTrue(
            app._partido_admite_pronostico(
                "pendiente",
                None,
                None,
                cierre_utc_iso,
                ahora_naive_art,
                apertura_naive_art,
            )
        )
        self.assertFalse(
            app._partido_admite_pronostico(
                "pendiente",
                None,
                None,
                cierre_utc_iso,
                datetime(2026, 12, 18, 18, 0),  # 18:00 ART exacto -> cerrado
                apertura_naive_art,
            )
        )

    def test_weekend_13_matches_split_open_and_closed_readonly_and_block_backend_writes(self):
        import pandas as pd

        ahora_ar = datetime(2026, 12, 19, 15, 0, tzinfo=app.TZ_AR)
        apertura_utc = (ahora_ar - timedelta(days=2)).astimezone(timezone.utc)

        filas = []
        # 5 partidos cerrados (2 con pronóstico, 1 sin pronóstico, 1 en_juego, 1 finalizado)
        for idx in range(1, 6):
            cierre_utc = (ahora_ar - timedelta(hours=idx)).astimezone(timezone.utc)
            estado = "en_juego" if idx == 4 else ("finalizado" if idx == 5 else "pendiente")
            gl_real = 2 if idx == 5 else None
            gv_real = 0 if idx == 5 else None
            pred_l = 2 if idx in (1, 4, 5) else float("nan")
            pred_v = 1 if idx in (1, 4, 5) else float("nan")
            filas.append(
                {
                    "id": idx,
                    "fecha_matchday": f"Liga Argentina · Finde {idx}",
                    "fecha_apertura": apertura_utc,
                    "fecha_cierre": cierre_utc,
                    "fecha_inicio_utc": cierre_utc,
                    "equipo_local": f"Local {idx}",
                    "equipo_visitante": f"Visitante {idx}",
                    "gol_local_real": gl_real,
                    "gol_visitante_real": gv_real,
                    "estado": estado,
                    "pred_local": pred_l,
                    "pred_visitante": pred_v,
                }
            )
        # 8 partidos abiertos
        for idx in range(6, 14):
            cierre_utc = (ahora_ar + timedelta(hours=idx)).astimezone(timezone.utc)
            filas.append(
                {
                    "id": idx,
                    "fecha_matchday": f"Liga Argentina · Finde {idx}",
                    "fecha_apertura": apertura_utc,
                    "fecha_cierre": cierre_utc,
                    "fecha_inicio_utc": cierre_utc,
                    "equipo_local": f"Local {idx}",
                    "equipo_visitante": f"Visitante {idx}",
                    "gol_local_real": None,
                    "gol_visitante_real": None,
                    "estado": "pendiente",
                    "pred_local": 1 if idx == 6 else float("nan"),
                    "pred_visitante": 0 if idx == 6 else float("nan"),
                }
            )

        df = pd.DataFrame(filas)
        self.assertEqual(len(df), 13)

        abiertos = []
        cerrados = []
        for p in df.itertuples(index=False):
            gl_real = None if pd.isna(p.gol_local_real) else int(p.gol_local_real)
            gv_real = None if pd.isna(p.gol_visitante_real) else int(p.gol_visitante_real)
            if app._partido_admite_pronostico(
                str(p.estado),
                gl_real,
                gv_real,
                p.fecha_cierre,
                ahora_ar,
                p.fecha_apertura,
            ):
                abiertos.append(p)
            else:
                cerrados.append(p)

        self.assertEqual(len(abiertos), 8)
        self.assertEqual(len(cerrados), 5)
        self.assertEqual(app._partido_a_pronostico_previo(cerrados[0]), (2, 1))
        self.assertIsNone(app._partido_a_pronostico_previo(cerrados[1]))

        # Backend: intentar guardar sobre un partido cerrado debe omitirse sin escribir
        cursor = Mock()
        cursor.fetchall.return_value = [
            (1, "pendiente", None, None, apertura_utc, (ahora_ar - timedelta(hours=1)).astimezone(timezone.utc))
        ]
        with patch.object(
            app, "execute_transaction", side_effect=lambda operation: operation(cursor)
        ):
            guardados, omitidos = app._guardar_pronosticos_en_lote(
                "MatiDevPy", {1: (3, 0)}, ahora_ar=ahora_ar
            )

        self.assertEqual((guardados, omitidos), (0, 1))


if __name__ == "__main__":
    unittest.main()
