# Animated explanations

Video and voice are high bandwidth channels, but they are the *worst* channels
for a machine to speak through: a video needs a video model, a voice, minutes of
rendering and it cannot be replayed frame by frame or verified. Text is cheap and
verifiable but lossy for anything with **order**, **motion** or **layout**
("first this, then that, while the other one moves").

An animated image sits in the useful middle: it carries sequence in time, it is
silent (no TTS voice, usable at work with the sound off), it loops forever in a
chat bubble, and it is generated from the same structured text the model already
produces — a title, a subtitle and an ordered list of steps.

| Channel | Cost | Verifiable | Shows order/motion | Needs a model |
| --- | --- | --- | --- | --- |
| Text | lowest | yes | no | no |
| Static image | low | no | no | image model |
| **Animated image (GIF)** | **low** | **yes (from the script)** | **yes** | **no** |
| Voice | medium | no | no | TTS |
| Video | high | no | yes | video + TTS + render |

## The offline provider

`codx.junior.media.providers.animation_local.LocalAnimationProvider` renders a
looping GIF with Pillow, offline, for free and **deterministically** (frame index
only: no clock, no randomness), so the content addressed cache is safe: the same
script always yields the same bytes.

It is registered under its own `animation` capability in
`default_image_registry()`, so the `image` resolution order (covers) is untouched.

## API

Store an animation and get its asset (cached, content addressed):

```bash
curl -sX POST "$CODX_API/api/media/animations" -H 'Content-Type: application/json' -d '{
  "title": "How the answer travels",
  "subtitle": "Chat -> tools -> animation",
  "steps": ["Read the script", "Render the frames", "Loop the GIF"],
  "format": "16:9"
}'
# -> { "asset": {...}, "url": "/api/media/assets/<id>", "frames": 32, "duration_ms": 2880 }
```

Render inline, without writing an asset (drop it in any `<img>` or markdown
image tag):

```html
<img src="/api/media/animations/preview?title=Loop%20it&steps=one&steps=two&format=9:16">
```

## Request fields

| Field | Meaning |
| --- | --- |
| `title` | Headline of the animation (falls back to `project`) |
| `subtitle` | Optional secondary line |
| `steps` | Ordered list, a json array or one text blob (`a\nb;c|d`), max 6 |
| `format` | `16:9` (960x540) or `9:16` (540x960) |
| `theme` | `{"bg": "#0f1220", "fg": "#f5f7ff", "accent": "#4f8cff"}` |
| `step_frames` | Frames per step, 2-40 (default 8) |
| `frame_ms` | Milliseconds per frame, 40-500 (default 90) |

The frame budget is capped (240 frames) so a request can never render an
unbounded animation.
