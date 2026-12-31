from django.conf import settings
from django.db import models
from decimal import Decimal
from datetime import datetime


class Worker(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'workers'
    )
    group = models.ForeignKey(
        'Group',
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'primary_workers'        
    )

    worker_id = models.CharField(max_length = 20, unique = True)
    name = models.CharField(max_length = 150)
    hourly_wage = models.DecimalField(max_digits = 10, decimal_places = 2, null = True, blank = True)
    aadhaar = models.CharField(max_length = 20, blank = True)
    bank_account_number = models.CharField(max_length = 40)
    bank_name = models.CharField(max_length = 120)
    bank_branch_code = models.CharField(max_length = 40)
    phone_number = models.CharField(max_length = 30)
    machine_number = models.OneToOneField(
        'Machine',
        on_delete = models.PROTECT,
        related_name = 'worker',
        null = True,
        blank = True
    )
    photo = models.ImageField(upload_to = "worker_photos/", null = True, blank = True)
    last_work_date = models.DateField(null = True, blank = True)
    last_session_one_start = models.TimeField(null = True, blank = True)
    last_session_one_end = models.TimeField(null = True, blank = True)
    last_session_two_start = models.TimeField(null = True, blank = True)
    last_session_two_end = models.TimeField(null = True, blank = True)
    created_at = models.DateTimeField(auto_now_add = True)

    def save(self, *args, **kwargs):
        if not self.worker_id or not self.worker_id.strip():
            raise ValueError('Worker ID is required.')
        self.worker_id = self.worker_id.strip()
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['name', '-created_at']

    def __str__(self):
        return f'{self.worker_id} - {self.name}'


class Client(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'clients'
    )    

    client_id = models.CharField(max_length = 20, unique = True, editable = False)
    name = models.CharField(max_length = 150)
    phone_number = models.CharField(max_length = 30)
    farm_location = models.CharField(max_length = 150)
    farm_size = models.DecimalField(max_digits = 10, decimal_places = 2)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['name', '-created_at']

    def save(self, *args, **kwargs):
        if not self.client_id:
            last_client = Client.objects.order_by('-id').first()
            next_id = 1 if not last_client else last_client.id + 1
            self.client_id = f'CLT-{next_id:05d}'
        super().save(*args, **kwargs)


    def __str__(self):
        return f'{self.client_id} - {self.name}'


class Machine(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'machines'
    )    

    machine_id = models.CharField(max_length = 20, unique = True, editable = False)
    make = models.CharField(max_length = 150)
    model = models.CharField(max_length = 30)
    chassis_number = models.CharField(max_length = 150, unique = True)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['make', 'model', '-created_at']

    def save(self, *args, **kwargs):
        if not self.machine_id:
            last_machine = Machine.objects.order_by('-id').first()
            next_id = 1 if not last_machine else last_machine.id + 1
            self.machine_id = f'MCH-{next_id:05d}'
        super().save(*args, **kwargs)


    def __str__(self):
        return f'{self.machine_id} - {self.make} {self.model} ({self.chassis_number})'



class QueueEntry(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'queue_entries'
    )    

    commitment_time = models.DateTimeField()
    customer = models.CharField(max_length = 150)
    phone_number = models.CharField(max_length = 30)
    farm_location = models.CharField(max_length = 50, null = True)
    farm_size = models.DecimalField(max_digits = 10, decimal_places = 2)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['commitment_time', 'created_at', 'id']

    def __str__(self):
        return f'{self.customer} - {self.phone_number}'


class Group(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'managed_groups'
    )    

    name = models.CharField(max_length = 50)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['name', '-created_at']

    def __str__(self):
        return f'{self.name}'



class ConsumableCategory(models.Model):
    code = models.CharField(max_length = 50, unique = True)
    name = models.CharField(max_length = 150)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name}'


class Consumable(models.Model):
    CATEGORY_PETROL = 'petrol'
    CATEGORY_MACHINE_SPARES = 'machine_spares'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'consumables'
    )    

    date = models.DateField()
    payment_category = models.CharField(max_length = 50)
    vendor_name = models.CharField(max_length = 150)
    amount = models.DecimalField(max_digits = 10, decimal_places = 2)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['-date', '-created_at']

    def get_payment_category_display(self):
        category = ConsumableCategory.objects.filter(code = self.payment_category).first()
        return category.name if category else self.payment_category

    def __str__(self):
        return f'{self.get_payment_category_display()} - {self.vendor_name} - {self.amount}' 



class ConsumablePayment(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'consumable_payments'
    )      

    consumable = models.ForeignKey(Consumable, on_delete = models.CASCADE, related_name = 'payments')
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits = 10, decimal_places = 2)
    remark = models.CharField(max_length = 255, default = "Consumable Payment")
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ['-payment_date', 'created_at', 'id']

    def __str__(self):
        return f'{self.consumable.vendor_name} - {self.amount} on {self.payment_date} ({self.remark})'


