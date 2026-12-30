from ..forms import GroupForm
from ..models import Group, Worker
from .base import OwnerScopedCrudTab, TabDefinition


class GroupsTab(OwnerScopedCrudTab):
    definition = TabDefinition(
        label = "Groups",
        route_name = 'tracker:group-list',
        active_route_names = ('group-list', 'group-create', 'group-update')
    )

    model = Group
    form_class = GroupForm
    list_template = 'tracker/group_list.html'
    form_template = 'tracker/group_form.html'
    list_context_name = 'groups'
    create_title = 'Add Group'
    update_title = 'Update Group'


    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('primary_workers')

    def get_form_kwargs(self, request, instance = None):
        kwargs = super().get_form_kwargs(request, instance = instance)
        kwargs['user'] = request.user
        return kwargs

    def post_save(self, request, instance, form):
        selected_members = form.cleaned_data['members']
        selected_member_ids = selected_members.values_list('pk', flat = True)
        Worker.objects.filter(owner = request.user, group = instance).exclude(pk__in = selected_member_ids).update(group = None)
        if selected_members:
            selected_members.update(group = instance)
        if 'past' in instance.name.casefold() and 'worker' in instance.name.casefold():
            selected_members.update(machine_number = None)
