from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone
from django.db.models import Q
from decimal import Decimal
from .models import (Client, ClientPayment, Consumable, ConsumableCategory, ConsumablePayment, Group, 
            Invoice, InvoiceDate, Machine, QueueEntry, Worker, WorkerPayment)


class MachineChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.chassis_number


class WorkerForm(forms.ModelForm):
    machine_number = MachineChoiceField(queryset = Machine.objects.none(), required = False)
    hourly_wage = forms.DecimalField(max_digits = 10, decimal_places = 2, required = False)
    suspend_worker = forms.BooleanField(
        required = False,
        label = 'Suspend Worker',
        help_text = 'Move this worker to the Past Workers group after the outstanding balance is cleared.'
    )
    worker_id = forms.CharField(
        max_length = 20,
        required = True,
        label = 'Worker ID',
        widget = forms.TextInput(attrs = {'autocomplete': 'off'})
    )

    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)

        machines = Machine.objects.none()
        if user and user.is_authenticated:
            machines = Machine.objects.filter(owner = user)
            if self.instance and self.instance.pk:
                machines = machines.filter(Q(worker__isnull = True) | Q(worker = self.instance))
            else:
                machines = machines.filter(worker__isnull = True)
            machines = machines.order_by('make', 'model', 'machine_id')

        self.fields['machine_number'].queryset = machines
        self.fields['machine_number'].empty_label = 'Select a machine'

        groups = Group.objects.none()
        if user and user.is_authenticated:
            groups = Group.objects.filter(owner = user).order_by('name')        

        self.fields['group'].queryset = groups
        self.fields['group'].required = False
        self.fields['group'].label = 'Group Name'
        self.fields['group'].empty_label = 'Select a group'

        if not self.instance or not self.instance.pk:
            self.fields.pop('suspend_worker')

        if self.instance and self.instance.pk:
            suspend_group = next(
                (
                    group for group in groups
                    if 'past' in group.name.casefold() and 'worker' in group.name.casefold()
                ),
                None
            )
            if suspend_group and self.instance.group_id == suspend_group.pk:
                self.fields['suspend_worker'].initial = True
                self.fields['suspend_worker'].help_text = 'This worker is already in the Past Workers group.'

    def clean_worker_id(self):
        worker_id = self.cleaned_data['worker_id'].strip()
        if not worker_id:
            raise forms.ValidationError('Enter a worker ID.')
        workers = Worker.objects.filter(worker_id__iexact=worker_id)
        if self.instance and self.instance.pk:
            workers = workers.exclude(pk=self.instance.pk)
        if workers.exists():
            raise forms.ValidationError('A worker with this ID already exists.')
        return worker_id

    def clean_suspend_worker(self):
        suspend = self.cleaned_data.get('suspend_worker', False)
        if not suspend:
            suspend = any(
                key in self.data
                for key in ('suspend', 'is_suspended')
            )
        if suspend and self.instance and self.instance.pk:
            total_earnings = sum(
                (item.worker_earnings for item in self.instance.invoice_work_items.all()),
                Decimal('0.00')
            )
            total_payments = sum(
                (payment.amount for payment in self.instance.payments.all()),
                Decimal('0.00')
            )
            balance = (total_earnings - total_payments).quantize(Decimal('0.01'))
            if balance != Decimal('0.00'):
                raise forms.ValidationError(
                    f'Cannot suspend worker. Outstanding balance must be zero (current balance: {balance}).'
                )
        return suspend

    class Meta:
        model = Worker
        fields = [
            'worker_id',
            'name',
            'hourly_wage',
            'bank_account_number',
            'bank_name',
            'bank_branch_code',
            'phone_number',
            'group',
            'machine_number',
            'photo',
            'suspend_worker'
        ]


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = [
            'name',
            'phone_number',
            'farm_location',
            'farm_size'
        ]    


class MachineForm(forms.ModelForm):
    class Meta:
        model = Machine
        fields = [
            'make',
            'model',
            'chassis_number'
        ]    