class Invoice(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'invoices'
    )  

    date = models.DateField()
    client = models.ForeignKey(Client, on_delete = models.PROTECT, related_name = 'invoices')
    client_hourly_rate = models.DecimalField(max_digits = 10, decimal_places = 2)
    group = models.ForeignKey(Group, on_delete = models.PROTECT, related_name = 'invoices')
    session_one_start = models.TimeField(null = True, blank = True)
    session_one_end = models.TimeField(null = True, blank = True)
    session_two_start = models.TimeField(null = True, blank = True)
    session_two_end = models.TimeField(null = True, blank = True)
    transport_charges = models.DecimalField(max_digits = 10, decimal_places = 2)
    adjustments = models.DecimalField(max_digits = 10, decimal_places = 2, default = 0)
    created_at = models.DateTimeField(auto_now_add = True)        

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f'Invoice #{self.pk} - {self.client.name} ({self.date})'

    @property
    def primary_group(self):
        invoice_date = self.invoice_dates.select_related('group').first()
        return invoice_date.group if invoice_date else self.group

    @property
    def work_date_range(self):
        dates = list(self.invoice_dates.values_list('date', flat=True).order_by('date'))
        if not dates:
            return str(self.date)
        if len(dates) == 1:
            return str(dates[0])
        return f'{dates[0]} - {dates[-1]}'


class InvoiceDate(models.Model):
    invoice = models.ForeignKey(
        Invoice,
        on_delete = models.CASCADE,
        related_name = 'invoice_dates',
    )
    date = models.DateField()
    group = models.ForeignKey(
        Group,
        on_delete = models.PROTECT,
        related_name = 'invoice_dates',
    )
    session_one_start = models.TimeField(null = True, blank = True)
    session_one_end = models.TimeField(null = True, blank = True)
    session_two_start = models.TimeField(null = True, blank = True)
    session_two_end = models.TimeField(null = True, blank = True)

    class Meta:
        ordering = ['date', 'id']

    def __str__(self):
        return str(self.date)


class InvoiceMemberWorkItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete = models.CASCADE, related_name = 'member_work_items')
    worker = models.ForeignKey(Worker, on_delete = models.PROTECT, related_name = 'invoice_work_items')    
    work_date = models.DateField()
    group_name = models.CharField(max_length = 150)
    hourly_rate = models.DecimalField(max_digits = 10, decimal_places = 2)
    worker_hourly_wage = models.DecimalField(max_digits = 10, decimal_places = 2, null = True, blank = True)
    session_one_start = models.TimeField(null = True, blank = True)
    session_one_end = models.TimeField(null = True, blank = True)
    session_two_start = models.TimeField(null = True, blank = True)
    session_two_end = models.TimeField(null = True, blank = True)    
    total_hours = models.DecimalField(max_digits = 10, decimal_places = 4, default = Decimal('0.0000'))
    created_at = models.DateTimeField(auto_now_add = True)        

    class Meta:
        ordering = ['worker__name', 'id']

    def __str__(self):
        return f'{self.worker.name} - {self.work_date}'

    @property
    def total_earnings(self):
        return (self.total_hours * self.hourly_rate).quantize(Decimal('0.01'))

    @property
    def invoice_line_total(self):
        return (self.total_hours * self.hourly_rate).quantize(Decimal('0.01'))        

    @property
    def worker_earnings(self):
        wage = self.worker_hourly_wage or Decimal('0.00')
        return (self.total_hours * wage).quantize(Decimal('0.01'))  

    

class WorkerPayment(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'worker_payments'
    )     

    worker = models.ForeignKey(Worker, on_delete = models.CASCADE, related_name = 'payments')    
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits = 10, decimal_places = 2)
    remark = models.CharField(max_length = 255, default = 'Payment Remark')
    created_at = models.DateTimeField(auto_now_add = True)        

    class Meta:
        ordering = ['payment_date', 'created_at', 'id']

    def __str__(self):
        return f'{self.worker.name} - {self.amount} on {self.payment_date} ({self.remark})'


class ClientPayment(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete = models.SET_NULL,
        null = True,
        blank = True,
        related_name = 'client_payments'
    )     

    invoice = models.ForeignKey(Invoice, on_delete = models.CASCADE, related_name = 'client_payments')
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits = 10, decimal_places = 2)
    remark = models.CharField(max_length = 255, default = 'Client Payment')
    created_at = models.DateTimeField(auto_now_add = True)        

    class Meta:
        ordering = ['payment_date', 'created_at', 'id']

    def __str__(self):
        return f'{self.invoice} - {self.amount} on {self.payment_date} ({self.remark})'

