from django.urls import reverse

from .consumables_tab import ConsumablesTab
from .clients_tab import ClientsTab
from .dashboard_tab import DashboardTab
from .groups_tab import GroupsTab
from .invoices_tab import InvoicesTab
from .machines_tab import MachinesTab
from .queue_tab import QueueTab
from .report_tab import ReportTab
from .worker_summary_tab import WorkerSummaryTab
from .workers_tab import WorkersTab

CONSUMABLES_TAB = ConsumablesTab()
CLIENTS_TAB = ClientsTab()
DASHBOARD_TAB = DashboardTab()
GROUPS_TAB = GroupsTab()
INVOICE_TAB = InvoicesTab()
MACHINES_TAB = MachinesTab()
QUEUE_TAB = QueueTab()
REPORT_TAB = ReportTab()
WORKER_SUMMARY_TAB = WorkerSummaryTab()
WORKERS_TAB = WorkersTab()


ALL_TABS = (

    DASHBOARD_TAB,
    QUEUE_TAB,
    WORKER_SUMMARY_TAB,
    CONSUMABLES_TAB,
    INVOICE_TAB,
    REPORT_TAB,

    CLIENTS_TAB,
    MACHINES_TAB,
    GROUPS_TAB,
    WORKERS_TAB,    
    

)

def get_navigation_tabs(current_url_name: str):
    tabs = []
    for tab in ALL_TABS:
        tabs.append({
            'label': tab.definition.label,
            'url': reverse(tab.definition.route_name),
            'is_active': current_url_name in tab.definition.active_route_names
            }
        )
    return tabs
