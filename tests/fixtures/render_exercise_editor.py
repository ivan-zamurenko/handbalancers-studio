"""Render only the actual empty editor template for offline UI interaction tests."""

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
        "path": "/coach/exercises",
        "headers": [],
        "path_params": {"id": sys.argv[2]} if len(sys.argv) > 2 and sys.argv[2] else {},
        "query_string": f"lang={sys.argv[1]}".encode(),
    }
)
print(render(request, "coach/exercise_editor.html", signed_in=True).body.decode())
