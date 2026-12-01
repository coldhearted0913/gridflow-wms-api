from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Admin'
        AUDITOR = 'auditor', 'Auditor'
        TECHNICIAN = 'technician', 'Technician'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.TECHNICIAN,
    )

    def __str__(self) -> str:
        return f'{self.username} ({self.role})'


class Location(models.Model):
    class LocationType(models.TextChoices):
        TRANSFER = 'TRANSFER', 'Transfer Point'
        STORAGE = 'STORAGE', 'Storage'

    code = models.CharField(max_length=2, unique=True)
    col = models.CharField(max_length=1)
    row = models.PositiveSmallIntegerField()
    location_type = models.CharField(
        max_length=16,
        choices=LocationType.choices,
        default=LocationType.STORAGE,
    )

    class Meta:
        ordering = ['row', 'col']

    def __str__(self) -> str:
        return f'{self.code} ({self.location_type})'


class Pallet(models.Model):
    class Status(models.TextChoices):
        STORED = 'STORED', 'Stored'
        UNLOADED = 'UNLOADED', 'Unloaded'

    pallet_number = models.CharField(max_length=64)
    barcode = models.CharField(max_length=128)
    item_name = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField()
    location = models.OneToOneField(
        Location,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='current_pallet',
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.STORED,
    )
    loaded_at = models.DateTimeField(auto_now_add=True)
    loaded_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='loaded_pallets',
    )
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='unloaded_pallets',
    )

    class Meta:
        ordering = ['-loaded_at']
        constraints = [
            models.UniqueConstraint(
                fields=['pallet_number'],
                condition=Q(status='STORED'),
                name='unique_active_pallet_number',
            )
        ]

    def __str__(self) -> str:
        loc = self.location.code if self.location else 'UNLOADED'
        return f'{self.pallet_number} @ {loc}'


class MovementLog(models.Model):
    class Action(models.TextChoices):
        LOAD = 'LOAD', 'Load'
        UNLOAD = 'UNLOAD', 'Unload'

    action = models.CharField(max_length=16, choices=Action.choices)
    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.CASCADE,
        related_name='movements',
    )
    location_code = models.CharField(max_length=2)
    performed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self) -> str:
        return f'{self.action} {self.pallet.pallet_number} ({self.location_code})'


class Shuttle(models.Model):
    class Status(models.TextChoices):
        IDLE = 'IDLE', 'Idle'
        ACTIVE = 'ACTIVE', 'Active'
        CHARGING = 'CHARGING', 'Charging'
        MAINTENANCE = 'MAINTENANCE', 'Maintenance'

    identifier = models.CharField(max_length=32, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IDLE,
    )
    battery_percentage = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'{self.identifier} ({self.status}, {self.battery_percentage}%)'


class DailyOccupancySnapshot(models.Model):
    date = models.DateField(unique=True)
    occupied_count = models.PositiveSmallIntegerField()
    free_count = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['date']

    def __str__(self) -> str:
        return f'{self.date}: {self.occupied_count}/24 occupied'
