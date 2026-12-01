# Voice assistant window — newest message on top + fixed max height with internal scroll

Status: **pending implementation** (spec only, no code touched).
Requested by the user in the voice chat, moved to the code chat for implementation.

## Requirement

In the voice assistant window (transcript list), show the **most recent messages at the top**
and let older ones be reached by scrolling. The container must have a **fixed max height**
and use internal scroll (`overflow-y: auto`), showing **at least the last two messages
visible without scrolling**. Apply to **both** the desktop UI and the **mobile** voice chat view.

## Implementation (avoid the classic bug)

Do NOT use `flex-direction: column-reverse` to invert: with scroll the browser anchors to the
opposite edge and new incoming messages cause jumps. **Reverse the data** and keep the
container in normal flow.

```vue
<!-- messages: [older ... newer] -->
<div ref="listRef" class="voice-chat-list">
  <ChatMessage v-for="m in orderedMessages" :key="m.id" :message="m" />
</div>
```

```js
// newest on top
const orderedMessages = computed(() => [...props.messages].reverse())
```

```css
.voice-chat-list{
  display: flex;
  flex-direction: column;      /* newest first = on top */
  gap: .5rem;
  max-height: 45vh;            /* desktop */
  min-height: 9rem;            /* guarantees 2 bubbles visible without scroll */
  overflow-y: auto;
  overscroll-behavior: contain; /* don't drag the background chat scroll */
  scrollbar-gutter: stable;
}
@media (max-width: 640px){
  .voice-chat-list{ max-height: 38vh; min-height: 8rem; }
}
```

## Details that matter

- **Two last visible**: `min-height` must cover two bubbles + `gap`. If bubbles can be long,
  use `max-height: max(9rem, 45vh)` and a 4-line `line-clamp` only in the compact list.
- **New message arrives**: if `scrollTop > 0` do not move the position (the user is reading the
  history); if `scrollTop === 0` the new message simply appears on top — no `scrollIntoView`.
- **Both places**: desktop and the mobile voice chat view are usually two different templates
  (`…/voice/*` and its mobile/sheet variant). If they share a component, the classes are enough;
  otherwise replicate the CSS block in both.