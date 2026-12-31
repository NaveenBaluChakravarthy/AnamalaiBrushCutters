
from decimal import Decimal
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Client,
    ClientPayment,
    Consumable,
    ConsumableCategory,
    ConsumablePayment,
    Group,
    Invoice,
    InvoiceDate,
    InvoiceMemberWorkItem,
    Machine,
    QueueEntry,
    Worker,
    WorkerPayment,
)
from .forms import InvoiceForm, MachineForm


def create_machine(owner, chassis_number):
    return Machine.objects.create(
        owner=owner,
        make='Test Make',
        model='Test Model',
        chassis_number=chassis_number,
    )


class NavigationTabsTests(TestCase):
    def test_client_page_searches_name_id_and_phone(self):
        user = get_user_model().objects.create_user(username='client-search-test')
        matching_client = Client.objects.create(
            owner=user,
            name='Searchable Client',
            phone_number='555-1234',
            farm_location='North Farm',
            farm_size='2.50',
        )
        other_client = Client.objects.create(
            owner=user,
            name='Other Client',
            phone_number='555-9999',
            farm_location='South Farm',
            farm_size='1.25',
        )
        self.client.force_login(user)

        for search_query in ('Searchable', matching_client.client_id, '555-1234'):
            response = self.client.get(reverse('tracker:client-list'), {'q': search_query})
            self.assertContains(response, matching_client.name)
            self.assertNotContains(response, other_client.name)

    def test_invoice_page_searches_client_name_id_and_phone(self):
        user = get_user_model().objects.create_user(username='invoice-client-search-test')
        matching_client = Client.objects.create(
            owner=user,
            name='Invoice Search Client',
            phone_number='555-2468',
            farm_location='West Farm',
            farm_size='3.00',
        )
        other_client = Client.objects.create(
            owner=user,
            name='Invoice Other Client',
            phone_number='555-9876',
            farm_location='East Farm',
            farm_size='2.00',
        )
        group = Group.objects.create(owner=user, name='Search Group')
        matching_invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=matching_client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
            adjustments='0.00',
        )
        other_invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=other_client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
            adjustments='0.00',
        )
        self.client.force_login(user)

        for search_query in ('Invoice Search', matching_client.client_id, '555-2468'):
            response = self.client.get(reverse('tracker:invoice-list'), {'q': search_query})
            invoice_ids = [row['invoice'].pk for row in response.context['invoice_rows']]
            self.assertIn(matching_invoice.pk, invoice_ids)
            self.assertNotIn(other_invoice.pk, invoice_ids)

    def test_logout_redirects_to_login_page(self):
        user = get_user_model().objects.create_user(username='logout-test')
        self.client.force_login(user)

        response = self.client.post(reverse('logout'))

        self.assertRedirects(response, reverse('login'))
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_worker_pages_show_owned_worker_count(self):
        user = get_user_model().objects.create_user(username='worker-count-test')
        other_user = get_user_model().objects.create_user(username='other-worker-count-test')
        past_group = Group.objects.create(owner=user, name='Past Workers')
        for index in range(2):
            Worker.objects.create(
                owner=user,
                worker_id=f'COUNT-{index}',
                name=f'Count Worker {index}',
                bank_account_number=f'{index}',
                bank_name='Test Bank',
                bank_branch_code='001',
                phone_number=f'555-010{index}',
            )
        suspended_worker = Worker.objects.filter(owner=user).first()
        suspended_worker.group = past_group
        suspended_worker.save(update_fields=['group'])
        Worker.objects.create(
            owner=other_user,
            worker_id='OTHER-COUNT',
            name='Other Worker',
            bank_account_number='999',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0999',
        )
        self.client.force_login(user)

        worker_response = self.client.get(reverse('tracker:worker-list'))
        summary_response = self.client.get(reverse('tracker:worker-summary-list'))

        self.assertEqual(worker_response.context['worker_count'], 2)
        self.assertEqual(worker_response.context['active_worker_count'], 1)
        self.assertEqual(worker_response.context['suspended_worker_count'], 1)
        self.assertContains(worker_response, '2 workers')
        self.assertContains(worker_response, '1 active, 1 suspended')
        self.assertEqual(summary_response.context['worker_count'], 2)
        self.assertEqual(summary_response.context['active_worker_count'], 1)
        self.assertEqual(summary_response.context['suspended_worker_count'], 1)
        self.assertContains(summary_response, '2 workers')
        self.assertContains(summary_response, '1 active, 1 suspended')

    def test_worker_photo_field_supports_mobile_camera_capture(self):
        user = get_user_model().objects.create_user(username='worker-photo-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:worker-create'))

        photo_field = response.context['form'].fields['photo']
        self.assertEqual(photo_field.widget.attrs.get('accept'), 'image/*')
        self.assertEqual(photo_field.widget.attrs.get('capture'), 'environment')

    def test_worker_aadhaar_is_saved_and_listed(self):
        user = get_user_model().objects.create_user(username='worker-aadhaar-test')
        self.client.force_login(user)

        response = self.client.post(reverse('tracker:worker-create'), {
            'worker_id': 'WRK-AADHAAR',
            'name': 'Aadhaar Worker',
            'aadhaar': '1234-5678-9012',
            'bank_account_number': '123',
            'bank_name': 'Test Bank',
            'bank_branch_code': '001',
            'phone_number': '555-0102',
        })

        self.assertEqual(response.status_code, 302)
        worker = Worker.objects.get(worker_id='WRK-AADHAAR')
        self.assertEqual(worker.aadhaar, '1234-5678-9012')

        list_response = self.client.get(reverse('tracker:worker-list'))
        self.assertContains(list_response, '1234-5678-9012')

        search_response = self.client.get(reverse('tracker:worker-list'), {'q': '5678'})
        self.assertContains(search_response, 'Aadhaar Worker')

    def test_worker_create_form_shows_only_unassigned_owned_machines(self):
        user = get_user_model().objects.create_user(username='worker-machine-form-test')
        assigned_machine = create_machine(user, 'M-ASSIGNED')
        available_machine = create_machine(user, 'M-AVAILABLE')
        create_machine(get_user_model().objects.create_user(username='other-machine-owner'), 'M-OTHER')
        Worker.objects.create(
            owner=user,
            worker_id='WRK-EXISTING',
            name='Existing Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0100',
            machine_number=assigned_machine,
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:worker-create'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('worker_id', response.context['form'].fields)
        self.assertContains(response, 'Worker ID')
        machine_field = response.context['form'].fields['machine_number']
        self.assertEqual(list(machine_field.queryset), [available_machine])
        self.assertContains(response, available_machine.chassis_number)
        self.assertNotContains(response, assigned_machine.chassis_number)

        worker_data = {
            'worker_id': 'WRK-NEW',
            'name': 'New Worker',
            'bank_account_number': '456',
            'bank_name': 'Test Bank',
            'bank_branch_code': '002',
            'phone_number': '555-0101',
            'machine_number': str(assigned_machine.pk),
        }
        invalid_response = self.client.post(reverse('tracker:worker-create'), worker_data)
        self.assertEqual(invalid_response.status_code, 200)
        self.assertIn('machine_number', invalid_response.context['form'].errors)

        worker_data['machine_number'] = str(available_machine.pk)
        response = self.client.post(reverse('tracker:worker-create'), worker_data)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Worker.objects.get(name='New Worker').machine_number, available_machine)

    def test_worker_tabs_sort_workers_by_group_name(self):
        user = get_user_model().objects.create_user(username='worker-group-sort-test')
        group_z = Group.objects.create(owner=user, name='Zeta Group')
        group_a = Group.objects.create(owner=user, name='Alpha Group')
        worker_z = Worker.objects.create(
            owner=user,
            group=group_z,
            worker_id='WRK-Z',
            name='Zed Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0137',
        )
        worker_a = Worker.objects.create(
            owner=user,
            group=group_a,
            worker_id='WRK-A',
            name='Amy Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0138',
        )
        self.client.force_login(user)

        worker_response = self.client.get(reverse('tracker:worker-list'))
        summary_response = self.client.get(reverse('tracker:worker-summary-list'))

        worker_ids = [worker.pk for worker in worker_response.context['workers']]
        summary_ids = [row['worker'].pk for row in summary_response.context['worker_rows']]
        self.assertEqual(worker_ids, [worker_a.pk, worker_z.pk])
        self.assertEqual(summary_ids, [worker_a.pk, worker_z.pk])

    def test_worker_update_can_release_assigned_machine(self):
        user = get_user_model().objects.create_user(username='worker-release-test')
        machine = create_machine(user, 'M-RELEASE')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-RELEASE',
            name='Release Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0199',
            machine_number=machine,
        )
        self.client.force_login(user)

        response = self.client.post(reverse('tracker:worker-update', args=[worker.pk]), {
            'worker_id': worker.worker_id,
            'name': worker.name,
            'bank_account_number': worker.bank_account_number,
            'bank_name': worker.bank_name,
            'bank_branch_code': worker.bank_branch_code,
            'phone_number': worker.phone_number,
            'release_machine': 'on',
        })

        self.assertEqual(response.status_code, 302)
        worker.refresh_from_db()
        self.assertIsNone(worker.machine_number)
        machine.refresh_from_db()
        self.assertFalse(hasattr(machine, 'worker'))

    def test_worker_can_be_suspended_with_zero_balance(self):
        user = get_user_model().objects.create_user(username='worker-suspend-test')
        machine = create_machine(user, 'M-SUSPEND')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-SUSPEND',
            name='Suspend Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0198',
            machine_number=machine,
        )
        self.client.force_login(user)

        response = self.client.post(reverse('tracker:worker-update', args=[worker.pk]), {
            'worker_id': worker.worker_id,
            'name': worker.name,
            'bank_account_number': worker.bank_account_number,
            'bank_name': worker.bank_name,
            'bank_branch_code': worker.bank_branch_code,
            'phone_number': worker.phone_number,
            'suspend_worker': 'on',
        })

        self.assertEqual(response.status_code, 302)
        worker.refresh_from_db()
        machine.refresh_from_db()
        self.assertIn('past', worker.group.name.casefold())
        self.assertIn('worker', worker.group.name.casefold())
        self.assertIsNone(worker.machine_number)
        self.assertFalse(hasattr(machine, 'worker'))

        list_response = self.client.get(reverse('tracker:worker-summary-list'))
        self.assertContains(list_response, 'Past Workers')
        self.assertContains(list_response, 'disabled')
        payment_response = self.client.post(
            reverse('tracker:worker-summary-payment', args=[worker.pk]),
            {
                'payment_date': timezone.localdate().isoformat(),
                'amount': '10.00',
                'remark': 'Should be blocked',
            },
        )
        self.assertRedirects(payment_response, reverse('tracker:worker-summary-list'))
        self.assertFalse(WorkerPayment.objects.filter(worker=worker).exists())

    def test_worker_cannot_be_suspended_with_outstanding_balance(self):
        user = get_user_model().objects.create_user(username='worker-suspend-blocked-test')
        machine = create_machine(user, 'M-SUSPEND-BLOCKED')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-SUSPEND-BLOCKED',
            name='Blocked Suspend Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0197',
            machine_number=machine,
        )
        WorkerPayment.objects.create(
            owner=user,
            worker=worker,
            payment_date=timezone.localdate(),
            amount='10.00',
            remark='Outstanding balance',
        )
        self.client.force_login(user)

        list_response = self.client.get(reverse('tracker:worker-list'))
        self.assertContains(list_response, 'Suspend Worker')
        self.assertNotContains(list_response, 'name="suspend_worker"')

        response = self.client.post(reverse('tracker:worker-suspend', args=[worker.pk]))

        self.assertRedirects(response, reverse('tracker:worker-list'))
        worker.refresh_from_db()
        machine.refresh_from_db()
        self.assertNotIn('past', (worker.group.name if worker.group else '').casefold())
        self.assertEqual(worker.machine_number, machine)

    def test_worker_update_uses_suspend_button_not_checkbox(self):
        user = get_user_model().objects.create_user(username='worker-suspend-button-test')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-SUSPEND-BUTTON',
            name='Suspend Button Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0196',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:worker-update', args=[worker.pk]))

        self.assertContains(response, 'Suspend Worker')
        self.assertNotContains(response, 'name="suspend_worker"')

    def test_worker_can_be_created_without_a_machine(self):
        user = get_user_model().objects.create_user(username='worker-without-machine-test')
        self.client.force_login(user)

        response = self.client.post(reverse('tracker:worker-create'), {
            'worker_id': 'WRK-NO-MACHINE',
            'name': 'Worker Without Machine',
            'bank_account_number': '123',
            'bank_name': 'Test Bank',
            'bank_branch_code': '001',
            'phone_number': '555-0188',
        })

        self.assertEqual(response.status_code, 302)
        worker = Worker.objects.get(worker_id='WRK-NO-MACHINE')
        self.assertIsNone(worker.machine_number)

    def test_machine_cannot_be_assigned_to_two_workers(self):
        user = get_user_model().objects.create_user(username='worker-machine-unique-test')
        machine = create_machine(user, 'M-UNIQUE')
        Worker.objects.create(
            owner=user,
            worker_id='WRK-FIRST-MACHINE',
            name='First Machine Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0177',
            machine_number=machine,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Worker.objects.create(
                    owner=user,
                    worker_id='WRK-SECOND-MACHINE',
                    name='Second Machine Worker',
                    bank_account_number='456',
                    bank_name='Test Bank',
                    bank_branch_code='002',
                    phone_number='555-0178',
                    machine_number=machine,
                )

    def test_dashboard_calculates_worker_payables(self):
        user = get_user_model().objects.create_user(username='dashboard-test')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-DASHBOARD',
            name='Dashboard Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0100',
            machine_number=create_machine(user, 'M-1'),
        )
        client = Client.objects.create(
            owner=user,
            name='Dashboard Client',
            phone_number='555-0101',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Dashboard Group')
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
            worker_hourly_wage='50.00',
            total_hours='2.0000',
        )
        WorkerPayment.objects.create(
            owner=user,
            worker=worker,
            payment_date=timezone.localdate(),
            amount='25.00',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:dashboard-list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['pending_payables_workers'],
            Decimal('75.00'),
        )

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

    def test_machine_chassis_number_must_be_unique(self):
        user = get_user_model().objects.create_user(username='machine-unique-test')
        Machine.objects.create(
            owner=user,
            make='Unique Make',
            model='Unique Model',
            chassis_number='UNIQUE-CHASSIS-001',
        )

        form = MachineForm(data={
            'make': 'Duplicate Make',
            'model': 'Duplicate Model',
            'chassis_number': 'UNIQUE-CHASSIS-001',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('chassis_number', form.errors)

    def test_machine_page_searches_make_model_and_number(self):
        user = get_user_model().objects.create_user(username='machine-search-test')
        matching_machine = Machine.objects.create(
            owner=user,
            make='Unique Search Make',
            model='Search Model',
            chassis_number='CHASSIS-SEARCH-001',
        )
        other_machine = Machine.objects.create(
            owner=user,
            make='Other Make',
            model='Other Model',
            chassis_number='CHASSIS-OTHER-999',
        )
        self.client.force_login(user)

        for search_query in (
            'Unique Search',
            'Search Model',
            matching_machine.machine_id,
            'CHASSIS-SEARCH',
        ):
            response = self.client.get(reverse('tracker:machine-list'), {'q': search_query})
            self.assertContains(response, matching_machine.make)
            self.assertNotContains(response, other_machine.make)

    def test_authenticated_report_page_renders(self):
        user = get_user_model().objects.create_user(username='report-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:report-list'))

        self.assertEqual(response.status_code, 200)

    def test_worker_report_renders_work_items(self):
        user = get_user_model().objects.create_user(username='worker-report-test')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-REPORT',
            name='Test Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0100',
            machine_number=create_machine(user, 'M-1'),
        )
        client = Client.objects.create(
            owner=user,
            name='Test Client',
            phone_number='555-0101',
            farm_location='Test farm_location',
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
        self.assertNotContains(response, '<th>Worker ID</th>', html=True)
        self.assertNotContains(response, '<th>Name</th>', html=True)

    def test_invoice_report_lists_invoices_in_date_range(self):
        user = get_user_model().objects.create_user(username='invoice-range-report-test')
        client = Client.objects.create(
            owner=user,
            name='Range Report Client',
            phone_number='555-0110',
            farm_location='Test farm',
            farm_size='2.00',
        )
        outside_client = Client.objects.create(
            owner=user,
            name='Outside Range Client',
            phone_number='555-0111',
            farm_location='Outside farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Range Report Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-RANGE',
            name='Range Report Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0112',
            machine_number=create_machine(user, 'M-RANGE'),
        )
        start_date = timezone.localdate()
        end_date = start_date + timedelta(days=5)
        invoice = Invoice.objects.create(
            owner=user,
            date=start_date,
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='25.00',
        )
        InvoiceMemberWorkItem.objects.create(
            invoice=invoice,
            worker=worker,
            work_date=start_date,
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            total_hours='1.2500',
        )
        outside_invoice = Invoice.objects.create(
            owner=user,
            date=end_date + timedelta(days=1),
            client=outside_client,
            client_hourly_rate='80.00',
            group=group,
            transport_charges='0.00',
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse('tracker:report-list'),
            {
                'section': 'works',
                'invoice_start_date': start_date.isoformat(),
                'invoice_end_date': end_date.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Works Report:')
        self.assertContains(response, 'Invoice Date')
        self.assertContains(response, start_date.isoformat())
        self.assertContains(response, 'Range Report Client')
        self.assertContains(response, '100.00')
        self.assertContains(response, 'Range Report Group')
        self.assertContains(response, '1.25')
        self.assertContains(response, '25.00')
        self.assertContains(response, '150.00')
        self.assertNotContains(response, 'Outside Range Client')
        self.assertEqual(response.context['invoice_totals']['invoice_count'], 1)
        self.assertEqual(response.context['invoice_totals']['total_hours'], Decimal('1.25'))
        self.assertEqual(response.context['invoice_totals']['total_transport_charges'], Decimal('25.00'))
        self.assertEqual(response.context['invoice_totals']['total_charges'], Decimal('150.00'))
        self.assertEqual(response.context['invoice_rows'][0]['worker_count'], 1)
        self.assertEqual(response.context['invoice_rows'][0]['group_name'], 'Range Report Group')
        self.assertEqual(response.context['invoice_rows'][0]['total_hours'], Decimal('1.25'))
        self.assertNotIn(outside_invoice, [row['invoice'] for row in response.context['invoice_rows']])

    def test_authenticated_invoice_list_renders(self):
        user = get_user_model().objects.create_user(username='invoice-list-test')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<th>Total Hours</th>', html=True)

    def test_invoice_summary_renders_printable_invoice_details(self):
        user = get_user_model().objects.create_user(username='invoice-summary-test')
        client = Client.objects.create(
            owner=user,
            name='Printable Client',
            phone_number='555-0140',
            farm_location='Printable farm_location',
            farm_size='2.00',
        )
        group = Group.objects.create(owner=user, name='Printable Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-PRINTABLE',
            name='Printable Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0141',
            machine_number=create_machine(user, 'M-6'),
        )
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            session_one_start='09:00',
            session_one_end='11:00',
            transport_charges='25.00',
            adjustments='-5.00',
        )
        InvoiceMemberWorkItem.objects.create(
            invoice=invoice,
            worker=worker,
            work_date=invoice.date,
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            session_one_start='09:00',
            session_one_end='11:00',
            total_hours='2.0000',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-summary', args=[invoice.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Printable Client')
        self.assertContains(response, 'Workers')
        self.assertContains(response, '<td>1</td>', html=True)
        self.assertContains(response, 'Grand total')
        self.assertContains(response, '220.00')
        self.assertContains(response, 'window.print()')
        self.assertContains(response, '@media print')
        self.assertContains(response, 'invoice-print-banner')
        self.assertContains(response, '/static/abc_logo.png')

    def test_invoice_summary_groups_by_date_and_session_timings(self):
        user = get_user_model().objects.create_user(username='invoice-summary-grouped-test')
        client = Client.objects.create(
            owner=user,
            name='Grouped Client',
            phone_number='555-0142',
            farm_location='Grouped farm',
            farm_size='2.00',
        )
        group = Group.objects.create(owner=user, name='Grouped Group')
        workers = [
            Worker.objects.create(
                owner=user,
                group=group,
                worker_id=f'WRK-GROUP-{index}',
                name=f'Grouped Worker {index}',
                hourly_wage='20.00',
                bank_account_number=f'123{index}',
                bank_name='Test Bank',
                bank_branch_code='001',
                phone_number=f'555-014{index}',
                machine_number=create_machine(user, f'M-G{index}'),
            )
            for index in (1, 2)
        ]
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
        )
        for worker in workers:
            InvoiceMemberWorkItem.objects.create(
                invoice=invoice,
                worker=worker,
                work_date=invoice.date,
                group_name=group.name,
                hourly_rate='100.00',
                worker_hourly_wage='20.00',
                session_one_start='09:00',
                session_one_end='11:00',
                total_hours='2.0000',
            )
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-summary', args=[invoice.pk]))

        self.assertEqual(response.status_code, 200)
        work_data = response.context['work_data']
        self.assertEqual(len(work_data), 1)
        self.assertEqual(work_data[0]['worker_count'], 2)
        self.assertEqual(work_data[0]['hours'], Decimal('4.00'))
        self.assertEqual(work_data[0]['subtotal'], Decimal('400.00'))

    def test_worker_summary_shows_id_and_records_payment(self):
        user = get_user_model().objects.create_user(username='worker-summary-payment-test')
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-SUMMARY',
            name='Summary Payment Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0142',
            machine_number=create_machine(user, 'M-7'),
        )
        self.client.force_login(user)

        list_response = self.client.get(reverse('tracker:worker-summary-list'))
        payment_url = reverse('tracker:worker-summary-payment', args=[worker.pk])
        form_response = self.client.get(payment_url)

        self.assertEqual(list_response.status_code, 200)
        self.assertContains(list_response, worker.worker_id)
        self.assertContains(list_response, payment_url)
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, 'Record Worker Payment')

        response = self.client.post(
            payment_url,
            {
                'payment_date': timezone.localdate().isoformat(),
                'amount': '25.00',
                'remark': 'Test payment',
            },
        )

        self.assertRedirects(response, reverse('tracker:worker-summary-list'))
        payment = WorkerPayment.objects.get(worker=worker)
        self.assertEqual(payment.amount, Decimal('25.00'))
        self.assertEqual(payment.owner, user)

    def test_invoice_list_renders_client_payments(self):
        user = get_user_model().objects.create_user(username='invoice-payment-list-test')
        client = Client.objects.create(
            owner=user,
            name='Payment Test Client',
            phone_number='555-0130',
            farm_location='Test farm_location',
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
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Invoice Test Group')
        self.client.force_login(user)

        response = self.client.get(reverse('tracker:invoice-create'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, client.name)
        self.assertContains(response, client.client_id)
        self.assertContains(response, client.phone_number)
        self.assertContains(response, group.name)
        self.assertContains(response, 'Search by name, client ID, or phone')
        self.assertContains(response, 'Select a group')

    def test_invoice_form_resolves_client_by_name_id_or_phone(self):
        user = get_user_model().objects.create_user(username='invoice-client-lookup-test')
        client = Client.objects.create(
            owner=user,
            name='Unique Lookup Client',
            phone_number='555-0199',
            farm_location='Lookup Farm',
            farm_size='1.00',
        )
        form = InvoiceForm(user=user)

        for value in (client.name, client.client_id, client.phone_number):
            form.cleaned_data = {'client': value}
            self.assertEqual(form.clean_client(), client)

    def test_create_invoice_persists_member_work_item_session_times(self):
        user = get_user_model().objects.create_user(username='invoice-member-test')
        client = Client.objects.create(
            owner=user,
            name='Member Test Client',
            phone_number='555-0120',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Member Test Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-MEMBER',
            name='Member Test Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0121',
            machine_number=create_machine(user, 'M-2'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': client.pk,
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '09:00',
                'invoice_dates-0-session_one_end': '12:00',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['09:00'],
                'member_session_one_end[]': ['12:00'],
                'member_session_two_start[]': [''],
                'member_session_two_end[]': [''],
                'member_worker_ids_1[]': [str(worker.pk)],
                'member_session_one_start_1[]': ['10:00'],
                'member_session_one_end_1[]': ['13:00'],
                'member_session_two_start_1[]': [''],
                'member_session_two_end_1[]': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('tracker:invoice-list'))
        item = InvoiceMemberWorkItem.objects.get(invoice__client=client)
        self.assertEqual(item.session_one_start.strftime('%H:%M'), '09:00')
        self.assertEqual(item.session_one_end.strftime('%H:%M'), '12:00')
        self.assertEqual(item.total_hours, 3)

    def test_create_invoice_across_date_range_supports_typed_client(self):
        user = get_user_model().objects.create_user(username='invoice-range-test')
        client = Client.objects.create(
            owner=user,
            name='Range Test Client',
            phone_number='555-0122',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Range Test Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-RANGE',
            name='Range Test Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0123',
            machine_number=create_machine(user, 'M-RANGE'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': str(client),
                'client_hourly_rate': '100.00',
                'group': group.pk,
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '2',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': '2026-11-24',
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '09:00',
                'invoice_dates-0-session_one_end': '12:00',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'invoice_dates-1-date': '2026-11-25',
                'invoice_dates-1-group': str(group.pk),
                'invoice_dates-1-session_one_start': '10:00',
                'invoice_dates-1-session_one_end': '13:00',
                'invoice_dates-1-session_two_start': '',
                'invoice_dates-1-session_two_end': '',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['09:00'],
                'member_session_one_end[]': ['12:00'],
                'member_session_two_start[]': [''],
                'member_session_two_end[]': [''],
                'member_worker_ids_1[]': [str(worker.pk)],
                'member_session_one_start_1[]': ['10:00'],
                'member_session_one_end_1[]': ['13:00'],
                'member_session_two_start_1[]': [''],
                'member_session_two_end_1[]': [''],
            },
        )
        self.assertEqual(response.status_code, 302)
        invoice = Invoice.objects.get(client=client)
        self.assertEqual(invoice.date.isoformat(), '2026-11-24')
        self.assertEqual(invoice.invoice_dates.count(), 2)
        items = list(invoice.member_work_items.order_by('work_date'))
        self.assertEqual([item.work_date for item in items], [
            date(2026, 11, 24),
            date(2026, 11, 25),
        ])
        self.assertEqual(items[0].session_one_start.strftime('%H:%M'), '09:00')
        self.assertEqual(items[1].session_one_start.strftime('%H:%M'), '10:00')

    def test_create_invoice_supports_multiple_formset_items_for_same_date(self):
        user = get_user_model().objects.create_user(username='invoice-same-date-test')
        client = Client.objects.create(
            owner=user,
            name='Same Date Client',
            phone_number='555-0130',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Same Date Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-SAME-DATE',
            name='Same Date Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0131',
            machine_number=create_machine(user, 'M-SAME-DATE'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': client.pk,
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '2',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': '2026-11-24',
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '09:00',
                'invoice_dates-0-session_one_end': '12:00',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'invoice_dates-1-date': '2026-11-24',
                'invoice_dates-1-group': str(group.pk),
                'invoice_dates-1-session_one_start': '10:00',
                'invoice_dates-1-session_one_end': '13:00',
                'invoice_dates-1-session_two_start': '',
                'invoice_dates-1-session_two_end': '',
                'member_worker_ids_0[]': [str(worker.pk)],
                'member_session_one_start_0[]': ['09:00'],
                'member_session_one_end_0[]': ['12:00'],
                'member_session_two_start_0[]': [''],
                'member_session_two_end_0[]': [''],
                'member_worker_ids_1[]': [str(worker.pk)],
                'member_session_one_start_1[]': ['10:00'],
                'member_session_one_end_1[]': ['13:00'],
                'member_session_two_start_1[]': [''],
                'member_session_two_end_1[]': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        invoice = Invoice.objects.get(client=client)
        self.assertEqual(invoice.invoice_dates.count(), 2)
        items = list(invoice.member_work_items.order_by('session_one_start'))
        self.assertEqual(len(items), 2)
        self.assertEqual(
            [item.session_one_start.strftime('%H:%M') for item in items],
            ['09:00', '10:00'],
        )

    def test_update_invoice_removes_marked_date_and_its_work_items(self):
        user = get_user_model().objects.create_user(username='invoice-delete-date-test')
        client = Client.objects.create(
            owner=user,
            name='Delete Date Client',
            phone_number='555-0134',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Delete Date Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-DELETE-DATE',
            name='Delete Date Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0135',
            machine_number=create_machine(user, 'M-DELETE-DATE'),
        )
        invoice = Invoice.objects.create(
            owner=user,
            date=date(2026, 11, 24),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
        )
        invoice_dates = [
            InvoiceDate.objects.create(
                invoice=invoice,
                date=date(2026, 11, day),
                group=group,
                session_one_start='09:00',
                session_one_end='12:00',
            )
            for day in (24, 25)
        ]
        for invoice_date in invoice_dates:
            InvoiceMemberWorkItem.objects.create(
                invoice=invoice,
                worker=worker,
                work_date=invoice_date.date,
                group_name=group.name,
                hourly_rate='100.00',
                worker_hourly_wage='20.00',
                session_one_start='09:00',
                session_one_end='12:00',
                total_hours='3.0000',
            )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-update', args=[invoice.pk]),
            {
                'client': str(client),
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '2',
                'invoice_dates-INITIAL_FORMS': '2',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-id': str(invoice_dates[0].pk),
                'invoice_dates-0-date': '2026-11-24',
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '09:00',
                'invoice_dates-0-session_one_end': '12:00',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'invoice_dates-1-id': str(invoice_dates[1].pk),
                'invoice_dates-1-date': '2026-11-25',
                'invoice_dates-1-group': str(group.pk),
                'invoice_dates-1-session_one_start': '09:00',
                'invoice_dates-1-session_one_end': '12:00',
                'invoice_dates-1-session_two_start': '',
                'invoice_dates-1-session_two_end': '',
                'invoice_dates-1-DELETE': 'on',
                'member_worker_ids_0[]': [str(worker.pk)],
                'member_session_one_start_0[]': ['09:00'],
                'member_session_one_end_0[]': ['12:00'],
                'member_session_two_start_0[]': [''],
                'member_session_two_end_0[]': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(invoice.invoice_dates.count(), 1)
        remaining_item = invoice.member_work_items.get()
        self.assertEqual(remaining_item.work_date, date(2026, 11, 24))

    def test_invoice_date_delete_endpoint_removes_date_and_work_immediately(self):
        user = get_user_model().objects.create_user(username='invoice-delete-immediate-test')
        client = Client.objects.create(
            owner=user,
            name='Immediate Delete Client',
            phone_number='555-0136',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Immediate Delete Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-IMMEDIATE',
            name='Immediate Delete Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0137',
            machine_number=create_machine(user, 'M-DELETE-IMMEDIATE'),
        )
        invoice = Invoice.objects.create(
            owner=user,
            date=date(2026, 11, 24),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            transport_charges='0.00',
        )
        dates = [
            InvoiceDate.objects.create(
                invoice=invoice,
                date=date(2026, 11, day),
                group=group,
                session_one_start='09:00',
                session_one_end='12:00',
            )
            for day in (24, 25)
        ]
        for invoice_date in dates:
            InvoiceMemberWorkItem.objects.create(
                invoice=invoice,
                worker=worker,
                work_date=invoice_date.date,
                group_name=group.name,
                hourly_rate='100.00',
                worker_hourly_wage='20.00',
                session_one_start='09:00',
                session_one_end='12:00',
                total_hours='3.0000',
            )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-date-delete', args=[invoice.pk, dates[1].pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(InvoiceDate.objects.filter(pk=dates[1].pk).exists())
        self.assertFalse(invoice.member_work_items.filter(work_date=date(2026, 11, 25)).exists())
        invoice.refresh_from_db()
        self.assertEqual(invoice.date, date(2026, 11, 24))

    def test_member_work_item_accepts_html_and_clock_time_formats(self):
        user = get_user_model().objects.create_user(username='invoice-time-format-test')
        client = Client.objects.create(
            owner=user,
            name='Time Format Client',
            phone_number='555-0130',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Time Format Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-TIME-FORMAT',
            name='W1',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0131',
            machine_number=create_machine(user, 'M-TIME'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': str(client),
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '08:00',
                'invoice_dates-0-session_one_end': '10:00',
                'invoice_dates-0-session_two_start': '13:00',
                'invoice_dates-0-session_two_end': '16:30',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['08:00'],
                'member_session_one_end[]': ['10:00:00'],
                'member_session_two_start[]': ['1:00 PM'],
                'member_session_two_end[]': ['04:30 PM'],
            },
        )

        self.assertEqual(response.status_code, 302)
        item = InvoiceMemberWorkItem.objects.get(invoice__client=client)
        self.assertEqual(item.session_one_end.strftime('%H:%M'), '10:00')
        self.assertEqual(item.session_two_start.strftime('%H:%M'), '13:00')
        self.assertEqual(item.session_two_end.strftime('%H:%M'), '16:30')

    def test_member_session_two_end_accepts_custom_time_not_default(self):
        user = get_user_model().objects.create_user(username='invoice-session-two-test')
        client = Client.objects.create(
            owner=user,
            name='Session Two Client',
            phone_number='555-0126',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Session Two Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-SESSION-TWO',
            name='Session Two Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0127',
            machine_number=create_machine(user, 'M-S2'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': str(client),
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '',
                'invoice_dates-0-session_one_end': '',
                'invoice_dates-0-session_two_start': '13:00',
                'invoice_dates-0-session_two_end': '16:30',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': [''],
                'member_session_one_end[]': [''],
                'member_session_two_start[]': ['13:00'],
                'member_session_two_end[]': ['16:30'],
            },
        )

        self.assertEqual(response.status_code, 302)
        item = InvoiceMemberWorkItem.objects.get(invoice__client=client)
        self.assertEqual(item.session_two_start.strftime('%H:%M'), '13:00')
        self.assertEqual(item.session_two_end.strftime('%H:%M'), '16:30')
        self.assertEqual(item.total_hours, Decimal('3.5000'))

    def test_invoice_submit_uses_date_session_fallback_on_first_click(self):
        user = get_user_model().objects.create_user(username='invoice-first-click-test')
        client = Client.objects.create(
            owner=user,
            name='First Click Client',
            phone_number='555-0128',
            farm_location='Test farm',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='First Click Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-FIRST-CLICK',
            name='First Click Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0129',
            machine_number=create_machine(user, 'M-FIRST'),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-create'),
            {
                'client': str(client),
                'client_hourly_rate': '100.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '0',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '',
                'invoice_dates-0-session_one_end': '',
                'invoice_dates-0-session_two_start': '12:30',
                'invoice_dates-0-session_two_end': '17:15',
                'member_worker_ids[]': [str(worker.pk)],
            },
        )

        self.assertEqual(response.status_code, 302)
        item = InvoiceMemberWorkItem.objects.get(invoice__client=client)
        self.assertEqual(item.session_two_start.strftime('%H:%M'), '12:30')
        self.assertEqual(item.session_two_end.strftime('%H:%M'), '17:15')
        self.assertEqual(item.total_hours, Decimal('4.7500'))

    def test_update_invoice_edits_existing_invoice_and_member_work(self):
        user = get_user_model().objects.create_user(username='invoice-update-test')
        client = Client.objects.create(
            owner=user,
            name='Update Test Client',
            phone_number='555-0122',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Update Test Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-UPDATE',
            name='Update Test Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0123',
            machine_number=create_machine(user, 'M-3'),
        )
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            session_one_start='09:00',
            session_one_end='12:00',
            transport_charges='0.00',
        )
        invoice_date = InvoiceDate.objects.create(
            invoice=invoice,
            date=invoice.date,
            group=group,
            session_one_start='09:00',
            session_one_end='12:00',
        )
        InvoiceMemberWorkItem.objects.create(
            invoice=invoice,
            worker=worker,
            work_date=invoice.date,
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            session_one_start='09:00',
            session_one_end='12:00',
            total_hours='3.0000',
        )
        self.client.force_login(user)

        edit_response = self.client.get(reverse('tracker:invoice-update', args=[invoice.pk]))
        self.assertEqual(edit_response.status_code, 200)
        self.assertContains(edit_response, '09:00')
        self.assertContains(edit_response, '12:00')

        response = self.client.post(
            reverse('tracker:invoice-update', args=[invoice.pk]),
            {
                'client': client.pk,
                'client_hourly_rate': '125.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '1',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-id': str(invoice_date.pk),
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '08:00',
                'invoice_dates-0-session_one_end': '10:30',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['08:00'],
                'member_session_one_end[]': ['10:30'],
                'member_session_two_start[]': [''],
                'member_session_two_end[]': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Invoice.objects.count(), 1)
        invoice.refresh_from_db()
        self.assertEqual(invoice.client_hourly_rate, 125)
        item = InvoiceMemberWorkItem.objects.get(invoice=invoice)
        self.assertEqual(item.total_hours, Decimal('2.5000'))
        self.assertEqual(item.invoice_line_total, Decimal('312.50'))
        self.assertEqual(item.worker_earnings, Decimal('50.00'))

    def test_invalid_member_time_does_not_save_invoice_changes(self):
        user = get_user_model().objects.create_user(username='invoice-invalid-time-test')
        client = Client.objects.create(
            owner=user,
            name='Invalid Time Client',
            phone_number='555-0124',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Invalid Time Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-INVALID-TIME',
            name='Invalid Time Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0125',
            machine_number=create_machine(user, 'M-4'),
        )
        invoice = Invoice.objects.create(
            owner=user,
            date=timezone.localdate(),
            client=client,
            client_hourly_rate='100.00',
            group=group,
            session_one_start='09:00',
            session_one_end='12:00',
            transport_charges='0.00',
        )
        invoice_date = InvoiceDate.objects.create(
            invoice=invoice,
            date=invoice.date,
            group=group,
            session_one_start='09:00',
            session_one_end='12:00',
        )
        InvoiceMemberWorkItem.objects.create(
            invoice=invoice,
            worker=worker,
            work_date=invoice.date,
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            session_one_start='09:00',
            session_one_end='12:00',
            total_hours='3.0000',
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse('tracker:invoice-update', args=[invoice.pk]),
            {
                'client': client.pk,
                'client_hourly_rate': '125.00',
                'transport_charges': '0.00',
                'adjustments': '0.00',
                'invoice_dates-TOTAL_FORMS': '1',
                'invoice_dates-INITIAL_FORMS': '1',
                'invoice_dates-MIN_NUM_FORMS': '0',
                'invoice_dates-MAX_NUM_FORMS': '1000',
                'invoice_dates-0-id': str(invoice_date.pk),
                'invoice_dates-0-date': timezone.localdate().isoformat(),
                'invoice_dates-0-group': str(group.pk),
                'invoice_dates-0-session_one_start': '09:00',
                'invoice_dates-0-session_one_end': '12:00',
                'invoice_dates-0-session_two_start': '',
                'invoice_dates-0-session_two_end': '',
                'member_worker_ids[]': [str(worker.pk)],
                'member_session_one_start[]': ['09:00'],
                'member_session_one_end[]': ['12:00'],
                'member_session_two_start[]': ['25:00'],
                'member_session_two_end[]': [''],
            },
        )

        self.assertEqual(response.status_code, 200)
        invoice.refresh_from_db()
        self.assertEqual(invoice.client_hourly_rate, 100)
        item = InvoiceMemberWorkItem.objects.get(invoice=invoice)
        self.assertEqual(item.total_hours, Decimal('3.0000'))
        self.assertContains(response, 'Invalid time format')

    def test_client_report_uses_member_work_item_hours(self):
        user = get_user_model().objects.create_user(username='client-hours-report-test')
        client = Client.objects.create(
            owner=user,
            name='Hours Report Client',
            phone_number='555-0126',
            farm_location='Test farm_location',
            farm_size='1.00',
        )
        group = Group.objects.create(owner=user, name='Hours Report Group')
        worker = Worker.objects.create(
            owner=user,
            group=group,
            worker_id='WRK-HOURS',
            name='Hours Report Worker',
            hourly_wage='20.00',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0127',
            machine_number=create_machine(user, 'M-5'),
        )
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
            work_date=invoice.date,
            group_name=group.name,
            hourly_rate='100.00',
            worker_hourly_wage='20.00',
            total_hours='1.2500',
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse('tracker:report-list'),
            {'section': 'client', 'client_id': client.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['selected_client'], client)
        self.assertEqual(response.context['client_totals']['total_hours'], Decimal('1.25'))
        self.assertContains(response, 'name = "client_id"')
        self.assertContains(response, 'Phone: 555-0126')
        self.assertContains(response, '1.25')
        self.assertContains(response, '100.00')
        self.assertContains(response, '125.00')
        self.assertContains(response, 'Number of Workers')
        self.assertContains(response, 'Client Hourly Rate')
        self.assertEqual(response.context['client_invoices'][0]['worker_count'], 1)

    def test_day_report_includes_consumable_purchases_and_payments(self):
        user = get_user_model().objects.create_user(username='day-report-consumables-test')
        start_date = timezone.localdate().replace(day=1)
        end_date = timezone.localdate()
        previous_date = start_date - timedelta(days=1)
        worker = Worker.objects.create(
            owner=user,
            worker_id='WRK-DAY-PAYMENT',
            name='Day Payment Worker',
            bank_account_number='123',
            bank_name='Test Bank',
            bank_branch_code='001',
            phone_number='555-0130',
            machine_number=create_machine(user, 'M-DAY-PAYMENT'),
        )
        prior_consumable = Consumable.objects.create(
            owner=user,
            date=previous_date,
            payment_category='petrol',
            vendor_name='Prior Supplier',
            amount='100.00',
        )
        current_consumable = Consumable.objects.create(
            owner=user,
            date=end_date,
            payment_category='machine_spares',
            vendor_name='Current Supplier',
            amount='50.00',
        )
        ConsumablePayment.objects.create(
            consumable=prior_consumable,
            payment_date=previous_date,
            amount='10.00',
        )
        ConsumablePayment.objects.create(
            owner=user,
            consumable=current_consumable,
            payment_date=end_date,
            amount='20.00',
        )
        WorkerPayment.objects.create(
            owner=user,
            worker=worker,
            payment_date=end_date,
            amount='30.00',
            remark='Worker wages',
        )
        self.client.force_login(user)

        response = self.client.get(
            reverse('tracker:report-list'),
            {
                'section': 'transactions',
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['opening_balance'], Decimal('-110.00'))
        self.assertEqual(response.context['closing_balance'], Decimal('-210.00'))
        self.assertEqual(len(response.context['day_transactions']), 3)
        self.assertContains(response, 'Current Supplier')
        self.assertContains(response, 'Worker Payment')
        self.assertContains(response, 'WRK-DAY-PAYMENT - Day Payment Worker')
        self.assertContains(response, 'Worker wages')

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

    def test_consumable_payment_is_reflected_in_dashboard(self):
        user = get_user_model().objects.create_user(username='consumable-payment-dashboard-test')
        consumable = Consumable.objects.create(
            owner=user,
            date=timezone.localdate(),
            payment_category='petrol',
            vendor_name='Test Supplier',
            amount='100.00',
        )
        ConsumablePayment.objects.create(
            consumable=consumable,
            payment_date=timezone.localdate(),
            amount='10.00',
        )
        self.client.force_login(user)

        payment_response = self.client.post(
            reverse('tracker:consumable-payment', args=[consumable.pk]),
            {
                'payment_date': timezone.localdate().isoformat(),
                'amount': '35.00',
                'remark': 'Partial payment',
            },
        )

        self.assertEqual(payment_response.status_code, 302)
        payment = ConsumablePayment.objects.get(
            consumable=consumable,
            owner=user,
            amount='35.00',
        )
        self.assertEqual(payment.owner, user)

        dashboard_response = self.client.get(reverse('tracker:dashboard-list'))

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertEqual(
            dashboard_response.context['pending_payables_consumables'],
            Decimal('55.00'),
        )

    def test_consumable_category_suggestions_and_custom_value(self):
        user = get_user_model().objects.create_user(username='consumable-category-test')
        ConsumableCategory.objects.create(code='petrol', name='Fuel')
        self.client.force_login(user)

        form_response = self.client.get(reverse('tracker:consumable-create'))

        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, 'list="consumable-category-options"')
        self.assertContains(form_response, '<option value="Fuel">')

        existing_category_response = self.client.post(
            reverse('tracker:consumable-create'),
            {
                'date': timezone.localdate().isoformat(),
                'payment_category': 'Fuel',
                'vendor_name': 'Test Supplier',
                'amount': '12.50',
            },
        )
        self.assertEqual(existing_category_response.status_code, 302)
        self.assertTrue(
            Consumable.objects.filter(
                owner=user,
                payment_category='petrol',
            ).exists()
        )

        response = self.client.post(
            reverse('tracker:consumable-create'),
            {
                'date': timezone.localdate().isoformat(),
                'payment_category': 'One-off supplies',
                'vendor_name': 'Test Supplier',
                'amount': '12.50',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Consumable.objects.filter(
                owner=user,
                payment_category='One-off supplies',
            ).exists()
        )

    def test_adding_paid_consumable_records_payment_immediately(self):
        user = get_user_model().objects.create_user(username='consumable-paid-test')
        self.client.force_login(user)
        payment_date = timezone.localdate()

        form_response = self.client.get(reverse('tracker:consumable-create'))
        self.assertContains(form_response, 'name="paid"')

        response = self.client.post(
            reverse('tracker:consumable-create'),
            {
                'date': payment_date.isoformat(),
                'payment_category': 'Machine spares',
                'vendor_name': 'Paid Supplier',
                'amount': '45.50',
                'paid': 'on',
            },
        )

        self.assertEqual(response.status_code, 302)
        consumable = Consumable.objects.get(owner=user, vendor_name='Paid Supplier')
        payment = ConsumablePayment.objects.get(consumable=consumable)
        self.assertEqual(payment.owner, user)
        self.assertEqual(payment.payment_date, payment_date)
        self.assertEqual(payment.amount, Decimal('45.50'))
        self.assertEqual(payment.remark, 'Consumable Payment')

    def test_remove_old_queue_entries_keeps_recent_entries(self):
        user = get_user_model().objects.create_user(username='queue-cleanup-test')
        old_entry = QueueEntry.objects.create(
            owner=user,
            commitment_time=timezone.now() - timedelta(days=15),
            customer='Old Customer',
            phone_number='555-0101',
            farm_size='1.00',
        )
        recent_entry = QueueEntry.objects.create(
            owner=user,
            commitment_time=timezone.now() - timedelta(days=7),
            customer='Recent Customer',
            phone_number='555-0102',
            farm_size='2.00',
        )
        other_entry = QueueEntry.objects.create(
            owner=get_user_model().objects.create_user(username='queue-cleanup-other'),
            commitment_time=timezone.now() - timedelta(days=30),
            customer='Other Customer',
            phone_number='555-0103',
            farm_size='3.00',
        )
        self.client.force_login(user)

        list_response = self.client.get(reverse('tracker:queue-list'))
        cleanup_response = self.client.post(reverse('tracker:queue-remove-old'))

        self.assertEqual(list_response.status_code, 200)
        self.assertContains(list_response, 'Remove Entries Older Than 2 Weeks')
        self.assertContains(list_response, '(1)')
        self.assertRedirects(cleanup_response, reverse('tracker:queue-list'))
        self.assertFalse(QueueEntry.objects.filter(pk=old_entry.pk).exists())
        self.assertTrue(QueueEntry.objects.filter(pk=recent_entry.pk).exists())
        self.assertTrue(QueueEntry.objects.filter(pk=other_entry.pk).exists())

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
