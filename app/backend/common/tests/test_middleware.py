"""Tests for common.middleware.HealthCheckMiddleware."""
from unittest.mock import patch

import pytest
from django.test import Client


@pytest.mark.django_db
class TestHealthCheck:
    def test_returns_ok_when_database_is_reachable(self):
        response = Client().get('/healthz/')
        assert response.status_code == 200
        assert response.json() == {'status': 'ok'}

    def test_ignores_allowed_hosts(self, settings):
        # Kubernetes probes use the pod IP as Host, which is not in ALLOWED_HOSTS.
        settings.ALLOWED_HOSTS = ['example.com']
        response = Client().get('/healthz/', HTTP_HOST='10.4.0.17:8000')
        assert response.status_code == 200

    def test_returns_503_when_database_is_down(self):
        with patch('common.middleware.connection.cursor', side_effect=Exception('down')):
            response = Client().get('/healthz/')
        assert response.status_code == 503

    def test_other_paths_still_validate_host(self, settings):
        settings.ALLOWED_HOSTS = ['example.com']
        response = Client().get('/stories/map/', HTTP_HOST='10.4.0.17:8000')
        assert response.status_code == 400


# ── Client IP behind the GKE load balancer (REST_FRAMEWORK NUM_PROXIES) ──────

from rest_framework.test import APIRequestFactory  # noqa: E402
from rest_framework.throttling import AnonRateThrottle  # noqa: E402


class TestClientIpBehindLoadBalancer:
    def _ident(self, settings, num_proxies, xff):
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': num_proxies}
        request = APIRequestFactory().get('/', HTTP_X_FORWARDED_FOR=xff, REMOTE_ADDR='35.191.21.57')
        return AnonRateThrottle().get_ident(request)

    def test_uses_client_from_google_lb_header(self, settings):
        assert self._ident(settings, 2, '193.140.1.2, 34.144.254.45') == '193.140.1.2'

    def test_client_supplied_prefix_is_ignored(self, settings):
        # A client can prepend fake entries; Google appends the real ones.
        assert self._ident(settings, 2, '1.1.1.1, 193.140.1.2, 34.144.254.45') == '193.140.1.2'

    def test_without_num_proxies_uses_remote_addr_hint(self, settings):
        # DRF default: the X-Forwarded-For header as a whole (local dev behaviour).
        assert self._ident(settings, None, '193.140.1.2') == '193.140.1.2'
