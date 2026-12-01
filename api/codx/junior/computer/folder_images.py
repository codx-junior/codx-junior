"""
Build a coworking image straight from a folder of the project.

The gallery (:mod:`codx.junior.computer.custom_images`) keeps the *definition*
of a custom desktop image.  This module produces that definition from a folder
that already exists in the project, so a request like

    "Create an image from the website folder so I can test"

ends up as a built Docker image and, optionally, a running session.

Flow
----
1. :func:`scan_folder` — read the folder and detect what it is: a static site,
   a Node app, a Python app, a folder that already ships its own ``Dockerfile``
   or a generic folder (static fallback).
2. :func:`render_dockerfile` — the "docker stuff": a recipe for that folder.
   When the folder already ships a ``Dockerfile`` it is reused verbatim and
   never overwritten.
3. :meth:`FolderImageBuilder.prepare` — creates the gallery folder and its
   manifest with ``source=folder`` plus the build context.
4. :meth:`FolderImageBuilder.build` — ``docker build`` of that context.
5. :meth:`FolderImageBuilder.run` — starts a computer session from the image.
   With "live changes" on, the project folder is bind mounted at the path the
   recipe serves from, so an edit on disk shows up in the container.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

#: ``source`` value of an image whose build context is a project folder.
FOLDER_SOURCE = "folder"

#: Folder entries that are never part of the scan nor of the image.
IGNORED_NAMES = {
    ".git", ".codx", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".nuxt", "target", ".cache", "coverage",
}

#: How many entries of a folder are listed in the scan (bounded work).
MAX_SCAN_FILES = 80
#: Seconds a ``docker build`` may take before it is killed.
DEFAULT_BUILD_TIMEOUT = 1800

DOCKERFILE_NAMES = ("Dockerfile", "dockerfile", "Dockerfile.dev")

#: Static fallback used when a folder cannot be classified.
STATIC_MOUNT = "/usr/share/nginx/html"
APP_MOUNT = "/app"


def _slug(value: str, fallback: str = "image") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug[:40] or fallback


class FolderScan(BaseModel):
    """What the inspector understood of one project folder."""

    folder: str = Field(description="Project-relative folder (e.g. website)")
    path: str = Field(default="", description="Absolute path of the folder")
    exists: bool = Field(default=False, description="The folder is readable")
    kind: str = Field(default="generic", description="static, node, python, docker or generic")
    files: List[str] = Field(default_factory=list, description="Bounded list of the top entries")
    has_dockerfile: bool = Field(default=False, description="The folder ships its own Dockerfile")
    dockerfile: Optional[str] = Field(default=None, description="Absolute path of that Dockerfile")
    base_image: str = Field(default="nginx:alpine", description="Base image of the recipe")
    port: int = Field(default=80, description="Port the folder is served on")
    start_command: str = Field(default="", description="Command that starts the app")
    mount_path: str = Field(default=STATIC_MOUNT, description="Where the folder is mounted for live changes")
    web_app: bool = Field(
        default=False,
        description="The image serves an HTTP app, so its port is routed instead of the desktop view",
    )
    notes: List[str] = Field(default_factory=list, description="Human readable findings")

    @property
    def summary(self) -> str:
        return ", ".join(self.notes) or self.kind


def _top_entries(path: str) -> List[str]:
    entries: List[str] = []
    try:
        for name in sorted(os.listdir(path)):
            if name in IGNORED_NAMES:
                continue
            entries.append(name)
            if len(entries) >= MAX_SCAN_FILES:
                break
    except OSError as ex:  # pragma: no cover - unreadable folder
        logger.warning("Could not list folder '%s': %s", path, ex)
    return entries


def _read_json(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _node_port(package: Dict[str, Any], entries: List[str]) -> int:
    """Guess the dev port of a Node app from its framework markers."""
    deps = {}
    for key in ("dependencies", "devDependencies"):
        value = package.get(key)
        if isinstance(value, dict):
            deps.update(value)
    if "vite" in deps:
        return 5173
    if "next" in deps:
        return 3000
    if "nuxt" in deps or "@angular/cli" in deps:
        return 3000
    if "react-scripts" in deps:
        return 3000
    if "vue-cli-service" in deps or "@vue/cli-service" in deps:
        return 8080
    if "vite.config.js" in entries or "vite.config.ts" in entries:
        return 5173
    return 3000


def scan_folder(path: str, folder: str = "") -> FolderScan:
    """
    Inspect a folder and describe how to turn it into an image.

    The scan is bounded (``MAX_SCAN_FILES`` entries, no recursion into
    ``node_modules``/``.git``/build outputs) and never raises for a missing
    folder: the returned model carries ``exists=False``.
    """
    path = os.path.abspath(path or "")
    relative = (folder or os.path.basename(path) or "folder").replace(os.sep, "/")
    scan = FolderScan(folder=relative, path=path, exists=os.path.isdir(path))
    if not scan.exists:
        scan.notes.append(f"The folder '{relative}' does not exist")
        return scan

    entries = _top_entries(path)
    scan.files = entries
    lowered = {entry.lower() for entry in entries}

    for name in DOCKERFILE_NAMES:
        candidate = os.path.join(path, name)
        if os.path.isfile(candidate):
            scan.has_dockerfile = True
            scan.dockerfile = candidate
            break

    if scan.has_dockerfile:
        scan.kind = "docker"
        scan.base_image = _dockerfile_base(scan.dockerfile or "") or "debian:stable-slim"
        scan.port = 8080
        scan.mount_path = APP_MOUNT
        # Own recipe: only a web base image means the port is worth routing.
        scan.web_app = _looks_like_web_base(scan.base_image)
        scan.notes.append(f"The folder already ships a Dockerfile ({os.path.basename(scan.dockerfile or '')})")
        return scan

    if "index.html" in lowered or "index.htm" in lowered:
        scan.kind = "static"
        scan.base_image = "nginx:alpine"
        scan.port = 80
        scan.mount_path = STATIC_MOUNT
        scan.web_app = True
        scan.notes.append("Static site served by nginx (index.html found)")
        return scan

    if "package.json" in entries:
        package = _read_json(os.path.join(path, "package.json"))
        scripts = package.get("scripts") if isinstance(package.get("scripts"), dict) else {}
        scan.kind = "node"
        scan.base_image = "node:20-alpine"
        scan.port = _node_port(package, entries)
        scan.mount_path = APP_MOUNT
        scan.web_app = True
        if "start" in scripts:
            scan.start_command = "npm run start"
        elif "dev" in scripts:
            scan.start_command = "npm run dev"
        elif "serve" in scripts:
            scan.start_command = "npm run serve"
        else:
            scan.start_command = "npm run start"
        scan.notes.append(f"Node application ({scan.start_command} on port {scan.port})")
        return scan

    python_markers = ("requirements.txt", "pyproject.toml", "app.py", "main.py", "manage.py", "wsgi.py")
    if any(marker in entries for marker in python_markers):
        scan.kind = "python"
        scan.base_image = "python:3.12-slim"
        scan.port = 8000
        scan.mount_path = APP_MOUNT
        scan.web_app = True
        if "manage.py" in entries:
            scan.start_command = "python manage.py runserver 0.0.0.0:8000"
        elif "app.py" in entries or "main.py" in entries:
            scan.start_command = "python app.py"
        else:
            scan.start_command = "python -m http.server 8000"
        scan.notes.append(f"Python application ({scan.start_command})")
        return scan

    scan.kind = "generic"
    scan.base_image = "nginx:alpine"
    scan.port = 80
    scan.mount_path = STATIC_MOUNT
    scan.web_app = True
    scan.notes.append("No known stack marker found: serving the folder as static content")
    return scan


#: Base image tokens that mean "this image serves HTTP": such a folder image is
#: a web app, so the session exposes its port through Traefik (testable in a
#: browser tab) instead of the screenshot live view.
WEB_BASE_HINTS = (
    "nginx", "httpd", "caddy", "traefik", "node", "deno", "bun", "python",
    "php", "ruby", "golang", "tomcat", "jetty", "static", "hugo",
)


def _looks_like_web_base(base_image: Optional[str]) -> bool:
    """Whether a base image is a web server/app runtime (no desktop)."""
    base = (base_image or "").lower()
    return any(hint in base for hint in WEB_BASE_HINTS)


def _dockerfile_base(path: str) -> Optional[str]:
    """Return the ``FROM`` image of a Dockerfile (best effort)."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line.upper().startswith("FROM "):
                    parts = line.split()
                    return parts[1] if len(parts) > 1 else None
    except OSError:
        return None
    return None


