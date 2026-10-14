from fastapi import APIRouter

from app.analytics.router import router as analytics_router
from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.contact.router import router as contact_router
from app.database_connections.router import router as connections_router
from app.health.router import router as health_router
from app.messaging.router import router as messaging_router
from app.monitoring.router import router as monitoring_router
from app.organizations.router import router as organizations_router
from app.platform_admin.router import router as platform_admin_router
from app.projects.router import router as projects_router
from app.records.router import router as records_router
from app.resources.router import router as resources_router
from app.user_history.router import router as user_history_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(contact_router)
api_router.include_router(organizations_router)
api_router.include_router(projects_router)
api_router.include_router(audit_router)
api_router.include_router(connections_router)
api_router.include_router(resources_router)
api_router.include_router(records_router)
api_router.include_router(monitoring_router)
api_router.include_router(analytics_router)
api_router.include_router(platform_admin_router)
api_router.include_router(user_history_router)
api_router.include_router(messaging_router)
