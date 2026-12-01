from datetime import timedelta

from django.db import connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import DailyOccupancySnapshot, Location, MovementLog, Pallet, Shuttle, User
from .permissions import (
    IsActiveAuthenticated,
    IsAdminRole,
    IsAuditorOrAdmin,
    IsTechnicianOrAdmin,
)
from .serializers import (
    CustomTokenObtainPairSerializer,
    LocationSerializer,
    LoadPalletSerializer,
    MovementLogSerializer,
    PalletSerializer,
    PasswordResetSerializer,
    ShuttleSerializer,
    UnloadPalletSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)


@api_view(['GET'])
@permission_classes([AllowAny])
def api_root(request):
    return Response(
        {'service': 'GridFlow WMS API', 'status': 'ok', 'health': '/health/'},
        status=status.HTTP_200_OK,
    )


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    return Response({'status': 'ok'}, status=status.HTTP_200_OK)


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


class MeView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class WarehouseMapView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        locations = Location.objects.select_related(
            'current_pallet', 'current_pallet__loaded_by'
        ).all()
        storage_locations = [
            loc for loc in locations if loc.location_type == Location.LocationType.STORAGE
        ]
        occupied_count = sum(
            1
            for loc in storage_locations
            if getattr(loc, 'current_pallet', None) is not None
            and loc.current_pallet.status == Pallet.Status.STORED
        )
        total_storage = len(storage_locations)
        free_count = total_storage - occupied_count

        return Response(
            {
                'locations': LocationSerializer(locations, many=True).data,
                'summary': {
                    'total_storage': total_storage,
                    'occupied_count': occupied_count,
                    'free_count': free_count,
                },
                'server_time': timezone.now().isoformat(),
            }
        )


