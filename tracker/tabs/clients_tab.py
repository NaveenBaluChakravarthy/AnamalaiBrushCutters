from django.db.models import Q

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

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        search_query = request.GET.get("q", "").strip()
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query)
                | Q(client_id__icontains=search_query)
                | Q(phone_number__icontains=search_query)
            )
        return queryset

    def get_list_context(self, request):
        context = super().get_list_context(request)
        context["search_query"] = request.GET.get("q", "").strip()
        return context