def render_dockerfile(scan: FolderScan, name: str, slug: str, description: str = "") -> str:
    """
    Render the recipe ("the docker stuff") for an inspected folder.

    The build context is the folder itself, so every ``COPY`` is relative to
    it.  A folder that already ships a Dockerfile never reaches this function:
    its own recipe is reused.
    """
    header = f"""# syntax=docker/dockerfile:1
#
# {name} — built from the folder '{scan.folder}'
#
# {(description or name).strip()}
#
# Generated by codx-junior from the folder content ({scan.kind}).
"""
    label = (
        f'LABEL org.opencontainers.image.title="{name}" \\\n'
        f'      org.opencontainers.image.description="{description or name}" \\\n'
        f'      org.opencontainers.image.source="codx-junior:coworking/{slug}"'
    )

    if scan.kind == "static" or scan.kind == "generic":
        return f"""{header}
ARG BASE_IMAGE={scan.base_image}
FROM ${{BASE_IMAGE}}

{label}

# The folder content is the site. With "live changes" the same path is bind
# mounted from the project, so edits are served without a rebuild.
COPY . {scan.mount_path}/

EXPOSE {scan.port}
"""

    if scan.kind == "node":
        return f"""{header}
ARG BASE_IMAGE={scan.base_image}
FROM ${{BASE_IMAGE}}

{label}

WORKDIR {scan.mount_path}

# Dependencies first so a content change does not invalidate the install layer.
COPY package*.json ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY . .

ENV PORT={scan.port}
EXPOSE {scan.port}
CMD ["sh", "-c", "{scan.start_command}"]
"""

    if scan.kind == "python":
        install = (
            "COPY requirements.txt ./\n"
            "RUN pip install --no-cache-dir -r requirements.txt"
            if "requirements.txt" in scan.files
            else "# No requirements.txt: the recipe runs with the standard library only."
        )
        return f"""{header}
ARG BASE_IMAGE={scan.base_image}
FROM ${{BASE_IMAGE}}

{label}

WORKDIR {scan.mount_path}

{install}
COPY . .

ENV PORT={scan.port}
EXPOSE {scan.port}
CMD ["sh", "-c", "{scan.start_command}"]
"""

    # Any other stack: a plain container that keeps the folder available.
    return f"""{header}
ARG BASE_IMAGE={scan.base_image}
FROM ${{BASE_IMAGE}}

{label}

WORKDIR {scan.mount_path}
COPY . .

EXPOSE {scan.port}
CMD ["sh", "-c", "{scan.start_command or 'sleep infinity'}"]
"""


