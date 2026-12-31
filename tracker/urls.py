from django.urls import path
from . import views

app_name = 'tracker'

urlpatterns = [
    path('', views.dashboard_tab.as_view('list'), name = 'dashboard-list'),

    path('workers/', views.workers_tab.as_view('list'), name = 'worker-list'),
    path('workers/new/', views.workers_tab.as_view('create'), name = 'worker-create'),
    path('workers/<int:pk>/edit/', views.workers_tab.as_view('update'), name = 'worker-update'),
    path('workers/<int:pk>/suspend/', views.workers_tab.as_view('suspend'), name = 'worker-suspend'),

    path('worker_summary/', views.worker_summary_tab.as_view('list'), name = 'worker-summary-list'),
    path('worker_summary/<int:pk>/payment/', views.worker_summary_tab.as_view('payment'), name = 'worker-summary-payment'),

    path('consumables/', views.consumables_tab.as_view('list'), name = 'consumable-list'),
    path('consumables/new/', views.consumables_tab.as_view('create'), name = 'consumable-create'),
    path('consumables/<int:pk>/edit/', views.consumables_tab.as_view('update'), name = 'consumable-update'),
    path('consumables/<int:pk>/payment/', views.consumables_tab.as_view('payment'), name = 'consumable-payment'),

    path('clients/', views.clients_tab.as_view('list'), name = 'client-list'),
    path('clients/new/', views.clients_tab.as_view('create'), name = 'client-create'),
    path('clients/<int:pk>/edit/', views.clients_tab.as_view('update'), name = 'client-update'),

    path('machines/', views.machines_tab.as_view('list'), name = 'machine-list'),
    path('machines/new/', views.machines_tab.as_view('create'), name = 'machine-create'),
    path('machines/<int:pk>/edit/', views.machines_tab.as_view('update'), name = 'machine-update'),

    path('queue/', views.queue_tab.as_view('list'), name = 'queue-list'),
    path('queue/<int:pk>/edit/', views.queue_tab.as_view('update'), name = 'queue-update'),
    path('queue/<int:pk>/delete/', views.queue_tab.as_view('delete'), name = 'queue-delete'),
    path('queue/remove-old/', views.queue_tab.as_view('remove_old'), name = 'queue-remove-old'),

    path('groups/', views.groups_tab.as_view('list'), name = 'group-list'),
    path('groups/new/', views.groups_tab.as_view('create'), name = 'group-create'),
    path('groups/<int:pk>/edit/', views.groups_tab.as_view('update'), name = 'group-update'),

    path('invoices/', views.invoices_tab.as_view('list'), name = 'invoice-list'),
    path('invoices/new/', views.invoices_tab.as_view('create'), name = 'invoice-create'),
    path('invoices/<int:pk>/edit/', views.invoices_tab.as_view('update'), name = 'invoice-update'),
    path('invoices/<int:pk>/dates/<int:date_pk>/delete/', views.invoices_tab.as_view('delete_date'), name = 'invoice-date-delete'),
    path('invoices/<int:pk>/summary/', views.invoices_tab.as_view('summary'), name = 'invoice-summary'),
    path('invoices/<int:pk>/payment/', views.invoices_tab.as_view('payment'), name = 'invoice-payment'),

    path('report/', views.report_tab.as_view('list'), name = 'report-list')    

]
