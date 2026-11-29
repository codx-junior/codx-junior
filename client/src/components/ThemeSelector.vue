<template>
  <div title="Change Theme" class="dropdown">
    <div tabindex="0" role="button" class="btn btn-sm gap-1 btn-ghost" aria-label="Change theme">
      <div class="bg-base-100 border-base-content/10 grid shrink-0 grid-cols-2 gap-0.5 rounded-md border p-1">
        <div class="bg-base-content size-1 rounded-full"></div>
        <div class="bg-primary size-1 rounded-full"></div>
        <div class="bg-secondary size-1 rounded-full"></div>
        <div class="bg-accent size-1 rounded-full"></div>
      </div> <svg width="12px" height="12px" class="mt-px hidden h-2 w-2 fill-current opacity-60 sm:inline-block"
        xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 2048">
        <path d="M1799 349l242 241-1017 1017L7 590l242-241 775 775 775-775z"></path>
      </svg>
    </div>
    <div tabindex="0"
      class="dropdown-content bg-base-100 bg-base-200 text-base-content rounded-box top-px h-[30.5rem] max-h-[calc(100vh-8.6rem)] overflow-y-auto border border-base-content/5 shadow-2xl outline-1 outline-black/5">
      <ul class="menu w-56">
        <li class="menu-title text-xs">codx-junior</li>
        <li v-for="theme in brandThemes" :key="theme.name">
          <button class="gap-3 px-2" :data-set-theme="theme.name" :aria-pressed="theme.name === $ui.theme"
            @click="setTheme(theme.name)">
            <span :data-theme="theme.name" class="bg-base-100 grid shrink-0 grid-cols-2 gap-0.5 rounded-md p-1 shadow-sm">
              <span class="bg-base-content size-1 rounded-full"></span>
              <span class="bg-primary size-1 rounded-full"></span>
              <span class="bg-secondary size-1 rounded-full"></span>
              <span class="bg-accent size-1 rounded-full"></span>
            </span>
            <span class="w-32 truncate">{{ theme.name }}</span>
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="currentColor"
              class="h-3 w-3 shrink-0" :class="theme.name === $ui.theme ? 'visible' : 'invisible'">
              <path d="M20.285 2l-11.285 11.567-5.286-5.011-3.714 3.716 9 8.728 15-15.285z"></path>
            </svg>
          </button>
        </li>

        <li class="menu-title text-xs">DaisyUI</li>
        <li v-for="theme in stockThemes" :key="theme.name">
          <button class="gap-3 px-2" :data-set-theme="theme.name" :aria-pressed="theme.name === $ui.theme"
            @click="setTheme(theme.name)">
            <span :data-theme="theme.name" class="bg-base-100 grid shrink-0 grid-cols-2 gap-0.5 rounded-md p-1 shadow-sm">
              <span class="bg-base-content size-1 rounded-full"></span>
              <span class="bg-primary size-1 rounded-full"></span>
              <span class="bg-secondary size-1 rounded-full"></span>
              <span class="bg-accent size-1 rounded-full"></span>
            </span>
            <span class="w-32 truncate">{{ theme.name }}</span>
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="currentColor"
              class="h-3 w-3 shrink-0" :class="theme.name === $ui.theme ? 'visible' : 'invisible'">
              <path d="M20.285 2l-11.285 11.567-5.286-5.011-3.714 3.716 9 8.728 15-15.285z"></path>
            </svg>
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>
<script>
import { BRAND_THEMES, STOCK_THEMES } from '@/config/themes'
import { normalizeTheme } from '@/utils/theme'

export default {
  data () {
    return {
      brandThemes: BRAND_THEMES,
      stockThemes: STOCK_THEMES
    }
  },
  methods: {
    setTheme(theme) {
      const next = normalizeTheme(theme)
      this.$ui.setTheme(next)
      this.$emit('change', next)
    }
  }
}
</script>