@dataclass
class DockerResult:
    """Outcome of one Docker subprocess call."""

    returncode: int = 0
    output: str = ""


def run_docker(args: List[str], timeout: int = DEFAULT_BUILD_TIMEOUT) -> DockerResult:
    """Run one ``docker`` command (no shell, captured output)."""
    command = ["docker", *args]
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
        )
        return DockerResult(returncode=completed.returncode, output=(completed.stdout or "").strip())
    except FileNotFoundError as ex:
        return DockerResult(returncode=127, output=f"docker CLI not available: {ex}")
    except subprocess.TimeoutExpired as ex:
        output = ex.stdout if isinstance(ex.stdout, str) else ""
        return DockerResult(returncode=124, output=(output or "docker build timed out").strip())


class CreateFolderImageRequest(BaseModel):
    """Ask codx-junior to turn a project folder into an image."""

    folder: str = Field(description="Project-relative folder, e.g. 'website'")
    prompt: str = Field(default="", description="The user request that triggered the build")
    name: Optional[str] = Field(default=None, description="Image name (defaults to the folder name)")
    description: Optional[str] = Field(default=None, description="What the image is for")
    base_image: Optional[str] = Field(default=None, description="Base image override")
    tags: List[str] = Field(default_factory=list, description="Search/filter tags")
    visibility: str = Field(default="project", description="user, project, custom or global")
    projects: List[str] = Field(default_factory=list, description="Projects allowed to see it")
    live: bool = Field(default=True, description="Mount the folder so changes appear without a rebuild")
    build: bool = Field(default=True, description="Build the image now")
    run: bool = Field(default=False, description="Start a computer session from the image")
    web: Optional[bool] = Field(
        default=None,
        description=(
            "Expose the app port through Traefik so the site opens in a browser "
            "tab (None = decided by the folder inspection)"
        ),
    )
    created_by: Optional[str] = Field(default=None, description="Username that asked for it")
    as_task: bool = Field(
        default=False,
        description=(
            "Create a codx-junior task that builds the image and answer at "
            "once, instead of running the (minutes long) build in this request"
        ),
    )


