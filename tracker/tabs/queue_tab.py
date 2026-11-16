from django.shortcuts import get_object_or_404, redirect, render
from ..forms import QueueEntryForm
from ..models import QueueEntry
from .base import BaseTab, TabDefinition

class QueueTab(BaseTab):
    definition = TabDefinition(
        label = 'Queue',
        route_name = 'tracker:queue-list',
        active_route_names = ('queue-list', 'queue-update')
    )

    def list(self, request):
        if request.method == 'POST':
            form = QueueEntryForm(request.POST)
            if form.is_valid():
                queue_entry = form.save(commit = False)
                queue_entry.owner = request.user
                queue_entry.save()
                return redirect('tracker:queue-list')
        else:
            form = QueueEntryForm()

        queue_entries = QueueEntry.objects.filter(owner = request.user).order_by('commitment_time', 'created_at', 'id')
        context = {
            'form': form,
            'queue_entries': queue_entries,
            'page_title': 'Queue'
        }
        return render(request, 'tracker/queue_list.html', context)


    def update(self, request, pk):
        queue_entry = get_object_or_404(QueueEntry, pk = pk, owner = request.user)
        if request.method == 'POST':
            form = QueueEntryForm(request.POST, instance = queue_entry)
            if form.is_valid():
                updated_entry = form.save(commit = False)
                updated_entry.owner = request.user
                updated_entry.save()
                return redirect('tracker:queue-list')
        else:
            form = QueueEntryForm(instance = queue_entry)

        context = {
            'form': form,
            'page_title': 'Update Queue Entry'
        }
        return render(request, 'tracker/queue_form.html', context)


    def delete(self, request, pk):
        queue_entry = get_object_or_404(QueueEntry, pk = pk, owner = request.user)
        if request.method == 'POST':
            queue_entry.delete()
        return redirect('tracker:queue-list')
