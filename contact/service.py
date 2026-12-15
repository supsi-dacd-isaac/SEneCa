"""Server-only checks and delivery for the optional contact dialog."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from hashlib import sha256
import os
import re
import smtplib
import ssl
from threading import Lock
import time

import requests

ACTION = "contact_submit"
SUBJECTS = {"info": "Info", "bug": "BUG", "suggestion": "Suggerimento", "other": "Altro"}
_ADDRESS = re.compile(
    r"[a-zA-Z0-9_+%~-]+(?:\.[a-zA-Z0-9_+%~-]+)*@"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}"
)


def valid_email(value: str) -> bool:
    return len(value) <= 254 and len(value.split("@")[0]) <= 64 and bool(_ADDRESS.fullmatch(value))


def _recipients(value: str) -> tuple[str, ...]:
    addresses = tuple(dict.fromkeys(item.strip() for item in value.split(",")))
    if not all(map(valid_email, addresses)):
        raise ValueError("Invalid recipient list")
    return addresses


@dataclass(frozen=True, repr=False)
class Settings:
    recipients: tuple[str, ...]
    bugs: tuple[str, ...]
    host: str
    port: int
    tls: str
    sender: str
    username: str
    password: str
    project: str
    site_key: str
    api_key: str
    hostname: str
    threshold: float

    @classmethod
    def load(cls, env=None) -> Settings | None:
        """An incomplete configuration disables the feature, never the simulator."""
        env = os.environ if env is None else env
        try:
            recipients = _recipients(env["CONTACT_RECIPIENTS"])
            bugs = env.get("BUG_REPORT_RECIPIENTS", "").strip()
            config = cls(
                recipients, _recipients(bugs) if bugs else recipients,
                env["CONTACT_SMTP_HOST"], int(env["CONTACT_SMTP_PORT"]),
                env["CONTACT_SMTP_TLS"].lower(), env["CONTACT_SMTP_SENDER"],
                env["CONTACT_SMTP_USERNAME"], env["CONTACT_SMTP_PASSWORD"],
                env["RECAPTCHA_PROJECT_ID"], env["RECAPTCHA_SITE_KEY"],
                env["RECAPTCHA_API_KEY"], env["RECAPTCHA_HOSTNAME"].lower(),
                float(env.get("RECAPTCHA_MIN_SCORE", "0.5")),
            )
        except (KeyError, ValueError):
            return None
        if (not all((config.host, config.username, config.password, config.site_key, config.api_key))
                or not valid_email(config.sender) or not 1 <= config.port <= 65535
                or config.tls not in ("starttls", "ssl")
                or not re.fullmatch(r"[a-z0-9-]+", config.project)
                or not re.fullmatch(r"[a-z0-9.-]+", config.hostname)
                or not 0 < config.threshold <= 1):
            return None
        return config


@dataclass(frozen=True, repr=False)
class Report:
    kind: str
    email: str
    name: str
    subject: str
    message: str
    steps: str = ""
    expected: str = ""
    details: str = ""

    def valid(self) -> bool:
        return (self.kind in SUBJECTS and valid_email(self.email)
                and 0 < len(self.subject.strip()) and len(self.subject) <= 140
                and 0 < len(self.message.strip()) and len(self.message) <= 4000
                and self.subject.isprintable() and len(self.name) <= 100
                and (not self.name or self.name.isprintable())
                and len(self.steps) <= 1500 and len(self.expected) <= 1000
                and not any("\x00" in s for s in (self.message, self.steps, self.expected)))

    def fingerprint(self) -> bytes:
        content = (self.kind, self.email.casefold(), self.subject, self.message, self.steps, self.expected)
        return sha256(repr(content).encode()).digest()


def verify(settings: Settings, token: str) -> bool:
    if not isinstance(token, str) or not 1 <= len(token) <= 16384:
        return False
    try:
        # Never include the API key in URLs, logs or client-side component data.
        response = requests.post(
            f"https://recaptchaenterprise.googleapis.com/v1/projects/{settings.project}/assessments",
            headers={"X-Goog-Api-Key": settings.api_key},
            json={"event": {"token": token, "siteKey": settings.site_key, "expectedAction": ACTION}},
            allow_redirects=False, timeout=(3, 7),
        )
        if response.status_code != 200:
            return False
        assessment = response.json()
        props = assessment["tokenProperties"]
        score = assessment["riskAnalysis"]["score"]
        return (props["valid"] is True and props["action"] == ACTION
                and props["hostname"] == settings.hostname
                and type(score) in (float, int) and settings.threshold <= score <= 1)
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return False


def _send(settings: Settings, report: Report) -> None:
    targets = settings.bugs if report.kind == "bug" else settings.recipients
    msg = EmailMessage()
    msg["From"] = settings.sender
    msg["To"] = "undisclosed-recipients:;"
    msg["Reply-To"] = report.email
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=settings.sender.split("@")[1])
    msg["Subject"] = f"[SEneCa][{SUBJECTS[report.kind]}] {report.subject}"
    body = [f"{report.name} <{report.email}>".strip(), report.message]
    if report.kind == "bug":
        if report.steps:
            body.append(f"Passi per riprodurre il problema\n{report.steps}")
        if report.expected:
            body.append(f"Risultato atteso\n{report.expected}")
        if report.details:
            body.append(f"Dettagli tecnici condivisi\n{report.details}")
    msg.set_content("\n\n".join(body))
    context = ssl.create_default_context()
    if settings.tls == "ssl":
        smtp = smtplib.SMTP_SSL(settings.host, settings.port, context=context, timeout=10)
    else:
        smtp = smtplib.SMTP(settings.host, settings.port, timeout=10)
    try:
        if settings.tls == "starttls":
            smtp.starttls(context=context)
        smtp.login(settings.username, settings.password)
        smtp.send_message(msg, from_addr=settings.sender, to_addrs=targets)
    finally:
        # A failed QUIT after DATA was accepted must not cause a second send.
        smtp.close()


class Delivery:
    """Bounded, process-wide anti-abuse state. Keep only digests and monotonic time."""

    def __init__(self):
        self._lock = Lock()
        self._attempts = deque()
        self._sent = {}

    def deliver(self, settings: Settings, report: Report, token: str, source: str) -> str:
        if not report.valid():
            return "invalid"
        client = sha256(source.encode()).digest()
        fingerprint = report.fingerprint()
        with self._lock:
            now = time.monotonic()
            while self._attempts and now - self._attempts[0][0] >= 600:
                self._attempts.popleft()
            self._sent = {k: t for k, t in self._sent.items() if now - t < 600}
            if fingerprint in self._sent:
                return "duplicate"
            if len(self._attempts) >= 60 or sum(c == client for _, c in self._attempts) >= 5:
                return "limit"
            self._attempts.append((now, client))
        if not verify(settings, token):
            return "captcha"
        with self._lock:
            if fingerprint in self._sent:
                return "duplicate"
            self._sent[fingerprint] = time.monotonic()
        try:
            _send(settings, report)
        except (OSError, smtplib.SMTPException, ValueError):
            with self._lock:
                self._sent.pop(fingerprint, None)
            return "mail"
        return "sent"