class FolderImageBuildResponse(BaseModel):
    """Full outcome of a folder → image request."""

    image: Any = Field(default=None, description="The gallery definition")
    scan: Optional[FolderScan] = Field(default=None, description="What the folder inspection found")
    image_ref: str = Field(default="", description="Docker reference of the built image")
    built: bool = Field(default=False, description="A docker build was executed")
    ok: bool = Field(default=False, description="The build succeeded")
    log: str = Field(default="", description="Build output (tail)")
    duration: float = Field(default=0.0, description="Build duration in seconds")
    session_id: Optional[str] = Field(default=None, description="Session started from the image")
    live_url: Optional[str] = Field(default=None, description="Live view of that session")
    live_changes: bool = Field(default=False, description="The project folder is mounted in the container")
    prompt: str = Field(default="", description="The request that triggered the build")
    notes: List[str] = Field(default_factory=list, description="Human readable findings")
    queued: bool = Field(default=False, description="A task was created to run the build")
    task_id: Optional[str] = Field(default=None, description="Task that builds the image")
    task_name: str = Field(default="", description="Name of that task")
    task_board: Optional[str] = Field(default=None, description="Board the task lives on")
    task_column: Optional[str] = Field(default=None, description="Column of that task")
    task_started: bool = Field(default=False, description="The turn of the task was started")
    message: str = Field(default="", description="Sentence to show the user")


@dataclass
class FolderBuildResult:
    """Everything the caller needs to report the outcome."""

    image: Any = None
    scan: Optional[FolderScan] = None
    image_ref: str = ""
    built: bool = False
    ok: bool = False
    log: str = ""
    duration: float = 0.0
    session: Any = None
    live_url: Optional[str] = None
    prompt: str = ""
    notes: List[str] = field(default_factory=list)

    @property
    def image_id(self) -> str:
        return getattr(self.image, "id", "")

    def tail(self, lines: int = 20) -> str:
        return "\n".join(self.log.splitlines()[-lines:])


