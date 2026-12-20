from email.message import EmailMessage

import aiosmtplib

from app.core.config import get_settings


async def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    """Send one email over SMTP (Mailpit locally). Phase 11 adds the outbox and retries."""
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html is not None:
        message.add_alternative(html, subtype="html")
    await aiosmtplib.send(
        message,
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_user or None,
        password=settings.smtp_password.get_secret_value() or None,
        timeout=10,
    )
