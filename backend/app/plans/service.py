"""Plans and their limits (Starter, Team, Enterprise), enforced by the server.

Limits apply when something is added: existing members, tables or keys are never
removed when a plan changes, but nothing new can be added past the limit. ``None``
means unlimited. Online payment comes later; the super admin changes plans.
"""

import enum
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.exceptions import PermissionDeniedError
from app.database_connections.models import DatabaseConnection
from app.embed.models import EmbedKey
from app.organizations.models import Organization, OrganizationMember
from app.projects.models import Project
from app.resources.models import Resource


class Plan(enum.StrEnum):
    STARTER = "starter"
    TEAM = "team"
    ENTERPRISE = "enterprise"


@dataclass(frozen=True)
class Limits:
    members: int | None
    projects: int | None
    connections: int | None
    resources: int | None
    ai_questions_per_month: int | None
    embed_keys: int | None


PLAN_LIMITS: dict[Plan, Limits] = {
    Plan.STARTER: Limits(
        members=3, projects=1, connections=1, resources=10, ai_questions_per_month=100, embed_keys=1
    ),
    Plan.TEAM: Limits(
        members=25,
        projects=5,
        connections=5,
        resources=100,
        ai_questions_per_month=2000,
        embed_keys=10,
    ),
    Plan.ENTERPRISE: Limits(
        members=None,
        projects=None,
        connections=None,
        resources=None,
        ai_questions_per_month=None,
        embed_keys=None,
    ),
}

LIMIT_NAMES = tuple(asdict(PLAN_LIMITS[Plan.STARTER]))


class PlanLimitError(PermissionDeniedError):
    code = "PLAN_LIMIT_REACHED"

    def __init__(self, plan: Plan, what: str, limit: int) -> None:
        super().__init__(
            f"The {plan.value.capitalize()} plan allows {limit} {what.replace('_', ' ')}. "
            "Upgrade the plan to add more.",
            details=[{"field": what, "message": str(limit)}],
        )


def limits_for(org: Organization) -> Limits:
    return PLAN_LIMITS[Plan(org.plan)]


async def count(db: AsyncSession, org: Organization, what: str) -> int:
    """Current usage of one limit."""
    if what == "members":
        stmt = select(func.count(OrganizationMember.id)).where(
            OrganizationMember.organization_id == org.id
        )
    elif what == "projects":
        stmt = select(func.count(Project.id)).where(Project.organization_id == org.id)
    elif what == "connections":
        stmt = (
            select(func.count(DatabaseConnection.id))
            .join(Project, Project.id == DatabaseConnection.project_id)
            .where(Project.organization_id == org.id)
        )
    elif what == "resources":
        stmt = (
            select(func.count(Resource.id))
            .join(Project, Project.id == Resource.project_id)
            .where(Project.organization_id == org.id)
        )
    elif what == "embed_keys":
        stmt = select(func.count(EmbedKey.id)).where(
            EmbedKey.organization_id == org.id, EmbedKey.revoked_at.is_(None)
        )
    elif what == "ai_questions_per_month":
        today = utcnow().date()
        stmt = select(func.coalesce(func.sum(AIUsageDaily.questions), 0)).where(
            AIUsageDaily.organization_id == org.id,
            AIUsageDaily.day >= today.replace(day=1),
        )
    else:  # pragma: no cover - programming error
        raise ValueError(what)
    return int(await db.scalar(stmt) or 0)


async def usage(db: AsyncSession, org: Organization) -> dict[str, int]:
    return {name: await count(db, org, name) for name in LIMIT_NAMES}


async def enforce(db: AsyncSession, org: Organization, what: str) -> None:
    """Refuse adding one more ``what`` when the plan's limit is reached."""
    if not get_settings().plans_enforced:
        return
    limit = getattr(limits_for(org), what)
    if limit is not None and await count(db, org, what) >= limit:
        raise PlanLimitError(Plan(org.plan), what, limit)
