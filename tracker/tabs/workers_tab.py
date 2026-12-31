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
        active_route_names = ('worker-list', 'worker-create', 'worker-update')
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
                Q(phone_number__icontains = search_query)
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
        context['workers'] = workers
        context['search_query'] = request.GET.get('q', '').strip()
        context['worker_count'] = Worker.objects.filter(owner=request.user).count()
        return context

    def get_form_kwargs(self, request, instance = None):
        kwargs = super().get_form_kwargs(request, instance)
        kwargs['user'] = request.user
        return kwargs

    def post_save(self, request, instance, form):
        suspend_worker = form.cleaned_data.get('suspend_worker', False)
        if suspend_worker:
            total_earnings = sum(
                (item.worker_earnings for item in instance.invoice_work_items.all()),
                Decimal('0.00')
            )
            total_payments = sum(
                (payment.amount for payment in instance.payments.all()),
                Decimal('0.00')
            )
            balance = (total_earnings - total_payments).quantize(Decimal('0.01'))
            if balance != Decimal('0.00'):
                form.add_error(
                    'suspend_worker',
                    f'Cannot suspend worker. Outstanding balance must be zero (current balance: {balance}).'
                )
                return None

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

        group = instance.group
        if group and 'past' in group.name.casefold() and 'worker' in group.name.casefold():
            if instance.machine_number_id:
                instance.machine_number = None
                instance.save(update_fields=['machine_number'])


