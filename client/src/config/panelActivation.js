// Desktop panel activation
//
// Every app screen of the desktop is a dockview PANEL. Dockview creates the
// content component of a panel as soon as the panel exists
// (`DockviewPanelModel` → `createContentComponent`), and `store/views.js` adds
// panels with `renderer: 'always'`, so a restored layout used to MOUNT every
// tab of every group on reload: each screen ran its `onMounted` (data fetches,
// sockets, timers) although the user only looks at the active tab of each
// group.
//
// The helpers below gate a panel content component on the panel being ACTIVE:
// the real component is mounted the first time its tab becomes active and,
// from then on, stays mounted (so switching tabs does not throw away scroll
// position, form state or the data already loaded). A tab the user never opens
// never mounts anything — only an inert placeholder.
import { defineComponent, h, onBeforeUnmount, onMounted, ref } from 'vue'

/** The dockview api of the panel that owns `params` (undefined outside a panel). */
export function panelApiFrom(params) {
  return params?.api || params?.params?.api || null
}

/**
 * Whether the panel content may be mounted right now.
 *
 * `true` when there is no dockview api at all: the same components are also
 * rendered OUTSIDE a panel (VibeDesktop), where gating would hide the screen.
 */
export function isPanelActive(params) {
  const api = panelApiFrom(params)
  if (!api) return true
  return api.isActive !== false
}

/**
 * Calls `onActivate` the first time the panel becomes active.
 * Returns a disposer (a no-op when there is no panel api to listen to).
 */
export function watchPanelActivation(params, onActivate) {
  const api = panelApiFrom(params)
  if (!api?.onDidActiveChange || typeof onActivate !== 'function') {
    return () => {}
  }
  const disposable = api.onDidActiveChange(event => {
    if (event?.isActive) onActivate()
  })
  return () => {
    disposable?.dispose?.()
  }
}

/**
 * Wraps a panel content component so it mounts on first activation.
 *
 * The wrapper receives exactly the same `params` prop dockview-vue passes to
 * any panel content component and forwards it untouched, so screens do not
 * need to know they are deferred.
 */
export function deferUntilActive(component) {
  return defineComponent({
    name: 'ActivePanelContent',
    inheritAttrs: false,
    props: {
      params: { type: Object, default: () => ({}) }
    },
    setup(props) {
      // A panel restored as the ACTIVE tab of its group must render at once.
      const active = ref(isPanelActive(props.params))
      let stopWatching = () => {}

      onMounted(() => {
        if (isPanelActive(props.params)) active.value = true
        stopWatching = watchPanelActivation(props.params, () => {
          active.value = true
        })
      })

      onBeforeUnmount(() => {
        stopWatching()
        stopWatching = () => {}
      })

      return () =>
        active.value
          ? h(component, { params: props.params })
          : h('div', {
              class: 'w-full h-full flex items-center justify-center',
              'data-panel-pending': ''
            })
    }
  })
}

export default deferUntilActive
