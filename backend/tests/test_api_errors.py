"""What the app prints when the API refuses a write (frontend/api_errors.py)."""
import io
import pathlib
import sys
import urllib.error

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))
import api_errors  # noqa: E402


def _refused(code, body: bytes):
    return urllib.error.HTTPError("http://localhost:8000/x", code, "Service Unavailable",
                                  {}, io.BytesIO(body))


def test_a_busy_book_reads_in_the_apis_own_words():
    exc = _refused(503, b'{"detail": "the book is busy, try again in a minute"}')
    assert api_errors.reason(exc) == "the book is busy, try again in a minute"


def test_a_refusal_with_a_reason_gives_the_reason():
    exc = _refused(400, b'{"detail": "a judgement moved without a reason"}')
    assert api_errors.reason(exc) == "a judgement moved without a reason"


def test_a_body_that_is_not_a_reason_falls_back_to_the_error_itself():
    assert api_errors.reason(_refused(502, b"<html>Bad Gateway</html>")) == \
        "HTTP Error 502: Service Unavailable"
    listed = _refused(422, b'{"detail": [{"loc": ["body"], "msg": "field required"}]}')
    assert api_errors.reason(listed) == "HTTP Error 422: Service Unavailable"


def test_no_answer_at_all_says_so():
    assert "refused" in api_errors.reason(urllib.error.URLError("connection refused"))
    assert api_errors.reason(TimeoutError("timed out")) == "timed out"
