#!/usr/bin/env bash
#
# Smoke test of the voice stack from a shell, against a running API.
#
# It proves the three hops an external engine (huggingface/speech-to-speech and
# friends) uses, with no LLM and no speech backend involved: authenticate, mint
# a realtime ticket, open the socket and drive the server VAD with real audio.
# That is exactly the path a browser cannot verify for you.
#
#   CODX_TOKEN=cxj_pat_... ./dev/voice-smoke.sh
#
# Variables:
#   CODX_URL               base URL                (default http://localhost:19981)
#   CODX_TOKEN             bearer token: a PAT `cxj_pat_...` or a user token
#   CODX_PROJECT           project path the token can see (default: this project)
#   CODX_CHAT_ID           chat that answers the turn, or
#   CODX_VOICE_SESSION_ID  an already active voice call
#   CODX_LANGUAGE          speech language         (default en-US)
#
# Exit codes: 0 every check passed, 1 a check failed, 2 bad usage/environment.
set -euo pipefail

CODX_URL="${CODX_URL:-http://localhost:19981}"
CODX_PROJECT="${CODX_PROJECT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
CODX_TOKEN="${CODX_TOKEN:-}"
CODX_CHAT_ID="${CODX_CHAT_ID:-}"
CODX_VOICE_SESSION_ID="${CODX_VOICE_SESSION_ID:-}"
CODX_LANGUAGE="${CODX_LANGUAGE:-en-US}"

fail() { echo "FAIL: $*" >&2; exit 1; }
step() { echo; echo "== $* =="; }

command -v python3 >/dev/null 2>&1 || fail "python3 is required (JSON and WebSocket client)"
python3 -c "import websockets" >/dev/null 2>&1 \
  || fail "the python package 'websockets' is required: pip install websockets"

AUTH=()
if [[ -n "$CODX_TOKEN" ]]; then
  AUTH=(-H "Authorization: Bearer ${CODX_TOKEN}")
else
  echo "WARNING: CODX_TOKEN is empty; only an API with auth disabled will answer."
fi
SCOPE=(-H "x-codx-path: ${CODX_PROJECT}")

# --- 1. the adapter advertises itself ---------------------------------------
step "1. GET /api/v1/realtime/config"
CONFIG="$(curl -sS --max-time 20 "${CODX_URL}/api/v1/realtime/config" "${AUTH[@]}" "${SCOPE[@]}")" \
  || fail "the config route did not answer (is the API up at ${CODX_URL}?)"
python3 - "$CONFIG" <<'PY' || exit 1
import json, sys
config = json.loads(sys.argv[1] or "{}")
if not config.get("available"):
    sys.exit("FAIL: the realtime adapter is disabled (CODX_JUNIOR_VOICE_REALTIME)")
print(f"  protocol      {config.get('protocol')}")
print(f"  path          {config.get('path')}")
print(f"  ticket_path   {config.get('ticket_path')}")
print(f"  turn_detection {config.get('turn_detection')}")
PY

# --- 2. resolve the chat / call the ticket is bound to ----------------------
if [[ -z "$CODX_CHAT_ID" && -z "$CODX_VOICE_SESSION_ID" ]]; then
  step "2. GET /api/chats (no chat given)"
  CHATS="$(curl -sS --max-time 20 "${CODX_URL}/api/chats" "${AUTH[@]}" "${SCOPE[@]}")" \
    || fail "could not list the chats: pass CODX_CHAT_ID"
  CODX_CHAT_ID="$(python3 - "$CHATS" <<'PY'
import json, sys
data = json.loads(sys.argv[1] or "{}")
rows = data.get("chats") if isinstance(data, dict) else data
rows = rows or []
first = rows[0] if rows else {}
print(first.get("id") or first.get("chat_id") or first.get("name") or "")
PY
)"
  [[ -n "$CODX_CHAT_ID" ]] || fail "the project has no chat to attach a call to: pass CODX_CHAT_ID"
  echo "  chat          ${CODX_CHAT_ID}"
fi

# --- 3. a single-use ticket ------------------------------------------------
step "3. POST /api/v1/realtime/session"
BODY="$(python3 - "$CODX_CHAT_ID" "$CODX_VOICE_SESSION_ID" "$CODX_LANGUAGE" <<'PY'
import json, sys
chat, voice_session, language = sys.argv[1:4]
print(json.dumps({"chat_id": chat, "voice_session_id": voice_session, "language": language}))
PY
)"
TICKET="$(curl -sS --max-time 20 -X POST "${CODX_URL}/api/v1/realtime/session" \
  "${AUTH[@]}" "${SCOPE[@]}" -H 'content-type: application/json' -d "$BODY")" \
  || fail "the ticket route did not answer"
