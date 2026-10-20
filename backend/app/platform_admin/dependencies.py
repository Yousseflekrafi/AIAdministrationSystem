from collections.abc import Awaitable, Callable

from fastapi import Depends

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.config import get_settings
from app.core.exceptions import PermissionDeniedError
from app.permissions.platform import PlatformPermission, has_platform_permission


def require_platform(permission: PlatformPermission) -> Callable[..., Awaitable[CurrentUser]]:
    """Platform staff only. Customer roles never grant access to the back office."""

    async def dependency(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not has_platform_permission(current.user.platform_role, permission):
            raise PermissionDeniedError()
        if get_settings().platform_require_two_factor and not current.user.two_factor_enabled:
            raise PermissionDeniedError(
                "The back office requires two-factor authentication. Turn it on in your account.",
                code="TWO_FACTOR_REQUIRED",
            )
        return current

    return dependency
