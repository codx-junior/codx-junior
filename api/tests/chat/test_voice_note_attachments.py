"""A voice note reaches the model as TWO attachments: audio + its script.

No provider decodes audio, so a recorded note used to reach the model as a file
name and the note "``audio/webm`` is not an image": the assistant could not
answer "what did I say?". The voice assistant transcribes the recording and the
composer attaches the script (``voice-note-<stamp>.txt``, ``text/plain``) next
to the audio. These tests pin the contract:

* the transcript is a storable attachment (the whole message is not rejected),
* the prompt names the pair AND the tool that reads the script, without
  inlining the text (the model decides),
* ``chat_attachment`` reads the script of a voice note and lists the pairs.
"""
import base64
from types import SimpleNamespace

from codx.junior.chat.chat_prompt_builder import ChatPromptBuilder
from codx.junior.chat.voice_notes import pair_transcripts, transcript_for
from codx.junior.db import ChatAttachment
from codx.junior.tools.attachment_tools import chat_attachment

STEM = "voice-note-2026-01-01T10-00-00-000Z"
TRANSCRIPT = "Remember to call the landlord about the boiler."


def attachment(file_name: str, file_type: str, data: bytes) -> ChatAttachment:
    """Build a stored attachment (server side model, validators included)."""
    return ChatAttachment(
        file_name=file_name,
        file_type=file_type,
        file_size=len(data),
        base64_data=base64.b64encode(data).decode("ascii"),
    )


def voice_note() -> list:
    """The pair the composer publishes for one recording."""
    return [
        attachment(f"{STEM}.txt", "text/plain", TRANSCRIPT.encode("utf-8")),
        attachment(f"{STEM}.webm", "audio/webm", b"\x1aE\xdf\xa3 opus audio body"),
    ]


def prepared(items) -> list:
    """Run the prompt builder preparation over *items*."""
    return [
        ChatPromptBuilder._prepare_attachment({
            "role": "user",
            "label": "chat turn 1 · user",
            "attachment": item,
        })
        for item in items
    ]


class FakeManager:
    """Chat manager stub: only ``find_by_id`` is used by the tool."""

    def __init__(self, chat):
        self.chat = chat

    def find_by_id(self, chat_id):
        return self.chat if chat_id == self.chat.id else None


class FakeSession:
    """Project session stub that exposes the chat manager."""

    def __init__(self, manager):
        self._manager = manager

    def get_chat_manager(self):
        return self._manager


def chat_with(attachments) -> SimpleNamespace:
    """A chat holding one user message with *attachments*."""
    return SimpleNamespace(
        id="chat-voice-1",
        messages=[SimpleNamespace(role="user", attachments=list(attachments))],
    )


def session_for(attachments) -> FakeSession:
    return FakeSession(FakeManager(chat_with(attachments)))


# ---------------------------------------------------------------------------
# Storing the pair
# ---------------------------------------------------------------------------
def test_the_transcript_of_a_voice_note_is_a_storable_attachment():
    """`text/plain` used to be rejected, which failed the whole message."""
    stored = attachment(f"{STEM}.txt", "text/plain", TRANSCRIPT.encode("utf-8"))
    assert stored.file_type == "text/plain"


def test_the_audio_and_the_transcript_are_paired_by_name():
    audio, _ = voice_note()[1], voice_note()[0]
    items = voice_note()

    assert pair_transcripts(items) == {f"{STEM}.webm": f"{STEM}.txt"}
    assert transcript_for(audio, items).file_name == f"{STEM}.txt"


# ---------------------------------------------------------------------------
# What the model is told
# ---------------------------------------------------------------------------
def test_the_audio_line_names_its_transcript_and_the_tool_to_read_it():
    items = voice_note()
    audio = [item for item in prepared(items) if item["media_type"] == "audio/webm"][0]

    assert f"{STEM}.txt" in audio["note"]
    assert "chat_attachment" in audio["note"]
    # The script is NOT inlined: the model decides whether it needs it.
    assert TRANSCRIPT not in audio["note"]
    assert audio["part"] is None


def test_the_attachments_block_lists_the_voice_note_pair_and_the_tool():
    block = ChatPromptBuilder._build_attachment_text_block(prepared(voice_note()))

    assert "## Attachments" in block
    assert "Voice notes (audio + its script):" in block
    assert f"{STEM}.webm → transcript {STEM}.txt" in block
    assert "chat_attachment" in block
    assert TRANSCRIPT not in block


def test_a_non_readable_attachment_keeps_the_old_note():
    """Nothing else changes: a PDF is still simply not sent to the model."""
    item = attachment("report.pdf", "text/plain", b"%PDF-1.7 body")
    prepared_item = prepared([item])[0]

    assert "chat_attachment" in prepared_item["note"]


# ---------------------------------------------------------------------------
# The tool that reads the script
# ---------------------------------------------------------------------------
def test_the_tool_reads_the_transcript_of_a_voice_note():
    response = chat_attachment(
        action="read",
        file_name=f"{STEM}.txt",
        chat_id="chat-voice-1",
        session=session_for(voice_note()),
    )

    assert TRANSCRIPT in response.user_response
    assert TRANSCRIPT in response.llm_response
    assert '"ok": true' in response.llm_response


def test_reading_the_audio_returns_its_transcript():
    """Asking for the recording must help: the script carries the content."""
    response = chat_attachment(
        action="read",
        file_name=f"{STEM}.webm",
        chat_id="chat-voice-1",
        session=session_for(voice_note()),
    )

    assert TRANSCRIPT in response.llm_response


def test_the_tool_lists_the_attachments_with_their_transcript():
    response = chat_attachment(
        action="list",
        chat_id="chat-voice-1",
        session=session_for(voice_note()),
    )

    assert f"{STEM}.webm" in response.llm_response
    assert f"{STEM}.txt" in response.llm_response
    assert "chat_attachment" in response.user_response


def test_an_audio_without_transcript_is_reported_instead_of_failing():
    response = chat_attachment(
        action="read",
        file_name=f"{STEM}.webm",
        chat_id="chat-voice-1",
        session=session_for([voice_note()[1]]),
    )

    assert '"ok": false' in response.llm_response
    assert "no_transcript" in response.llm_response


def test_an_unknown_attachment_is_reported():
    response = chat_attachment(
        action="read",
        file_name="missing.txt",
        chat_id="chat-voice-1",
        session=session_for(voice_note()),
    )

    assert '"ok": false' in response.llm_response
    assert "attachment_not_found" in response.llm_response
