import os
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from .models import DailyOccupancySnapshot, Location, MovementLog, Pallet, Shuttle, User

TEST_EVAL_ENV = {
    'EVAL_ADMIN_USERNAME': 'test_admin',
    'EVAL_ADMIN_PASSWORD': 'AdminTestPassword123!',
    'EVAL_AUDITOR_USERNAME': 'test_auditor',
    'EVAL_AUDITOR_PASSWORD': 'AuditorTestPassword123!',
    'EVAL_TECHNICIAN_USERNAME': 'test_tech',
    'EVAL_TECHNICIAN_PASSWORD': 'TechTestPassword123!',
}


class WarehouseAPITestCase(TestCase):
    def setUp(self):
        with patch.dict(os.environ, TEST_EVAL_ENV):
            call_command('seed_demo')
        self.client = APIClient()

    def _login(self, username: str, password: str) -> str:
        res = self.client.post(
            '/api/auth/login/',
            {'username': username, 'password': password},
            format='json',
        )
        self.assertEqual(res.status_code, 200, res.content)
        return res.data['access']

    def _auth_client(self, username: str, password: str) -> APIClient:
        token = self._login(username, password)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return client

    def test_health_check_is_public(self):
        res = self.client.get('/health/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], 'ok')

    def test_seed_demo_is_idempotent(self):
        # Add a custom non-demo pallet
        tech = User.objects.get(username='test_tech')
        loc = Location.objects.get(code='B2')
        Pallet.objects.create(
            pallet_number='CUSTOM-99',
            barcode='9999999999',
            item_name='Custom Item',
            quantity=5,
            location=loc,
            status=Pallet.Status.STORED,
            loaded_by=tech,
        )

        # Run seed_demo a second time
        with patch.dict(os.environ, TEST_EVAL_ENV):
            call_command('seed_demo')

        self.assertEqual(Location.objects.count(), 25)
        self.assertEqual(Shuttle.objects.count(), 1)
        self.assertEqual(DailyOccupancySnapshot.objects.count(), 6)
        self.assertTrue(
            Pallet.objects.filter(pallet_number='CUSTOM-99', status=Pallet.Status.STORED).exists()
        )

    def test_role_based_access_control(self):
        tech_client = self._auth_client('test_tech', TEST_EVAL_ENV['EVAL_TECHNICIAN_PASSWORD'])
        auditor_client = self._auth_client('test_auditor', TEST_EVAL_ENV['EVAL_AUDITOR_PASSWORD'])
        admin_client = self._auth_client('test_admin', TEST_EVAL_ENV['EVAL_ADMIN_PASSWORD'])

        # All roles can view map and shuttle
        for c in (tech_client, auditor_client, admin_client):
            self.assertEqual(c.get('/api/warehouse/map/').status_code, 200)
            self.assertEqual(c.get('/api/shuttle/').status_code, 200)

        # Auditor cannot load or unload or manage users
        res = auditor_client.post(
            '/api/warehouse/load/',
            {
                'pallet_number': 'PLT-NEW',
                'barcode': '123456',
                'item_name': 'Test',
                'quantity': 1,
                'destination_location': 'B1',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(
            auditor_client.post('/api/warehouse/unload/', {'location_code': 'A2'}, format='json').status_code,
            403,
        )
        self.assertEqual(auditor_client.get('/api/users/').status_code, 403)

        # Technician cannot view auditor dashboard or manage users
        self.assertEqual(tech_client.get('/api/auditor/dashboard/').status_code, 403)
        self.assertEqual(tech_client.get('/api/users/').status_code, 403)

        # Auditor and Admin can view auditor dashboard
        self.assertEqual(auditor_client.get('/api/auditor/dashboard/').status_code, 200)
        self.assertEqual(admin_client.get('/api/auditor/dashboard/').status_code, 200)

    def test_load_and_unload_workflow(self):
        tech_client = self._auth_client('test_tech', TEST_EVAL_ENV['EVAL_TECHNICIAN_PASSWORD'])

        # Cannot load to A1
        res_a1 = tech_client.post(
            '/api/warehouse/load/',
            {
                'pallet_number': 'PLT-2001',
                'barcode': '111222333',
                'item_name': 'Widgets',
                'quantity': 10,
                'destination_location': 'A1',
            },
            format='json',
        )
        self.assertEqual(res_a1.status_code, 400)

        # Load to B1 (free)
        res_load = tech_client.post(
            '/api/warehouse/load/',
            {
                'pallet_number': 'PLT-2001',
                'barcode': '111222333',
                'item_name': 'Widgets',
                'quantity': 10,
                'destination_location': 'B1',
            },
            format='json',
        )
        self.assertEqual(res_load.status_code, 201)
        self.assertEqual(res_load.data['pallet']['location_code'], 'B1')

        # Cannot load to B1 again (occupied)
        res_dup_loc = tech_client.post(
            '/api/warehouse/load/',
            {
                'pallet_number': 'PLT-2002',
                'barcode': '444555666',
                'item_name': 'Gadgets',
                'quantity': 5,
                'destination_location': 'B1',
            },
            format='json',
        )
        self.assertEqual(res_dup_loc.status_code, 400)

        # Unload B1
        res_unload = tech_client.post(
            '/api/warehouse/unload/',
            {'location_code': 'B1'},
            format='json',
        )
        self.assertEqual(res_unload.status_code, 200)
        self.assertEqual(res_unload.data['pallet']['status'], Pallet.Status.UNLOADED)
        self.assertIsNone(res_unload.data['pallet']['location_code'])

        # Verify movement logs created
        self.assertEqual(
            MovementLog.objects.filter(pallet__pallet_number='PLT-2001').count(), 2
        )

    def test_auditor_dashboard_seven_day_history(self):
        auditor_client = self._auth_client('test_auditor', TEST_EVAL_ENV['EVAL_AUDITOR_PASSWORD'])
        res = auditor_client.get('/api/auditor/dashboard/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data['history']), 7)
        self.assertTrue(res.data['history'][-1]['is_live'])
        self.assertEqual(res.data['summary']['total_storage'], 24)
        self.assertEqual(res.data['summary']['occupied_count'], 6)
        self.assertEqual(res.data['summary']['free_count'], 18)

    def test_admin_user_management_and_deactivation(self):
        admin_client = self._auth_client('test_admin', TEST_EVAL_ENV['EVAL_ADMIN_PASSWORD'])
        res_create = admin_client.post(
            '/api/users/',
            {
                'username': 'new_tech',
                'password': 'NewTechPassword123!',
                'role': 'technician',
            },
            format='json',
        )
        self.assertEqual(res_create.status_code, 201)
        new_user_id = res_create.data['id']

        # Reset password
        res_reset = admin_client.post(
            f'/api/users/{new_user_id}/reset-password/',
            {'password': 'UpdatedPassword123!'},
            format='json',
        )
        self.assertEqual(res_reset.status_code, 200)

        # New password works
        self._login('new_tech', 'UpdatedPassword123!')

        # Deactivate user
        res_del = admin_client.delete(f'/api/users/{new_user_id}/')
        self.assertEqual(res_del.status_code, 200)

        # Deactivated user cannot log in
        res_login = self.client.post(
            '/api/auth/login/',
            {'username': 'new_tech', 'password': 'UpdatedPassword123!'},
            format='json',
        )
        self.assertEqual(res_login.status_code, 401)
