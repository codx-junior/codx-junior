"""Docker labels a container needs to be routed by the bundled Traefik.

The Traefik started next to codx-junior
(``codx-junior-installer/runtime/docker-compose.slave.yaml``) constrains its
Docker provider with ``Label(`codx.local`,`true`)`` so the edge labels on the
Traefik container itself — and on anything else running on the host — are never
turned into routers.

A container codx-junior exposes *through* Traefik must therefore carry that
label.  Without it the provider ignores the container entirely, its router is
never created, and the request falls through to codx-junior's own
``Host(<domain>)`` router: the app URL answers with the codx-junior SPA instead
of the coworking instance (browser, desktop, web IDE or workspace app).

Keep every label builder going through this module so the two sides (the
Traefik constraint and the containers it must discover) cannot drift apart.
"""

from typing import List

#: Constraint label required by the bundled Traefik Docker provider.
DISCOVERY_LABEL = "codx.local=true"


def discovery_labels() -> List[str]:
    """Labels every container exposed by codx-junior must carry."""
    return [DISCOVERY_LABEL, "traefik.enable=true"]
