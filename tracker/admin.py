from io import StringIO

from django.contrib import admin
from django.contrib import messages
from django.core.management import call_command
from django.core.serializers import deserialize
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.urls import path
from django.utils import timezone


from .forms import ConsumableForm
from .models import (Client, ClientPayment, Consumable, ConsumableCategory, ConsumablePayment, Group, 
            Invoice, Machine, QueueEntry, Worker, WorkerPayment, InvoiceMemberWorkItem)


def export_all_data_view(request):
    buffer = StringIO()
    call_command('dumpdata', indent = 2, stdout = buffer)

    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    response = HttpResponse(buffer.getvalue(), content_type = 'application/json')
    response['Content-Disposition'] = f'attachment; filename="worktracker_full_export_{timestamp}.json"'
    return response


def import_all_data_view(request):
    if request.method == 'POST':
        json_file = request.FILES.get('json_file')
        if not json_file:
            messages.error(request, 'Please choose a JSON file to import.')
            return render(request, 'admin/import_data.html')

        try:
            payload = json_file.read().decode('utf-8')
        except UnicodeDecodeError:
            messages.error(request, 'Uploaded file is not valid UTF-8 JSON.')
            return render(request, 'admin/import_data.html')

        try:
            with transaction.atomic():
                count = 0
                for obj in deserialize('json', payload):
                    obj.save()
                    count += 1
        except Exception as exc:
            messages.error(request, f'IMport failed: {exc}')
            return render(request, 'admin/import_data.html') 

        messages.success(request, f'Import completed successfully. Loaded {count} objects.')
        return redirect('admin:index')

    return render(request, 'admin/import_data.html')


def purge_all_data_except_users_view(request):
    if request.method == 'POST':
        confirmation = request.POST.get('confirmation', '').strip()
        if confirmation != 'DELETE ALL DATA':
            messages.error(request, 'Confirmation text mismatch. Data not deleted.')
            return render(request, 'admin/purge_data.html')  

        with transaction.atomic():
            ClientPayment.objects.all().delete()
            WorkerPayment.objects.all().delete()
            Consumable.objects.all().delete()
            InvoiceMemberWorkItem.objects.all().delete()
            Invoice.objects.all().delete()
            QueueEntry.objects.all().delete()
            Worker.objects.all().delete()
            Client.objects.all().delete()
            Machine.objects.all().delete()
            Group.objects.all().delete()

        messages.success(request, 'All tracker data deleted successfully.')
        return redirect('admin:index')

    return render(request, 'admin/purge_data.html')  


def _get_admin_urls(get_urls_func):

    def get_urls():
        custom_urls = [
            path('purge-all-data/',
                admin.site.admin_view(purge_all_data_except_users_view),
                name = 'purge-all-data'
                ),
            path('import-all-data/',
                admin.site.admin_view(import_all_data_view),
                name = 'import-all-data'
                ),
            path('export-all-data/',
                admin.site.admin_view(export_all_data_view),
                name = 'export-all-data'
                )                                
        ]
        return custom_urls + get_urls_func()

    return get_urls


admin.site.get_urls = _get_admin_urls(admin.site.get_urls)


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    list_display = ('worker_id', 'name', 'aadhaar', 'owner', 'hourly_wage', 'group', 'machine_number', 'phone_number', 'created_at')
    search_fields = ('worker_id', 'name', 'aadhaar', 'bank_account_number', 'machine_number__chassis_number', 'group__name', 'owner__username')


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('client_id', 'name', 'owner', 'phone_number', 'farm_location', 'farm_size', 'created_at')
    search_fields = ('client_id', 'name', 'phone_number', 'farm_location', 'owner__username')


@admin.register(Machine)
class MachineAdmin(admin.ModelAdmin):
    list_display = ('machine_id', 'make', 'model', 'chassis_number', 'owner', 'created_at')
    search_fields = ('machine_id', 'make', 'model', 'chassis_number', 'owner__username')    


@admin.register(QueueEntry)
class QueueEntryAdmin(admin.ModelAdmin):
    list_display = ('commitment_time', 'customer', 'phone_number', 'farm_location', 'farm_size', 'owner', 'created_at')
    search_fields = ('customer', 'phone_number', 'owner__username')


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'created_at')
    search_fields = ('name', 'owner__username')    


@admin.register(Consumable)
class ConsumableAdmin(admin.ModelAdmin):
    list_display = ('date', 'payment_category', 'vendor_name', 'amount', 'owner', 'created_at')
    search_fields = ('payment_category', 'vendor_name', 'owner__username')     


@admin.register(ConsumableCategory)
class ConsumableCategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')     


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('id', 'date', 'client', 'group', 'client_hourly_rate', 'owner', 'created_at')
    search_fields = ('client__name', 'group__name', 'owner__username')          


@admin.register(InvoiceMemberWorkItem)
class InvoiceMemberWorkItemAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'worker', 'work_date', 'group_name', 'hourly_rate')
    search_fields = ('worker__name', 'group__name', 'invoice__id')     


@admin.register(WorkerPayment)
class WorkerPaymentAdmin(admin.ModelAdmin):
    list_display = ('worker', 'payment_date', 'amount', 'remark', 'owner', 'created_at')
    search_fields = ('worker__name', 'worker__worker_id', 'remark', 'owner__username')   


@admin.register(ClientPayment)
class ClientPaymentAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'payment_date', 'amount', 'remark', 'owner', 'created_at')
    search_fields = ('invoice__id', 'invoice__client__name', 'remark', 'owner__username')       

                    
