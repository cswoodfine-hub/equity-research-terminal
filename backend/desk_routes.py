"""Read-only dashboard. The private API and its write routes stay on loopback."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from starlette.responses import Response, JSONResponse, RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

import response_cache

READS = {"prices": "prices", "news": "news", "valuation": "fair-value?rating_only=true",
         "forecast": "forecast-board"}
HEADERS = {"Cache-Control": "no-store"}


def routes(root, base):
    def read(path):
        cached = response_cache.current_company_body(path)
        if cached is not None:
            return cached
        with urllib.request.urlopen(base + path, timeout=180) as result:
            return result.read()

    def dispatch(request):
        params = request.path_params
        try:
            if "ticker" not in params:
                return Response(read("/book/revision" if params["name"] == "revision" else "/companies"),
                                media_type="application/json", headers=HEADERS) if params["name"] in (
                                    "revision", "companies") else Response(status_code=404)
            symbol, name = params["ticker"], params["name"]
            if not re.fullmatch(r"[A-Z0-9.-]{1,20}", symbol) or symbol in (".", "..") or name not in READS:
                return Response(status_code=404)
            # Only warm known symbols. Do not let arbitrary URLs fill the model cache.
            if not any(c["ticker"] == symbol for c in json.loads(read("/companies"))):
                return Response(status_code=404)
            version = json.loads(read("/book/revision"))["revision"]
            if request.query_params.get("v") != version:
                return Response(status_code=409, headers=HEADERS)
            response_cache.prefer_report(symbol)
            raw = read(f"/companies/{symbol}/{READS[name]}")
            if json.loads(read("/book/revision"))["revision"] != version:
                return Response(status_code=409, headers=HEADERS)
            return Response(raw, media_type="application/json", headers=HEADERS)
        except (OSError, ValueError, KeyError):
            return JSONResponse({"error": "Report temporarily unavailable"}, status_code=503, headers=HEADERS)

    return [Route("/desk", lambda request: RedirectResponse("/desk/")),
            Route("/desk/api/{name}", dispatch),
            Route("/desk/api/{ticker}/{name}", dispatch),
            Mount("/desk", app=StaticFiles(directory=root / "desk" / "out", html=True))]
