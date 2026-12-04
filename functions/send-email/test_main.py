import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import requests

import main


def event(payload):
    data = base64.b64encode(json.dumps(payload).encode()).decode()
    return SimpleNamespace(data={'message': {'data': data}})


GOOD = {'from': 'a@x.com', 'to': ['b@y.com'], 'subject': 'Hi', 'text': 'Body'}


def response(status):
    return MagicMock(status_code=status, text='')


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv('RESEND_API_KEY', 're_test')


def test_sends_valid_message():
    with patch('main.requests.post', return_value=response(200)) as post:
        main.handle(event(GOOD))
    body = post.call_args.kwargs['json']
    assert body == GOOD
    assert post.call_args.kwargs['headers']['Authorization'] == 'Bearer re_test'


def test_single_recipient_string_becomes_list():
    with patch('main.requests.post', return_value=response(200)) as post:
        main.handle(event({**GOOD, 'to': 'b@y.com'}))
    assert post.call_args.kwargs['json']['to'] == ['b@y.com']


@pytest.mark.parametrize('status', [429, 500, 503])
def test_transient_status_raises_for_retry(status):
    with patch('main.requests.post', return_value=response(status)):
        with pytest.raises(main.TransientError):
            main.handle(event(GOOD))


def test_network_error_raises_for_retry():
    with patch('main.requests.post', side_effect=requests.Timeout()):
        with pytest.raises(main.TransientError):
            main.handle(event(GOOD))


def test_permanent_rejection_is_not_retried():
    with patch('main.requests.post', return_value=response(422)):
        main.handle(event(GOOD))  # no exception


def test_malformed_message_is_dropped():
    bad = SimpleNamespace(data={'message': {'data': base64.b64encode(b'not json').decode()}})
    with patch('main.requests.post') as post:
        main.handle(bad)
    post.assert_not_called()


def test_missing_fields_are_dropped():
    with patch('main.requests.post') as post:
        main.handle(event({'to': ['b@y.com']}))
    post.assert_not_called()


def test_missing_api_key_drops_without_sending(monkeypatch):
    monkeypatch.delenv('RESEND_API_KEY')
    with patch('main.requests.post') as post:
        main.handle(event(GOOD))
    post.assert_not_called()


def test_placeholder_api_key_drops_without_sending(monkeypatch):
    monkeypatch.setenv('RESEND_API_KEY', 'PLACEHOLDER')
    with patch('main.requests.post') as post:
        main.handle(event(GOOD))
    post.assert_not_called()
