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
