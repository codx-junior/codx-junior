<script setup>
/**
 * The boot screen — the deep-universe scene.
 *
 * One scene for every canvas: a phone, a tablet and a monitor all get the same
 * full-bleed deep field, the ribbon mark, the wordmark and a single thin
 * progress line. It replaced a set of portrait posters that had to be
 * letterboxed on a wide window (a phone screen in the middle of a monitor) and
 * that needed a second, downloaded art system; this one composes itself on any
 * aspect ratio, so `BootScreen.vue` renders it unconditionally.
 *
 * Decisions this file owns:
 * - **The sky is data, not art.** `deepSpace.js` returns one deterministic SVG
 *   for a fixed seed, so the splash costs ~9 KB of markup instead of a
 *   downloaded poster: nothing to preload, nothing to 404, sharp at any DPI —
 *   which is also why it is cheap enough to send to a phone.
 * - **A stable sky, not a random one.** The poster set rotated per cold start;
 *   this screen is the app's identity, so it should look the same every boot.
 * - **The mark is the authoritative raster** (`/only_icon.png`, already
 *   requested by `index.html` as the favicon, so it is in cache). The brand has
 *   no SVG master yet — `design/01-brand/logo-system.md` — so drawing one here
 *   would invent a second logo.
 * - **Deliberately theme-independent.** This is deep space: the scene paints its
 *   own near-black field and cold ink, so a light daisyUI theme cannot wash out
 *   the wordmark. Brand colour comes from the tokens (`--color-brand`,
 *   `--color-brand-dark`), never from a hex, so the scene follows the palette.
 * - **Motion is one slow drift, one flare shimmer and one indeterminate sweep,
 *   all dropped for `prefers-reduced-motion`**, which leaves a complete static
 *   frame.
 *
 * The stage is announced by `BootScreen.vue` (`role="status"`), so everything
 * here is decoration: the images are `alt=""`/`aria-hidden` and the copy is
 * inside that live region.
 */
import { starfieldSvg } from './deepSpace.js'

// Static markup generated at build time from a fixed seed (no user input, no
// interpolation of anything external): this is what `v-html` is safe for.
const STARS = starfieldSvg()
</script>

<template>
  <div class="deep">
    <div class="deep-sky" aria-hidden="true">
      <div class="deep-nebula"></div>
      <div class="deep-galaxy"></div>
      <div class="deep-stars" v-html="STARS"></div>
      <div class="deep-orbit deep-orbit-outer"></div>
      <div class="deep-orbit deep-orbit-inner"></div>
      <div class="deep-planet"></div>
      <div class="deep-vignette"></div>
    </div>

    <div class="deep-stage">
      <img
        class="deep-mark"
        src="/only_icon.png"
        alt=""
        aria-hidden="true"
        draggable="false"
        fetchpriority="high"
      />

      <p class="deep-wordmark">
        <span>codx</span><span class="deep-hyphen">-</span><span>junior</span>
      </p>

      <p class="deep-caption">initializing modules</p>

      <div class="deep-progress" aria-hidden="true">
        <span class="deep-progress-bar"></span>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* The scene is a full-bleed canvas, not a card: it covers whatever surface is
   the boot background, so no theme colour leaks around it. */
.deep {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: var(--deep-void, #04050b);
  color-scheme: dark;
}

.deep-sky {
  position: absolute;
  inset: 0;
  pointer-events: none;
}

/* Three nebulae and a cool band across the middle: the depth comes from colour
   temperature (orchid, indigo, teal), which is what makes the field read as deep
   space instead of a black rectangle with dots. */
.deep-nebula {
  position: absolute;
  inset: -12%;
  background:
    radial-gradient(
      44% 36% at 20% 16%,
      color-mix(in srgb, var(--color-brand) 26%, transparent) 0%,
      transparent 70%
    ),
    radial-gradient(40% 32% at 80% 24%, rgb(79 70 229 / 28%) 0%, transparent 72%),
    radial-gradient(56% 44% at 64% 86%, rgb(13 148 136 / 20%) 0%, transparent 74%),
    radial-gradient(
      32% 26% at 34% 64%,
      color-mix(in srgb, var(--color-brand-dark) 24%, transparent) 0%,
      transparent 70%
    );
  filter: blur(8px);
}

.deep-galaxy {
  position: absolute;
  left: -20%;
  right: -20%;
  top: 42%;
  height: 42%;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgb(148 163 255 / 10%) 28%,
    rgb(233 213 255 / 14%) 50%,
    rgb(148 163 255 / 8%) 72%,
    transparent 100%
  );
  filter: blur(30px);
  opacity: 0.85;
  transform: rotate(-14deg);
}

.deep-stars {
  position: absolute;
  inset: 0;
}

/* The generated sky has no scope attribute, so it is reached with :deep(). It
   drifts a little more than the frame shows (scale) so no edge is exposed. */
.deep-stars :deep(svg) {
  display: block;
  width: 100%;
  height: 100%;
  transform: scale(1.04);
  animation:
    deep-arrive 1600ms ease-out both,
    deep-drift 140s ease-in-out 1600ms infinite alternate;
}

/* Two thin orbital rings behind the stage: the "chart" half of the composition.
   They are flattened into ellipses by scaleY, so they read as seen edge-on. */
.deep-orbit {
  position: absolute;
  left: 50%;
  top: 50%;
  border: 1px solid rgb(226 232 240 / 6%);
  border-radius: 50%;
  transform-origin: center;
}

