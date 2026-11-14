from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from ..forms import ClientPaymentForm, InvoiceForm
from ..models import ClientPayment, Group, Invoice, InvoiceMemberWorkItem, Worker
from .base import OwnerScopedCrudTab, TabDefinition

class InvoicesTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = 'Invoice',
        route_name ='tracker:invoice-list',
        active_route_names = ('invoice-list', 'invoice-create', 'invoice-update', 
                              'invoice-summary', 'invoice-payment')
    )

    model = Invoice
    form_class = InvoiceForm
    list_template = 'tracker/invoice_list.html'
    form_template = 'tracker/invoice_form.html'
    list_context_name = 'invoices'
    create_title = 'Create Invoice'
    update_title = 'Update Invoice'

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related('client', 'group')
            .prefetch_related('member_work_items__worker', 'client_payments')
        )


    def _invoice_labor_and_grand_total(self, invoice):
        labor_total = sum((item.invoice_line_total for item in invoice.member_work_items.all()), 
                          Decimal('0.00'))
        labor_total = labor_total.quantize(Decimal('0.01'))
        grand_total = (labor_total + invoice.transport_charges + invoice.adjustments).quantize(Decimal('0.01'))
        return labor_total, grand_total


    def get_list_context(self, request):
        invoice_rows = []
        for invoice in self.get_queryset(request):
            _, grand_total = self._invoice_labor_and_grand_total(invoice)
            paid_total = sum((payment.amount for payment in invoice.client_payments.all()), Decimal('0.00'))
            outstanding_total = (grand_total - paid_total).quantize(Decimal('0.01'))
            invoice_rows.append({
                'invoice': invoice,
                'paid_total': paid_total,
                'outstanding_total': outstanding_total,
            })
        return {
            'invoice_rows': invoice_rows,
        }

    def get_form_kwargs(self, request, instance = None):
        kwargs = super().get_form_kwargs(request, instance)
        kwargs['user'] = request.user
        return kwargs


    def get_member_payload(self, request):
        groups = Group.objects.filter(owner = request.user).prefetch_related('primary_workers')
        payload = {}
        for group in groups:
            payload[str(group.pk)] = [{
                'id': worker.pk,
                'label': f'{worker.worker_id} - {worker.name}'
            }
            for worker in group.primary_workers.all().order_by('name', 'worker_id')
            ]
            
        return payload


    def _form_context(self, request, form, page_title, instance=None):
        group_members_data = self.get_member_payload(request)
        existing_member_rows = []
        if instance is not None:
            group_members = group_members_data.setdefault(str(instance.group_id), [])
            group_member_ids = {member['id'] for member in group_members}
            for item in instance.member_work_items.select_related('worker'):
                existing_member_rows.append({
                    'worker_id': item.worker_id,
                    'session_one_start': item.session_one_start.strftime('%H:%M') if item.session_one_start else '',
                    'session_one_end': item.session_one_end.strftime('%H:%M') if item.session_one_end else '',
                    'session_two_start': item.session_two_start.strftime('%H:%M') if item.session_two_start else '',
                    'session_two_end': item.session_two_end.strftime('%H:%M') if item.session_two_end else '',
                })
                if item.worker_id not in group_member_ids:
                    group_members.append({
                        'id': item.worker_id,
                        'label': f'{item.worker.worker_id} - {item.worker.name}',
                    })

        return {
            'form': form,
            'page_title': page_title,
            'group_members_data': group_members_data,
            'existing_member_rows': existing_member_rows,
        }


    def _hours_between(self, start_time, end_time):
        if not start_time or not end_time:
            return Decimal('0.00')
        start_seconds = start_time.hour * 3600 + start_time.minute * 60 + start_time.second
        end_seconds = end_time.hour * 3600 + end_time.minute * 60 + end_time.second
        return Decimal(end_seconds - start_seconds) / Decimal(3600)


    def _parse_time_or_none(self, time_str):
        if not time_str:
            return None
        return datetime.strptime(time_str, '%H:%M').time()

    def _extract_member_rows(self, request, invoice):
        worker_ids = request.POST.getlist('member_worker_ids[]')
        member_session_one_start = request.POST.getlist('member_session_one_start[]')
        member_session_one_end = request.POST.getlist('member_session_one_end[]')
        member_session_two_start = request.POST.getlist('member_session_two_start[]')
        member_session_two_end = request.POST.getlist('member_session_two_end[]')
        
        if not worker_ids:
            return None, ['At least one worker item is required.']

        try:
            member_ids = [int(worker_id) for worker_id in worker_ids]
        except ValueError:
            return None, ['Invalid worker id.']

        if len(member_ids) != len(set(member_ids)):
            return None, ['Duplicate worker ids are not allowed.']

        allowed_workers = Worker.objects.filter(owner = request.user, pk__in = member_ids)
        if invoice.pk:
            allowed_workers = allowed_workers.filter(
                Q(group = invoice.group) | Q(invoice_work_items__invoice = invoice)
            )
        else:
            allowed_workers = allowed_workers.filter(group = invoice.group)
        allowed_workers = allowed_workers.distinct()
        allowed_by_id = {worker.pk: worker for worker in allowed_workers}

        default_session_one_start = invoice.session_one_start.strftime('%H:%M') if invoice.session_one_start else ''
        default_session_one_end = invoice.session_one_end.strftime('%H:%M') if invoice.session_one_end else ''
        default_session_two_start = invoice.session_two_start.strftime('%H:%M') if invoice.session_two_start else ''
        default_session_two_end = invoice.session_two_end.strftime('%H:%M') if invoice.session_two_end else ''

        rows = []
        for index, worker_id in enumerate(member_ids):
            worker = allowed_by_id.get(worker_id)
            if worker is None:
                return None, ['One or more member entries are not in the selected group.']
            if worker.hourly_wage is None:
                return None, [f'Hourly wage is required for {worker.name}']

            session_one_start_raw = (
                member_session_one_start[index].strip()
                if index < len(member_session_one_start)
                else default_session_one_start
            )
            
            session_one_end_raw = (
                member_session_one_end[index].strip()
                if index < len(member_session_one_end)
                else default_session_one_end
            )

            session_two_start_raw = (
                member_session_two_start[index].strip()
                if index < len(member_session_two_start)
                else default_session_two_start
            )
            
            session_two_end_raw = (
                member_session_two_end[index].strip()
                if index < len(member_session_two_end)
                else default_session_two_end
            )

            try:
                session_one_start = self._parse_time_or_none(session_one_start_raw)
                session_one_end = self._parse_time_or_none(session_one_end_raw)
                session_two_start = self._parse_time_or_none(session_two_start_raw)
                session_two_end = self._parse_time_or_none(session_two_end_raw)
            except ValueError:
                return None, [f'Invalid time format for {worker.name}. Use HH:MM']
            
            if bool(session_one_start) != bool(session_one_end):
                return None, [f'Session 1 start and end time are required for {worker.name}']
            if bool(session_two_start) != bool(session_two_end):
                return None, [f'Session 2 start and end time are required for {worker.name}']
            
            has_session_one = bool(session_one_start) and bool(session_one_end)
            has_session_two = bool(session_two_start) and bool(session_two_end)
            if not has_session_one and not has_session_two:
                return None, [f'At least one session is required for {worker.name}']

            if has_session_one and session_one_end <= session_one_start:
                return None, [f'Invalid session 1 time for {worker.name}']
            if has_session_two and session_two_end <= session_two_start:
                return None, [f'Invalid session 2 time for {worker.name}']
            if (
                has_session_one
                and has_session_two
                and session_one_start < session_two_end
                and session_two_start < session_one_end
            ):
                return None, [f'Sessions overlap for {worker.name}']

            total_hours = (
                self._hours_between(session_one_start, session_one_end)
                + self._hours_between(session_two_start, session_two_end)
            )

                
            rows.append({
                'worker': worker,
                'session_one_start': session_one_start,
                'session_one_end': session_one_end,
                'session_two_start': session_two_start,
                'session_two_end': session_two_end,
                'total_hours': total_hours,
            })
        return rows, []
                

    def _persist_member_rows(self, instance, rows):
        InvoiceMemberWorkItem.objects.filter(invoice = instance).delete()

        new_items = []
        for row in rows:
            worker = row['worker']
            new_items.append(
                InvoiceMemberWorkItem(
                    invoice = instance,
                    worker = worker,
                    work_date = instance.date,
                    group_name = instance.group.name,
                    hourly_rate = instance.client_hourly_rate,
                    worker_hourly_wage = worker.hourly_wage,
                    session_one_start = row['session_one_start'],
                    session_one_end = row['session_one_end'],
                    session_two_start = row['session_two_start'],
                    session_two_end = row['session_two_end'],
                    total_hours = row['total_hours'],
                )
            )

            worker.group = instance.group
            worker.last_work_date = instance.date
            worker.last_session_one_start = row['session_one_start']
            worker.last_session_one_end = row['session_one_end']
            worker.last_session_two_start = row['session_two_start']
            worker.last_session_two_end = row['session_two_end']
            worker.save(
                update_fields = [
                    'group',
                    'last_work_date',
                    'last_session_one_start',
                    'last_session_one_end',
                    'last_session_two_start',
                    'last_session_two_end',
                ]
            )
        InvoiceMemberWorkItem.objects.bulk_create(new_items)


    def list(self, request):
        return render(request, self.list_template, self.get_list_context(request))

                
    def create(self, request):
        form = self.form_class(**self.get_form_kwargs(request))
        if request.method == 'POST' and form.is_valid():
            instance = form.save(commit=False)
            rows, errors = self._extract_member_rows(request, instance)
            if errors:
                for error in errors:
                    form.add_error(None, error)
                return render(request, 
                              self.form_template, 
                              self._form_context(request, form, self.create_title))
                
            with transaction.atomic():
                self.save_instance(request, instance, form)
                self._persist_member_rows(instance, rows)
            return redirect(self.definition.route_name)

        return render(request, 
                    self.form_template, 
                    self._form_context(request, form, self.create_title))
        
                
    def update(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        form = self.form_class(**self.get_form_kwargs(request, instance = instance))
        if request.method == 'POST' and form.is_valid():
            updated_instance = form.save(commit=False)
            rows, errors = self._extract_member_rows(request, updated_instance)
            if errors:
                for error in errors:
                    form.add_error(None, error)
                return render(request, 
                              self.form_template, 
                              self._form_context(request, form, self.update_title, updated_instance))
            with transaction.atomic():
                self.save_instance(request, updated_instance, form)
                self._persist_member_rows(updated_instance, rows)
            return redirect(self.definition.route_name)

        return render(request, 
                    self.form_template, 
                    self._form_context(request, form, self.update_title, instance))
        
        
    def summary(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        work_items = instance.member_work_items.select_related('worker').all()

        member_rows = []
        total_hours = Decimal('0.00')
        labor_total = Decimal('0.00')

        for item in work_items:
            subtotal = item.invoice_line_total
            total_hours += item.total_hours
            labor_total += subtotal
            member_rows.append({
                'item': item,
                'subtotal': subtotal,
                'hours': item.total_hours.quantize(Decimal('0.01')),
            })
        
        grand_total = (labor_total + instance.transport_charges + instance.adjustments).quantize(Decimal('0.01'))
                
        return render(
            request,
            'tracker/invoice_summary.html',
            {
                'invoice': instance,
                'member_rows': member_rows,
                'total_hours': total_hours,
                'labor_total': labor_total,
                'grand_total': grand_total,
            }
        )

                
    def payment(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        form = ClientPaymentForm(data = request.POST or None)

        _, grand_total = self._invoice_labor_and_grand_total(instance)
        paid_total = sum((payment.amount for payment in instance.client_payments.all()), Decimal('0.00')).quantize(Decimal('0.01'))
        outstanding_total = (grand_total - paid_total).quantize(Decimal('0.01'))

        if request.method == 'POST' and form.is_valid():
            payment = form.save(commit = False)
            payment.invoice = instance
            payment.owner = request.user
            payment.save()
            return redirect(self.definition.route_name)
                
        return render(
            request,
            'tracker/invoice_payment_form.html',
            {
                'invoice': instance,
                'form': form,
                'paid_total': paid_total,
                'grand_total': grand_total,
                'outstanding_total': outstanding_total,
            }
        )
        