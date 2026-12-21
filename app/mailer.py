"""Sends email over SMTP. All settings come from environment variables."""

import os
import smtplib
import ssl
from email.message import EmailMessage


def send_email(to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = os.environ["MAIL_FROM"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    user = os.environ.get("SMTP_USER")
    # Encrypted unless switched off for a local test inbox.
    encrypt = os.environ.get("SMTP_STARTTLS", "true").lower() != "false"
    if user and not encrypt:
        raise RuntimeError("Refusing to send the SMTP password without encryption.")

    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=15) as smtp:
        if encrypt:
            smtp.starttls(context=ssl.create_default_context())
        if user:
            smtp.login(user, os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)
