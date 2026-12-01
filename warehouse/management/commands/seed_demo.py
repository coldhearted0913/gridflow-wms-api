import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from warehouse.models import (
    DailyOccupancySnapshot,
    Location,
    MovementLog,
    Pallet,
    Shuttle,
    User,
)

DEMO_PALLETS = [
    {
        'pallet_number': 'PLT-1001',
        'barcode': '8901234500011',
        'item_name': 'Industrial Servo Motors (Box of 12)',
        'quantity': 24,
        'location_code': 'A2',
    },
    {
        'pallet_number': 'PLT-1002',
        'barcode': '8901234500028',
        'item_name': 'Stainless Steel Fasteners M8',
        'quantity': 500,
        'location_code': 'B3',
    },
    {
        'pallet_number': 'PLT-1003',
        'barcode': '8901234500035',
        'item_name': 'Optical Barcode Scanners',
        'quantity': 40,
        'location_code': 'C1',
    },
    {
        'pallet_number': 'PLT-1004',
        'barcode': '8901234500042',
        'item_name': 'Lithium Battery Packs 48V',
        'quantity': 16,
        'location_code': 'C4',
    },
    {
        'pallet_number': 'PLT-1005',
        'barcode': '8901234500059',
        'item_name': 'Hydraulic Valve Assemblies',
        'quantity': 30,
        'location_code': 'D2',
    },
    {
        'pallet_number': 'PLT-1006',
        'barcode': '8901234500066',
        'item_name': 'Thermal Shipping Labels (Rolls)',
        'quantity': 120,
        'location_code': 'E5',
    },
]

# Past 6 days end-of-day occupied counts (out of 24 storage locations)
SAMPLE_HISTORY_OCCUPIED = [8, 10, 9, 12, 11, 7]


class Command(BaseCommand):
    help = 'Idempotently seed demo accounts, 5x5 warehouse grid, shuttle, sample pallets, and 6-day history.'

    @transaction.atomic
    def handle(self, *args, **options):
        accounts = [
            ('EVAL_ADMIN_USERNAME', 'EVAL_ADMIN_PASSWORD', User.Role.ADMIN),
            ('EVAL_AUDITOR_USERNAME', 'EVAL_AUDITOR_PASSWORD', User.Role.AUDITOR),
            ('EVAL_TECHNICIAN_USERNAME', 'EVAL_TECHNICIAN_PASSWORD', User.Role.TECHNICIAN),
        ]

        missing = [
            var
            for user_var, pass_var, _ in accounts
            for var in (user_var, pass_var)
            if not os.environ.get(var)
        ]
        if missing:
            raise CommandError(
                f'Missing required environment variables for seed_demo: {", ".join(missing)}'
            )

        seeded_users = {}
        for user_var, pass_var, role in accounts:
            username = os.environ[user_var].strip()
            password = os.environ[pass_var]
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'role': role,
                    'is_active': True,
                    'is_staff': role == User.Role.ADMIN,
                    'is_superuser': role == User.Role.ADMIN,
                },
            )
            user.role = role
            user.is_active = True
            user.is_staff = role == User.Role.ADMIN
            user.is_superuser = role == User.Role.ADMIN
            user.set_password(password)
            user.save()
            seeded_users[role] = user
            action = 'Created' if created else 'Updated'
            self.stdout.write(f'{action} {role} user: {username}')

        # Seed 5x5 warehouse grid (A-E, 1-5)
        for row in range(1, 6):
            for col in ('A', 'B', 'C', 'D', 'E'):
                code = f'{col}{row}'
                loc_type = (
                    Location.LocationType.TRANSFER
                    if code == 'A1'
                    else Location.LocationType.STORAGE
                )
                Location.objects.get_or_create(
                    code=code,
                    defaults={'col': col, 'row': row, 'location_type': loc_type},
                )

        # Seed single shuttle
        Shuttle.objects.get_or_create(
            identifier='SH-01',
            defaults={
                'status': Shuttle.Status.IDLE,
                'battery_percentage': 87,
            },
        )

        # Seed sample pallets only if no pallets exist yet (preserves existing data on re-runs)
        if not Pallet.objects.exists():
            tech_user = seeded_users[User.Role.TECHNICIAN]
            for item in DEMO_PALLETS:
                loc = Location.objects.get(code=item['location_code'])
                pallet = Pallet.objects.create(
                    pallet_number=item['pallet_number'],
                    barcode=item['barcode'],
                    item_name=item['item_name'],
                    quantity=item['quantity'],
                    location=loc,
                    status=Pallet.Status.STORED,
                    loaded_by=tech_user,
                )
                MovementLog.objects.create(
                    action=MovementLog.Action.LOAD,
                    pallet=pallet,
                    location_code=loc.code,
                    performed_by=tech_user,
                    notes=f'Initial seed: palletized at A1 and transferred to {loc.code}',
                )
            self.stdout.write(f'Seeded {len(DEMO_PALLETS)} sample pallets.')

        # Seed past 6 days of occupancy snapshots (today is computed live)
        today = timezone.localdate()
        for idx, occupied in enumerate(SAMPLE_HISTORY_OCCUPIED):
            day = today - timedelta(days=6 - idx)
            DailyOccupancySnapshot.objects.get_or_create(
                date=day,
                defaults={
                    'occupied_count': occupied,
                    'free_count': 24 - occupied,
                },
            )

        self.stdout.write(self.style.SUCCESS('Demo seed completed successfully.'))

