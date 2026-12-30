from decimal import Decimal
from django.utils.dateparse import parse_date

from django.shortcuts import get_object_or_404, redirect, render
from ..models import (Client, ClientPayment, Consumable, ConsumableCategory, ConsumablePayment, Group,
            Invoice, InvoiceMemberWorkItem, Machine, QueueEntry, Worker, WorkerPayment)
from .base import BaseTab, TabDefinition


class ReportTab(BaseTab):
    definition = TabDefinition(
        label = 'Report',
        route_name = 'tracker:report-list',
        active_route_names = ('report-list', )
    )

    def _invoice_totals(self, invoice):
        labor_total = sum((item.invoice_line_total for item in invoice.member_work_items.all()))
        labor_total = labor_total.quantize(Decimal('0.01'))
        grand_total = (labor_total + invoice.transport_charges + invoice.adjustments).quantize(Decimal('0.01'))
        return labor_total, grand_total

    def list(self, request):
        section = request.GET.get('section', 'client')
        if section in ('invoice', 'works'):
            section = 'works'
        elif section in ('day', 'transactions'):
            section = 'transactions'
        if section not in ('client', 'worker', 'works', 'transactions'):
            section = 'client'

        clients = Client.objects.filter(owner = request.user).order_by('name', 'client_id')
        workers = Worker.objects.filter(owner = request.user).order_by('name', 'worker_id')

        selected_client = None
        selected_worker = None
        client_invoices = []
        worker_items = []
        worker_payments = []
        day_transactions = []
        day_start_date = request.GET.get('start_date', '').strip()
        day_end_date = request.GET.get('end_date', '').strip()
        invoice_start_date = request.GET.get('invoice_start_date', '').strip()
        invoice_end_date = request.GET.get('invoice_end_date', '').strip()
        invoice_rows = []
        opening_balance = Decimal('0.00')
        closing_balance = Decimal('0.00')

        client_totals = {
            'total_hours': Decimal('0.00'),
            'hourly_rates': [],
            'total_charges': Decimal('0.00')
        }

        worker_totals = {
            'total_earnings': Decimal('0.00'),
            'total_payments': Decimal('0.00'),
            'net_balance': Decimal('0.00')
        }

        invoice_totals = {
            'invoice_count': 0,
            'total_hours': Decimal('0.00'),
            'total_transport_charges': Decimal('0.00'),
            'total_charges': Decimal('0.00')
        }

        if section == 'client':
            selected_client_id = request.GET.get('client_id')
            if selected_client_id:
                selected_client = clients.filter(pk = selected_client_id).first()

            if selected_client:
                invoices = (
                    Invoice.objects.filter(owner = request.user, client = selected_client)
                    .select_related('group', 'client')
                    .prefetch_related('member_work_items__worker')
                    .order_by('-date', '-created_at')
                )

                client_invoices = []
                hourly_rates = set()

                for invoice in invoices:
                    labor_total, grand_total = self._invoice_totals(invoice)
                    member_work_items = list(invoice.member_work_items.all())
                    invoice_total_hours = sum(
                        (item.total_hours for item in member_work_items),
                        Decimal('0.00')
                    )
                    worker_count = len({
                        item.worker_id
                        for item in member_work_items
                        if item.worker_id
                    })

                    client_totals['total_hours'] += invoice_total_hours
                    client_totals['total_charges'] += grand_total
                    hourly_rates.add(str(invoice.client_hourly_rate))

                    client_invoices.append({
                        'invoice': invoice,
                        'labor_total': labor_total,
                        'grand_total': grand_total,
                        'invoice_total_hours': invoice_total_hours.quantize(Decimal('0.01')),
                        'worker_count': worker_count
                    })

                client_totals['total_hours'] = client_totals['total_hours'].quantize(Decimal('0.01'))
                client_totals['total_charges'] = client_totals['total_charges'].quantize(Decimal('0.01'))
                client_totals['hourly_rates'] = sorted(hourly_rates)

        elif section == 'works':
            start_date = parse_date(invoice_start_date) if invoice_start_date else None
            end_date = parse_date(invoice_end_date) if invoice_end_date else None

            if start_date and end_date and start_date > end_date:
                start_date, end_date = end_date, start_date
                invoice_start_date, invoice_end_date = str(start_date), str(end_date)

            if start_date and end_date:
                invoices = (
                    Invoice.objects.filter(
                        owner=request.user,
                        date__gte=start_date,
                        date__lte=end_date,
                    )
                    .select_related('client', 'group')
                    .prefetch_related('member_work_items')
                    .order_by('-date', '-created_at')
                )

                for invoice in invoices:
                    _, grand_total = self._invoice_totals(invoice)
                    member_work_items = list(invoice.member_work_items.all())
                    worker_count = len({
                        item.worker_id
                        for item in member_work_items
                        if item.worker_id
                    })
                    total_hours = sum(
                        (item.total_hours for item in member_work_items),
                        Decimal('0.00')
                    ).quantize(Decimal('0.01'))
                    invoice_rows.append({
                        'invoice': invoice,
                        'worker_count': worker_count,
                        'group_name': invoice.primary_group.name if invoice.primary_group else '-',
                        'total_hours': total_hours,
                        'transport_charges': invoice.transport_charges,
                        'grand_total': grand_total,
                    })
                    invoice_totals['total_hours'] += total_hours
                    invoice_totals['total_transport_charges'] += invoice.transport_charges
                    invoice_totals['total_charges'] += grand_total

                invoice_totals['invoice_count'] = len(invoice_rows)
                invoice_totals['total_hours'] = invoice_totals['total_hours'].quantize(Decimal('0.01'))
                invoice_totals['total_transport_charges'] = invoice_totals['total_transport_charges'].quantize(Decimal('0.01'))
                invoice_totals['total_charges'] = invoice_totals['total_charges'].quantize(Decimal('0.01'))

        elif section == 'worker':
            selected_worker_id = request.GET.get('worker_id')
            if selected_worker_id:
                selected_worker = workers.filter(pk = selected_worker_id).first()

            if selected_worker:
                worker_items = (
                    InvoiceMemberWorkItem.objects.filter(invoice__owner = request.user, worker = selected_worker)
                    .select_related('invoice', 'invoice__client', 'invoice__group', 'worker')
                    .order_by('-work_date', '-id')
                )

                worker_payments = (
                    WorkerPayment.objects.filter(owner = request.user, worker = selected_worker)
                    .order_by('-payment_date', '-id')
                )

                worker_totals['total_earnings'] = sum(
                    (item.worker_earnings for item in worker_items),
                    Decimal('0.00')
                    ).quantize(Decimal('0.01'))

                worker_totals['total_payments'] = sum(
                    (payment.amount for payment in worker_payments),
                    Decimal('0.00')
                    ).quantize(Decimal('0.01'))
                worker_totals['net_balance'] = (
                    worker_totals['total_earnings'] - worker_totals['total_payments']
                ).quantize(Decimal('0.01'))


        elif section == 'transactions':
            start_date = parse_date(day_start_date) if day_start_date else None
            end_date = parse_date(day_end_date) if day_end_date else None

            if start_date and end_date and start_date > end_date:
                start_date, end_date = end_date, start_date
                day_start_date, day_end_date = str(start_date), str(end_date)

            if start_date and end_date:
                client_receipts_base = ClientPayment.objects.filter(
                    owner = request.user).select_related('invoice__client')
                worker_payments_base = WorkerPayment.objects.filter(
                    owner = request.user).select_related('worker')
                consumables_base = Consumable.objects.filter(
                    owner = request.user)
                consumable_payments_base = ConsumablePayment.objects.filter(
                    consumable__owner = request.user).select_related('consumable')


                opening_client_receipts = sum(
                    (payment.amount for payment in client_receipts_base.filter(payment_date__lt = start_date)),
                    Decimal('0.00')
                )
                opening_worker_payments = sum(
                    (payment.amount for payment in worker_payments_base.filter(payment_date__lt = start_date)),
                    Decimal('0.00')
                )
                opening_consumables = sum(
                    (consumable.amount for consumable in consumables_base.filter(date__lt = start_date)),
                    Decimal('0.00')
                )
                opening_consumables_payments = sum(
                    (payment.amount for payment in consumable_payments_base.filter(payment_date__lt = start_date)),
                    Decimal('0.00')
                )
                
                opening_balance = (opening_client_receipts - \
                                        (opening_worker_payments + opening_consumables + opening_consumables_payments)
                                    ).quantize(Decimal('0.01'))


                client_receipts_in_range = client_receipts_base.filter(
                    payment_date__gte = start_date, payment_date__lte = end_date
                ).order_by('payment_date', 'id')
                
                worker_payments_in_range = worker_payments_base.filter(
                    payment_date__gte = start_date, payment_date__lte = end_date
                ).order_by('payment_date', 'id')

                consumables_in_range = consumables_base.filter(
                    date__gte = start_date, date__lte = end_date
                ).order_by('date', 'id')

                consumable_payments_in_range = consumable_payments_base.filter(
                    payment_date__gte = start_date, payment_date__lte = end_date
                ).order_by('payment_date', 'id')


                for payment in client_receipts_in_range:
                    day_transactions.append(
                        {
                            'date': payment.payment_date,
                            'type': 'Client Receipt',
                            'party': f"{payment.invoice.client.client_id} - {payment.invoice.client.name}",
                            'remark': payment.remark,
                            'credit': payment.amount,
                            'debit': Decimal('0.00'),
                            'net_effect': payment.amount
                        }
                    )   

                for payment in worker_payments_in_range:
                    day_transactions.append(
                        {
                            'date': payment.payment_date,
                            'type': 'Worker Payment',
                            'party': f"{payment.worker.worker_id} - {payment.worker.name}",
                            'remark': payment.remark,
                            'debit': payment.amount,
                            'credit': Decimal('0.00'),
                            'net_effect': -payment.amount
                        }
                    )  

                for payment in consumable_payments_in_range:
                    day_transactions.append(
                        {
                            'date': payment.payment_date,
                            'type': 'Consumable Payment',
                            'party': f"{payment.consumable.vendor_name}",
                            'remark': payment.remark,
                            'debit': payment.amount,
                            'credit': Decimal('0.00'),
                            'net_effect': -payment.amount
                        }
                    )                  
                for consumable in consumables_in_range:
                    day_transactions.append(
                        {
                            'date': consumable.date,
                            'type': 'Consumable Payment',
                            'party': consumable.vendor_name,
                            'remark': consumable.get_payment_category_display(),
                            'debit': consumable.amount,
                            'credit': Decimal('0.00'),
                            'net_effect': -consumable.amount
                        }
                    )  

                day_transactions.sort(key = lambda x: (x['date'], x['type'], x['party']))
                period_net_change = sum(
                    (x['net_effect'] for x in day_transactions),
                    Decimal('0.00')
                ).quantize(Decimal('0.01'))

                closing_balance = (opening_balance + period_net_change).quantize(Decimal('0.01'))
                

        context = {
            'section': section,
            'clients': clients,
            'workers': workers,

            'selected_client': selected_client,
            'selected_worker': selected_worker,
            
            'client_invoices': client_invoices,
            'client_totals': client_totals,
            
            'worker_items': worker_items,
            'worker_payments': worker_payments,
            'worker_totals': worker_totals,

            'invoice_rows': invoice_rows,
            'invoice_totals': invoice_totals,
            'invoice_start_date': invoice_start_date,
            'invoice_end_date': invoice_end_date,
            
            'day_transactions': day_transactions,
            'day_start_date': day_start_date,
            'day_end_date': day_end_date,
            
            'opening_balance': opening_balance,
            'closing_balance': closing_balance
        }
        return render(request, 'tracker/report_list.html', context)

        