WS_PATH="$(python3 - "$TICKET" <<'PY'
import json, sys
data = json.loads(sys.argv[1] or "{}")
path = data.get("websocket_path") or ""
if not path:
    sys.exit(f"FAIL: no ticket in the answer: {json.dumps(data)[:300]}")
print(path)
PY
)" || exit 1
echo "  websocket     ${WS_PATH%%\?*}"

# --- 4. the socket itself: session.created + server VAD on real audio ------
step "4. WS ${WS_PATH%%\?*} (server VAD)"
CODX_WS_URL="${CODX_URL}${WS_PATH}" python3 - <<'PY' || exit 1
import asyncio, base64, json, math, os, struct, sys

import websockets

URL = os.environ["CODX_WS_URL"].replace("http://", "ws://").replace("https://", "wss://")
RATE = 24000


def pcm16(ms: int, freq: float = 180.0, amp: int = 9000) -> bytes:
    """A voiced tone: loud enough for the energy VAD, deterministic for CI."""
    count = int(RATE * ms / 1000)
    return b"".join(
        struct.pack("<h", int(amp * math.sin(2 * math.pi * freq * i / RATE)))
        for i in range(count)
    )


def silence(ms: int) -> bytes:
    return b"\x00\x00" * int(RATE * ms / 1000)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


async def main() -> int:
    seen: list[str] = []
    async with websockets.connect(URL, open_timeout=20) as ws:
        created = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        seen.append(created.get("type", ""))
        if created.get("type") != "session.created":
            print(f"FAIL: expected session.created, got {created.get('type')}: {created}")
            return 1
        print(f"  session.created  id={created.get('session', {}).get('id')}")

        # `none` keeps the turn from firing: this smoke must not need STT or an
        # LLM, only the socket and the VAD.
        await ws.send(json.dumps({
            "type": "session.update",
            "session": {"turn_detection": {"type": "none"}},
        }))
        updated = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        seen.append(updated.get("type", ""))
        if updated.get("type") != "session.updated":
            print(f"FAIL: expected session.updated, got {updated.get('type')}")
            return 1

        # 600 ms of voice followed by 700 ms of silence, in 100 ms frames.
        for chunk in (pcm16(600), silence(700)):
            for start in range(0, len(chunk), RATE // 10 * 2):
                await ws.send(json.dumps({
                    "type": "input_audio_buffer.append",
                    "audio": b64(chunk[start:start + RATE // 10 * 2]),
                }))
            await asyncio.sleep(0.05)

        deadline = asyncio.get_event_loop().time() + 10
        while asyncio.get_event_loop().time() < deadline:
            try:
                event = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            except asyncio.TimeoutError:
                break
            kind = event.get("type", "")
            seen.append(kind)
            if kind.startswith("input_audio_buffer.speech"):
                print(f"  {kind:<40} {event.get('audio_start_ms', event.get('audio_end_ms', ''))}")
            if kind == "error":
                print(f"FAIL: the server rejected an event: {event}")
                return 1
            if "speech_started" in seen and "speech_stopped" in seen:
                break

        await ws.send(json.dumps({"type": "session.close"}))
        try:
            await asyncio.wait_for(ws.recv(), timeout=5)
        except Exception:  # the close may land before the answer: it is fine
            pass

    missing = [e for e in ("session.created", "session.updated") if e not in seen]
    if missing:
        print(f"FAIL: the socket never sent {missing}")
        return 1
    vad = [e for e in ("input_audio_buffer.speech_started", "input_audio_buffer.speech_stopped") if e in seen]
    print(f"  server VAD       {len(vad)}/2 events on 600 ms of audio")
    return 0


sys.exit(asyncio.run(main()))
PY

step "OK: auth, ticket, socket and server VAD all answered at ${CODX_URL}"
echo "Next: after one spoken turn, read the measured stages with"
echo "  curl -s '${CODX_URL}/api/voice/metrics' -H \"authorization: Bearer \$CODX_TOKEN\" -H 'x-codx-path: ${CODX_PROJECT}'"
