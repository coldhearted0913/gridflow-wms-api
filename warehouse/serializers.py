from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import DailyOccupancySnapshot, Location, MovementLog, Pallet, Shuttle, User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'role', 'is_active', 'date_joined', 'last_login']
        read_only_fields = ['id', 'date_joined', 'last_login']


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['role'] = user.role
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ['id', 'username', 'password', 'role', 'is_active']
        read_only_fields = ['id']

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['role', 'is_active']


class PasswordResetSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class PalletSerializer(serializers.ModelSerializer):
    location_code = serializers.CharField(source='location.code', read_only=True, default=None)
    loaded_by_username = serializers.CharField(source='loaded_by.username', read_only=True, default=None)
    unloaded_by_username = serializers.CharField(source='unloaded_by.username', read_only=True, default=None)

    class Meta:
        model = Pallet
        fields = [
            'id',
            'pallet_number',
            'barcode',
            'item_name',
            'quantity',
            'location_code',
            'status',
            'loaded_at',
            'loaded_by_username',
            'unloaded_at',
            'unloaded_by_username',
        ]


class LocationSerializer(serializers.ModelSerializer):
    is_occupied = serializers.SerializerMethodField()
    pallet = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = ['code', 'col', 'row', 'location_type', 'is_occupied', 'pallet']

    def get_is_occupied(self, obj: Location) -> bool:
        if obj.location_type == Location.LocationType.TRANSFER:
            return False
        pallet = getattr(obj, 'current_pallet', None)
        return pallet is not None and pallet.status == Pallet.Status.STORED

    def get_pallet(self, obj: Location):
        pallet = getattr(obj, 'current_pallet', None)
        if pallet is not None and pallet.status == Pallet.Status.STORED:
            return PalletSerializer(pallet).data
        return None


class LoadPalletSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(max_length=64, trim_whitespace=True)
    barcode = serializers.CharField(max_length=128, trim_whitespace=True)
    item_name = serializers.CharField(max_length=255, trim_whitespace=True)
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    destination_location = serializers.CharField(max_length=2, trim_whitespace=True)

    def validate_pallet_number(self, value: str) -> str:
        if not value:
            raise serializers.ValidationError('Pallet number is required.')
        if Pallet.objects.filter(pallet_number=value, status=Pallet.Status.STORED).exists():
            raise serializers.ValidationError(
                f'Pallet "{value}" is already stored in the warehouse.'
            )
        return value

    def validate_barcode(self, value: str) -> str:
        if not value:
            raise serializers.ValidationError('Barcode is required.')
        return value

    def validate_item_name(self, value: str) -> str:
        if not value:
            raise serializers.ValidationError('Item/product name is required.')
        return value

    def validate_destination_location(self, value: str) -> str:
        code = value.upper()
        try:
            location = Location.objects.get(code=code)
        except Location.DoesNotExist:
            raise serializers.ValidationError(f'Location "{code}" does not exist.')

        if location.location_type == Location.LocationType.TRANSFER:
            raise serializers.ValidationError(
                'A1 is the transfer point and cannot store pallets.'
            )

        if hasattr(location, 'current_pallet') and location.current_pallet is not None:
            raise serializers.ValidationError(
                f'Location {code} is already occupied.'
            )
        return code


class UnloadPalletSerializer(serializers.Serializer):
    location_code = serializers.CharField(max_length=2, trim_whitespace=True)

    def validate_location_code(self, value: str) -> str:
        code = value.upper()
        try:
            location = Location.objects.get(code=code)
        except Location.DoesNotExist:
            raise serializers.ValidationError(f'Location "{code}" does not exist.')

        if location.location_type == Location.LocationType.TRANSFER:
            raise serializers.ValidationError(
                'A1 is the transfer point and cannot be unloaded.'
            )

        if not hasattr(location, 'current_pallet') or location.current_pallet is None:
            raise serializers.ValidationError(
                f'Location {code} is currently empty.'
            )
        return code


class ShuttleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shuttle
        fields = ['id', 'identifier', 'status', 'battery_percentage', 'updated_at']


class MovementLogSerializer(serializers.ModelSerializer):
    pallet_number = serializers.CharField(source='pallet.pallet_number', read_only=True)
    item_name = serializers.CharField(source='pallet.item_name', read_only=True)
    performed_by_username = serializers.CharField(
        source='performed_by.username', read_only=True, default=None
    )

    class Meta:
        model = MovementLog
        fields = [
            'id',
            'action',
            'pallet_number',
            'item_name',
            'location_code',
            'performed_by_username',
            'timestamp',
            'notes',
        ]


class DailyOccupancySnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyOccupancySnapshot
        fields = ['date', 'occupied_count', 'free_count']

