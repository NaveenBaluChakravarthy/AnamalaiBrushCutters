from ..forms import MachineForm
from ..models import Machine
from .base import OwnerScopedCrudTab, TabDefinition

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

