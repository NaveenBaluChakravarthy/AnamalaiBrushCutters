from datetime import timedelta

from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from ..forms import QueueEntryForm
from ..models import QueueEntry
from .base import BaseTab, TabDefinition

class QueueTab(BaseTab):
    definition = TabDefinition(
        label = 'Queue',
        route_name = 'tracker:queue-list',
        active_route_names = ('queue-list', 'queue-update', 'queue-remove-old')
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
        stale_cutoff = timezone.now() - timedelta(days = 14)
        stale_queue_count = queue_entries.filter(commitment_time__lt = stale_cutoff).count()
        context = {
            'form': form,
            'queue_entries': queue_entries,
            'stale_queue_count': stale_queue_count,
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


    def remove_old(self, request):
        if request.method == 'POST':
            stale_cutoff = timezone.now() - timedelta(days = 14)
            QueueEntry.objects.filter(
                owner = request.user,
                commitment_time__lt = stale_cutoff
            ).delete()
        return redirect('tracker:queue-list')
