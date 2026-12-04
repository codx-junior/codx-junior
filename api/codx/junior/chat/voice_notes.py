"""Voice notes: a recording and its transcript travel together.

No LLM provider decodes audio, so a recorded voice note used to reach the model
as a bare filename ("``voice-note-x.webm`` is not an image"): the assistant could
see that a note existed but never WHAT was said, which is the whole point of the
note.

The voice assistant transcribes the recording (server speech-to-text, see
``codx/junior/voice/speech.py``) and the composer attaches BOTH files:

* ``voice-note-<stamp>.txt`` — the script, a readable ``text/plain`` attachment,
* ``voice-note-<stamp>.webm`` — the original audio, kept for the user.

The pair is recognised by the file stem. The prompt builder names both in the
``## Attachments`` block and the ``chat_attachment`` tool reads the script, so
the model decides whether it needs it (the payload is never dumped into the
prompt: a long note would cost tokens on every following turn).
"""

from __future__ import annotations

import base64
import binascii
from typing import Any, Dict, Iterable, Optional

#: Tool the model calls to read an attachment that is not sent inline.
CHAT_ATTACHMENT_TOOL = "chat_attachment"

#: Media types that hold text the model can read on demand.
TRANSCRIPT_MEDIA_TYPES = ("text/plain", "text/markdown")

#: Extensions used to recognise a transcript when no media type was reported.
TRANSCRIPT_EXTENSIONS = (".txt", ".md")

#: A spoken note is short: anything longer is cut (and reported as truncated).
MAX_TRANSCRIPT_CHARS = 20000


def attachment_attribute(attachment: Any, name: str, default: Any = "") -> Any:
    """Read *name* from a ``ChatAttachment`` or from a plain dict."""
    if isinstance(attachment, dict):
        return attachment.get(name, default)
    return getattr(attachment, name, default)


def attachment_name(attachment: Any) -> str:
    """Return the stored file name of an attachment."""
    return str(attachment_attribute(attachment, "file_name", "") or "")


def attachment_media_type(attachment: Any) -> str:
    """Return the normalised MIME type of an attachment (parameters stripped)."""
    return str(
        attachment_attribute(attachment, "file_type", "") or ""
    ).split(";")[0].strip().lower()


def attachment_payload(attachment: Any) -> str:
    """Return the base64 payload held by an attachment."""
    return str(attachment_attribute(attachment, "base64_data", "") or "")


def is_audio_attachment(attachment: Any) -> bool:
    """True when the attachment is a voice note / audio recording."""
    return attachment_media_type(attachment).startswith("audio/")


def is_transcript_attachment(attachment: Any) -> bool:
    """True when the attachment is a readable text file (a voice-note script)."""
    media_type = attachment_media_type(attachment)
    if media_type in TRANSCRIPT_MEDIA_TYPES:
        return True
    name = attachment_name(attachment).lower()
    return media_type == "" and name.endswith(TRANSCRIPT_EXTENSIONS)


def file_stem(name: str) -> str:
    """Return *name* without its extension (the voice-note pairing key)."""
    value = str(name or "")
    return value.rsplit(".", 1)[0] if "." in value else value


def transcript_name_for(audio_name: str) -> str:
    """Return the transcript file name paired with *audio_name*."""
    return f"{file_stem(audio_name)}.txt"


def decode_transcript(attachment: Any) -> str:
    """Decode a text attachment payload into its text (``""`` when unreadable)."""
    payload = attachment_payload(attachment)
    if not payload:
        return ""
    if payload.lstrip().startswith("data:"):
        payload = payload.split(",", 1)[-1]
    try:
        raw = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError):
        return ""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    return text.strip()


def pair_transcripts(attachments: Iterable[Any]) -> Dict[str, str]:
    """Map every audio attachment name to the name of its transcript.

    :param attachments: Attachments of the conversation (any mix of types).
    :return: ``{audio file name: transcript file name}`` for the notes that
        carry their script; notes without a transcript are absent.
    """
    items = [item for item in (attachments or []) if item is not None]
    transcripts = {}
    for attachment in items:
        if is_transcript_attachment(attachment):
            key = file_stem(attachment_name(attachment)).lower()
            transcripts[key] = attachment_name(attachment)
    pairs: Dict[str, str] = {}
    for attachment in items:
        if not is_audio_attachment(attachment):
            continue
        name = attachment_name(attachment)
        transcript = transcripts.get(file_stem(name).lower())
        if transcript:
            pairs[name] = transcript
    return pairs


def transcript_for(audio: Any, attachments: Iterable[Any]) -> Optional[Any]:
    """Return the transcript attachment paired with *audio* (``None`` if absent)."""
    stem = file_stem(attachment_name(audio)).lower()
    for attachment in attachments or []:
        if not is_transcript_attachment(attachment):
            continue
        if file_stem(attachment_name(attachment)).lower() == stem:
            return attachment
    return None
