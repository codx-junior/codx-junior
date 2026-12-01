"""Pressing "Build image" on *From folder* creates a task instead of blocking.

A ``docker build`` of a folder image takes minutes, so the gallery no longer
runs it inside the HTTP request: ``as_task`` creates the codx-junior task that
builds the image, starts its turn behind the response and answers at once with
``queued=true`` plus the created task, so the user is told a task was created.
"""

import asyncio
import inspect

from codx.junior.computer.folder_images import (
    CreateFolderImageRequest,
    FolderImageBuildResponse,
)


class _TaskManager:
    """TaskManager double recording the task it was asked to create."""

    def __init__(self):
        self.calls = []

    def create_task(self, **kwargs):
        self.calls.append(kwargs)
        from types import SimpleNamespace

        return SimpleNamespace(
            id="task-1",
            name=kwargs["name"],
            board="kanban",
            column="tasks",
        )


class _Session:
    """Session double: real task manager, recording turns."""

    def __init__(self):
        self.task_manager = _TaskManager()
        self.turns = []

    def get_task_manager(self):
        return self.task_manager

    async def chat_with_project(self, chat_id=None, **kwargs):
        self.turns.append(chat_id)


def _request(**kwargs):
    return CreateFolderImageRequest(folder="website", **kwargs)


def test_the_folder_request_carries_the_as_task_flag():
    """The UI asks for the delegation with a plain body field."""
    assert _request().as_task is False
    assert _request(as_task=True).as_task is True


def test_the_task_description_names_the_tool_and_every_argument():
    from codx.junior.api.computer import image_build_task_text

    name, description, content = image_build_task_text(
        _request(prompt="Create an image from the website folder", run=True, live=False)
    )

    assert name == "Build coworking image from website"
    assert "create_coworking_image" in description
    assert "`folder`: `website`" in description
    assert "`live`: off" in description
    assert "`run`: yes" in description
    assert "`prompt`: `Create an image from the website folder`" in description
    assert "`visibility`: `project`" in description
    assert "website" in content


def test_the_build_is_delegated_to_a_task_and_answered_queued():
    from codx.junior.api.computer import _delegate_image_build

    async def main():
        session = _Session()
        response = await _delegate_image_build(session, _request())
        # The turn of the task runs behind the response.
        await asyncio.sleep(0)
        return session, response

    session, response = asyncio.run(main())

    assert isinstance(response, FolderImageBuildResponse)
    assert response.queued is True
    assert response.task_id == "task-1"
    assert response.task_name == "Build coworking image from website"
    assert response.task_board == "kanban"
    assert response.task_column == "tasks"
    assert response.task_started is True
    assert "new task" in response.message.lower()
    assert session.turns == ["task-1"]

    created = session.task_manager.calls[0]
    assert created["name"] == "Build coworking image from website"
    assert created["profiles"] == ["coworking_image_builder"]
    assert created["status"] == "todo"
    assert "create_coworking_image" in created["description"]
    assert created["content"]


def test_a_failing_task_creation_answers_an_actionable_error():
    import pytest
    from fastapi import HTTPException

    from codx.junior.api.computer import _delegate_image_build

    class _Broken(_Session):
        def get_task_manager(self):
            raise RuntimeError("no boards")

    with pytest.raises(HTTPException) as info:
        asyncio.run(_delegate_image_build(_Broken(), _request()))

    assert info.value.status_code == 500
    assert "task" in info.value.detail.lower()


def test_the_from_folder_endpoint_delegates_before_any_docker_build():
    from codx.junior.api.computer import create_coworking_image_from_folder

    source = inspect.getsource(create_coworking_image_from_folder)
    assert "req.as_task" in source
    assert "_delegate_image_build" in source
    # Delegation must happen before the builder that runs `docker build`.
    assert source.index("_delegate_image_build") < source.index("FolderImageBuilder")


# ── the card *Build* button (rebuild of an existing definition) ───────────
def _image(**kwargs):
    from types import SimpleNamespace

    values = {"id": "img-1", "name": "Website", "context_folder": "website"}
    values.update(kwargs)
    return SimpleNamespace(**values)


def test_the_rebuild_task_names_the_image_id_not_the_folder():
    """A rebuild must not re-inspect the folder: the definition owns the recipe."""
    from codx.junior.api.computer import image_rebuild_task_text

    name, description, content = image_rebuild_task_text(_image())

    assert name == "Rebuild coworking image Website"
    assert "create_coworking_image" in description
    assert "`image_id`: `img-1`" in description
    assert "`folder`: `website`" in description
    assert "never overwrites the recipe" in description
    assert "Website" in content


