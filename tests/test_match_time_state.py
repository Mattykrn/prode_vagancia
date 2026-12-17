import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import app


class MatchTimeAndStateTests(unittest.TestCase):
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

    def test_prediction_deadline_is_inclusive_until_exact_close(self):
        cierre = datetime(2026, 2, 1, 6, 0, tzinfo=timezone.utc)
        partido = ("pendiente", None, None, cierre)

        self.assertTrue(
            app._partido_admite_pronostico(
                *partido, ahora_ar=cierre - timedelta(microseconds=1)
            )
        )
        self.assertTrue(app._partido_admite_pronostico(*partido, ahora_ar=cierre))
        self.assertFalse(
            app._partido_admite_pronostico(
                *partido, ahora_ar=cierre + timedelta(microseconds=1)
            )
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


if __name__ == "__main__":
    unittest.main()
