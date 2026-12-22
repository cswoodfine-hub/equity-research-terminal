"""A host that stopped answering is left alone for a while; an answer marks nothing."""

import socket
import urllib.error

import pytest

import host_breaker as hb

NASDAQ = "https://api.nasdaq.com/api/quote/ARGX/short-interest?assetClass=stocks"


@pytest.fixture(autouse=True)
def _clear():
    hb.clear()
    yield
    hb.clear()


def test_a_host_marked_down_stays_down_for_the_window_and_no_longer():
    hb.mark_down(NASDAQ, now=1000.0)
    end = 1000.0 + hb.DOWN_MINUTES * 60
    assert hb.is_down(NASDAQ, now=1000.0)
    assert hb.is_down("https://API.nasdaq.com/api/analyst/PRAX/earnings-date", now=end - 1)
    assert not hb.is_down(NASDAQ, now=end)
    assert not hb.is_down("https://cdn-api.cboe.com/api/global/x.json", now=1000.0)


def test_only_a_host_that_gave_no_answer_counts():
    assert hb.stopped_answering(socket.timeout("timed out"))
    assert hb.stopped_answering(urllib.error.URLError(socket.timeout("timed out")))
    assert hb.stopped_answering(ConnectionResetError())
    refused = urllib.error.HTTPError(NASDAQ, 403, "Forbidden", {}, None)
    assert not hb.stopped_answering(refused)        # an answer, about this symbol only
    assert not hb.stopped_answering(ValueError("not JSON"))
