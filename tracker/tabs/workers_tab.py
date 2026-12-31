from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from decimal import Decimal

from ..forms import WorkerForm
from ..models import Worker, Group
from .base import OwnerScopedCrudTab, TabDefinition


class WorkersTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = 'Workers',
        route_name = 'tracker:worker-list',
        active_route_names = ('worker-list', 'worker-create', 'worker-update', 'worker-suspend')
    )

    model = Worker
    form_class = WorkerForm
    list_template = 'tracker/worker_list.html'
    form_template = 'tracker/worker_form.html'
    list_context_name = 'workers'
    create_title = 'Add Worker'
    update_title = 'Update Worker'

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related('group')
        search_query = request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(worker_id__icontains = search_query) |
                Q(name__icontains = search_query) |
                Q(group__name__icontains = search_query) |
                Q(machine_number__chassis_number__icontains = search_query) |
                Q(phone_number__icontains = search_query) |
                Q(aadhaar__icontains = search_query)
            )
        return queryset

    def get_list_context(self, request):
        context = super().get_list_context(request)
        workers = list(context['workers'])
        workers.sort(
            key = lambda worker: (
                1 if worker.group is None else 0,
                worker.group.name.casefold() if worker.group else '',
                worker.name.casefold(),
                worker.worker_id.casefold(),
            )
        )
        for worker in workers:
            worker.is_past_worker = bool(
                worker.group
                and 'past' in worker.group.name.casefold()
                and 'worker' in worker.group.name.casefold()
            )
        context['workers'] = workers
        context['search_query'] = request.GET.get('q', '').strip()
        owned_workers = Worker.objects.filter(owner=request.user).select_related('group')
        suspended_count = sum(1 for worker in owned_workers if self._is_past_worker(worker))
        active_count = owned_workers.count() - suspended_count
        context['worker_count'] = owned_workers.count()
        context['active_worker_count'] = active_count
        context['suspended_worker_count'] = suspended_count
        return context

    @staticmethod
    def _is_past_worker(worker):
        return bool(
            worker.group
            and 'past' in worker.group.name.casefold()
            and 'worker' in worker.group.name.casefold()
        )

    @staticmethod
    def _outstanding_balance(worker):
        total_earnings = sum(
            (item.worker_earnings for item in worker.invoice_work_items.all()),
            Decimal('0.00')
        )
        total_payments = sum(
            (payment.amount for payment in worker.payments.all()),
            Decimal('0.00')
        )
        return (total_earnings - total_payments).quantize(Decimal('0.01'))

    def suspend(self, request, pk):
        if request.method != 'POST':
            return redirect(self.definition.route_name)

        instance = get_object_or_404(self.get_queryset(request), pk=pk)
        if self._is_past_worker(instance):
            messages.info(request, f'{instance.name} is already suspended.')
            return redirect(self.definition.route_name)

        balance = self._outstanding_balance(instance)
        if balance != Decimal('0.00'):
            messages.error(
                request,
                f'Cannot suspend {instance.name}. Outstanding balance must be zero (current balance: {balance}).'
            )
            return redirect(self.definition.route_name)

        past_group = (
            Group.objects.filter(owner=request.user)
            .filter(name__iexact='Past Workers')
            .first()
        )
        if past_group is None:
            past_group = next(
                (
                    group for group in Group.objects.filter(owner=request.user)
                    if 'past' in group.name.casefold() and 'worker' in group.name.casefold()
                ),
                None
            )
        if past_group is None:
            past_group = Group.objects.create(owner=request.user, name='Past Workers')

        instance.group = past_group
        instance.machine_number = None
        instance.save(update_fields=['group', 'machine_number'])
        messages.success(request, f'{instance.name} has been suspended and moved to Past Workers.')
        return redirect(self.definition.route_name)

    def get_form_kwargs(self, request, instance = None):
        kwargs = super().get_form_kwargs(request, instance)
        kwargs['user'] = request.user
        return kwargs

    def post_save(self, request, instance, form):
        # suspend_worker = (
        #     'suspend_worker' in request.POST
        #     or 'suspend' in request.POST
        #     or 'is_suspended' in request.POST
        # )
        # if suspend_worker:
        #     return self.suspend(request, instance.pk)

        group = instance.group
        if group and 'past' in group.name.casefold() and 'worker' in group.name.casefold():
            if instance.machine_number_id:
                instance.machine_number = None
                instance.save(update_fields=['machine_number'])


