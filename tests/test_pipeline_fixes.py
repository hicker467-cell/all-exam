import json
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Stub optional heavy deps if not installed in the local test environment
if "pymupdf" not in sys.modules:
    sys.modules["pymupdf"] = types.ModuleType("pymupdf")
if "playwright" not in sys.modules:
    pw_mod = types.ModuleType("playwright")
    pw_sync = types.ModuleType("playwright.sync_api")
    pw_sync.sync_playwright = MagicMock()
    pw_mod.sync_api = pw_sync
    sys.modules["playwright"] = pw_mod
    sys.modules["playwright.sync_api"] = pw_sync

import ai_parser
import content_extractor
import database
import main
import notifier


class TestNotifierFixes(unittest.TestCase):
    def test_valid_http_url(self):
        self.assertTrue(notifier._is_valid_http_url("https://example.gov.in/notice.pdf?id=1"))
        self.assertTrue(notifier._is_valid_http_url("http://scert.bihar.gov.in"))
        self.assertFalse(notifier._is_valid_http_url("/relative/notice.pdf"))
        self.assertFalse(notifier._is_valid_http_url("javascript:alert(1)"))
        self.assertFalse(notifier._is_valid_http_url("https://example.com/my notice.pdf"))
        self.assertFalse(notifier._is_valid_http_url(""))

    @patch("notifier.TELEGRAM_CHAT_ID", "12345")
    @patch("notifier.TELEGRAM_BOT_TOKEN", "fake-token")
    @patch("notifier.requests.post")
    def test_html_escape_and_invalid_button_url_and_none_dates(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"content-type": "application/json"}
        mock_resp.text = '{"ok": true}'
        mock_resp.json.return_value = {"ok": True}
        mock_post.return_value = mock_resp

        doc = {
            "source_name": "SCERT & BCST <Bihar>",
            "title": "Class 6 & 9 Result <2027>",
            "summary_hindi": "Marks >= 50% & Rank < 10",
            "has_full_details": True,
            "dates": None,
            "link": "javascript:void(0)",
        }
        ok = notifier.send_telegram_alert(doc)
        self.assertTrue(ok)
        payload = mock_post.call_args.kwargs["data"]
        text = payload["text"]
        self.assertIn("SCERT &amp; BCST &lt;Bihar&gt;", text)
        self.assertIn("Class 6 &amp; 9 Result &lt;2027&gt;", text)
        self.assertIn("Marks &gt;= 50% &amp; Rank &lt; 10", text)
        self.assertNotIn("reply_markup", payload)

    @patch("notifier.TELEGRAM_CHAT_ID", "12345")
    @patch("notifier.TELEGRAM_BOT_TOKEN", "fake-token")
    @patch("notifier.requests.post")
    def test_send_photo_caption_1024_does_not_bisect_html_tags(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"content-type": "application/json"}
        mock_resp.text = '{"ok": true}'
        mock_resp.json.return_value = {"ok": True}
        mock_post.return_value = mock_resp

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(b"fake-png")
            img_path = tf.name

        try:
            doc = {
                "source_name": "Test Board",
                "title": "NMMS 2027",
                "summary_hindi": "अ" * 1500,
                "has_full_details": True,
                "dates": {"form_last_date": "2027-01-15"},
                "link": "https://example.gov.in/notice",
            }
            ok = notifier.send_telegram_alert(doc, img_path)
            self.assertTrue(ok)
            caption = mock_post.call_args.kwargs["data"]["caption"]
            self.assertLessEqual(len(caption), 1024)
            self.assertEqual(caption.count("<b>"), caption.count("</b>"))
            self.assertEqual(caption.count("<i>"), caption.count("</i>"))
            self.assertIn("reply_markup", mock_post.call_args.kwargs["data"])
        finally:
            os.remove(img_path)


