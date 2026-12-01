<template>
  <span
    v-if="active"
    class="inline-flex items-center gap-1.5 min-w-0"
    role="status"
    :title="title"
  >
    <!-- API reachable: the normal progress spinner ("it is working"). -->
    <span v-if="!offline" :class="spinnerClass"></span>

    <!-- API communication lost: a PULSATING ERROR signal instead of a spinner.
         The turn may still be running on the server, but this client cannot
         see it — a spinner would be a lie. -->
    <span v-else class="relative inline-flex shrink-0 h-2.5 w-2.5" aria-hidden="true">
      <span class="absolute inline-flex h-full w-full rounded-full bg-error opacity-75 animate-ping"></span>
      <span class="relative inline-flex h-2.5 w-2.5 rounded-full bg-error"></span>
    </span>

    <span
      v-if="text"
      class="text-xs truncate"
      :class="offline ? 'text-error font-medium' : labelClass"
    >{{ text }}</span>
  </span>
</template>

<script>
/**
 * Progress signal that tells the truth about the connection.
 *
 * While the API is reachable it is the usual daisyUI spinner. When API
 * communication is lost it becomes a PULSATING ERROR dot: processing may still
 * continue on the server, but the page cannot know, so a spinner no longer means
 * progress. As soon as the connection is back it returns to the spinner without
 * any user interaction.
 *
 * The state comes from the store (`$session.connected`), which
 * `SocketManager` feeds on connect / disconnect / reconnect, so every indicator
 * using this component changes together. A short grace period avoids flashing an
 * error while the socket is still establishing (page load, tab wake-up).
 */
export default {
  name: 'ProgressSignal',
  props: {
    /** Show the signal at all (v-if convenience for the caller). */
    active: { type: Boolean, default: true },
    /** daisyUI loading variant: dots | spinner | bars */
    variant: { type: String, default: 'dots' },
    /** xs | sm | md */
    size: { type: String, default: 'sm' },
    /** Text shown while the API is reachable. */
    label: { type: String, default: '' },
    /** Text shown while the API is unreachable. */
    offlineLabel: { type: String, default: 'No connection — reconnecting…' },
    /** Classes of the online label. */
    labelClass: { type: String, default: 'text-base-content/60' },
    /** ms the connection must stay down before the error signal is shown. */
    graceMs: { type: Number, default: 2000 }
  },
  data() {
    return {
      offline: false,
      graceTimer: null
    }
  },
  computed: {
    connected() {
      // `undefined` means "not known yet": assume connected, never guess an
      // error state that the user cannot act on.
      return this.$session?.connected !== false
    },
    spinnerClass() {
      return `loading loading-${this.variant} loading-${this.size} text-primary shrink-0`
    },
    text() {
      return this.offline ? this.offlineLabel : this.label
    },
    title() {
      if (this.offline) {
        return 'Lost connection to the API — reconnecting. The turn keeps running on the server.'
      }
      return this.label || 'Working…'
    }
  },
  watch: {
    connected: {
      immediate: true,
      handler(value) {
        this.applyConnection(value)
      }
    }
  },
  beforeUnmount() {
    this.clearGrace()
  },
  methods: {
    clearGrace() {
      if (this.graceTimer) clearTimeout(this.graceTimer)
      this.graceTimer = null
    },
    applyConnection(connected) {
      if (connected) {
        // Back online: spinner again, immediately.
        this.clearGrace()
        this.offline = false
        return
      }
      if (this.offline || this.graceTimer) return
      this.graceTimer = setTimeout(() => {
        this.graceTimer = null
        if (!this.connected) this.offline = true
      }, this.graceMs)
    }
  }
}
</script>
