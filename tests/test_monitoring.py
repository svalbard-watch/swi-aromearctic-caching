"""ping_monitoring(): one GET with a timeout when the endpoint is set, never fatal."""

import io
import urllib.error
from unittest.mock import MagicMock

import pytest

from src import monitoring

ENV = "SWI_AAFORECAST_MONITORING_ENDPOINT"
URL = "https://monitor.example/ping/aromearctic"


@pytest.fixture
def urlopen(monkeypatch):
    response = MagicMock(status=200)
    response.__enter__.return_value = response
    mock = MagicMock(return_value=response)
    monkeypatch.setattr(monitoring.urllib.request, "urlopen", mock)
    return mock


def test_the_endpoint_is_called_once_with_a_timeout(monkeypatch, urlopen):
    monkeypatch.setenv(ENV, URL)
    assert monitoring.ping_monitoring() == 200
    urlopen.assert_called_once_with(URL, timeout=monitoring.TIMEOUT_SECONDS)


@pytest.mark.parametrize(
    "value", [None, "", "file:///etc/passwd", "ftp://monitor.example/"]
)
def test_no_http_endpoint_no_call(monkeypatch, urlopen, value):
    if value is None:
        monkeypatch.delenv(ENV, raising=False)
    else:
        monkeypatch.setenv(ENV, value)
    assert monitoring.ping_monitoring() is None
    urlopen.assert_not_called()


def test_an_error_status_is_returned_not_raised(monkeypatch, urlopen):
    monkeypatch.setenv(ENV, URL)
    urlopen.side_effect = urllib.error.HTTPError(URL, 503, "down", {}, io.BytesIO())
    assert monitoring.ping_monitoring() == 503


@pytest.mark.parametrize(
    "error",
    [urllib.error.URLError("no route"), TimeoutError("slow"), ConnectionResetError()],
)
def test_a_failed_ping_is_not_fatal(monkeypatch, urlopen, error):
    monkeypatch.setenv(ENV, URL)
    urlopen.side_effect = error
    assert monitoring.ping_monitoring() is None
