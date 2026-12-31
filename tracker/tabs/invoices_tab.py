from datetime import datetime
from decimal import Decimal
import re

from django.http import JsonResponse
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from ..forms import ClientPaymentForm, InvoiceForm, InvoiceDateFormSet
from ..models import ClientPayment, Group, Invoice, InvoiceDate, InvoiceMemberWorkItem, Worker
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
        queryset = (
            super()
            .get_queryset(request)
            .select_related('client', 'group')
            .prefetch_related('member_work_items__worker', 'client_payments')
        )
        search_query = request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(client__name__icontains=search_query)
                | Q(client__client_id__icontains=search_query)
                | Q(client__phone_number__icontains=search_query)
            )
        return queryset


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
            total_hours = sum(
                (item.total_hours for item in invoice.member_work_items.all()),
                Decimal('0.00'),
            ).quantize(Decimal('0.01'))
            paid_total = sum((payment.amount for payment in invoice.client_payments.all()), Decimal('0.00'))
            outstanding_total = (grand_total - paid_total).quantize(Decimal('0.01'))
            invoice_rows.append({
                'invoice': invoice,
                'total_hours': total_hours,
                'paid_total': paid_total,
                'outstanding_total': outstanding_total,
            })
        return {
            'invoice_rows': invoice_rows,
            'search_query': request.GET.get('q', '').strip(),
        }

    def get_form_kwargs(self, request, instance = None):
        kwargs = super().get_form_kwargs(request, instance)
        kwargs['user'] = request.user
        return kwargs


    def get_member_payload(self, request):
        groups = Group.objects.filter(owner = request.user).prefetch_related('primary_workers')
        payload = {}
        for group in groups:
            workers = group.primary_workers.all().order_by('name', 'worker_id')
            payload[str(group.pk)] = [{
                'id': worker.pk,
                'serial': serial,
                'label': f'{worker.worker_id} - {worker.name}'
            }
            for serial, worker in enumerate(workers, start=1)
            ]
            
        return payload


    def _form_context(self, request, form, date_formset, page_title, instance=None):
        group_members_data = self.get_member_payload(request)
        existing_member_rows_by_date = []
        invoice_grand_total = Decimal('0.00')
        if instance is not None:
            labor_total = sum(
                (item.invoice_line_total for item in instance.member_work_items.all()),
                Decimal('0.00'),
            ).quantize(Decimal('0.01'))
            invoice_grand_total = (
                labor_total + instance.transport_charges + instance.adjustments
            ).quantize(Decimal('0.01'))
            for invoice_date in instance.invoice_dates.select_related('group').prefetch_related('invoice__member_work_items__worker'):
                date_rows = []
                for item in invoice_date.invoice.member_work_items.select_related('worker').filter(work_date=invoice_date.date):
                    date_rows.append({
                        'worker_id': item.worker_id,
                        'session_one_start': item.session_one_start.strftime('%H:%M') if item.session_one_start else '',
                        'session_one_end': item.session_one_end.strftime('%H:%M') if item.session_one_end else '',
                        'session_two_start': item.session_two_start.strftime('%H:%M') if item.session_two_start else '',
                        'session_two_end': item.session_two_end.strftime('%H:%M') if item.session_two_end else '',
                    })
                existing_member_rows_by_date.append(date_rows)

        return {
            'form': form,
            'page_title': page_title,
            'invoice_pk': instance.pk if instance else '',
            'group_members_data': group_members_data,
            'existing_member_rows_by_date': existing_member_rows_by_date,
            'client_options': form.client_options,
            'date_formset': date_formset,
            'invoice_grand_total': invoice_grand_total,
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
        value = str(time_str).strip()

        if re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?', value):
            return datetime.strptime(
                value.split('.')[0],
                '%H:%M:%S' if len(value.split(':')) == 3 else '%H:%M',
            ).time()

        match = re.fullmatch(r'(1[0-2]|0?[1-9]):([0-5]\d)\s*([AaPp][Mm])', value)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2))
            if match.group(3).upper() == 'PM' and hour != 12:
                hour += 12
            if match.group(3).upper() == 'AM' and hour == 12:
                hour = 0
            return datetime.strptime(f'{hour:02d}:{minute:02d}', '%H:%M').time()

        raise ValueError('Invalid time')

    def _extract_member_rows(self, request, invoice, date_formset):
        rows_by_form_index = {}

        active_forms = [
            (form_index, form) for form_index, form in enumerate(date_formset.forms)
            if hasattr(form, 'cleaned_data')
            and form.cleaned_data
            and not form.cleaned_data.get('DELETE')
        ]
        if not active_forms:
            return None, ['At least one work date is required.']

        for date_index, date_form in active_forms:
            data = date_form.cleaned_data
            group = data['group']
            suffix = str(date_index)
            date_fallback_times = {
                'session_one_start': data.get('session_one_start'),
                'session_one_end': data.get('session_one_end'),
                'session_two_start': data.get('session_two_start'),
                'session_two_end': data.get('session_two_end'),
            }

            worker_ids = request.POST.getlist(f'member_worker_ids_{suffix}[]')
            s1_starts = request.POST.getlist(f'member_session_one_start_{suffix}[]')
            s1_ends = request.POST.getlist(f'member_session_one_end_{suffix}[]')
            s2_starts = request.POST.getlist(f'member_session_two_start_{suffix}[]')
            s2_ends = request.POST.getlist(f'member_session_two_end_{suffix}[]')

            if date_index == 0 and not worker_ids:
                worker_ids = request.POST.getlist('member_worker_ids[]')
                s1_starts = request.POST.getlist('member_session_one_start[]')
                s1_ends = request.POST.getlist('member_session_one_end[]')
                s2_starts = request.POST.getlist('member_session_two_start[]')
                s2_ends = request.POST.getlist('member_session_two_end[]')

            if not worker_ids:
                return None, [f'At least one worker item is required for {data["date"]}.']

            try:
                member_ids = [int(worker_id) for worker_id in worker_ids]
            except ValueError:
                return None, ['Invalid worker id.']
            if len(member_ids) != len(set(member_ids)):
                return None, ['Duplicate worker ids are not allowed.']

            allowed_by_id = {
                worker.pk: worker
                for worker in Worker.objects.filter(owner=request.user, group=group, pk__in=member_ids)
            }
            date_rows = []
            for index, worker_id in enumerate(member_ids):
                worker = allowed_by_id.get(worker_id)
                if worker is None:
                    return None, [f'One or more member entries are not in the selected group for {data["date"]}.']
                if worker.hourly_wage is None:
                    return None, [f'Hourly wage is required for {worker.name}']

                member_values = [
                    s1_starts[index].strip() if index < len(s1_starts) else '',
                    s1_ends[index].strip() if index < len(s1_ends) else '',
                    s2_starts[index].strip() if index < len(s2_starts) else '',
                    s2_ends[index].strip() if index < len(s2_ends) else '',
                ]
                fallback_values = [
                    date_fallback_times['session_one_start'].strftime('%H:%M') if date_fallback_times['session_one_start'] else '',
                    date_fallback_times['session_one_end'].strftime('%H:%M') if date_fallback_times['session_one_end'] else '',
                    date_fallback_times['session_two_start'].strftime('%H:%M') if date_fallback_times['session_two_start'] else '',
                    date_fallback_times['session_two_end'].strftime('%H:%M') if date_fallback_times['session_two_end'] else '',
                ]
                raw_times = [
                    member_value or fallback_value
                    for member_value, fallback_value in zip(member_values, fallback_values)
                ]
                try:
                    s1_start, s1_end, s2_start, s2_end = [
                        self._parse_time_or_none(value) for value in raw_times
                    ]
                except ValueError:
                    return None, [f'Invalid time format for {worker.name}. Use HH:MM']

                if bool(s1_start) != bool(s1_end):
                    return None, [f'Session 1 start and end times are required for {worker.name}']
                if bool(s2_start) != bool(s2_end):
                    return None, [f'Session 2 start and end times are required for {worker.name}']
                if not (s1_start and s1_end) and not (s2_start and s2_end):
                    return None, [f'At least one session is required for {worker.name}']
                if s1_start and s1_end and s1_end < s1_start:
                    return None, [f'Invalid session 1 time for {worker.name}']
                if s2_start and s2_end and s2_end < s2_start:
                    return None, [f'Invalid session 2 time for {worker.name}']
                if s1_start and s1_end and s2_start and s2_end:
                    if s1_start < s2_end and s2_start < s1_end:
                        return None, [f'Sessions overlap for {worker.name}']

                total_hours = self._hours_between(s1_start, s1_end) + self._hours_between(s2_start, s2_end)
                date_rows.append({
                    'worker': worker,
                    'session_one_start': s1_start,
                    'session_one_end': s1_end,
                    'session_two_start': s2_start,
                    'session_two_end': s2_end,
                    'total_hours': total_hours,
                })
            rows_by_form_index[date_index] = date_rows

        return rows_by_form_index, []
                

    def _persist_member_rows(self, instance, rows_by_form_index, date_formset):
        InvoiceMemberWorkItem.objects.filter(invoice = instance).delete()

        new_items = []
        for date_index, date_form in enumerate(date_formset.forms):
            if (
                not hasattr(date_form, 'cleaned_data')
                or not date_form.cleaned_data
                or date_form.cleaned_data.get('DELETE')
            ):
                continue

            invoice_date = date_form.instance
            for row in rows_by_form_index.get(date_index, []):
                worker = row['worker']
                new_items.append(
                    InvoiceMemberWorkItem(
                        invoice = instance,
                        worker = worker,
                        work_date = invoice_date.date,
                        group_name = invoice_date.group.name,
                        hourly_rate = instance.client_hourly_rate,
                        worker_hourly_wage = worker.hourly_wage,
                        session_one_start = row['session_one_start'],
                        session_one_end = row['session_one_end'],
                        session_two_start = row['session_two_start'],
                        session_two_end = row['session_two_end'],
                        total_hours = row['total_hours'],
                    )
                )

                worker.group = invoice_date.group
                worker.last_work_date = invoice_date.date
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


    def delete_date(self, request, pk, date_pk):
        if request.method != 'POST':
            return JsonResponse({'error': 'POST required.'}, status=405)

        invoice = get_object_or_404(self.get_queryset(request), pk=pk)
        invoice_date = get_object_or_404(invoice.invoice_dates.all(), pk=date_pk)
        remaining_date = invoice.invoice_dates.exclude(pk=date_pk).order_by('date', 'id').first()
        if remaining_date is None:
            return JsonResponse({'error': 'An invoice must have at least one work date.'}, status=400)

        with transaction.atomic():
            invoice.member_work_items.filter(work_date=invoice_date.date).delete()
            invoice_date.delete()
            invoice.date = remaining_date.date
            invoice.group = remaining_date.group
            invoice.session_one_start = remaining_date.session_one_start
            invoice.session_one_end = remaining_date.session_one_end
            invoice.session_two_start = remaining_date.session_two_start
            invoice.session_two_end = remaining_date.session_two_end
            invoice.save(update_fields=[
                'date',
                'group',
                'session_one_start',
                'session_one_end',
                'session_two_start',
                'session_two_end',
            ])
        return JsonResponse({'deleted': True})


    def _get_date_formset(self, request, instance=None):
        if request.method != 'POST':
            date_formset = InvoiceDateFormSet(instance = instance)
            for date_form in date_formset.forms:
                date_form.fields['group'].queryset = Group.objects.filter(owner = request.user).order_by('name')
            return date_formset

        date_formset = InvoiceDateFormSet(data = request.POST, instance = instance)
        for date_form in date_formset.forms:
            date_form.fields['group'].queryset = Group.objects.filter(owner = request.user).order_by('name')
        return date_formset


    def _apply_date_formset_to_invoice(self, instance, date_formset):
        date_rows = [
            form.cleaned_data for form in date_formset.forms
            if hasattr(form, 'cleaned_data')
            and form.cleaned_data
            and not form.cleaned_data.get('DELETE')
        ]
        if not date_rows:
            return

        first = date_rows[0]
        instance.date = first['date']
        instance.group = first['group']
        instance.session_one_start = first.get('session_one_start')
        instance.session_one_end = first.get('session_one_end')
        instance.session_two_start = first.get('session_two_start')
        instance.session_two_end = first.get('session_two_end')


    def create(self, request):
        form = self.form_class(**self.get_form_kwargs(request))
        date_formset = self._get_date_formset(request)
        if request.method == 'POST' and form.is_valid() and date_formset.is_valid():
            instance = form.save(commit=False)
            self._apply_date_formset_to_invoice(instance, date_formset)
            rows, errors = self._extract_member_rows(request, instance, date_formset)
            if errors:
                for error in errors:
                    form.add_error(None, error)
                return render(request, 
                              self.form_template, 
                              self._form_context(request, form, date_formset, self.create_title))
                
            with transaction.atomic():
                self.save_instance(request, instance, form)
                date_formset.instance = instance
                date_formset.save()
                self._persist_member_rows(instance, rows, date_formset)
            return redirect(self.definition.route_name)

        return render(request, 
                    self.form_template, 
                    self._form_context(request, form, date_formset, self.create_title))
        
                
    def update(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        form = self.form_class(**self.get_form_kwargs(request, instance = instance))
        date_formset = self._get_date_formset(request, instance)
        if request.method == 'POST' and form.is_valid() and date_formset.is_valid():
            updated_instance = form.save(commit=False)
            self._apply_date_formset_to_invoice(updated_instance, date_formset)
            rows, errors = self._extract_member_rows(request, updated_instance, date_formset)
            if errors:
                for error in errors:
                    form.add_error(None, error)
                return render(request, 
                              self.form_template, 
                              self._form_context(request, form, date_formset, self.update_title, updated_instance))
            with transaction.atomic():
                self.save_instance(request, updated_instance, form)
                date_formset.instance = updated_instance
                date_formset.save()
                self._persist_member_rows(updated_instance, rows, date_formset)
            return redirect(self.definition.route_name)

        return render(request, 
                    self.form_template, 
                    self._form_context(request, form, date_formset, self.update_title, instance))


    def summary(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        work_items = instance.member_work_items.select_related('worker').order_by(
            'work_date',
            'session_one_start',
            'session_one_end',
            'session_two_start',
            'session_two_end',
        )

        grouped_work = {}
        total_hours = Decimal('0.00')
        labor_total = Decimal('0.00')

        for item in work_items:
            subtotal = item.invoice_line_total
            total_hours += item.total_hours
            labor_total += subtotal
            key = (
                item.work_date,
                item.session_one_start,
                item.session_one_end,
                item.session_two_start,
                item.session_two_end,
                item.hourly_rate,
            )
            if key not in grouped_work:
                grouped_work[key] = {
                    'work_date': item.work_date,
                    'session_one_start': item.session_one_start,
                    'session_one_end': item.session_one_end,
                    'session_two_start': item.session_two_start,
                    'session_two_end': item.session_two_end,
                    'hourly_rate': item.hourly_rate,
                    'worker_ids': set(),
                    'hours': Decimal('0.00'),
                    'subtotal': Decimal('0.00'),
                }

            grouped = grouped_work[key]
            grouped['worker_ids'].add(item.worker_id)
            grouped['hours'] += item.total_hours
            grouped['subtotal'] += subtotal

        work_data = []
        for grouped in grouped_work.values():

            ts2_start = None
            ts2_end = None
            if grouped['session_two_start'] and grouped['session_two_end']:
                if grouped['session_two_start'] < grouped['session_two_end']:
                    ts2_start = grouped['session_two_start']
                    ts2_end = grouped['session_two_end']

            work_data.append({
                'work_date': grouped['work_date'],
                'worker_count': len(grouped['worker_ids']),
                'session_one_start': grouped['session_one_start'],
                'session_one_end': grouped['session_one_end'],
                'session_two_start': ts2_start,
                'session_two_end': ts2_end,
                'hours': grouped['hours'].quantize(Decimal('0.01')),
                'hourly_rate': grouped['hourly_rate'].quantize(Decimal('0.01')),
                'subtotal': grouped['subtotal'].quantize(Decimal('0.01')),
            })
        
        grand_total = (labor_total + instance.transport_charges + instance.adjustments).quantize(Decimal('0.01'))
                
        return render(
            request,
            'tracker/invoice_summary.html',
            {
                'invoice': instance,
                'work_data': work_data,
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
        