"""Import every ORM model so SQLAlchemy metadata (and Alembic) sees all tables."""

from app.ai.catalog_models import AIModel
from app.ai.models import AIInteraction, AIUsageDaily
from app.alerts.models import OrganizationAlert
from app.approvals.models import ChangeRequest
from app.audit.models import AuditLog
from app.auth.models import AuthSession, AuthToken, RecoveryCode
from app.contact.models import ContactMessage, ContactReply
from app.data_alerts.models import DataAlert
from app.database_connections.models import DatabaseConnection
from app.documents.models import Document
from app.embed.models import EmbedKey
from app.messaging.models import Conversation, ConversationParticipant, Message
from app.organizations.models import Organization, OrganizationMember
from app.projects.models import Project
from app.resources.models import Resource, ResourceField
from app.reviews.models import Review
from app.saved_views.models import SavedView
from app.scheduled_reports.models import ScheduledReport
from app.users.models import User

__all__ = [
    "AIInteraction",
    "AIModel",
    "AIUsageDaily",
    "AuditLog",
    "AuthSession",
    "AuthToken",
    "ChangeRequest",
    "ContactMessage",
    "ContactReply",
    "Conversation",
    "ConversationParticipant",
    "DataAlert",
    "DatabaseConnection",
    "Document",
    "EmbedKey",
    "Message",
    "Organization",
    "OrganizationAlert",
    "OrganizationMember",
    "Project",
    "RecoveryCode",
    "Resource",
    "ResourceField",
    "Review",
    "SavedView",
    "ScheduledReport",
    "User",
]
