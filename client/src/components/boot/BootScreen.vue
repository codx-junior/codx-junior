<script setup>
/**
 * The codx-junior boot screen ("Wake up, codx-junior").
 *
 * Brand rule: the mark is the folded-ribbon glyph of `public/only_icon.png`,
 * redrawn here as Unicode half-block art (one character = two pixel rows) so it
 * keeps its 45° cuts and the hollow centre at terminal resolution. This is a
 * loading state, not a second logo: it appears only while the app is booting,
 * never in navigation or on a content page.
 *
 * Colour comes exclusively from the live daisyUI theme tokens. Both stops are
 * mixed from `--color-primary` / `--color-secondary` with `--color-base-content`
 * so the art stays brand-hued yet readable on the dark and the light theme
 * instead of hard-coding the magenta pair.
 */
const ART = `        ████████████████████▄
        ██████████████████████▄
        ███████████████████████▄
        █████████████████████████▄
        ███████████████████████████▄
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
████████                    ████████
▀███████████████████▄       ███████▀
  ████████████████████▄     ██████
   ▀███████████████████▄    ████▀
     ▀███████████████████▄  ██▀
       ████████████████████ █▀`
</script>

<template>
  <div class="boot" role="status" aria-live="polite">
    <div class="boot-halo" aria-hidden="true"></div>

    <div class="boot-stage" aria-hidden="true">
      <pre class="boot-mark">{{ ART }}</pre>

      <p class="boot-title">
        Wake up, codx-junior<span class="boot-dots"><span>.</span><span>.</span><span>.</span></span><span
          class="boot-caret"
        ></span>
      </p>
    </div>

    <p class="sr-only">Starting codx-junior.</p>
  </div>
</template>

<style scoped>
.boot {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  min-height: 100dvh;
  overflow: hidden;
  padding: 2rem 1rem;
  background: var(--color-base-100);
  user-select: none;
}

/* Soft brand light behind the mark. Two stops of the logo gradient, breathing
   slowly: this is the "still working" signal, so it may loop. */
.boot-halo {
  position: absolute;
  width: min(70vmin, 560px);
  aspect-ratio: 1;
  border-radius: 50%;
  background: radial-gradient(
    circle at 50% 50%,
    color-mix(in oklab, var(--color-primary) 26%, transparent) 0%,
    color-mix(in oklab, var(--color-secondary) 14%, transparent) 42%,
    transparent 68%
  );
  filter: blur(42px);
  opacity: 0.7;
  animation: boot-breathe 6s ease-in-out infinite;
  pointer-events: none;
}

.boot-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rem;
  transform: translateY(-2vh);
}

/* The mark itself — a gradient poured through the block characters. */
.boot-mark {
  margin: 0;
  font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas,
    "Liberation Mono", monospace;
  font-size: clamp(8px, 0.6vw + 5px, 14px);
  line-height: 1;
  letter-spacing: 0;
  background-image: linear-gradient(
    135deg,
    color-mix(in oklab, var(--color-primary) 55%, var(--color-base-content)) 0%,
    var(--color-primary) 48%,
    color-mix(in oklab, var(--color-secondary) 76%, var(--color-base-content)) 100%
  );
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent;
  filter: drop-shadow(
    0 8px 28px color-mix(in oklab, var(--color-primary) 26%, transparent)
  );
  animation: boot-mark-in 620ms steps(22, end) both;
}

.boot-title {
  margin: 0;
  font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas,
    "Liberation Mono", monospace;
  font-size: clamp(1.0625rem, 0.35vw + 1rem, 1.25rem);
  font-weight: 500;
  letter-spacing: 0.01em;
  white-space: nowrap;
  color: color-mix(in oklab, var(--color-primary) 58%, var(--color-base-content));
  opacity: 0;
  animation: boot-rise 460ms ease-out 260ms both;
}

.boot-dots span {
  opacity: 0.25;
  animation: boot-dot 1.4s ease-in-out infinite;
}
.boot-dots span:nth-child(2) {
  animation-delay: 0.18s;
}
.boot-dots span:nth-child(3) {
  animation-delay: 0.36s;
}

.boot-caret {
  display: inline-block;
  width: 0.55em;
  height: 1em;
  margin-left: 0.15ch;
  border-radius: 1px;
  background: var(--color-primary);
  transform: translateY(0.12em);
  animation: boot-caret 1.05s steps(2, jump-none) infinite;
}

/* If a browser cannot clip a gradient to text, fall back to the flat brand
   colour instead of an invisible (transparent) mark. */
@supports not ((-webkit-background-clip: text) or (background-clip: text)) {
  .boot-mark {
    color: var(--color-primary);
    -webkit-text-fill-color: currentColor;
  }
}

/* Line-by-line terminal reveal: the clip grows in 22 steps, one per art row. */
@keyframes boot-mark-in {
  from {
    clip-path: inset(0 0 100% 0);
  }
  to {
    clip-path: inset(0 0 0 0);
  }
}

@keyframes boot-rise {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes boot-breathe {
  0%,
  100% {
    opacity: 0.55;
    transform: scale(0.94);
  }
  50% {
    opacity: 0.85;
    transform: scale(1.04);
  }
}

@keyframes boot-dot {
  0%,
  100% {
    opacity: 0.25;
  }
  50% {
    opacity: 1;
  }
}

@keyframes boot-caret {
  0%,
  55% {
    opacity: 1;
  }
  56%,
  100% {
    opacity: 0;
  }
}

/* Motion is decoration: the screen stays complete without it. */
@media (prefers-reduced-motion: reduce) {
  .boot-halo,
  .boot-mark,
  .boot-title,
  .boot-dots span,
  .boot-caret {
    animation: none;
  }

  .boot-mark {
    clip-path: none;
  }

  .boot-title {
    opacity: 1;
    transform: none;
  }

  .boot-dots span {
    opacity: 0.8;
  }

  .boot-halo {
    opacity: 0.4;
    transform: none;
  }
}
</style>
