"""A request without a project session must answer 4xx, never 500.

Every project-scoped router depends on ``get_current_session``. The middleware
deliberately skips building a session when the request carries no ``codx_path``
(a health probe must stay cheap) and it used to leak that as an
``AttributeError``: an unauthenticated probe such as ``GET /api/voice/sessions``
answered ``500``, which an external client reads as "the server is broken".

The dependency now resolves the default project and otherwise raises the
actionable ``422`` used by every other write path.
"""

from types import SimpleNamespace

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from codx.junior.api import get_current_session


def make_client() -> TestClient:
    """Mount ``get_current_session`` on a bare app (no middleware)."""
    app = FastAPI()

    @app.get("/probe")
    def probe(session=Depends(get_current_session)):
        return {"attached": session is not None}

    return TestClient(app)


def test_missing_session_never_answers_500():
    response = make_client().get("/probe")

    assert response.status_code < 500, response.text


def test_unknown_project_path_is_rejected_with_an_actionable_422():
    response = make_client().get("/probe", params={"codx_path": "/tmp/not-a-project"})

    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "codx_path_not_found"
    assert "GET /api/projects" in detail["message"]


def test_an_attached_session_is_returned_untouched():
    session = object()
    request = SimpleNamespace(state=SimpleNamespace(codx_junior_session=session))

    assert get_current_session(request) is session
