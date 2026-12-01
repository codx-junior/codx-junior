# Splash screen — must fit the mobile viewport (no overflow, no scroll, no crop)

Status: **ready to implement** (spec written from the voice-chat report; the actual
component was NOT inspected in this chat — locate it first, see §1).
Priority: high. Reported symptom: "el splash screen sale mal en la versión móvil,
se ha estropeado, no cabe en la pantalla".

## 1. Locate the code before touching it

Search the client for the splash markup (do not guess):

```
# markup / component
rg -n "splash|Splash|loading-screen|app-loader" client/src client/index.html client/public
# viewport meta (very often the real culprit)
rg -n "name=\"viewport\"" client/index.html client/public/index.html
```

Usual suspects in this codebase: `client/index.html` (static pre-boot splash that is
rendered before Vue mounts) and/or a `client/src/components/**/Splash*.vue` /
`App.vue` overlay. Fix **both** if both exist — the static one is the one users see
on mobile first.

## 2. Root causes to check, in this order

1. `height: 100vh` / `min-height: 100vh` — on mobile `vh` is the **large** viewport
   (URL bar hidden), so the content is taller than the visible area → overflow.
2. `width: 100vw` — includes the scrollbar, causes a 1-2 px horizontal overflow and
   a vertical scrollbar in some Android builds.
3. Fixed pixel size on the logo/image (`width: 300px`, `height:` in the img tag) or a
   big fixed `min-height` on the inner card.
4. Missing `viewport-fit=cover` + missing safe-area padding → content under the notch
   / rounded corners in landscape.
5. A background image declared on `body`/container without
   `background-size: cover` → the block is laid out larger than the viewport.
6. `position: absolute` with negative offsets (`top: -20px`) or a non-zero
   `margin`/`translateY` centering trick that pushes the block out of view.

## 3. The fix (copy this shape)

`client/index.html`:

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
```

Splash container (CSS):

```css
.splash-screen{
  position: fixed;          /* never participates in the page flow */
  inset: 0;                 /* top/right/bottom/left: 0 — fills the browser chrome area */
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: clamp(.5rem, 2vh, 1.5rem);

  height: 100vh;            /* fallback */
  height: 100dvh;           /* real visible viewport on mobile (dvh = dynamic) */

  overflow: hidden;         /* nothing escapes, no internal scroll */
  box-sizing: border-box;

  /* keep the content clear of notch / home indicator */
  padding:
    max(1rem, env(safe-area-inset-top))
    max(1rem, env(safe-area-inset-right))
    max(1rem, env(safe-area-inset-bottom))
    max(1rem, env(safe-area-inset-left));

  background-size: cover;
  background-position: center;
  background-repeat: no-repeat;
}

.splash-screen img,
.splash-screen svg,
.splash-screen .logo{
  /* scales down on small screens, never up beyond its natural size */
  width: auto;
  height: auto;
  max-width: min(60vw, 220px);
  max-height: 35dvh;
  object-fit: contain;
}

.splash-screen .title{
  font-size: clamp(1rem, 4.5vw, 1.6rem);
  max-width: 90%;
  text-align: center;
  overflow-wrap: anywhere;
}

/* landscape phones: vertical room is scarce */
@media (orientation: landscape) and (max-height: 480px){
  .splash-screen{ gap: .25rem; }
  .splash-screen img,
  .splash-screen svg,
  .splash-screen .logo{ max-height: 55dvh; max-width: min(35vw, 160px); }
  .splash-screen .title{ font-size: clamp(.85rem, 3vh, 1.15rem); }
  .splash-screen .subtitle{ display: none; }   /* optional/secondary copy only */
}

/* while the splash is visible the page behind must not scroll */
body.splash-active{ overflow: hidden; }
```

Rules of thumb:
- Use `100dvh` (with a `100vh` line before it as fallback). Never `100%` of a parent
  that has no explicit height.
- Never `100vw`.
- Size the logo with `max-*` + `object-fit: contain`, never with fixed px.
- If the splash is a Vue component, add/remove `splash-active` on `document.body`
  when it mounts/unmounts so the landing page cannot scroll underneath.

## 4. Verify (required before closing the task)

1. `npm run build` in `client/` and hard-reload the served bundle.
2. DevTools device toolbar: **375×667**, **390×844**, **360×640**, and
   **844×390 (landscape)**.
3. In the console, on each size:
   `document.documentElement.scrollHeight <= window.innerHeight` must be `true`
   and `document.documentElement.scrollWidth <= window.innerWidth` must be `true`.
4. Screenshot portrait + landscape and attach them to the task.
5. Test the throttled "Slow 3G" case: the splash must stay centered while assets load.