class QueueEntryForm(forms.ModelForm):

    commitment_time = forms.DateTimeField(
        initial = timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
        widget = forms.DateTimeInput(
            attrs = {'type': 'datetime-local', 'class': 'form-control'}, 
            format = '%Y-%m-%dT%H:%M'),
        input_formats = ['%Y-%m-%dT%H:%M']
    )
    class Meta:
        model = QueueEntry
        fields = [
            'commitment_time',
            'customer',
            'phone_number',
            'farm_location',
            'farm_size'
        ]  

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['commitment_time'].input_formats = [
            '%Y-%m-%dT%H:%M'
        ]


class GroupForm(forms.ModelForm):

    members = forms.ModelMultipleChoiceField(
        queryset = Worker.objects.none(),
        required = False,
        widget = forms.SelectMultiple(attrs = {'size': '8'})
    )

    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_authenticated:
            self.fields['members'].queryset = Worker.objects.filter(owner = user).order_by('name', 'worker_id')
            if self.instance and self.instance.pk:
                self.fields['members'].initial = Worker.objects.filter(owner = user, group = self.instance)

    def clean_members(self):
        members = self.cleaned_data['members']
        instance = self.instance if self.instance and self.instance.pk else None
        conflicts = members.exclude(group__isnull = True)
        if instance is not None:
            conflicts = conflicts.exclude(group = instance)

        if conflicts.exists():
            conflict_names = ', '.join(conflicts.values_list('name', flat = True))
            raise forms.ValidationError(
                f'Workers already assigned to another group cannot be added: {conflict_names}'
            )
        
        return members


    class Meta:
        model = Group
        fields = ['name', 'members']



class ConsumableForm(forms.ModelForm):
    date = forms.DateField(widget = forms.DateInput(attrs = {'type': 'date'}))
    payment_category = forms.CharField(
        required = True,
        max_length = 150,
        widget = forms.TextInput(attrs = {'list': 'consumable-category-options'})
    )
    paid = forms.BooleanField(required=False, label='Paid')

    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.category_options = list(ConsumableCategory.objects.order_by('name'))
        if self.instance and self.instance.pk:
            self.fields.pop('paid', None)
        if self.instance and self.instance.pk and not self.is_bound:
            category = next(
                (item for item in self.category_options
                 if item.code == self.instance.payment_category),
                None
            )
            if category:
                self.initial['payment_category'] = category.name

    def clean_payment_category(self):
        value = self.cleaned_data['payment_category']
        category = next(
            (item for item in self.category_options if item.code == value),
            None
        )
        if category:
            return category.code

        category = next(
            (item for item in self.category_options
             if item.name.casefold() == value.casefold()),
            None
        )
        return category.code if category else value

    class Meta:
        model = Consumable
        fields = [
            'date',
            'payment_category',
            'vendor_name',
            'amount'
        ]


class InvoiceForm(forms.ModelForm):
    client = forms.CharField(
        required = True,
        widget = forms.TextInput(attrs = {
            'list': 'invoice-client-options',
            'autocomplete': 'off',
            'placeholder': 'Search by name, client ID, or phone',
        }))
    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)

        clients = Client.objects.none()

        if user and user.is_authenticated:
            clients = Client.objects.filter(owner = user).order_by('name', 'client_id')      

        self.fields['client'].queryset = clients
        self.client_options = list(clients)
        if self.instance and self.instance.pk and self.instance.client_id:
            self.fields['client'].initial = str(self.instance.client)


    def clean_client(self):
        value = self.cleaned_data['client'].strip()
        if not value:
            raise forms.ValidationError('Select or enter a client.')

        clients = getattr(self.fields['client'], 'queryset', Client.objects.none())
        client = None

        if client is None:
            client = clients.filter(client_id__iexact = value).first()
        if client is None:
            exact_matches = list(clients.filter(name__iexact = value))
            if len(exact_matches) == 1:
                client = exact_matches[0]
        if client is None:
            exact_matches = list(clients.filter(phone_number__iexact = value))
            if len(exact_matches) == 1:
                client = exact_matches[0]
        if client is None:
            label_matches = [
                item for item in clients
                if str(item).casefold() == value.casefold()
            ]
            if len(label_matches) == 1:
                client = label_matches[0]
        if client is None and value.isdigit():
            client = clients.filter(pk = int(value)).first()
        if client is None:
            partial_matches = list(
                clients.filter(
                    Q(name__icontains=value)
                    | Q(client_id__icontains=value)
                    | Q(phone_number__icontains=value)
                )[:2]
            )
            if len(partial_matches) == 1:
                client = partial_matches[0]

        if client is None:
            raise forms.ValidationError(
                'Enter a client name, client ID, or phone number from the dropdown.'
            )
        return client

    class Meta:
        model = Invoice
        fields = [
            'client',
            'client_hourly_rate',
            'transport_charges',
            'adjustments'
        ]


