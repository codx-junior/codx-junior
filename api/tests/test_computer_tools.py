"""``create_coworking_image`` can rebuild an existing definition by id.

The gallery delegates every `docker build` to a codx-junior task, and the
*Build* button of a card rebuilds a definition that already exists: the tool must
therefore accept ``image_id`` and run ``docker build`` with the ``Dockerfile`` of
the definition instead of re-inspecting the folder (which would overwrite the
recipe the definition ships).
"""

import inspect

from codx.junior.tools.computer_tools import (
    CREATE_COWORKING_IMAGE_TOOL_JSON,
    create_coworking_image,
)


def test_the_tool_accepts_an_image_id_to_rebuild_a_definition():
    params = inspect.signature(create_coworking_image).parameters
    assert "image_id" in params
    assert params["image_id"].default is None


def test_the_tool_schema_exposes_the_rebuild_argument():
    schema = CREATE_COWORKING_IMAGE_TOOL_JSON["function"]["parameters"]
    assert "image_id" in schema["properties"]
    # `folder` stays required: creating an image still needs one, and the rebuild
    # task passes the context folder next to the image id.
    assert "folder" in schema["required"]


def test_the_rebuild_path_builds_instead_of_preparing_the_folder():
    source = inspect.getsource(create_coworking_image)
    assert "builder.build," in source
    assert source.index("builder.build,") < source.index("builder.create,")


def test_the_build_tool_declares_a_build_sized_timeout():
    """A ``docker build`` takes minutes: it must not be cut at the 120s default.

    The real failure: the delegated task called the tool, the executor aborted it
    after 120s ("timed out after 120s and was aborted") and the image was never
    rebuilt. A slow-but-legitimate tool has to declare its own budget.
    """
    from codx.junior.ai.smol.constants import DEFAULT_TOOL_TIMEOUT_SECONDS
    from codx.junior.tools.computer_tools import (
        COMPUTER_TOOL_SETTINGS,
        COWORKING_IMAGE_TOOL_SETTINGS,
    )

    assert COWORKING_IMAGE_TOOL_SETTINGS["timeout_seconds"] > DEFAULT_TOOL_TIMEOUT_SECONDS
    # The override is per tool: the other computer tools keep the default.
    assert "timeout_seconds" not in COMPUTER_TOOL_SETTINGS
    for key, value in COMPUTER_TOOL_SETTINGS.items():
        assert COWORKING_IMAGE_TOOL_SETTINGS[key] == value


def test_the_registry_registers_the_build_tool_with_that_timeout():
    from pathlib import Path

    import codx.junior.tools as registry

    source = Path(registry.__file__).read_text(encoding="utf-8")
    start = source.index('"tool_json": CREATE_COWORKING_IMAGE_TOOL_JSON')
    entry = source[start : source.index("},", start)]
    assert '"settings": COWORKING_IMAGE_TOOL_SETTINGS,' in entry
