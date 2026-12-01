from rest_framework.permissions import BasePermission
from .models import User


class IsActiveAuthenticated(BasePermission):
    """Allow access only to authenticated, active users."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsAdminRole(BasePermission):
    """Allow access only to active users with the admin role."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.Role.ADMIN
        )


class IsTechnicianOrAdmin(BasePermission):
    """Allow stock operations only to technicians and admins."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in (User.Role.TECHNICIAN, User.Role.ADMIN)
        )


class IsAuditorOrAdmin(BasePermission):
    """Allow auditor dashboard access only to auditors and admins."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in (User.Role.AUDITOR, User.Role.ADMIN)
        )

