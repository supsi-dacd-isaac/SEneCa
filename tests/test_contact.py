"""Contact tests run offline without sending mail or using service credentials."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import smtplib
import threading
import unittest
from unittest.mock import Mock, patch

import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from contact import service
from contact.service import Delivery, Report, Settings
from contact.ui import _component, technical_details

ROOT = Path(__file__).resolve().parents[1]
ENV = {
    "CONTACT_RECIPIENTS": "one@example.org, two@example.org,one@example.org",
    "CONTACT_SMTP_HOST": "smtp.example.org", "CONTACT_SMTP_PORT": "587",
    "CONTACT_SMTP_TLS": "starttls", "CONTACT_SMTP_SENDER": "sender@example.org",
    "CONTACT_SMTP_USERNAME": "user", "CONTACT_SMTP_PASSWORD": "sample-password",
    "RECAPTCHA_PROJECT_ID": "test-project", "RECAPTCHA_SITE_KEY": "site-id",
    "RECAPTCHA_API_KEY": "server-only", "RECAPTCHA_HOSTNAME": "test.example.org",
}
CFG = Settings.load(ENV)
NOTE = Report("info", "visitor@example.org", "Renée", "Dati del modello", "Grazie!")
PROPS = dict(valid=True, action="contact_submit", hostname="test.example.org")


def response(score=0.8, **changes):
    result = Mock(status_code=200)
    result.json.return_value = {"tokenProperties": PROPS | changes, "riskAnalysis": {"score": score}}
    return result


class ContactTests(unittest.TestCase):
    def test_config_fails_closed_and_validation(self):
        self.assertIsNone(Settings.load({}))
        for override in ({"CONTACT_SMTP_TLS": "never"}, {"CONTACT_SMTP_PORT": "x"},
                         {"RECAPTCHA_MIN_SCORE": "nan"}, {"CONTACT_SMTP_SENDER": "bad"},
                         {"RECAPTCHA_HOSTNAME": "https://example.org"}, {"RECAPTCHA_API_KEY": ""},
                         {"BUG_REPORT_RECIPIENTS": "a@example.org,evil\nBcc: other@example.org"}):
            self.assertIsNone(Settings.load(ENV | override))
        self.assertEqual(CFG.recipients, ("one@example.org", "two@example.org"))
        self.assertEqual(CFG.recipients, CFG.bugs)
        self.assertNotIn("server-only", repr(CFG))

    def test_invalid_data_never_reaches_google(self):
        with patch.object(service, "verify") as verify:
            for data in (dict(email="x@x.io\r\nBcc: a@b.ch"), dict(subject="bad\nline"),
                         dict(kind="invalid"), dict(name="a"*101), dict(message="  "),
                         dict(steps="x"*1501), dict(message="x"*4001)):
                self.assertEqual(Delivery().deliver(CFG, replace(NOTE, **data), "token", "ip"), "invalid")
            verify.assert_not_called()

    @patch("contact.service.requests.post")
    def test_only_expected_hostname_action_and_score_pass(self, post):
        post.return_value = response()
        self.assertTrue(service.verify(CFG, "token"))
        url = post.call_args.args[0]
        self.assertEqual(url, "https://recaptchaenterprise.googleapis.com/v1/projects/test-project/assessments")
        self.assertEqual(post.call_args.kwargs["json"], {
            "event": {"token": "token", "siteKey": "site-id", "expectedAction": "contact_submit"}})
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        for value in (None, "", 42, "a"*17000):
            self.assertFalse(service.verify(CFG, value))
        self.assertEqual(post.call_count, 1)
        with patch.object(service, "_send") as send:
            for result in (response(action="login"), response(hostname="other.example.org"),
                           response(valid=False), response(0.1), response(True), response("0.8"),
                           Mock(status_code=429), Mock(status_code=200, json=lambda: {})):
                post.return_value = result
                self.assertEqual(Delivery().deliver(CFG, NOTE, "token", "ip"), "captcha")
            post.side_effect = requests.Timeout()
            self.assertEqual(Delivery().deliver(CFG, NOTE, "token", "ip"), "captcha")
            send.assert_not_called()

    @patch("contact.service.smtplib.SMTP")
    @patch("contact.service.requests.post", return_value=response())
    def test_tls_private_routing_and_bug_only_details(self, post, smtp):
        cfg = Settings.load(ENV | {"BUG_REPORT_RECIPIENTS": "bugs@example.org"})
        for kind in service.SUBJECTS:
            smtp.reset_mock()
            note = replace(NOTE, kind=kind, details="scenario 1", steps="step 1", expected="result")
            self.assertEqual(Delivery().deliver(cfg, note, "token", "client"), "sent")
            client = smtp.return_value
            self.assertEqual([c[0] for c in client.method_calls], ["starttls", "login", "send_message", "close"])
            args = client.send_message.call_args
            msg = args.args[0]
            self.assertEqual(args.kwargs["to_addrs"], cfg.bugs if kind == "bug" else cfg.recipients)
            self.assertEqual(msg["From"], cfg.sender)
            self.assertEqual(msg["Reply-To"], NOTE.email)
            self.assertNotIn("one@example.org", str(msg))
            self.assertEqual("scenario 1" in msg.get_content(), kind == "bug")
            self.assertNotIn("sample-password", str(msg))
            self.assertNotIn(NOTE.email, str(post.call_args))

    @patch("contact.service.verify", return_value=True)
    @patch("contact.service.smtplib.SMTP_SSL")
    def test_smtp_retry_duplicate_and_limits(self, smtp_ssl, verify):
        sender = Delivery()
        cfg = replace(CFG, tls="ssl", port=465)
        smtp_ssl.return_value.send_message.side_effect = [smtplib.SMTPException("private"), {}, {}, {}, {}]
        for result in ("mail", "sent", "duplicate"):
            self.assertEqual(sender.deliver(cfg, NOTE, "token", "same"), result)
        for n in range(3):
            self.assertEqual(sender.deliver(cfg, replace(NOTE, subject=str(n)), "token", "same"), "sent")
        self.assertEqual(sender.deliver(cfg, replace(NOTE, subject="more"), "token", "same"), "limit")
        self.assertEqual(verify.call_count, 5)
        with patch.object(service.time, "monotonic", return_value=service.time.monotonic()+601):
            smtp_ssl.return_value.send_message.side_effect = None
            self.assertEqual(sender.deliver(cfg, NOTE, "token", "same"), "sent")

    @patch("contact.service._send")
    def test_concurrent_duplicate_is_sent_once(self, send):
        gate = threading.Barrier(2, timeout=5)
        sender = Delivery()
        with patch("contact.service.verify", side_effect=lambda *_: gate.wait() >= 0):
            with ThreadPoolExecutor(max_workers=2) as workers:
                results = list(workers.map(lambda i: sender.deliver(CFG, NOTE, "token", str(i)), range(2)))
        self.assertCountEqual(results, ["sent", "duplicate"])
        send.assert_called_once()

    def test_details_are_scoped_to_the_visible_scenario(self):
        state = {"exp_ui": {"FiT": 0.15}, "exp_FiT": 0.3, "exp_user_df": "private",
                 "pv_input_FiT": 0.5, "contact_email": "private", "secret": "private"}
        with patch("contact.ui.language", return_value="it"):
            detail = technical_details("Esplora_SURE_PySD", state)
            self.assertIn("FiT = 0.15", detail)
            self.assertIn("FiT = 0.3", detail)
            self.assertNotIn("0.5", detail)
            self.assertNotIn("private", detail)
            self.assertIn("0.5", technical_details("PV_e_Batterie", state))
            self.assertNotIn("FiT", technical_details("", state))


class ContactDialogTests(unittest.TestCase):
    def app(self):
        # Each AppTest creates its own component registry but shares Streamlit caches.
        _component.clear()
        return AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()

    def test_disabled_by_default(self):
        with patch.dict(os.environ, {"RECAPTCHA_SITE_KEY": ""}):
            app = self.app()
            self.assertFalse(app.exception)
            self.assertNotIn("open_contact", [b.key for b in app.button])

    @patch.dict(os.environ, ENV)
    def test_contact_available_when_page_stops_early(self):
        def unavailable_page():
            st.sidebar.checkbox("Scenario")
            st.warning("Data unavailable")
            st.stop()

        with patch.object(st, "navigation") as navigation:
            navigation.return_value.url_path = "PV_e_Batterie"
            navigation.return_value.run.side_effect = unavailable_page
            app = self.app()
            self.assertFalse(app.exception)
            self.assertEqual(app.warning[0].value, "Data unavailable")
            self.assertEqual(app.sidebar.button(key="open_contact").proto.type, "tertiary")
            app.sidebar.button(key="open_contact").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["contact_page"], "PV_e_Batterie")
            self.assertIsNotNone(app.text_area(key="contact_message"))

    @patch.dict(os.environ, ENV)
    def test_languages_and_error_preserve_draft(self):
        for lang, title in (("it", "Contatti e segnalazioni"), ("en", "Contact and feedback"),
                            ("fr", "Contact et signalements"), ("de", "Kontakt und Feedback")):
            app = self.app()
            app.radio(key="ui_language").set_value(lang).run()
            self.assertEqual(app.button(key="open_contact").label, title)
            app.button(key="open_contact").click().run()
            app.selectbox(key="contact_kind").set_value("bug").run()
            self.assertNotIn("contact_share", [item.key for item in app.checkbox])
            self.assertTrue(any("Home" in code.value for code in app.code))
            app.text_area(key="contact_message").set_value("draft")
            app.button(key="contact_send").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            self.assertEqual(app.text_area(key="contact_message").value, "draft")
            self.assertNotIn("contact_pending", app.session_state)

    @patch.dict(os.environ, ENV)
    @patch("contact.ui._delivery")
    @patch("contact.ui._component")
    def test_one_shot_proof_and_automatic_bug_context(self, component, delivery):
        captcha = component.return_value
        captcha.return_value = {}
        delivery.return_value.deliver.return_value = "sent"
        app = self.app()
        app.button(key="open_contact").click().run()
        app.selectbox(key="contact_kind").set_value("bug").run()
        app.text_input(key="contact_email").set_value(NOTE.email)
        app.text_input(key="contact_subject").set_value(NOTE.subject)
        app.text_area(key="contact_message").set_value("draft")
        app.button(key="contact_send").click().run()
        attempt, draft = app.session_state["contact_pending"]
        self.assertIn("Home", draft.details)
        self.assertIn(draft.details, [code.value for code in app.code])
        self.assertNotIn("server-only", str(captcha.call_args))
        captcha.return_value = {"proof": {"request": "stale", "token": "value"}}
        app.run()
        delivery.return_value.deliver.assert_not_called()
        captcha.return_value = {"proof": {"request": attempt, "token": "value"}}
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        app.run()
        delivery.return_value.deliver.assert_called_once()
        self.assertEqual(delivery.return_value.deliver.call_args.args[1].details, draft.details)

    @patch.dict(os.environ, ENV)
    def test_switching_from_bug_to_another_request_omits_details(self):
        app = self.app()
        app.button(key="open_contact").click().run()
        app.selectbox(key="contact_kind").set_value("bug").run()
        app.selectbox(key="contact_kind").set_value("suggestion").run()
        app.text_input(key="contact_email").set_value(NOTE.email)
        app.text_input(key="contact_subject").set_value(NOTE.subject)
        app.text_area(key="contact_message").set_value("draft")
        app.button(key="contact_send").click().run()
        self.assertFalse(app.exception)
        _, draft = app.session_state["contact_pending"]
        self.assertEqual(draft.kind, "suggestion")
        self.assertEqual(draft.details, "")
