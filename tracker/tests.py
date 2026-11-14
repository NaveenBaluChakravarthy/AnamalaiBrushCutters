
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Client,
    ClientPayment,
    Consumable,
    ConsumablePayment,
    Group,
    Invoice,
    InvoiceMemberWorkItem,
    QueueEntry,
    Worker,
)


class NavigationTabsTests(TestCase):
    def test_authenticated_pages_show_all_navigation_tabs(self):
        user = get_user_model().objects.create_user(username='navigation-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:worker-list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [tab['label'] for tab in response.context['navigation_tabs']],
            [
                'Dashboard',
                'Worker Summary',
                'Workers',
                'Clients',
                'Machines',
                'Consumables',
                'Groups',
                'Invoice',
                'Report',
                'Queue',
            ],
        )
        self.assertTrue(
            next(
                tab
                for tab in response.context['navigation_tabs']
                if tab['label'] == 'Workers'
            )['is_active']
        )

    def test_authenticated_machine_list_renders(self):
        user = get_user_model().objects.create_user(username='machine-list-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:machine-list'))

        self.assertEqual(response.status_code, 200)

    def test_authenticated_report_page_renders(self):
        user = get_user_model().objects.create_user(username='report-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:report-list'))

        self.assertEqual(response.status_code, 200)

    def test_worker_report_renders_work_items(self):
        user = get_user_model().objects.create_user(username='worker-report-test')
        worker = Worker.objects.create(
            owner=user,
            name='Test Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0100',
            machine_number='M-1',
        )
        client = Client.objects.create(
            owner=user,
            name='Test Client',
            phone_number='555-0101',
            area='Test Area',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Test Group')
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
        )
        InvoiceMemberWorkItem.objects.create(
            invoice=invoice,
            worker=worker,
            work_date=timezone.localdate(),
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            total_hours='2.0000',
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse('tracker:report-list'),
            {'section': 'worker', 'worker_id': worker.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Group')
        self.assertContains(response, '20.00')
        self.assertContains(response, '40.00')

    def test_authenticated_invoice_list_renders(self):
        user = get_user_model().objects.create_user(username='invoice-list-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-list'))

        self.assertEqual(response.status_code, 200)

    def test_invoice_list_renders_client_payments(self):
        user = get_user_model().objects.create_user(username='invoice-payment-list-test')
        client = Client.objects.create(
            owner=user,
            name='Payment Test Client',
            phone_number='555-0130',
            area='Test Area',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Payment Test Group')
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='120.00',
            adjustments='30.00',
        )
        ClientPayment.objects.create(
            owner=user,
            invoice=invoice,
            payment_date=timezone.localdate(),
            amount='50.00',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '50.00')
        self.assertContains(response, '100.00')

    def test_invoice_create_form_uses_users_clients_and_groups(self):
        user = get_user_model().objects.create_user(username='invoice-create-test')
        client = Client.objects.create(
            owner=user,
            name='Invoice Test Client',
            phone_number='555-0110',
            area='Test Area',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Invoice Test Group')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-create'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, client.name)
        self.assertContains(response, group.name)
        self.assertContains(response, 'Select a client')
        self.assertContains(response, 'Select a group')

    def test_create_invoice_persists_member_work_item_session_times(self):
        user = get_user_model().objects.create_user(username='invoice-member-test')
        client = Client.objects.create(
            owner=user,
            name='Member Test Client',
            phone_number='555-0120',
            area='Test Area',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Member Test Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            name='Member Test Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0121',
            machine_number='M-2',
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'date': timezone.localdate().isoformat(),
                'client': client.pk,
                'client_hourly_rate': '100.00',
                'group': group.pk,
                'session_one_start': '09:00',
                'session_one_end': '12:00',
                'session_two_start': '',
                'session_two_end': '',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['09:00'],
                'member_session_one_end[]': ['12:00'],
                'member_session_two_start[]': [''],
                'member_session_two_end[]': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('tracker:invoice-list'))
        item = InvoiceMemberWorkItem.objects.get(invoice__client=client)
        self.assertEqual(item.session_one_start.strftime('%H:%M'), '09:00')
        self.assertEqual(item.session_one_end.strftime('%H:%M'), '12:00')
        self.assertEqual(item.total_hours, 3)

    def test_group_create_form_renders_member_selection(self):
        user = get_user_model().objects.create_user(username='group-create-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:group-create'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="members"')
        self.assertContains(response, 'Add Group')

    def test_consumable_list_renders_entries_and_payment_history(self):
        user = get_user_model().objects.create_user(username='consumable-list-test')
        consumable = Consumable.objects.create(
            owner=user,
            date=timezone.localdate(),
            payment_category='petrol',
            vendor_name='Test Supplier',
            amount='100.00',
        )
        ConsumablePayment.objects.create(
            owner=user,
            consumable=consumable,
            payment_date=timezone.localdate(),
            amount='35.00',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:consumable-list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            reverse('tracker:consumable-update', args=[consumable.pk]),
        )
        self.assertContains(
            response,
            reverse('tracker:consumable-payment', args=[consumable.pk]),
        )
        self.assertContains(response, '35.00')
        self.assertContains(response, '65.00')

    def test_queue_entry_can_be_edited_from_queue_list(self):
        user = get_user_model().objects.create_user(username='queue-edit-test')
        queue_entry = QueueEntry.objects.create(
            owner=user,
            time=timezone.now(),
            customer='Test Customer',
            phone_number='555-0100',
            farm_size='1.00',
        )
        self.client.force_login(user)

        list_response = self.client.get(reverse('tracker:queue-list'))
        edit_response = self.client.get(
            reverse('tracker:queue-update', args=[queue_entry.pk])
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertContains(
            list_response,
            reverse('tracker:queue-update', args=[queue_entry.pk]),
        )
        self.assertEqual(edit_response.status_code, 200)
