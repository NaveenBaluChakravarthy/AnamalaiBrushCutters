from ..forms import ClientForm
from ..models import Client
from .base import OwnerScopedCrudTab, TabDefinition


class ClientsTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = "Clients",
        route_name = "tracker:client-list",
        active_route_names = (
            "client-list",
            "client-create",
            "client-update",
        )
    )

    model = Client
    form_class = ClientForm
    list_template = "tracker/client_list.html"
    form_template = "tracker/client_form.html"
    list_context_name = "clients"
    create_title = "Add Client"
    update_title = "Update Client"
