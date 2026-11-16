from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.shortcuts import render
from django.db.models import Prefetch

from ..models import (Client, ClientPayment, Consumable, ConsumableCategory, ConsumablePayment, Group, 
            Invoice, Machine, QueueEntry, Worker, WorkerPayment)
from .base import BaseTab, TabDefinition


class DashboardTab(BaseTab):
    definition = TabDefinition(
        label = "Dashboard",
        route_name = 'tracker:dashboard-list',
        active_route_names = ('dashboard-list',)
    )

    def _invoice_grand_total(self, invoice):
        labor_total = sum((item.invoice_line_total for item in invoice.member_work_items.all()), Decimal('0.00'))
        return (labor_total + invoice.transport_charges + invoice.adjustments).quantize(Decimal('0.01'))


    def list(self, request):

        
        total_clients = Client.objects.filter(owner = request.user).count()
        total_workers = Worker.objects.filter(owner = request.user).count()
        total_machines = Machine.objects.filter(owner = request.user).count()

        current_timestamp = timezone.now()
        time_horizon = current_timestamp + timedelta(days = 1)
        total_queue_size = QueueEntry.objects.filter(owner = request.user).count()
        pending_clients_in_horizon = QueueEntry.objects.filter(
                        owner = request.user,
                        commitment_time__lte = time_horizon,
                        commitment_time__gte = current_timestamp,
                        ).order_by('commitment_time')
        n_clients_in_horizon = pending_clients_in_horizon.count()
        if n_clients_in_horizon > 0:
            next_client = pending_clients_in_horizon[0]
        else:
            next_client = 'Empty'
        print(next_client)
        

        invoices = (
            Invoice.objects.filter(owner = request.user)
            .prefetch_related(
                'member_work_items',
                Prefetch(
                    'client_payments',
                    queryset = ClientPayment.objects.filter(owner = request.user),
                    to_attr = 'prefetched_client_receipts'
                )
            ).order_by('id')
        )

        pending_receivables_clients = Decimal('0.00')
        pending_payables_clients = Decimal('0.00')
        for invoice in invoices:
            grand_total = self._invoice_grand_total(invoice)
            received_total = sum(
                (receipt.amount for receipt in invoice.prefetched_client_receipts),
                Decimal('0.00')
            ).quantize(Decimal('0.01'))

            balance = (grand_total - received_total).quantize(Decimal('0.01'))
            if balance > Decimal('0.00'):
                pending_receivables_clients += balance
            elif balance < Decimal('0.00'):
                pending_payables_clients += abs(balance)

            
        workers = Worker.objects.filter(owner = request.user).prefetch_related(
            Prefetch('invoice_work_items', to_attr = 'prefetched_work_items'),
            Prefetch('payments', queryset = WorkerPayment.objects.filter(owner = request.user), 
                    to_attr = 'prefetched_payments')
        )

        pending_payables_workers = Decimal('0.00')
        for worker in workers:
            total_earnings = sum(
                (item.worker_earnings for item in worker.prefetched_work_items),
                Decimal('0.00')
            )
            total_paid = sum(
                (payment.amount for payment in worker.prefetched_payments),
                Decimal('0.00')
            )
            worker_balance = (total_earnings - total_paid).quantize(Decimal('0.01'))            
            pending_payables_workers += worker_balance

            
        total_consumables = sum(
            (consumable.amount for consumable in Consumable.objects.filter(owner = request.user)),
            Decimal('0.00')
        ).quantize(Decimal('0.01')) 

        total_consumables_payments = sum(
            (
                payment.amount
                for payment in ConsumablePayment.objects.filter(consumable__owner = request.user)
            ),
            Decimal('0.00')
        ).quantize(Decimal('0.01'))         

        pending_receivables_clients = pending_receivables_clients.quantize(Decimal('0.01'))
        pending_payables_clients = pending_payables_clients.quantize(Decimal('0.01'))
        pending_payables_workers = pending_payables_workers.quantize(Decimal('0.01'))
        pending_payables_consumables = (total_consumables - total_consumables_payments).quantize(Decimal('0.01'))

        total_pending_payables = (
            pending_payables_workers + pending_payables_consumables + pending_payables_clients
        ).quantize(Decimal('0.01'))




        context = {
            'total_clients': total_clients,
            'total_workers': total_workers,
            'total_machines': total_machines,

            'total_queue_size': total_queue_size,
            'next_client': next_client,
            'n_clients_in_horizon': n_clients_in_horizon,
            
            'pending_receivables_clients': pending_receivables_clients,
            'pending_payables_workers': pending_payables_workers,
            'pending_payables_clients': pending_payables_clients,
            'pending_payables_consumables': pending_payables_consumables,
            'total_pending_payables': total_pending_payables
        }
        return render(request, 'tracker/dashboard_list.html', context)