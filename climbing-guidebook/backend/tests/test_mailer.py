import smtplib
from email import policy
from email.parser import BytesParser

import pytest

from app.services import mailer
from app.services.mailer import send_email_sync


@pytest.mark.parametrize(
    ("smtp_from", "expected_address"),
    [
        ("sender@example.com", "sender@example.com"),
        ("Old name <sender@example.com>", "sender@example.com"),
        ("", "login@example.com"),
    ],
)
def test_sender_name_does_not_change_smtp_envelope(monkeypatch, smtp_from, expected_address):
    sent = []

    class FakeSMTP(smtplib.SMTP):
        def __init__(self, *args, **kwargs):
            pass

        def __exit__(self, *args):
            pass

        def login(self, user, password):
            assert user == "login@example.com"

        def ehlo_or_helo_if_needed(self):
            pass

        def sendmail(self, from_addr, to_addrs, msg, *args, **kwargs):
            sent.append((from_addr, to_addrs, BytesParser(policy=policy.default).parsebytes(msg)))

    monkeypatch.setattr(mailer.settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(mailer.settings, "smtp_user", "login@example.com")
    monkeypatch.setattr(mailer.settings, "smtp_from", smtp_from)
    monkeypatch.setattr(mailer.settings, "smtp_security", "ssl")
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)

    # The autouse outbox mocks the module attribute; exercise the real SMTP formatting here.
    send_email_sync("recipient@example.com", "Восстановление пароля", "Тестовое письмо")

    [(envelope_from, recipients, message)] = sent
    assert envelope_from == expected_address
    assert recipients == ["recipient@example.com"]
    assert str(message["From"]) == f"support 6a9a <{expected_address}>"
