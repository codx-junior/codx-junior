<script setup>
/**
 * The codx-junior boot screen ("Wake up, codx-junior").
 *
 * Brand rule: the mark is the folded-ribbon glyph of `public/only_icon.png`,
 * authored here as half-block art (one character = two pixel rows) so it keeps
 * its 45° cuts and the hollow centre. This is a loading state, not a second
 * logo: it appears only while the app is booting, never in navigation or on a
 * content page.
 *
 * The art is the SOURCE, not the paint. It used to be rendered as a monospace
 * text block, which fails on a phone: the cell advances more than the
 * `█` glyph inks (6.67px vs 4.88px at the 8px mobile clamp floor, measured in
 * Chrome), so neighbouring cells never touch and the mark reads as a dithered
 * grid instead of a solid ribbon; the cell box is also 1.2× taller than wide,
 * which stretches the 45° cuts. The cells below are therefore rasterised from
 * the same art string into vector rects: square pixels, no font dependency, no
 * seams, crisp at any device pixel ratio.
 *
 * Colour comes exclusively from the live daisyUI theme tokens. Both stops are
 * mixed from `--color-primary` / `--color-secondary` with `--color-base-content`
 * so the art stays brand-hued yet readable on the dark and the light theme
 * instead of hard-coding the magenta pair. The gradient runs top-left →
 * bottom-right (135°, logo-system.md) across the mark box.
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

/** Art rows/cells: one character is two vertical pixel cells. */
const ART_LINES = ART.split('\n')
const CELL_COLS = Math.max(...ART_LINES.map((line) => line.length))
const CELL_ROWS = ART_LINES.length * 2
const MARK_VIEWBOX = `0 0 ${CELL_COLS} ${CELL_ROWS}`
const MARK_ASPECT = `${CELL_COLS} / ${CELL_ROWS}`

/** `█` fills both pixel rows of its cell, `▀` the upper one, `▄` the lower. */
const MARK_CELLS = (() => {
  const grid = Array.from({ length: CELL_ROWS }, () => new Array(CELL_COLS).fill(false))
  ART_LINES.forEach((line, index) => {
    const top = index * 2
    for (let col = 0; col < line.length; col++) {
      const char = line[col]
      if (char === '█') {
        grid[top][col] = true
        grid[top + 1][col] = true
      } else if (char === '▀') {
        grid[top][col] = true
      } else if (char === '▄') {
        grid[top + 1][col] = true
      }
    }
  })
  return grid
})()

/**
 * Merge the pixel grid into as few rectangles as possible: a solid band becomes
 * one shape, so no hairline can appear between two neighbouring rects and a
 * phone gets ~60 nodes instead of ~600.
 */
const MARK_RECTS = (() => {
  const used = MARK_CELLS.map((row) => row.map(() => false))
  const freeRun = (row, col, width) => {
    for (let step = 0; step < width; step++) {
      if (!MARK_CELLS[row][col + step] || used[row][col + step]) return false
    }
    return true
  }
  const rects = []
  for (let row = 0; row < CELL_ROWS; row++) {
    for (let col = 0; col < CELL_COLS; col++) {
      if (!MARK_CELLS[row][col] || used[row][col]) continue
      let width = 1
      while (col + width < CELL_COLS && freeRun(row, col + width, 1)) width++
      let height = 1
      while (row + height < CELL_ROWS && freeRun(row + height, col, width)) height++
      for (let dy = 0; dy < height; dy++) {
        for (let dx = 0; dx < width; dx++) used[row + dy][col + dx] = true
      }
      rects.push({ x: col, y: row, width, height })
    }
  }
  return rects
})()
</script>

<template>
  <div class="boot" role="status" aria-live="polite">
    <div class="boot-halo" aria-hidden="true"></div>

    <div class="boot-stage" aria-hidden="true">
      <svg
        class="boot-mark"
        :viewBox="MARK_VIEWBOX"
        :style="{ aspectRatio: MARK_ASPECT }"
        shape-rendering="crispEdges"
        role="presentation"
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <linearGradient
            id="boot-mark-gradient"
            gradientUnits="userSpaceOnUse"
            x1="0"
            y1="0"
            :x2="CELL_COLS"
            :y2="CELL_ROWS"
          >
            <stop class="boot-stop-from" offset="0" />
            <stop class="boot-stop-mid" offset=".48" />
            <stop class="boot-stop-to" offset="1" />
          </linearGradient>
        </defs>
        <g fill="url(#boot-mark-gradient)">
          <rect
            v-for="rect in MARK_RECTS"
            :key="`${rect.x}-${rect.y}`"
            :x="rect.x"
            :y="rect.y"
            :width="rect.width"
            :height="rect.height"
          />
        </g>
      </svg>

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

/* The mark itself — a vector glyph, so its size is viewport-driven and its
   pixels stay square on a portrait phone instead of following font metrics. */
.boot-mark {
  display: block;
  height: clamp(128px, 30vh, 240px);
  width: auto;
  max-width: min(78vw, 320px);
  filter: drop-shadow(
    0 8px 28px color-mix(in oklab, var(--color-primary) 26%, transparent)
  );
  animation: boot-mark-in 620ms steps(22, end) both;
}

/* Brand gradient stops, mixed from the live theme. The plain token first is the
   fallback for browsers without color-mix. */
.boot-stop-from {
  stop-color: var(--color-primary);
  stop-color: color-mix(in oklab, var(--color-primary) 55%, var(--color-base-content));
}
.boot-stop-mid {
  stop-color: var(--color-primary);
}
.boot-stop-to {
  stop-color: var(--color-secondary);
  stop-color: color-mix(in oklab, var(--color-secondary) 76%, var(--color-base-content));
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