def test_the_rebuild_is_delegated_to_a_task_and_answered_queued():
    from codx.junior.api.computer import _delegate_image_rebuild

    async def main():
        session = _Session()
        response = await _delegate_image_rebuild(session, _image())
        await asyncio.sleep(0)
        return session, response

    session, response = asyncio.run(main())

    assert response.queued is True
    assert response.task_id == "task-1"
    assert response.task_name == "Rebuild coworking image Website"
    assert response.task_started is True
    assert "new task" in response.message.lower()
    assert session.turns == ["task-1"]

    created = session.task_manager.calls[0]
    assert created["profiles"] == ["coworking_image_builder"]
    assert "`image_id`: `img-1`" in created["description"]


def test_a_failing_rebuild_task_answers_an_actionable_error():
    import pytest
    from fastapi import HTTPException

    from codx.junior.api.computer import _delegate_image_rebuild

    class _Broken(_Session):
        def get_task_manager(self):
            raise RuntimeError("no boards")

    with pytest.raises(HTTPException) as info:
        asyncio.run(_delegate_image_rebuild(_Broken(), _image()))

    assert info.value.status_code == 500
    assert "rebuilds" in info.value.detail.lower()


def test_the_prompt_of_the_rebuild_carries_the_resolved_definition():
    """The prompt the model receives must not need any search."""
    from codx.junior.api.computer import image_rebuild_task_text

    image = _image(
        folder="img-1.hal-ux",
        dockerfile="Dockerfile",
        docker_image=lambda: "codx-coworking/hal-ux:latest",
    )
    _, _, content = image_rebuild_task_text(image)

    assert "Rebuild the coworking image 'Website'" in content
    assert "do not search the project" in content
    assert "`img-1`" in content
    assert "codx-coworking/hal-ux:latest" in content
    assert "`website`" in content
    assert "`Dockerfile`" in content
    assert "`create_coworking_image`" in content


def test_the_prompt_of_a_folder_build_carries_every_argument():
    from codx.junior.api.computer import image_build_task_text

    _, _, content = image_build_task_text(_request(prompt="Make it look nice", live=False))

    assert "do not search the project" in content
    assert "`website`" in content
    assert "`Make it look nice`" in content
    assert "live: off" in content
    assert "`create_coworking_image`" in content


# ── the profile and the tool that resolve the definition ──────────────────
def _builtin_profile_dir():
    import pathlib

    import codx.junior.profiles as profiles_pkg

    return pathlib.Path(profiles_pkg.__file__).parent / "coworking_image_builder"


def test_the_build_task_runs_with_a_dedicated_narrow_profile():
    """A build card needs the gallery tools, not the whole project toolset."""
    import json

    folder = _builtin_profile_dir()
    definition = json.loads((folder / "coworking_image_builder.profile").read_text())
    content = (folder / "coworking_image_builder.md").read_text()

    assert definition["name"] == "coworking_image_builder"
    assert "*" not in definition["tools"]
    assert "get_coworking_image" in definition["tools"]
    assert "create_coworking_image" in definition["tools"]
    assert "get_coworking_image" in content


def test_the_build_profile_is_the_one_used_by_the_delegation():
    from codx.junior.api.computer import IMAGE_BUILD_TASK_PROFILE

    assert IMAGE_BUILD_TASK_PROFILE == "coworking_image_builder"


def test_the_lookup_tool_resolves_id_name_and_folder():
    from types import SimpleNamespace

    from codx.junior.tools.computer_tools import match_coworking_image

    images = [
        SimpleNamespace(id="img-1", slug="hal-ux", name="Hal Ux Prototype", context_folder="hal-ux"),
        SimpleNamespace(id="img-2", slug="site", name="Website", context_folder="website"),
    ]

    assert match_coworking_image(images, image_id="img-2").id == "img-2"
    assert match_coworking_image(images, name="hal ux prototype").id == "img-1"
    assert match_coworking_image(images, folder="website").id == "img-2"
    assert match_coworking_image(images, name="nothing") is None


def test_the_lookup_tool_is_registered_for_the_gallery_profile():
    from codx.junior.tools import TOOLS

    entry = next(
        t for t in TOOLS
        if t["tool_json"]["function"]["name"] == "get_coworking_image"
    )
    assert entry["tool_call"] is not None
    names = {t["tool_json"]["function"]["name"] for t in TOOLS}
    assert "create_coworking_image" in names


def test_the_build_endpoint_delegates_before_any_docker_build():
    from codx.junior.api.computer import build_coworking_image

    source = inspect.getsource(build_coworking_image)
    assert "as_task" in source
    assert source.index("_delegate_image_rebuild") < source.index("FolderImageBuilder")
