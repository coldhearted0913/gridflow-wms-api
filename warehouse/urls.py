from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    AuditorDashboardView,
    CustomTokenObtainPairView,
    LoadPalletView,
    MeView,
    ShuttleStatusView,
    UnloadPalletView,
    UserDetailView,
    UserListCreateView,
    UserResetPasswordView,
    WarehouseMapView,
    api_root,
    health_check,
)

urlpatterns = [
    path('', api_root, name='api-root'),
    path('health/', health_check, name='health-check'),
    path('api/auth/login/', CustomTokenObtainPairView.as_view(), name='token-obtain-pair'),
    path('api/auth/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('api/auth/me/', MeView.as_view(), name='auth-me'),
    path('api/warehouse/map/', WarehouseMapView.as_view(), name='warehouse-map'),
    path('api/warehouse/load/', LoadPalletView.as_view(), name='warehouse-load'),
    path('api/warehouse/unload/', UnloadPalletView.as_view(), name='warehouse-unload'),
    path('api/shuttle/', ShuttleStatusView.as_view(), name='shuttle-status'),
    path('api/auditor/dashboard/', AuditorDashboardView.as_view(), name='auditor-dashboard'),
    path('api/users/', UserListCreateView.as_view(), name='user-list-create'),
    path('api/users/<int:user_id>/', UserDetailView.as_view(), name='user-detail'),
    path('api/users/<int:user_id>/reset-password/', UserResetPasswordView.as_view(), name='user-reset-password'),
]

