from fastapi import APIRouter

from app.ai.admin_router import router as ai_review_router
from app.ai.catalog_router import admin_router as ai_models_admin_router
from app.ai.catalog_router import org_router as ai_models_org_router
from app.ai.conversations_router import router as ai_conversations_router
from app.ai.model_admin import router as ai_model_router
from app.ai.router import router as ai_router
from app.ai.router import status_router as ai_status_router
from app.ai.usage_router import admin_router as ai_usage_admin_router
from app.ai.usage_router import org_router as ai_usage_org_router
from app.alerts.router import router as alerts_router
from app.analytics.router import router as analytics_router
from app.approvals.router import router as approvals_router
from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.contact.admin_router import router as contact_inbox_router
from app.contact.router import router as contact_router
from app.data_alerts.router import router as data_alerts_router
from app.database_connections.router import router as connections_router
from app.documents.admin_router import router as documents_admin_router
from app.documents.router import router as documents_router
from app.embed.admin_router import router as embed_billing_router
from app.embed.router import ai_router as embed_ai_router
from app.embed.router import manage_router as embed_manage_router
from app.embed.router import public_router as embed_public_router
from app.embed.router import records_router as embed_records_router
from app.health.router import router as health_router
from app.insights.router import router as insights_router
from app.messaging.router import router as messaging_router
from app.monitoring.router import router as monitoring_router
from app.organizations.router import router as organizations_router
from app.plans.router import router as plans_router
from app.platform_admin.router import router as platform_admin_router
from app.projects.router import router as projects_router
from app.records.router import router as records_router
from app.resources.router import router as resources_router
from app.reviews.router import router as reviews_router
from app.saved_views.router import org_router as saved_views_org_router
from app.saved_views.router import router as saved_views_router
from app.scheduled_reports.router import router as scheduled_reports_router
from app.user_history.router import router as user_history_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(contact_router)
api_router.include_router(contact_inbox_router)
api_router.include_router(organizations_router)
api_router.include_router(plans_router)
api_router.include_router(projects_router)
api_router.include_router(audit_router)
api_router.include_router(connections_router)
api_router.include_router(resources_router)
api_router.include_router(records_router)
api_router.include_router(data_alerts_router)
api_router.include_router(saved_views_router)
api_router.include_router(saved_views_org_router)
api_router.include_router(scheduled_reports_router)
api_router.include_router(approvals_router)
api_router.include_router(ai_models_org_router)
api_router.include_router(ai_models_admin_router)
api_router.include_router(ai_router)
api_router.include_router(ai_status_router)
api_router.include_router(ai_model_router)
api_router.include_router(ai_review_router)
api_router.include_router(ai_usage_admin_router)
api_router.include_router(ai_usage_org_router)
api_router.include_router(monitoring_router)
api_router.include_router(analytics_router)
api_router.include_router(insights_router)
api_router.include_router(platform_admin_router)
api_router.include_router(alerts_router)
api_router.include_router(documents_router)
api_router.include_router(reviews_router)
api_router.include_router(documents_admin_router)
api_router.include_router(ai_conversations_router)
api_router.include_router(user_history_router)
api_router.include_router(messaging_router)
api_router.include_router(embed_manage_router)
api_router.include_router(embed_billing_router)
api_router.include_router(embed_public_router)
api_router.include_router(embed_records_router)
api_router.include_router(embed_ai_router)
