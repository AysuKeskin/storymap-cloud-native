from django.conf import settings
from django.db import connection
from django.http import JsonResponse


class HealthCheckMiddleware:
    """
    Answers GET /<API_URL_PREFIX>healthz/ before any other middleware runs.

    Kubernetes probes and GKE load-balancer health checks send the pod IP as
    the Host header, which ALLOWED_HOSTS would reject with 400. Handling the
    path here, ahead of SecurityMiddleware and CommonMiddleware, skips host
    validation for this one URL only.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.path = '/' + settings.API_URL_PREFIX + 'healthz/'

    def __call__(self, request):
        if request.path != self.path:
            return self.get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
        except Exception:
            return JsonResponse({'status': 'db-unavailable'}, status=503)
        return JsonResponse({'status': 'ok'})
