"""Public contact form.

Unauthenticated, so it is rate limited per client IP and protected by a honeypot field.
Messages are stored for the super admin's inbox (``app.contact.admin_router``), the
team is notified at ``CONTACT_EMAIL``, and the sender gets a fixed-text
acknowledgment (no user content is echoed, so the form cannot relay spam). Logs only
carry the topic.
"""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.contact.models import ContactMessage
from app.contact.schemas import ContactAccepted, ContactRequest
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.email import send_email
from app.core.logging import get_logger
from app.core.rate_limit import enforce_rate_limit

logger = get_logger(__name__)

router = APIRouter(prefix="/contact", tags=["contact"])

ACKNOWLEDGMENT = """Hello,

Thank you for contacting AAP. We received your message and a member of our team will
reply to this address, usually within two business days.

If you did not send this message, you can ignore this email.

— The AAP team
"""


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ContactAccepted)
async def submit_contact(
    payload: ContactRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> ContactAccepted:
    settings = get_settings()
    client = get_client_info(request)
    await enforce_rate_limit(
        "contact", client.ip or "unknown", settings.rate_limit_contact_per_hour, 3600
    )
    if payload.website:
        # Same answer as a real submission, so bots learn nothing.
        logger.info("contact_honeypot_triggered")
        return ContactAccepted()

    db.add(
        ContactMessage(
            name=payload.name,
            email=str(payload.email),
            company=payload.company,
            topic=payload.topic,
            message=payload.message,
        )
    )
    await db.commit()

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
    await send_email(str(payload.email), "We received your message — AAP", ACKNOWLEDGMENT)
    logger.info("contact_message_received", topic=payload.topic)
    return ContactAccepted()
