"""Public contact form.

Unauthenticated, so it is rate limited per client IP and protected by a honeypot field.
The message is emailed to ``CONTACT_EMAIL`` and never stored or logged; logs only carry
the topic.
"""

from fastapi import APIRouter, Request, status

from app.contact.schemas import ContactAccepted, ContactRequest
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.email import send_email
from app.core.logging import get_logger
from app.core.rate_limit import enforce_rate_limit

logger = get_logger(__name__)

router = APIRouter(prefix="/contact", tags=["contact"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ContactAccepted)
async def submit_contact(payload: ContactRequest, request: Request) -> ContactAccepted:
    settings = get_settings()
    client = get_client_info(request)
    await enforce_rate_limit(
        "contact", client.ip or "unknown", settings.rate_limit_contact_per_hour, 3600
    )
    if payload.website:
        # Same answer as a real submission, so bots learn nothing.
        logger.info("contact_honeypot_triggered")
        return ContactAccepted()

    body = "\n".join(
        [
            f"From: {payload.name} <{payload.email}>",
            f"Company: {payload.company or '-'}",
            f"Topic: {payload.topic}",
            "",
            payload.message,
        ]
    )
    await send_email(settings.contact_email, f"[AAP contact] {payload.topic}: {payload.name}", body)
    logger.info("contact_message_received", topic=payload.topic)
    return ContactAccepted()
