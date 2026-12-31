from decimal import Decimal
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from ..forms import WorkerPaymentForm
from ..models import Worker, WorkerPayment
from .base import BaseTab, TabDefinition


class WorkerSummaryTab(BaseTab):
    definition = TabDefinition(
        label = 'Worker Summary',
        route_name = 'tracker:worker-summary-list',
        active_route_names = ('worker-summary-list', 'worker-summary-payment')
    )

    @staticmethod
    def _is_past_worker(worker):
        return bool(
            worker.group
            and 'past' in worker.group.name.casefold()
            and 'worker' in worker.group.name.casefold()
        )

    def get_queryset(self, request):
        queryset = (
            Worker.objects.filter(owner = request.user)
            .select_related('group')
            .prefetch_related('invoice_work_items', 'payments')
            .order_by('name', 'worker_id')
        )

        search_query = request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains = search_query) |
                Q(worker_id__icontains = search_query) |
                Q(group__name__icontains = search_query) |
                Q(phone_number__icontains = search_query)

            )

        return queryset


    def _build_worker_rows(self, request):
        rows = []
        for worker in self.get_queryset(request):
            total_earnings = sum(
                (item.worker_earnings for item in worker.invoice_work_items.all()),
                Decimal('0.00')
            )
            total_payments = sum(
                (payment.amount for payment in worker.payments.all()),
                Decimal('0.00')
            )
            net_balance = total_earnings - total_payments
            rows.append(
                {
                'worker': worker,
                'total_earnings': total_earnings.quantize(Decimal('0.01')),
                'total_payments': total_payments.quantize(Decimal('0.01')),
                'net_balance': net_balance.quantize(Decimal('0.01')),
                'is_past_worker': self._is_past_worker(worker),
                }
            )
        return sorted(
            rows,
            key = lambda x: (
                1 if x['worker'].group is None else 0,
                x['worker'].group.name.casefold() if x['worker'].group else '',
                x['worker'].name.casefold(),
                x['worker'].worker_id.casefold(),
            )
        )


    def list(self, request):
        owned_workers = list(
            Worker.objects.filter(owner=request.user).select_related('group')
        )
        suspended_count = sum(1 for worker in owned_workers if self._is_past_worker(worker))
        active_count = len(owned_workers) - suspended_count
        return render(request, 
                      'tracker/worker_summary_list.html', 
                       {
                        'worker_rows': self._build_worker_rows(request),
                         'search_query': request.GET.get('q', '').strip(),
                         'worker_count': len(owned_workers),
                         'active_worker_count': active_count,
                         'suspended_worker_count': suspended_count,
                        }
                      )
        

    def payment(self, request, pk):
        worker = get_object_or_404(
            Worker.objects.filter(owner = request.user).select_related('group'), 
            pk = pk)
        if self._is_past_worker(worker):
            return redirect(self.definition.route_name)
        form = WorkerPaymentForm(data = request.POST or None)

        if request.method == 'POST' and form.is_valid():
            payment = form.save(commit = False)
            payment.owner = request.user
            payment.worker = worker
            payment.save()
            return redirect(self.definition.route_name)

        current_earnings = sum(
            (item.worker_earnings for item in worker.invoice_work_items.all()),
            Decimal('0.00')
        )

        current_payments = sum(
            (payment.amount for payment in worker.payments.all()),
            Decimal('0.00')
        )

        current_balance = current_earnings - current_payments

        return render(request, 
                      'tracker/worker_payment_form.html', 
                      {
                        'worker': worker,
                        'form': form,
                        'current_earnings': current_earnings.quantize(Decimal('0.01')),
                        'current_payments': current_payments.quantize(Decimal('0.01')),
                        'current_balance': current_balance.quantize(Decimal('0.01'))
                      }
                      )
