from .tabs import get_navigation_tabs


def navigation_tabs(request):
    current_url_name = request.resolver_match.url_name if request.resolver_match else ''
    return {'navigation_tabs': get_navigation_tabs(current_url_name)}
