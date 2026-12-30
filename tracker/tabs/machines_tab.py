from ..forms import MachineForm
from ..models import Machine
from .base import OwnerScopedCrudTab, TabDefinition
from django.db.models import Q

class MachinesTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = 'Machines',
        route_name = 'tracker:machine-list',
        active_route_names = ('machine-list', 'machine-create', 'machine-update')
    )

    model = Machine
    form_class = MachineForm
    list_template = 'tracker/machine_list.html'
    form_template = 'tracker/machine_form.html'
    list_context_name = 'machines'
    create_title = 'Add Machine'
    update_title = 'Update Machine'

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        search_query = request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(make__icontains=search_query)
                | Q(model__icontains=search_query)
                | Q(machine_id__icontains=search_query)
                | Q(chassis_number__icontains=search_query)
            )
        return queryset

    def get_list_context(self, request):
        context = super().get_list_context(request)
        context['search_query'] = request.GET.get('q', '').strip()
        return context