class TestDatabaseFixes(unittest.TestCase):
    def test_dedup_hash_preserves_functional_query_and_strips_tracking(self):
        h1 = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/view.php?id=101&utm_source=tg")
        h2 = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/view.php?id=102&fbclid=abc")
        h3 = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/view.php?id=101&v=99")
        self.assertNotEqual(h1, h2)
        self.assertEqual(h1, h3)

    def test_dedup_hash_handles_none_dates(self):
        h1 = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/a.pdf", None)
        h2 = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/a.pdf", {"form_last_date": None})
        self.assertEqual(h1, h2)

    @patch("database.get_db")
    def test_is_duplicate_matches_dedup_hash_or_base_hash(self, mock_get_db):
        stored = {}

        class FakeColl:
            def find_one(self, query):
                for cond in query.get("$or", []):
                    for k, v in cond.items():
                        if stored.get(k) == v:
                            return stored
                return None

        mock_db = MagicMock()
        mock_db.notifications = FakeColl()
        mock_get_db.return_value = mock_db

        temp_hash = database.generate_dedup_hash("nmms", "Notice", "https://gov.in/a.pdf")
        final_hash = database.generate_dedup_hash(
            "nmms", "Notice", "https://gov.in/a.pdf", {"form_last_date": "2027-01-15"}
        )
        self.assertNotEqual(temp_hash, final_hash)

        stored["dedup_hash"] = final_hash
        stored["base_hash"] = temp_hash

        self.assertTrue(database.is_duplicate(temp_hash))
        self.assertTrue(database.is_duplicate(final_hash))
        self.assertFalse(database.is_duplicate("nonexistent-hash"))


class TestAIParserFixes(unittest.TestCase):
    @patch("ai_parser.time.sleep")
    @patch("ai_parser.get_ai_client")
    def test_ai_fail_closed_on_error(self, mock_get_client, mock_sleep):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = RuntimeError("429 Rate limit")
        mock_get_client.return_value = mock_client

        res = ai_parser.analyze_notice("NMMS 2027", "Last date 2027-01-15", "SCERT")
        self.assertFalse(res["is_target_exam"])
        self.assertFalse(res["is_active_future_event"])
        self.assertEqual(mock_sleep.call_count, 2)

    @patch("ai_parser.time.sleep")
    @patch("ai_parser.get_ai_client")
    def test_ai_429_falls_back_to_secondary_model(self, mock_get_client, mock_sleep):
        mock_client = MagicMock()
        ok_resp = MagicMock()
        ok_resp.choices = [
            MagicMock(
                message=MagicMock(
                    content=json.dumps({
                        "is_target_exam": True,
                        "is_active_future_event": True,
                        "alert_type": "LIVE_UPDATE",
                        "has_full_details": False,
                        "dates": {},
                        "summary_hindi": "",
                    })
                )
            )
        ]
        mock_client.chat.completions.create.side_effect = [
            RuntimeError("429 rate_limit_exceeded"),
            ok_resp,
        ]
        mock_get_client.return_value = mock_client

        res = ai_parser.analyze_notice("AISSEE-2027", "AISSEE-2027", "NTA")
        self.assertTrue(res["is_target_exam"])
        self.assertTrue(res["is_active_future_event"])
        mock_sleep.assert_not_called()
        self.assertEqual(
            mock_client.chat.completions.create.call_args_list[1].kwargs["model"],
            "openai/gpt-oss-20b",
        )

    @patch("ai_parser.time.sleep")
    @patch("ai_parser.get_ai_client")
    def test_ai_404_model_not_found_falls_back_without_sleeping(self, mock_get_client, mock_sleep):
        mock_client = MagicMock()
        ok_resp = MagicMock()
        ok_resp.choices = [
            MagicMock(
                message=MagicMock(
                    content=json.dumps({
                        "is_target_exam": True,
                        "is_active_future_event": True,
                        "alert_type": "LIVE_UPDATE",
                        "has_full_details": False,
                        "dates": {},
                        "summary_hindi": "",
                    })
                )
            )
        ]
        mock_client.chat.completions.create.side_effect = [
            RuntimeError("429 rate_limit_exceeded"),
            RuntimeError("404 model_not_found"),
            ok_resp,
        ]
        mock_get_client.return_value = mock_client

        res = ai_parser.analyze_notice("C.V. Raman 2027", "C.V. Raman 2027", "BCST")
        self.assertTrue(res["is_target_exam"])
        self.assertTrue(res["is_active_future_event"])
        mock_sleep.assert_not_called()
        self.assertEqual(
            mock_client.chat.completions.create.call_args_list[2].kwargs["model"],
            "qwen/qwen3.8-27b",
        )

    @patch("ai_parser.get_ai_client")
    def test_ai_keeps_short_extra_details(self, mock_get_client):
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.choices = [
            MagicMock(
                message=MagicMock(
                    content=json.dumps({
                        "is_target_exam": True,
                        "is_active_future_event": True,
                        "alert_type": "LIVE_UPDATE",
                        "has_full_details": True,
                        "rejection_reason": "",
                        "academic_year": "2026-2027",
                        "dates": {"form_last_date": "2027-01-15"},
                        "summary_hindi": "अंतिम तिथि 15 जनवरी 2027 है।",
                    })
                )
            )
        ]
        mock_client.chat.completions.create.return_value = mock_resp
        mock_get_client.return_value = mock_client

        res = ai_parser.analyze_notice("NMMS Bihar 2027", "NMMS Bihar 2027 Last Date: 15 Jan", "SCERT")
        self.assertTrue(res["has_full_details"])
        self.assertEqual(res["summary_hindi"], "अंतिम तिथि 15 जनवरी 2027 है।")