class InvoiceDateForm(forms.ModelForm):
    date = forms.DateField(widget = forms.DateInput(attrs = {'type': 'date', 'autocomplete': 'off'}))
    group = forms.ModelChoiceField(queryset = Group.objects.none(), empty_label = 'Select a group')
    session_one_start = forms.TimeField(required = False, widget = forms.TimeInput(attrs = {'type': 'time', 'autocomplete': 'off'}))
    session_one_end = forms.TimeField(required = False, widget = forms.TimeInput(attrs = {'type': 'time', 'autocomplete': 'off'}))
    session_two_start = forms.TimeField(required = False, widget = forms.TimeInput(attrs = {'type': 'time', 'autocomplete': 'off'}))
    session_two_end = forms.TimeField(required = False, widget = forms.TimeInput(attrs = {'type': 'time', 'autocomplete': 'off'}))

    class Meta:
        model = InvoiceDate
        fields = [
            'date',
            'group',
            'session_one_start',
            'session_one_end',
            'session_two_start',
            'session_two_end',
        ]


class InvoiceDateInlineFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        dates = []
        active_forms = []
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or form.cleaned_data.get('DELETE'):
                continue
            if not form.cleaned_data:
                continue
            date = form.cleaned_data.get('date')
            if date:
                active_forms.append(form)
                dates.append(date)

        if not active_forms:
            raise forms.ValidationError('Add at least one invoice date.')

        for form in active_forms:
            data = form.cleaned_data
            if not data.get('group'):
                raise forms.ValidationError('Select a group for every invoice date.')
            if not data.get('date'):
                raise forms.ValidationError('Provide a date for every work block.')
            s1_start = data.get('session_one_start')
            s1_end = data.get('session_one_end')
            s2_start = data.get('session_two_start')
            s2_end = data.get('session_two_end')

            if bool(s1_start) != bool(s1_end):
                raise forms.ValidationError('Session 1 start and end times must both be set.')
            if bool(s2_start) != bool(s2_end):
                raise forms.ValidationError('Session 2 start and end times must both be set.')
            if not (s1_start and s1_end) and not (s2_start and s2_end):
                raise forms.ValidationError('Provide at least one session for every invoice date.')
            if s1_start and s1_end and s1_end < s1_start:
                raise forms.ValidationError('Session 1 end time must be after start time.')
            if s2_start and s2_end and s2_end < s2_start:
                raise forms.ValidationError('Session 2 end time must be after start time.')
            if s1_start and s1_end and s2_start and s2_end:
                if s1_start < s2_end and s2_start < s1_end:
                    raise forms.ValidationError('Session 1 and session 2 must not overlap.')


InvoiceDateFormSet = inlineformset_factory(
    Invoice,
    InvoiceDate,
    form = InvoiceDateForm,
    formset = InvoiceDateInlineFormSet,
    extra = 1,
    can_delete = True,
)



class WorkerPaymentForm(forms.ModelForm):
    payment_date = forms.DateField(widget = forms.DateInput(attrs = {'type': 'date'}))
    class Meta:
        model = WorkerPayment
        fields = [
            'payment_date',
            'amount',
            'remark'
        ]


class ClientPaymentForm(forms.ModelForm):
    payment_date = forms.DateField(widget = forms.DateInput(attrs = {'type': 'date'}))
    class Meta:
        model = ClientPayment
        fields = [
            'payment_date',
            'amount',
            'remark'
        ]        


class ConsumablePaymentForm(forms.ModelForm):
    payment_date = forms.DateField(widget = forms.DateInput(attrs = {'type': 'date'}))
    class Meta:
        model = ConsumablePayment
        fields = [
            'payment_date',
            'amount',
            'remark'
        ]        