.deep-orbit-inner {
  width: min(58vw, 720px);
  aspect-ratio: 1;
  transform: translate(-50%, -50%) rotate(-18deg) scaleY(0.42);
}

.deep-orbit-outer {
  width: min(94vw, 1180px);
  aspect-ratio: 1;
  border-color: rgb(226 232 240 / 4%);
  transform: translate(-50%, -50%) rotate(24deg) scaleY(0.34);
}

/* A planet limb clipped by the bottom-right corner. It is lit from the upper
   left, so the only warm edge in the frame sits opposite the mark and keeps the
   composition balanced. */
.deep-planet {
  position: absolute;
  right: -22vw;
  bottom: -58vh;
  width: min(90vw, 1320px);
  aspect-ratio: 1;
  background:
    radial-gradient(circle at 32% 20%, rgb(148 163 255 / 16%), transparent 46%),
    radial-gradient(circle at 30% 18%, #0b1024 0%, #05060d 62%, #02030a 100%);
  border-radius: 50%;
  box-shadow:
    inset 8px 8px 80px rgb(167 139 250 / 10%),
    -2px -2px 70px rgb(139 92 246 / 16%);
  opacity: 0.92;
}

/* Portrait (a phone held upright): `slice` crops the 16:9 sky hard here, so the
   limb is pulled back towards the corner and the band steepened. Same scene,
   framed for a tall canvas instead of a squeezed one. */
@media (max-aspect-ratio: 3/4) {
  .deep-galaxy {
    top: 46%;
    height: 34%;
    transform: rotate(-24deg);
  }

  .deep-planet {
    right: -46vw;
    bottom: -26vh;
    width: min(168vw, 820px);
  }

  .deep-orbit-inner {
    width: min(84vw, 520px);
  }

  .deep-orbit-outer {
    width: min(132vw, 760px);
  }
}

/* Vignette last: it darkens the corners under the starfield, which is what lets
   the typography sit on top of a busy frame. */
.deep-vignette {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(
      ellipse at 50% 46%,
      transparent 30%,
      rgb(2 3 8 / 55%) 78%,
      rgb(2 3 8 / 92%) 100%
    ),
    linear-gradient(180deg, rgb(2 3 8 / 62%) 0%, transparent 20%, transparent 72%, rgb(2 3 8 / 78%) 100%);
}

/* ── Stage ──────────────────────────────────────────────────────────────── */

.deep-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 0 24px;
  text-align: center;
  animation: deep-arrive 900ms cubic-bezier(0.22, 0.61, 0.36, 1) both;
}

.deep-mark {
  width: clamp(58px, 5vw, 84px);
  height: auto;
  filter: drop-shadow(0 0 20px color-mix(in srgb, var(--color-brand) 45%, transparent))
    drop-shadow(0 0 64px color-mix(in srgb, var(--color-brand-dark) 38%, transparent));
}

/* The wordmark is text, not artwork: the interface family, `-0.01em` tracking
   and the hyphen in brand orchid, exactly as `design/01-brand/logo-system.md`
   specifies for a wordmark surface. */
.deep-wordmark {
  margin: clamp(18px, 1.8vw, 28px) 0 0;
  font-size: clamp(30px, 2.9vw, 46px);
  font-weight: 600;
  letter-spacing: -0.01em;
  line-height: 1;
  color: #f4f6ff;
  text-shadow: 0 1px 28px rgb(4 5 11 / 85%);
}

.deep-hyphen {
  color: var(--color-brand);
}

.deep-caption {
  margin: clamp(16px, 1.5vw, 22px) 0 0;
  font-size: 11px;
  font-weight: 500;
  line-height: 1;
  text-transform: uppercase;
  letter-spacing: 0.34em;
  /* Trailing tracking pushes the word off centre; the padding gives it back. */
  padding-left: 0.34em;
  color: rgb(203 213 225 / 55%);
}

.deep-progress {
  margin-top: clamp(14px, 1.4vw, 20px);
  width: clamp(150px, 13vw, 220px);
  height: 2px;
  border-radius: 999px;
  overflow: hidden;
  background: rgb(226 232 240 / 12%);
}

.deep-progress-bar {
  display: block;
  width: 42%;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(
    90deg,
    transparent 0%,
    var(--color-brand) 42%,
    color-mix(in srgb, var(--color-brand) 45%, white) 62%,
    transparent 100%
  );
  animation: deep-sweep 2.6s cubic-bezier(0.5, 0, 0.5, 1) infinite;
}

@keyframes deep-arrive {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

@keyframes deep-drift {
  from {
    transform: scale(1.04) translate3d(-0.6%, 0.4%, 0);
  }
  to {
    transform: scale(1.06) translate3d(0.6%, -0.4%, 0);
  }
}

@keyframes deep-sweep {
  from {
    transform: translateX(-110%);
  }
  to {
    transform: translateX(250%);
  }
}

/* Motion is decoration: the frame is complete without it, and the boot screen
   is exactly the place where a vestibular trigger is least welcome. */
@media (prefers-reduced-motion: reduce) {
  .deep-stage,
  .deep-progress-bar,
  .deep-stars :deep(svg) {
    animation: none;
  }

  .deep-progress-bar {
    opacity: 0.85;
    transform: translateX(0);
  }
}
</style>
