<script setup>
/**
 * The codx-junior boot screen.
 *
 * One screen on every device: the deep-universe scene (`DeepSpaceSplash.vue`).
 * It is the same composition in a hand and on a desk — full-bleed dark field,
 * the ribbon mark, the wordmark, the progress line — because the scene is
 * generated from data and composes itself on any canvas. There is no portrait
 * poster to letterbox on a monitor and no second art system to keep in sync.
 *
 * The rules this file owns:
 * - The scene is absolutely positioned and fills this wrapper (`inset: 0`), so
 *   the wrapper is the full viewport and paints the same void colour the HTML
 *   shell paints (`--deep-void` in `index.html`). That is what makes the hand-off
 *   from the document to the first Vue frame invisible: no white flash, no grey
 *   band above the scene.
 * - Theme-independent on purpose: this is deep space, so the base is the void,
 *   not `--color-base-100`. A light daisyUI theme must not wash the scene out.
 * - The screen is announced once (`role="status"` plus the visually hidden
 *   sentence) and the decoration inside the scene stays out of the accessibility
 *   tree.
 * - No download: the sky is ~9 KB of generated markup and the mark is the
 *   favicon raster that is already in cache, so the first paint needs no image
 *   and nothing has to be preloaded.
 *
 * How long it stays is NOT decided here: `App.vue` owns the gate — store ready
 * AND at least `BOOT_MIN_MS` (`./bootHold.js`).
 */
import DeepSpaceSplash from './DeepSpaceSplash.vue'
</script>

<template>
  <div class="boot" role="status" aria-live="polite">
    <DeepSpaceSplash />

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
  /* The same void the document paints before any CSS or JS arrives, so the
     first frame continues that colour instead of flashing a themed surface. */
  background: var(--deep-void, #04050b);
  color-scheme: dark;
  user-select: none;
}
</style>
