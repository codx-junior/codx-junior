"""
``Message.images`` is a real model field.

The chat image editor rewrites one entry of ``message.images`` and persists the
whole message through ``PUT /api/chats/message``, which builds the model with
``Message(**payload)``. A field that is not declared on the model is dropped by
pydantic, so the edit never reached the stored conversation and the original
picture came back on the next reload.
"""
import json

from codx.junior.db import ChatAttachment, Message


def _image(src: str, alt: str = "") -> str:
    return json.dumps({"src": src, "alt": alt})


def test_message_keeps_images_through_the_model():
    message = Message(
        doc_id="m1",
        role="user",
        content="look",
        images=[_image("data:image/png;base64,AAAA")],
    )
    assert message.images == [_image("data:image/png;base64,AAAA")]

    rebuilt = Message(**message.model_dump())
    assert rebuilt.images == message.images


def test_editing_one_image_replaces_it_without_losing_the_others():
    images = [_image("data:image/png;base64,OLD"), _image("data:image/png;base64,KEEP")]
    message = Message(doc_id="m1", role="user", content="look", images=images)

    edited = list(message.images)
    edited[0] = _image("data:image/png;base64,NEW")
    message.images = edited

    stored = Message(**message.model_dump())
    assert stored.images[0] == _image("data:image/png;base64,NEW")
    assert stored.images[1] == images[1]


def test_images_default_to_an_empty_list():
    assert Message(doc_id="m1", role="user", content="hi").images == []


def test_edited_attachment_survives_the_model():
    """A picture edited in the entry is persisted as a message attachment."""
    payload = {
        "doc_id": "m1",
        "role": "user",
        "content": "",
        "attachments": [
            ChatAttachment(
                file_name="screenshot.png",
                file_type="image/png",
                file_size=4,
                base64_data="ZWRpdGVk",
            ).model_dump()
        ],
    }
    message = Message(**payload)
    assert message.attachments[0].base64_data == "ZWRpdGVk"
    assert Message(**message.model_dump()).attachments[0].base64_data == "ZWRpdGVk"
