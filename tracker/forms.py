from django import forms
from django.utils import timezone
from .models import (Client, ClientPayment, Consumable, ConsumableCategory, ConsumablePayment, Group, 
            Invoice, Machine, QueueEntry, Worker, WorkerPayment)


class WorkerForm(forms.ModelForm):
    machine_number = forms.ChoiceField(choices = (), required = True)
    hourly_wage = forms.DecimalField(max_digits = 10, decimal_places = 2, required = False)

    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)

        machines = Machine.objects.none()
        if user and user.is_authenticated:
            machines = Machine.objects.filter(owner = user).order_by('make', 'model', 'machine_id')
        
        machine_choices = [
            (
                machine.chassis_number,
                f'{machine.chassis_number}'
            )
            for machine in machines
        ]

        current_value = None
        if self.instance and self.instance.pk:
            current_value = self.instance.machine_number
            if current_value and not any(value == current_value for value, _ in machine_choices):
                machine_choices.insert(0, (current_value, current_value))

        self.fields['machine_number'].choices = [('', 'Select a machine')] + machine_choices

        groups = Group.objects.none()
        if user and user.is_authenticated:
            groups = Group.objects.filter(owner = user).order_by('name')        

        self.fields['group'].queryset = groups
        self.fields['group'].required = False
        self.fields['group'].label = 'Group Name'
        self.fields['group'].empty_label = 'Select a group'


    class Meta:
        model = Worker
        fields = [
            'name',
            'hourly_wage',
            'bank_account_number',
            'bank_name',
            'bank_branch_code',
            'phone_number',
            'group',
            'machine_number',
            'photo'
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

    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.category_options = list(ConsumableCategory.objects.order_by('name'))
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
    date = forms.DateField(
        widget = forms.DateInput(attrs = {'type': 'date'}))
    session_one_start = forms.TimeField(
        required = False,
        widget = forms.TimeInput(attrs = {'type': 'time'}),
        input_formats = ['%H:%M'])
    session_one_end = forms.TimeField(
        required = False,
        widget = forms.TimeInput(attrs = {'type': 'time'}),
        input_formats = ['%H:%M'])
    session_two_start = forms.TimeField(
        required = False,
        widget = forms.TimeInput(attrs = {'type': 'time'}),
        input_formats = ['%H:%M'])
    session_two_end = forms.TimeField(
        required = False,
        widget = forms.TimeInput(attrs = {'type': 'time'}),
        input_formats = ['%H:%M'])  


    def __init__(self, *args, user = None, **kwargs):
        super().__init__(*args, **kwargs)

        clients = Client.objects.none()
        groups = Group.objects.none()

        if user and user.is_authenticated:
            clients = Client.objects.filter(owner = user).order_by('name', 'client_id')      
            groups = Group.objects.filter(owner = user).order_by('name')      

        self.fields['client'].queryset = clients
        self.fields['group'].queryset = groups
        self.fields['client'].empty_label = 'Select a client'
        self.fields['group'].empty_label = 'Select a group'

    
    def clean(self):
        cleaned_data = super().clean()

        session_one_start = cleaned_data.get('session_one_start')
        session_one_end = cleaned_data.get('session_one_end')
        session_two_start = cleaned_data.get('session_two_start')
        session_two_end = cleaned_data.get('session_two_end')

        if bool(session_one_start) != bool(session_one_end):
            self.add_error('session_one_end', 'Session 1 start and end times must both be set.')
        if bool(session_two_start) != bool(session_two_end):
            self.add_error('session_two_end', 'Session 2 start and end times must both be set.')

        has_session_one = bool(session_one_start and session_one_end)
        has_session_two = bool(session_two_start and session_two_end)
        if not has_session_one and not has_session_two:
            raise forms.ValidationError('Provide start and end times for atleast one session.')
        if has_session_one and session_one_end <= session_one_start:
            self.add_error('session_one_end', 'Session 1 end time must be after start time.')
        if has_session_two and session_two_end <= session_two_start:
            self.add_error('session_two_end', 'Session 2 end time must be after start time.')
        if (
            has_session_one
            and has_session_two
            and session_one_start < session_two_end
            and session_two_start < session_one_end
        ):
            self.add_error('session_two_start', 'Session 1 and session 2 must not overlap.')

        return cleaned_data


    class Meta:
        model = Invoice
        fields = [
            'date',
            'client',
            'client_hourly_rate',
            'group',
            'session_one_start',
            'session_one_end',
            'session_two_start',
            'session_two_end',
            'transport_charges',
            'adjustments'
        ]
        widgets = {
            "date": forms.DateInput(attrs = {"type": "date"})
        }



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