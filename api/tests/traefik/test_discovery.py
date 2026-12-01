"""The Docker label that makes a container routable by the bundled Traefik.

The installer constrains Traefik's Docker provider with
``Label(`codx.local`,`true`)``.  Every container codx-junior wants to expose
must carry that label, otherwise the provider ignores it and the request is
answered by codx-junior's own ``Host(...)`` router — a coworking URL that
renders the SPA instead of the machine.
"""

from pathlib import Path

from codx.junior.traefik.discovery import DISCOVERY_LABEL, discovery_labels

INSTALLER_COMPOSE = (
    Path(__file__).resolve().parents[3]
    / "codx-junior-installer/runtime/docker-compose.slave.yaml"
)


def test_discovery_labels_enable_the_provider_and_the_label():
    labels = discovery_labels()

    assert DISCOVERY_LABEL in labels
    assert "traefik.enable=true" in labels


def test_the_label_matches_the_installer_provider_constraint():
    """Guard against drift: the constraint and the label are one contract."""
    compose = INSTALLER_COMPOSE.read_text(encoding="utf-8")

    assert "--providers.docker.constraints=Label(`codx.local`,`true`)" in compose
    assert DISCOVERY_LABEL == "codx.local=true"