class LoadPalletView(APIView):
    permission_classes = [IsTechnicianOrAdmin]

    def post(self, request):
        serializer = LoadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            location = Location.objects.select_for_update().get(
                code=data['destination_location']
            )
            if location.location_type == Location.LocationType.TRANSFER:
                return Response(
                    {'detail': 'A1 is the transfer point and cannot store pallets.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if hasattr(location, 'current_pallet') and location.current_pallet is not None:
                return Response(
                    {'detail': f'Location {location.code} is already occupied.'},
                    status=status.HTTP_409_CONFLICT,
                )
            if Pallet.objects.filter(
                pallet_number=data['pallet_number'], status=Pallet.Status.STORED
            ).exists():
                return Response(
                    {
                        'detail': f'Pallet "{data["pallet_number"]}" is already stored in the warehouse.'
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            pallet = Pallet.objects.create(
                pallet_number=data['pallet_number'],
                barcode=data['barcode'],
                item_name=data['item_name'],
                quantity=data['quantity'],
                location=location,
                status=Pallet.Status.STORED,
                loaded_by=request.user,
            )
            MovementLog.objects.create(
                action=MovementLog.Action.LOAD,
                pallet=pallet,
                location_code=location.code,
                performed_by=request.user,
                notes=f'Palletized at A1 and transferred to {location.code}',
            )

        return Response(
            {
                'message': f'Pallet {pallet.pallet_number} loaded at A1 and transferred to {location.code}.',
                'pallet': PalletSerializer(pallet).data,
            },
            status=status.HTTP_201_CREATED,
        )


class UnloadPalletView(APIView):
    permission_classes = [IsTechnicianOrAdmin]

    def post(self, request):
        serializer = UnloadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data['location_code']

        with transaction.atomic():
            location = Location.objects.select_for_update().get(code=code)
            pallet = getattr(location, 'current_pallet', None)
            if pallet is None or pallet.status != Pallet.Status.STORED:
                return Response(
                    {'detail': f'Location {code} is currently empty.'},
                    status=status.HTTP_409_CONFLICT,
                )

            pallet.status = Pallet.Status.UNLOADED
            pallet.location = None
            pallet.unloaded_at = timezone.now()
            pallet.unloaded_by = request.user
            pallet.save()

            MovementLog.objects.create(
                action=MovementLog.Action.UNLOAD,
                pallet=pallet,
                location_code=code,
                performed_by=request.user,
                notes=f'Returned from {code} to A1 and removed from stock',
            )

        return Response(
            {
                'message': f'Pallet {pallet.pallet_number} returned from {code} to A1 and removed from stock.',
                'pallet': PalletSerializer(pallet).data,
            },
            status=status.HTTP_200_OK,
        )


class ShuttleStatusView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        shuttle = Shuttle.objects.order_by('id').first()
        if shuttle is None:
            return Response(
                {'detail': 'No shuttle configured.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ShuttleSerializer(shuttle).data)


class AuditorDashboardView(APIView):
    permission_classes = [IsAuditorOrAdmin]

    def get(self, request):
        total_storage = Location.objects.filter(
            location_type=Location.LocationType.STORAGE
        ).count()
        stored_pallets = Pallet.objects.select_related(
            'location', 'loaded_by'
        ).filter(status=Pallet.Status.STORED)
        occupied_count = stored_pallets.count()
        free_count = max(0, total_storage - occupied_count)
        occupancy_rate = round((occupied_count / total_storage) * 100, 1) if total_storage else 0.0

        today = timezone.localdate()
        start_date = today - timedelta(days=6)
        snapshots = {
            s.date: s
            for s in DailyOccupancySnapshot.objects.filter(
                date__gte=start_date, date__lt=today
            )
        }

        history = []
        for offset in range(6, 0, -1):
            day = today - timedelta(days=offset)
            snap = snapshots.get(day)
            if snap:
                history.append(
                    {
                        'date': day.isoformat(),
                        'occupied_count': snap.occupied_count,
                        'free_count': snap.free_count,
                        'is_live': False,
                    }
                )
            else:
                history.append(
                    {
                        'date': day.isoformat(),
                        'occupied_count': 0,
                        'free_count': total_storage,
                        'is_live': False,
                    }
                )

        # Today's data point reflects live warehouse state
        history.append(
            {
                'date': today.isoformat(),
                'occupied_count': occupied_count,
                'free_count': free_count,
                'is_live': True,
            }
        )

        recent_movements = MovementLog.objects.select_related(
            'pallet', 'performed_by'
        ).all()[:20]

        return Response(
            {
                'summary': {
                    'total_storage': total_storage,
                    'occupied_count': occupied_count,
                    'free_count': free_count,
                    'occupancy_rate': occupancy_rate,
                },
                'history': history,
                'stored_pallets': PalletSerializer(stored_pallets, many=True).data,
                'recent_movements': MovementLogSerializer(recent_movements, many=True).data,
            }
        )


class UserListCreateView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        users = User.objects.order_by('id')
        return Response(UserSerializer(users, many=True).data)

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, user_id: int):
        target = get_object_or_404(User, pk=user_id)
        serializer = UserUpdateSerializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        new_role = serializer.validated_data.get('role', target.role)
        new_active = serializer.validated_data.get('is_active', target.is_active)

        if target.pk == request.user.pk:
            if not new_active:
                return Response(
                    {'detail': 'You cannot deactivate your own account.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if new_role != User.Role.ADMIN:
                return Response(
                    {'detail': 'You cannot remove your own admin role.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer.save()
        return Response(UserSerializer(target).data)

    def delete(self, request, user_id: int):
        target = get_object_or_404(User, pk=user_id)
        if target.pk == request.user.pk:
            return Response(
                {'detail': 'You cannot remove your own access.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.is_active = False
        target.save(update_fields=['is_active'])
        return Response(
            {'message': f'Access removed for user {target.username}.', 'user': UserSerializer(target).data},
            status=status.HTTP_200_OK,
        )


class UserResetPasswordView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, user_id: int):
        target = get_object_or_404(User, pk=user_id)
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target.set_password(serializer.validated_data['password'])
        target.save(update_fields=['password'])
        return Response(
            {'message': f'Password updated for user {target.username}.'},
            status=status.HTTP_200_OK,
        )
