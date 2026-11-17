from dataclasses import dataclass
from typing import Callable

from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect

@dataclass(frozen=True)
class TabDefinition:
    label: str
    route_name: str
    active_route_names: tuple[str, ...]


class BaseTab:
    definition: TabDefinition

    def as_view(self, action_name: str) -> Callable:
        action = getattr(self, action_name)
        @login_required
        def view(request, *args, **kwargs):
            return action(request, *args, **kwargs)

        return view


class OwnerScopedCrudTab(BaseTab):
    model = None
    form_class = None
    list_template = ''
    form_template = ''
    list_context_name = 'items'
    create_title = 'Create'
    update_title = 'Update'


    def get_queryset(self, request):
        return self.model.objects.filter(owner = request.user)

    def get_list_context(self, request):
        return {self.list_context_name: self.get_queryset(request)}

    def get_form_kwargs(self, request, instance=None):
        kwargs = {}
        if request.method == 'POST':
            kwargs['data'] = request.POST
            kwargs['files'] = request.FILES
        if instance is not None:
            kwargs['instance'] = instance
        return kwargs

    def save_instance(self, request, instance, form):
        instance.owner = request.user
        instance.save()

    def post_save(self, request, instance, form):
        return None

    def list(self, request):
        context = self.get_list_context(request)
        return render(request, self.list_template, context)

    def create(self, request):
        form = self.form_class(**self.get_form_kwargs(request))
        if request.method == 'POST' and form.is_valid():
            instance = form.save(commit=False)
            self.save_instance(request, instance, form)
            post_save_response = self.post_save(request, instance, form)
            if post_save_response is not None:
                return post_save_response
            return redirect(self.definition.route_name)
        return render(request, self.form_template, {'form': form, 'title': self.create_title})


    def update(self, request, pk):
        instance = get_object_or_404(self.get_queryset(request), pk = pk)
        form = self.form_class(**self.get_form_kwargs(request, instance))
        if request.method == 'POST' and form.is_valid():
            instance = form.save(commit=False)
            self.save_instance(request, instance, form)
            post_save_response = self.post_save(request, instance, form)
            if post_save_response is not None:
                return post_save_response
            return redirect(self.definition.route_name)
        return render(request, self.form_template, {'form': form, 'title': self.update_title})