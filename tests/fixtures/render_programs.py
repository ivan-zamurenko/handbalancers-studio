"""Render only the actual program catalogue template for offline UI interaction tests."""

import sys

from starlette.requests import Request
from studio.main import create_app
from studio.public.routes import render

app = create_app({"app_env": "test"})
request = Request(
    {
        "type": "http",
        "method": "GET",
        "app": app,
        "path": "/programs",
        "headers": [],
        "path_params": {},
        "query_string": f"lang={sys.argv[1]}".encode(),
    }
)
print(render(request, "member/programs.html", signed_in=True).body.decode())
