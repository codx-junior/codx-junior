"""Workspace apps are routed by the bundled Traefik.

The engine writes the routing labels into the workspace compose file.  The
provider only reads labels from containers carrying ``codx.local=true``, so a
workspace app without it is answered by the codx-junior SPA instead.
"""

from codx.junior.workspaces.engines.compose import DockerComposeEngine
from codx.junior.workspaces.model import Workspace, WorkspaceApp


def _workspace():
    return Workspace(name="Demo", folder_path="demo")


def test_a_workspace_app_is_discoverable_by_the_bundled_traefik():
    app = WorkspaceApp(name="Site", path="/ws/demo/site", port=8080)

    labels = DockerComposeEngine.traefik_labels(_workspace(), app)

    assert "codx.local=true" in labels
    assert "traefik.enable=true" in labels


def test_the_route_itself_is_unchanged():
    app = WorkspaceApp(name="Site", path="/ws/demo/site/", port=8080)

    labels = DockerComposeEngine.traefik_labels(_workspace(), app)

    assert "traefik.http.routers.codx-ws-demo-site.rule=PathPrefix(`/ws/demo/site`)" in labels
    assert "traefik.http.services.codx-ws-demo-site.loadbalancer.server.port=8080" in labels
