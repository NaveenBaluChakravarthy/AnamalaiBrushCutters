from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect

from ..forms import ConsumableForm, ConsumablePaymentForm
from ..models import Consumable, ConsumablePayment
from .base import OwnerScopedCrudTab, TabDefinition

class ConsumablesTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = "Consumables",
        route_name = "tracker:consumable-list",
        active_route_names = (
            "consumable-list",
            "consumable-create",
            "consumable-update",
            "consumable-payment",
        )
    )

    model = Consumable
    form_class = ConsumableForm
    list_template = "tracker/consumable_list.html"
    form_template = "tracker/consumable_form.html"
    list_context_name = "consumables"
    create_title = "Add Consumable"
    update_title = "Update Consumable"


    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('payments')

    def get_list_context(self, request):
        rows = []
        for consumable in self.get_queryset(request):
            paid_total = sum((payment.amount for payment in consumable.payments.all()), Decimal('0.00')).quantize(Decimal('0.01'))  
            outstanding = (consumable.amount - paid_total).quantize(Decimal('0.01'))
            rows.append({
                'consumable': consumable,
                'total_paid': paid_total,
                'balance': outstanding,
                'payments': list(consumable.payments.all().order_by('-payment_date'))
            })
        return {'consumable_rows': rows}

    def post_save(self, request, instance, form):
        if request.method == 'POST' and form.cleaned_data.get('paid'):
            ConsumablePayment.objects.create(
                owner=request.user,
                consumable=instance,
                payment_date=instance.date,
                amount=instance.amount,
                remark='Consumable Payment',
            )
        return None


    def payment(self, request, pk):
        consumable = get_object_or_404(self.model, pk=pk, owner=request.user)
        if request.method == 'POST':
            form = ConsumablePaymentForm(data = request.POST or None)
            if form.is_valid():
                payment = form.save(commit=False)
                payment.consumable = consumable
                payment.owner = request.user
                payment.save()
                return redirect(self.definition.route_name)
        else:
            form = ConsumablePaymentForm()

        paid_total = sum((payment.amount for payment in consumable.payments.all()), Decimal('0.00')).quantize(Decimal('0.01'))
        outstanding = (consumable.amount - paid_total).quantize(Decimal('0.01'))    
        return render(
                request, 
                'tracker/consumable_payment_form.html', 
                {
                    'form': form, 
                    'consumable': consumable, 
                    'paid_total': paid_total, 
                    'outstanding': outstanding
                }
            )