class TestContentExtractorFixes(unittest.TestCase):
    @patch("content_extractor.requests.get")
    def test_extract_content_skips_fragment_file_urls(self, mock_get):
        res = content_extractor.extract_content_from_link(
            "https://state.bihar.gov.in/dst/CitizenHome.html#file=Notice_2027.pdf"
        )
        self.assertEqual(res, "")
        mock_get.assert_not_called()


class TestMainPipelineFixes(unittest.TestCase):
    def test_validate_allows_two_word_exam_titles_and_fails_closed(self):
        ai_ok = {"is_target_exam": True, "is_active_future_event": True}
        self.assertTrue(main.validate_date_and_relevance({"title": "NMMS Result"}, ai_ok)[0])
        self.assertTrue(main.validate_date_and_relevance({"title": "BSEB Matric"}, ai_ok)[0])
        self.assertFalse(main.validate_date_and_relevance({"title": "Click Here"}, ai_ok)[0])
        self.assertFalse(main.validate_date_and_relevance({"title": "NMMS Result 2027"}, {})[0])

    def test_sanitize_dates(self):
        cleaned = main._sanitize_dates({
            "form_start_date": "2027-01-01",
            "form_last_date": "TBD",
            "admit_card_date": None,
            "exam_date": "2027-02-15",
        })
        self.assertEqual(cleaned, {"form_start_date": "2027-01-01", "exam_date": "2027-02-15"})

    @patch("main.save_notification")
    @patch("main.send_telegram_alert")
    @patch("main.capture_screenshot", return_value=None)
    @patch("main.analyze_notice")
    @patch("main.extract_content_from_link", return_value="Last date 2027-01-15 for NMMS Class 8")
    @patch("main.is_duplicate", return_value=False)
    def test_process_notice_saves_only_after_telegram_success(
        self, _dup, _ext, mock_ai, _ss, mock_tg, mock_save
    ):
        mock_ai.return_value = {
            "is_target_exam": True,
            "is_active_future_event": True,
            "alert_type": "LIVE_UPDATE",
            "has_full_details": True,
            "dates": {"form_last_date": "2027-01-15"},
            "summary_hindi": "अंतिम तिथि 15 जनवरी 2027",
        }
        item = {"exam_id": "nmms", "title": "NMMS 2027 Notice", "link": "https://gov.in/nmms", "source_name": "SCERT"}

        mock_tg.return_value = False
        self.assertFalse(main.process_notice(item))
        mock_save.assert_not_called()

        mock_tg.return_value = True
        mock_save.return_value = True
        self.assertTrue(main.process_notice(item))
        mock_save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
