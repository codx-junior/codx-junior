<script setup>
import MenubarSub from './MenubarSub.vue'
import MenubarItem from './MenubarItem.vue'
import MenuDivider from './MenuDivider.vue'
import { useDevReload } from '@/composables/useDevReload'

// "Dev mode" submenu: the reload actions live here and nowhere else, both in
// the sidebar footer menu (`WindowsMenuItems.vue`) and in the avatar menu
// (`MainMenuItems.vue`). State and actions come from `useDevReload`.
const { info, busy, dev, git, branchLabel, reload } = useDevReload()
</script>

<template>
  <template v-if="dev">
    <MenuDivider />
    <MenubarSub title="Dev mode">
      <template v-slot:menubaritem>
        <i class="fa-solid fa-code"></i>
        Dev mode
        <span class="badge badge-xs badge-warning ml-2">dev</span>
      </template>

      <div class="px-2 py-1 text-xs opacity-70" :title="info?.source || ''">
        {{ branchLabel }}
      </div>
      <div
        v-if="git.available && git.dirty"
        class="px-2 pb-1 text-xs text-warning tooltip"
        data-tip="Uncommitted changes in the checkout"
      >
        working tree has local changes
      </div>

      <MenubarItem class="flex gap-2" :disabled="!!busy" @click="reload('client')">
        <i class="fa-solid fa-rotate-right"></i>
        Reload client (Vite)
        <span v-if="busy === 'client'" class="loading loading-spinner loading-xs ml-auto"></span>
      </MenubarItem>
      <MenubarItem class="flex gap-2" :disabled="!!busy" @click="reload('api')">
        <i class="fa-solid fa-bolt"></i>
        Reload API
        <span v-if="busy === 'api'" class="loading loading-spinner loading-xs ml-auto"></span>
      </MenubarItem>
      <MenubarItem class="flex gap-2" :disabled="!!busy" @click="reload('background')">
        <i class="fa-solid fa-gears"></i>
        Reload background worker
        <span v-if="busy === 'background'" class="loading loading-spinner loading-xs ml-auto"></span>
      </MenubarItem>

      <MenuDivider />

      <MenubarItem class="flex gap-2" :disabled="!!busy" @click="reload('all')">
        <i class="fa-solid fa-arrows-rotate"></i>
        Reload all + pull latest
        <span v-if="busy === 'all'" class="loading loading-spinner loading-xs ml-auto"></span>
      </MenubarItem>
    </MenubarSub>
  </template>
</template>
