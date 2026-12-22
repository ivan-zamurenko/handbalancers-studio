"""Render only the actual program catalogue and builder templates for offline UI interaction tests."""

import sys

from starlette.requests import Request
from studio.main import create_app
from studio.public.routes import render

app = create_app({"app_env": "test"})
builder = sys.argv[2:3] == ["builder"]
assignment = sys.argv[2:3] == ["assignment"]
program_id = sys.argv[3] if builder and len(sys.argv) > 3 else ""
path = "/coach/assignments/new" if assignment else "/programs"
if builder:
    path += f"/{program_id}/edit" if program_id else "/new"

request = Request(
    {
        "type": "http",
        "method": "GET",
        "app": app,
        "path": path,
        "headers": [],
        "path_params": {"id": program_id},
        "query_string": f"lang={sys.argv[1]}".encode(),
    }
)
template = "shared/program_builder.html" if builder else "member/programs.html"
request.state.show_assignments = sys.argv[2:3] == ["coach"]
if assignment:
    template = "coach/assignment.html"
print(render(request, template, signed_in=True).body.decode())