class FolderImageBuilder:
    """Create, build and run a coworking image from a project folder."""

    def __init__(
        self,
        library: Any,
        project_path: Optional[str],
        runner: Optional[Callable[[List[str]], Any]] = None,
    ):
        self.library = library
        self.project_path = os.path.abspath(project_path or "")
        self.runner = runner or run_docker

    # ── paths ──────────────────────────────────────────────────────────────
    def abs_folder(self, folder: str) -> str:
        """Absolute path of a project folder; refuses anything outside it."""
        relative = (folder or "").replace("\\", "/").strip().strip("/")
        if not relative:
            raise ValueError("A project folder is required")
        if os.path.isabs(folder):
            raise ValueError("The folder must be relative to the project root")
        parts = [part for part in relative.split("/") if part not in ("", ".")]
        if any(part == ".." for part in parts):
            raise ValueError(f"Invalid folder: {folder}")
        if not self.project_path:
            raise ValueError("The project path is unknown")
        resolved = os.path.abspath(os.path.join(self.project_path, *parts))
        if not (resolved == self.project_path or resolved.startswith(self.project_path + os.sep)):
            raise ValueError(f"The folder '{folder}' is outside the project")
        return resolved

    # ── prepare ────────────────────────────────────────────────────────────
    def prepare(self, req: CreateFolderImageRequest):
        """Create the gallery definition of the folder (no build yet)."""
        from codx.junior.computer.custom_images import (
            DOCKERFILE_FILE,
            CreateCoworkingImageRequest,
        )

        path = self.abs_folder(req.folder)
        relative = os.path.relpath(path, self.project_path).replace(os.sep, "/")
        scan = scan_folder(path, "" if relative == "." else relative)
        if not scan.exists:
            raise ValueError(f"The folder '{req.folder}' does not exist in the project")

        name = (req.name or "").strip() or self._default_name(scan)
        description = (req.description or req.prompt or "").strip() or (
            f"Built from the project folder '{scan.folder}'"
        )
        tags = list(req.tags or []) or sorted({"folder", scan.kind})
        web_app = scan.web_app if req.web is None else bool(req.web)
        item = self.library.create(
            CreateCoworkingImageRequest(
                name=name,
                description=description,
                source=FOLDER_SOURCE,
                base_image=(req.base_image or scan.base_image),
                tags=tags,
                visibility=req.visibility,
                projects=req.projects,
                env=[],
                live_port=scan.port,
                context_folder=scan.folder,
                live_mount=bool(req.live),
                live_mount_path=scan.mount_path,
                web_app=web_app,
                scaffold=False,
            ),
            created_by=req.created_by,
        )

        folder = self.library.folder_path(item.id)
        dockerfile = os.path.join(folder, DOCKERFILE_FILE)
        if scan.has_dockerfile and scan.dockerfile:
            # Reuse the recipe the folder already ships; never overwrite it.
            with open(scan.dockerfile, "r", encoding="utf-8") as handle:
                content = handle.read()
            scan.notes.append("The recipe of the folder is reused as-is")
        else:
            content = render_dockerfile(scan, item.name, item.slug, item.description)
        os.makedirs(os.path.dirname(dockerfile), exist_ok=True)
        with open(dockerfile, "w", encoding="utf-8") as handle:
            handle.write(content)
        item.dockerfile = DOCKERFILE_FILE
        self.library.save(item)
        # Refreshes support_files and the README of the definition folder.
        try:
            self.library._scaffold(item)
        except Exception as ex:  # pragma: no cover - cosmetic
            logger.warning("Could not refresh the scaffold of %s: %s", item.id, ex)
        stored = self.library.get(item.id) or item
        stored.context_folder = scan.folder
        stored.live_mount = bool(req.live)
        stored.live_mount_path = scan.mount_path
        stored.base_image = (req.base_image or scan.base_image)
        stored.live_port = scan.port
        stored.web_app = web_app
        stored.dockerfile = DOCKERFILE_FILE
        return self.library.save(stored), scan

    def _default_name(self, scan: FolderScan) -> str:
        base = os.path.basename(scan.folder or scan.path) or "folder"
        return base.replace("_", " ").replace("-", " ").title() or "Folder image"

    # ── build ──────────────────────────────────────────────────────────────
    def build(self, image_id: str, timeout: int = DEFAULT_BUILD_TIMEOUT) -> FolderBuildResult:
        """Build the image of a ``source=folder`` definition."""
        from codx.junior.computer.custom_images import DOCKERFILE_FILE

        item = self.library.get(image_id)
        if not item:
            raise ValueError(f"Coworking image not found: {image_id}")
        definition_folder = self.library.folder_path(image_id)
        if not definition_folder:
            raise ValueError(f"The definition folder of '{image_id}' is missing")
        context = self.abs_folder(getattr(item, "context_folder", None) or "")
        dockerfile = os.path.join(definition_folder, item.dockerfile or DOCKERFILE_FILE)
        if not os.path.isfile(dockerfile):
            raise ValueError(f"The recipe '{dockerfile}' does not exist")
        image_ref = item.docker_image()
        started = time.time()
        result = self.runner(["build", "-f", dockerfile, "-t", image_ref, context])
        ok = getattr(result, "returncode", 1) == 0
        item.status = "ready" if ok else "error"
        item.error = None if ok else (getattr(result, "output", "") or "docker build failed")[-2000:]
        self.library.save(item)
        return FolderBuildResult(
            image=item,
            image_ref=image_ref,
            built=True,
            ok=ok,
            log=getattr(result, "output", "") or "",
            duration=round(time.time() - started, 2),
        )

    # ── run ────────────────────────────────────────────────────────────────
    def share_spec(self, item: Any) -> Optional[List[Dict[str, Any]]]:
        """Bind mounts that turn "live changes" on for a definition."""
        if not getattr(item, "live_mount", False) or not getattr(item, "context_folder", None):
            return None
        return [
            {
                "folder": item.context_folder,
                "name": item.name,
                "mount_path": getattr(item, "live_mount_path", None) or APP_MOUNT,
            }
        ]

    def run(self, image_id: str, manager: Any, chat_id: Optional[str] = None) -> Any:
        """Start a computer session from the built image."""
        item = self.library.get(image_id)
        if not item:
            raise ValueError(f"Coworking image not found: {image_id}")
        # A folder image serves HTTP, so the session is a *web app* session:
        # Traefik routes the app port at `/computer/<id>/` and the site opens in
        # a browser tab.  Without it the plain web container has no desktop and
        # would only produce the screenshot stream.
        web_app = bool(getattr(item, "web_app", False)) and bool(getattr(item, "live_port", None))
        session = manager.create_session(
            name=item.name,
            chat_id=chat_id,
            kind="linux",
            image=item.docker_image(),
            image_provider="custom",
            share_project=None,
            share_folders=self.share_spec(item),
            downloads_folder=None,
            description=item.description,
            live_view="web" if web_app else None,
            live_port=int(item.live_port) if web_app else None,
            live_scheme="http" if web_app else None,
            strip_prefix=True if web_app else None,
        )
        return session

    # ── one-shot ───────────────────────────────────────────────────────────
    def create(
        self,
        req: CreateFolderImageRequest,
        manager: Any = None,
        chat_id: Optional[str] = None,
    ) -> FolderBuildResult:
        """Inspect → scaffold → build → (optionally) run, in one call."""
        item, scan = self.prepare(req)
        result = FolderBuildResult(
            image=item,
            scan=scan,
            image_ref=item.docker_image(),
            prompt=req.prompt or "",
            notes=list(scan.notes),
        )
        if req.build:
            built = self.build(item.id)
            result.built = built.built
            result.ok = built.ok
            result.log = built.log
            result.duration = built.duration
            result.image = built.image
            item = built.image
        if req.run and (result.ok or not req.build) and manager is not None:
            try:
                result.session = self.run(item.id, manager, chat_id=chat_id)
                result.live_url = getattr(result.session, "vnc_url", None) or getattr(
                    result.session, "vnc_public_url", None
                )
            except Exception as ex:
                logger.exception("Could not run the image %s: %s", item.id, ex)
                result.notes.append(f"The image was not started: {ex}")
        return result
