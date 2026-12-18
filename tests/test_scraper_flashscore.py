import unittest
from unittest.mock import Mock, patch

import requests

import app
import scraper_flashscore as scraper


HTML_CON_PARTIDO = """
<script type="application/json">
{"events":[{"home":{"name":"Boca"},"away":{"name":"River"},
 "league":"Liga Argentina","startTime":"2026-12-20T21:00:00Z",
 "status":"scheduled"}]}
</script>
"""


class FlashscoreScraperTests(unittest.TestCase):
    def test_extracts_embedded_event_and_reports_counts(self):
        response = Mock(status_code=200, text=HTML_CON_PARTIDO)
        with patch.object(scraper.requests, "get", return_value=response):
            resultado = scraper.obtener_partidos_del_dia()

        self.assertEqual(resultado.total_encontrado, 1)
        self.assertEqual(resultado.total_valido, 1)
        self.assertEqual(resultado.partidos[0].equipo_local, "Boca")
        self.assertIn("Encontrados: 1", resultado.diagnostico)

    def test_empty_or_unrecognized_html_returns_actionable_diagnostic(self):
        response = Mock(status_code=200, text="<html><body>Challenge</body></html>")
        with patch.object(scraper.requests, "get", return_value=response):
            resultado = scraper.obtener_partidos_del_dia()

        self.assertEqual(resultado.partidos, [])
        self.assertEqual(resultado.total_encontrado, 0)
        self.assertIn("no se detectaron partidos", resultado.diagnostico)
        self.assertIn("contenido dinámico", resultado.diagnostico)

    def test_malformed_embedded_json_is_reported_without_raising(self):
        html = '<script type="application/json">{"events": [}</script>'
        response = Mock(status_code=200, text=html)
        with patch.object(scraper.requests, "get", return_value=response):
            resultado = scraper.obtener_partidos_del_dia()

        self.assertEqual(resultado.partidos, [])
        self.assertIn("JSON embebido inválido", resultado.diagnostico)

    def test_http_and_timeout_failures_return_diagnostics(self):
        response = Mock(status_code=403, text="")
        with patch.object(scraper.requests, "get", return_value=response):
            http_result = scraper.obtener_partidos_del_dia()

        with (
            patch.object(
                scraper.requests,
                "get",
                side_effect=requests.Timeout("timed out"),
            ) as get,
            patch.object(scraper.time, "sleep"),
        ):
            timeout_result = scraper.obtener_partidos_del_dia()

        self.assertIn("HTTP 403", http_result.errores[0])
        self.assertIn("Timeout", timeout_result.errores[0])
        self.assertEqual(get.call_count, scraper.MAX_RETRIES + 1)

    def test_empty_sync_does_not_call_upsert_or_touch_database(self):
        resultado = scraper.ResultadoScraping(
            diagnostico="Encontrados: 0 | Válidos tras filtros: 0."
        )
        with (
            patch.object(app, "obtener_partidos_del_dia", return_value=resultado),
            patch.object(app, "_upsert_partidos_flashscore") as upsert,
        ):
            stats = app.sincronizar_flashscore()

        upsert.assert_not_called()
        self.assertEqual(stats["creados"], 0)
        self.assertEqual(stats["actualizados"], 0)
        self.assertEqual(stats["total_valido"], 0)
        self.assertIn("Encontrados: 0", stats["diagnostico"])

    def test_flashscore_id_stays_within_postgres_signed_bigint_range(self):
        pg_bigint_max = (1 << 63) - 1
        # Probar varias claves (incluyendo hashes cuyo primer bit es 1)
        for i in range(50):
            pid = app._clave_flashscore_a_id(f"fs__clave_prueba_{i}")
            self.assertGreaterEqual(pid, app.FLASHSCORE_ID_OFFSET)
            self.assertLessEqual(pid, pg_bigint_max)

    def test_automatic_flashscore_sync_is_disabled_by_default(self):
        with (
            patch.object(app, "FLASHSCORE_AUTO_SYNC", False),
            patch.object(app, "sincronizar_flashscore") as sync,
        ):
            app.auto_sincronizar_flashscore_con_throttle()

        sync.assert_not_called()


if __name__ == "__main__":
    unittest.main()
