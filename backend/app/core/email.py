"""Outbound email.

Development uses Mailpit (SMTP on port 1025, web UI on 8025) from Docker Compose, so
verification and reset links are delivered to a real inbox and never written to logs.
"""

from collections.abc import Sequence
from email.message import EmailMessage

import aiosmtplib

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


async def send_email(
    to: str,
    subject: str,
    body: str,
    attachments: Sequence[tuple[str, bytes, str]] = (),
) -> bool:
    """Send a plain-text email; ``attachments`` are (filename, content, media type)."""
    settings = get_settings()
    if settings.email_backend == "disabled":
        logger.info("email_skipped", reason="backend_disabled", subject=subject)
        return False
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    for filename, content, media in attachments:
        maintype, _, subtype = media.split(";")[0].partition("/")
        message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            start_tls=settings.smtp_use_tls,
            timeout=10,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        # Delivery failures must not reveal account existence or break the request.
        logger.warning("email_send_failed", subject=subject, error=type(exc).__name__)
        return False
    return True
