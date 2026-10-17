"""Import every ORM model so SQLAlchemy metadata (and Alembic) sees all tables."""

from app.ai.models import AIInteraction
from app.alerts.models import OrganizationAlert
from app.audit.models import AuditLog
from app.auth.models import AuthSession, AuthToken
from app.contact.models import ContactMessage, ContactReply
from app.database_connections.models import DatabaseConnection
from app.documents.models import Document
from app.embed.models import EmbedKey
from app.messaging.models import Conversation, ConversationParticipant, Message
from app.organizations.models import Organization, OrganizationMember
from app.projects.models import Project
from app.resources.models import Resource, ResourceField
from app.reviews.models import Review
from app.users.models import User

__all__ = [
    "AIInteraction",
    "AuditLog",
    "AuthSession",
    "AuthToken",
    "ContactMessage",
    "ContactReply",
    "Conversation",
    "ConversationParticipant",
    "DatabaseConnection",
    "Document",
    "EmbedKey",
    "Message",
    "Organization",
    "OrganizationAlert",
    "OrganizationMember",
    "Project",
    "Resource",
    "ResourceField",
    "Review",
    "User",
]
