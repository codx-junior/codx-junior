<template>
  <!-- `disabled` keeps the panel in place when it is EMBEDDED (docked in the
       left bar / inside a desktop tab): only the full-screen overlay and the
       undocked window are teleported to <body>. -->
  <Teleport to="body" :disabled="isEmbedded">
    <!-- ── Floating pill while the call is minimized ─────────────────── -->
    <div
      v-if="showPill"
      class="fixed bottom-4 right-4 z-[80] flex items-center gap-3 rounded-full border border-success/30 bg-base-100/95 px-3 py-2 shadow-2xl backdrop-blur"
    >
      <button
        class="relative flex h-10 w-10 items-center justify-center rounded-full bg-success/15 text-success"
        title="Open voice call"
        @click="$voice.restore()"
      >
        <i class="fa-solid fa-phone"></i>
        <span
          class="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-base-100"
          :class="$voice.status === 'error' ? 'bg-error' : 'bg-success animate-pulse'"
        ></span>
      </button>
      <div class="min-w-0 pr-1">
        <div class="truncate text-xs font-semibold">{{ callTitle }}</div>
        <div class="flex items-center gap-2 text-[11px] text-base-content/60">
          <!-- The assistant can be taking a voice note while the call is
               minimized: the pill must say so, exactly like the call panel. -->
          <template v-if="$voice.isTakingNote">
            <i class="fa-solid fa-microphone-lines text-warning"></i>
            <span class="truncate">Taking a note</span>
            <span class="tabular-nums">{{ $voice.noteLabel }}</span>
          </template>
          <template v-else>
            <span class="truncate">{{ $voice.statusLabel }}</span>
            <span class="tabular-nums">{{ elapsedLabel }}</span>
          </template>
        </div>
      </div>
      <button
        class="btn btn-ghost btn-xs btn-circle"
        :class="$voice.muted ? 'text-error' : 'text-success'"
        :title="$voice.muted ? 'Unmute microphone' : 'Mute microphone'"
        @click="$voice.toggleMute()"
      >
        <i :class="$voice.muted ? 'fa-solid fa-microphone-slash' : 'fa-solid fa-microphone'"></i>
      </button>
      <button
        class="btn btn-error btn-xs btn-circle"
        title="End call"
        @click="$voice.endCall({ reason: 'ended from minimized call', announce: true })"
      >
        <i class="fa-solid fa-phone-slash"></i>
      </button>
    </div>

    <!-- ── Main panel ────────────────────────────────────────────────── -->
    <div
      v-if="panelVisible"
      class="voice-overlay"
      :class="overlayClass"
      :style="overlayStyle"
      @click.self="onOverlayClick"
    >
      <section
        class="voice-panel flex max-h-full w-full flex-col overflow-hidden rounded-t-3xl border border-base-content/10 bg-base-100 shadow-2xl sm:max-w-2xl sm:rounded-3xl"
        :class="[{ 'voice-panel-fullscreen': $voice.captions }, panelClass]"
        :role="isModal ? 'dialog' : 'region'"
        :aria-modal="isModal ? 'true' : undefined"
        :data-ui="panelAnchor"
        :aria-label="isCallRunning ? 'codx-junior assistant' : 'codx-junior assistant setup'"
      >
        <!-- Placement chrome (desktop only). The assistant can be docked back
             into the left bar, undocked into a draggable window or moved to its
             own tab; on the undocked window this bar is also the drag handle,
             so the user can move it and keep working behind it. -->
        <div
          v-if="showChrome"
          class="voice-assistant-chrome flex shrink-0 items-center gap-1 border-b border-base-content/10 bg-base-200/50 px-2 py-1"
          :class="isFloating ? 'cursor-grab select-none' : ''"
          @pointerdown="onChromePointerDown"
        >
          <i v-if="isFloating" class="fa-solid fa-grip-vertical fa-xs text-base-content/40"></i>
          <span class="truncate text-[10px] font-semibold uppercase tracking-widest text-base-content/45">
            Assistant
          </span>
          <div class="ml-auto flex items-center gap-0.5">
            <button
              v-if="!isDocked"
              class="btn btn-ghost btn-xs btn-circle"
              data-ui="voice-dock"
              title="Dock in the left bar"
              @click.stop="dockAssistant"
            >
              <i class="fa-solid fa-table-columns fa-xs"></i>
            </button>
            <button
              v-if="!isFloating"
              class="btn btn-ghost btn-xs btn-circle"
              data-ui="voice-undock"
              title="Undock: float the assistant over the workspace"
              @click.stop="undockAssistant"
            >
              <i class="fa-solid fa-up-right-and-down-left-from-center fa-xs"></i>
            </button>
            <button
              v-if="!isTab"
              class="btn btn-ghost btn-xs btn-circle"
              data-ui="voice-open-tab"
              title="Open in a tab"
              @click.stop="openAssistantTab"
            >
              <i class="fa-regular fa-window-restore fa-xs"></i>
            </button>
            <button
              class="btn btn-ghost btn-xs btn-circle"
              data-ui="voice-close"
              title="Close the assistant"
              @click.stop="$voice.close()"
            >
              <i class="fa-solid fa-xmark fa-xs"></i>
            </button>
          </div>
        </div>

        <!-- ═════════════ CONNECTING ═════════════ -->
        <template v-if="isConnecting">
          <div class="flex flex-col items-center justify-center gap-4 px-6 py-16 text-center">
            <span class="flex h-16 w-16 items-center justify-center rounded-full bg-codx-primary/10 text-codx-primary">
              <i class="fa-solid fa-phone-volume fa-beat text-2xl"></i>
            </span>
            <div>
              <h2 class="text-base font-semibold">Starting the call…</h2>
              <p class="mt-1 text-xs text-base-content/60">
                Opening the chat and the microphone.
              </p>
            </div>
            <button class="btn btn-ghost btn-sm" @click="$voice.close()">Cancel</button>
          </div>
        </template>

        <!-- ═════════════ SETUP ═════════════ -->
        <template v-else-if="!isCallRunning && !isEndedSummary">
          <header class="flex items-start justify-between gap-3 border-b border-base-content/10 px-5 py-4">
            <div class="flex items-center gap-3">
              <img
                src="/assistant-orb.png"
                alt=""
                class="h-11 w-11 rounded-2xl object-cover ring-1 ring-codx-primary/30"
                draggable="false"
              />
              <div>
                <h2 class="text-base font-semibold">codx-junior assistant</h2>
                <p class="text-xs text-base-content/60">
                  Ask about projects, task status, settings or support. I can act while we talk, and everything is saved in the chat.
                </p>
              </div>
            </div>
            <button class="btn btn-ghost btn-sm btn-circle" aria-label="Close" @click="$voice.close()">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-4">
            <div
              v-if="$voice.error"
              class="rounded-xl border border-error/30 bg-error/10 px-3 py-2 text-xs text-error"
            >
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>{{ $voice.error }}
            </div>
            <!-- Capability warnings -->
            <div
              v-if="!$voice.support.speechSynthesis && !$voice.capabilities?.synthesis?.available"
              class="rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning"
            >
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              This browser cannot speak: answers will be shown as text only.
            </div>
            <div
              v-if="!canCaptureAtAll"
              class="rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning"
            >
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              Voice input is not available here. You can still start the call and type your instructions.
            </div>

            <!-- Start in the current chat -->
            <div class="rounded-2xl border border-base-content/10 bg-base-200/50 p-4">
              <div class="text-[11px] uppercase tracking-wide text-base-content/50">Continue in this chat</div>
              <div class="mt-1 flex items-center gap-2">
                <i class="fa-regular fa-comments text-base-content/50"></i>
                <span class="min-w-0 flex-1 truncate text-sm font-semibold">{{ setupChatName }}</span>
              </div>
              <div class="mt-3 flex flex-wrap gap-2">
                <button class="btn btn-primary btn-sm" @click="startHere">
                  <i class="fa-solid fa-phone"></i>
                  {{ setupChat ? 'Start call here' : 'Start a call' }}
                </button>
                <button class="btn btn-outline btn-sm" @click="$voice.startNewConversation()">
                  <i class="fa-solid fa-plus"></i>
                  New conversation
                </button>
              </div>
            </div>

            <!-- Resume / history -->
            <div>
              <div class="mb-2 flex items-center justify-between gap-2">
                <div class="text-[11px] uppercase tracking-wide text-base-content/50">Recent calls</div>
                <button class="btn btn-ghost btn-xs" :disabled="$voice.loadingSessions" @click="$voice.loadRecentSessions()">
                  <i class="fa-solid fa-rotate" :class="{ 'fa-spin': $voice.loadingSessions }"></i>
                </button>
              </div>
              <div v-if="$voice.loadingSessions" class="py-4 text-center text-xs text-base-content/50">
                Loading calls…
              </div>
              <div v-else-if="!$voice.recentSessions.length" class="rounded-xl border border-dashed border-base-content/15 py-5 text-center text-xs text-base-content/50">
                No previous voice conversations yet.
              </div>
              <ul v-else class="space-y-1.5">
                <li v-for="session in $voice.recentSessions" :key="session.session_id">
                  <button
                    class="flex w-full items-center gap-3 rounded-xl border border-base-content/10 px-3 py-2 text-left transition-colors hover:border-codx-primary/40 hover:bg-base-200/60"
                    @click="$voice.resumeSession(session)"
                  >
                    <span
                      class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full"
                      :class="session.status === 'active' ? 'bg-success/15 text-success' : 'bg-base-content/10 text-base-content/50'"
                    >
                      <i :class="session.status === 'active' ? 'fa-solid fa-phone' : 'fa-solid fa-phone-slash'"></i>
                    </span>
                    <span class="min-w-0 flex-1">
                      <span class="block truncate text-sm">{{ session.title || 'codx-junior assistant' }}</span>
                      <span class="block truncate text-[11px] text-base-content/50">
                        {{ session.last_user_text || session.chat_id }}
                        · {{ formatDate(session.updated_at) }}
                      </span>
                    </span>
                    <span class="badge badge-sm" :class="session.status === 'active' ? 'badge-success' : 'badge-ghost'">
                      {{ session.status === 'active' ? 'Resume' : 'Continue' }}
                    </span>
                  </button>
                </li>
              </ul>
            </div>

            <!-- Language -->
            <label class="flex items-center gap-3 rounded-xl border border-base-content/10 px-3 py-2 text-xs">
              <i class="fa-solid fa-language text-base-content/50"></i>
              <span class="shrink-0">Speech language</span>
              <select class="select select-bordered select-xs ml-auto" :value="$voice.language" @change="$voice.setLanguage($event.target.value)">
                <option v-for="option in speechLanguageOptions" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </label>

            <!-- Conversation profile: the role the assistant speaks as. Empty
                 inherits the chat's own profile, so a call started inside a task
                 keeps its team. -->
            <label class="flex items-center gap-3 rounded-xl border border-base-content/10 px-3 py-2 text-xs">
              <i class="fa-solid fa-user-tie text-base-content/50"></i>
              <span class="shrink-0">Profile</span>
              <select
                class="select select-bordered select-xs ml-auto max-w-[55%]"
                :value="$voice.profile"
                @change="$voice.setProfile($event.target.value)"
              >
                <option value="">Chat profile</option>
                <option v-for="profile in profileOptions" :key="profile.name" :value="profile.name">
                  {{ profile.name }}
                </option>
              </select>
            </label>
          </div>
        </template>

        <!-- ═════════════ CALL ═════════════ -->
        <template v-else-if="isCallRunning">
          <header class="flex items-center gap-3 border-b border-base-content/10 px-4 py-3 sm:px-5">
            <button class="btn btn-ghost btn-sm btn-circle" title="Minimize call" @click="$voice.minimize()">
              <i class="fa-solid fa-chevron-down"></i>
            </button>
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2">
                <span class="truncate text-sm font-semibold">{{ callTitle }}</span>
                <span class="badge badge-sm" :class="statusBadgeClass">{{ $voice.statusLabel }}</span>
                <!-- The voice assistant owns the note recorder, so the call
                     header mirrors it: a note taken from the composer while a
                     call is running is visible here too. -->
                <span
                  v-if="$voice.isTakingNote"
                  class="badge badge-sm badge-warning gap-1"
                  data-ui="voice-note-badge"
                  :title="`The assistant is recording a voice note: ${$voice.noteLabel}`"
                >
                  <i class="fa-solid fa-microphone-lines"></i>Note {{ $voice.noteLabel }}
                </span>
              </div>
              <div class="flex items-center gap-2 text-[11px] text-base-content/50">
                <span class="tabular-nums">{{ elapsedLabel }}</span>
                <span>·</span>
                <span class="truncate">{{ callChatName }}</span>
                <span v-if="$voice.profileName" class="truncate">· {{ $voice.profileName }}</span>
                <span
                  v-if="$voice.visualRoute"
                  class="badge badge-sm badge-outline gap-1 text-[10px]"
                  data-ui="voice-visual-route"
                  :title="visualRouteTitle"
                >
                  <i class="fa-solid fa-palette"></i>{{ $voice.visualRoute.profile }} · prototype / not live
                </span>
                <span v-if="!$voice.isOnCallChat" class="text-warning">· viewing another chat</span>
              </div>
            </div>
          </header>

          <div class="relative min-h-0 flex-1 overflow-y-auto">
            <!-- Product call-session artwork, used as a quiet backdrop. The
                 image is decorative: the live orb, captions and status remain
                 the source of truth. -->
            <img
              src="/assistant-call-bg.png"
              alt=""
              aria-hidden="true"
              class="pointer-events-none absolute inset-x-0 top-0 h-80 w-full object-cover opacity-[0.12]"
              draggable="false"
            />
            <div class="pointer-events-none absolute inset-x-0 top-0 h-80 bg-gradient-to-b from-base-100/0 via-base-100/55 to-base-100"></div>

            <!-- Voice orb -->
            <div class="relative flex flex-col items-center px-5 pb-2 pt-6">
              <div
                class="voice-orb relative flex h-28 w-28 items-center justify-center rounded-full"
                :class="orbClass"
              >
                <span class="absolute inset-0 rounded-full border border-current opacity-20" :class="orbPulseClass"></span>
                <i :class="orbIcon" class="text-3xl"></i>
                <span class="absolute bottom-2 text-[10px] uppercase tracking-widest text-base-content/50">
                  {{ orbHint }}
                </span>
              </div>
              <div
                v-if="$voice.progressText && $voice.status === 'thinking'"
                class="mt-2 max-w-xs text-center text-xs text-base-content/60"
              >
                <i class="fa-solid fa-circle-notch fa-spin mr-1 text-[10px]"></i>
                {{ $voice.progressText }}
              </div>
              <div class="mt-3 flex h-5 items-end gap-1" aria-hidden="true">
                <span
                  v-for="index in 9"
                  :key="index"
                  class="w-1 rounded-full bg-current transition-all duration-150"
                  :class="[barsActive ? 'animate-pulse' : '', $voice.level > index * 9 ? 'opacity-90' : 'opacity-20']"
                  :style="{ height: `${6 + Math.min(18, ($voice.level / 100) * 18 + index * 1.2)}px` }"
                ></span>
              </div>
            </div>

            <!-- Live caption — ONE line, shown while the text messages are
                 hidden (a call starts voice-only). It follows whoever owns the
                 floor: while the user speaks it shows the words being detected,
                 while the assistant answers the words being said
                 (utils/voice/captions.js). -->
            <div
              v-if="!$voice.captions"
              class="mx-auto flex w-full max-w-xl items-center px-5 pb-4"
              data-ui="voice-live-caption"
            >
              <div
                v-if="liveCaption"
                class="voice-caption-line flex min-h-[2.25rem] w-full min-w-0 items-center gap-2 rounded-xl bg-base-200/70 px-3 py-2"
              >
                <span
                  class="shrink-0 text-[10px] font-semibold uppercase tracking-wide"
                  :class="liveCaption.role === 'user' ? 'text-primary' : 'text-base-content/45'"
                >{{ captionSpeaker }}</span>
                <span
                  class="min-w-0 flex-1 truncate text-sm"
                  :class="liveCaption.role === 'user' ? 'text-base-content' : 'text-base-content/80'"
                  aria-live="polite"
                  data-ui="voice-live-caption-text"
                >{{ liveCaption.text }}</span>
              </div>
              <!-- Reserved height: the orb must not jump when the words start. -->
              <div
                v-else
                class="flex min-h-[2.25rem] w-full items-center justify-center text-[11px] text-base-content/40"
              >
                {{ orbHint }}
              </div>
            </div>

            <!-- Captions — newest first.
                 The list has a fixed maximum height and scrolls internally, so
                 the last two exchanges are always visible without scrolling.
                 The order is inverted in `captionMessages` (data) instead of
                 with `column-reverse`: that keeps the scroll anchor at the real
                 top edge and avoids the jumps column-reverse produces. -->
            <div
              v-if="$voice.captions"
              ref="captions"
              class="voice-captions mx-auto w-full max-w-xl px-5 pb-4"
            >
              <div
                v-if="$voice.interim"
                class="ml-8 rounded-xl bg-primary/5 px-3 py-2 text-sm italic text-base-content/60"
              >
                <span class="mb-0.5 block text-[10px] uppercase tracking-wide text-base-content/40">You</span>
                {{ $voice.interim }}
              </div>
              <div
                v-for="message in captionMessages"
                :key="message.doc_id || message.id"
                class="rounded-xl px-3 py-2 text-sm"
                :class="message.role === 'user'
                  ? 'ml-8 bg-primary/10 text-base-content'
                  : 'mr-8 bg-base-200/70 text-base-content/90'"
              >
                <span class="mb-0.5 block text-[10px] uppercase tracking-wide text-base-content/45">
                  {{ message.role === 'user' ? 'You' : ($voice.profileName || 'codx-junior') }}
                </span>
                <span class="whitespace-pre-wrap break-words">{{ shortText(message.content) }}</span>
              </div>
              <div v-if="!captionMessages.length && !$voice.interim" class="py-3 text-center text-xs text-base-content/50">
                Talk naturally. If you speak while I am thinking or answering, I stop and listen.
                Say “stop” to interrupt me, “end the call” to hang up.
              </div>
            </div>

            <!-- Typed fallback -->
            <div class="border-t border-base-content/10 px-4 py-3 sm:px-5">
              <div class="flex items-center gap-2">
                <input
                  v-model="typedText"
                  class="input input-bordered input-sm min-w-0 flex-1"
                  :placeholder="typedPlaceholder"
                  :disabled="$voice.status === 'thinking' || $voice.status === 'transcribing'"
                  @keydown.enter.prevent="sendTyped"
                />
                <button
                  class="btn btn-primary btn-sm"
                  :disabled="!typedText.trim() || $voice.status === 'thinking' || $voice.status === 'transcribing'"
                  @click="sendTyped"
                >
                  <i class="fa-solid fa-paper-plane"></i>
                </button>
              </div>
              <div v-if="$voice.error" class="mt-2 flex items-start gap-2 text-[11px] text-error">
                <i class="fa-solid fa-triangle-exclamation mt-0.5"></i>
                <span class="min-w-0 flex-1">{{ $voice.error }}</span>
                <button class="link" @click="$voice.retryMicrophone()">Retry mic</button>
              </div>
            </div>
          </div>

          <!-- Controls — minimal bar.
               Only two actions stay visible: finish the task (dump the call into
               the chat) and hang up. Every other control moved into the overflow
               menu, so the call screen does not fill up with icons on a phone. -->
          <footer class="relative flex items-center justify-center gap-2 border-t border-base-content/10 px-3 py-3">
            <!-- Microphone mute. One tap, the state is visible at a glance, and
                 it is a different control than the speaker: while muted the
                 room noise cannot cut the answer nor start a turn. -->
            <button
              class="btn btn-sm btn-circle"
              :class="$voice.muted ? 'btn-error' : 'btn-ghost text-success'"
              :title="$voice.muted ? 'Microphone muted: background noise cannot interrupt' : 'Mute microphone'"
              :aria-label="$voice.muted ? 'Unmute microphone' : 'Mute microphone'"
              :aria-pressed="$voice.muted ? 'true' : 'false'"
              data-ui="voice-mic-toggle"
              @click="$voice.toggleMute()"
            >
              <i :class="$voice.muted ? 'fa-solid fa-microphone-slash' : 'fa-solid fa-microphone'"></i>
            </button>
            <span
              v-if="$voice.muted"
              class="text-[11px] font-medium text-error"
              title="Only your microphone is off: the assistant keeps working"
            >Mic off</span>
            <!-- Interrupting is the natural gesture: talk over the assistant
                 (barge-in) or say “stop”. There is no separate Stop button — it
                 duplicated what the microphone already does. -->
            <button
              class="btn btn-sm gap-2"
              title="Finish the task and continue in the chat"
              @click="finishTask"
            >
              <i class="fa-solid fa-check"></i>
              <span class="hidden sm:inline">Finish</span>
            </button>
            <button class="btn btn-error btn-sm gap-2" title="End call" @click="endCall">
              <i class="fa-solid fa-phone-slash"></i>
              <span class="hidden sm:inline">End</span>
            </button>
            <button
              class="btn btn-circle btn-sm btn-ghost"
              :class="showMore ? 'btn-active' : ''"
              title="More options"
              aria-haspopup="true"
              :aria-expanded="showMore"
              @click="showMore = !showMore"
            >
              <i class="fa-solid fa-ellipsis"></i>
            </button>

            <!-- Secondary menu: the icons that used to crowd the bar. -->
            <div v-if="showMore" class="fixed inset-0 z-[9]" @click="showMore = false"></div>
            <div
              v-if="showMore"
              class="absolute bottom-full left-2 z-10 mb-2 w-64 overflow-hidden rounded-xl border border-base-content/10 bg-base-100 py-1 shadow-2xl"
            >
              <button class="voice-menu-item" @click="toggleMuteFromMenu">
                <i
                  class="w-4 text-[11px]"
                  :class="$voice.muted ? 'fa-solid fa-microphone-slash text-error' : 'fa-solid fa-microphone text-success'"
                ></i>
                <span class="min-w-0 flex-1 truncate">{{ $voice.muted ? 'Unmute microphone' : 'Mute microphone' }}</span>
              </button>
              <button class="voice-menu-item" @click="toggleCaptionsFromMenu">
                <i
                  class="w-4 text-[11px]"
                  :class="$voice.captions ? 'fa-solid fa-closed-captioning text-info' : 'fa-regular fa-closed-captioning'"
                ></i>
                <span class="min-w-0 flex-1 truncate">{{ $voice.captions ? 'Hide text messages' : 'Show text messages' }}</span>
              </button>
              <button class="voice-menu-item" @click="speakLastFromMenu">
                <i
                  class="w-4 text-[11px]"
                  :class="$voice.status === 'speaking' ? 'fa-solid fa-stop text-info' : 'fa-solid fa-volume-high'"
                ></i>
                <span class="min-w-0 flex-1 truncate">{{ $voice.status === 'speaking' ? 'Stop speaking' : 'Repeat last answer' }}</span>
              </button>
              <button class="voice-menu-item" @click="$voice.toggleNarration()">
                <i
                  class="w-4 text-[11px]"
                  :class="$voice.narrateProgress ? 'fa-solid fa-bullhorn text-info' : 'fa-solid fa-bullhorn text-base-content/30'"
                ></i>
                <span class="min-w-0 flex-1 truncate">{{ $voice.narrateProgress ? 'Spoken progress on' : 'Spoken progress off' }}</span>
              </button>
              <button class="voice-menu-item" @click="openFillersFromMenu">
                <i
                  class="w-4 text-[11px]"
                  :class="$voice.fillers?.enabled ? 'fa-solid fa-comment text-info' : 'fa-regular fa-comment text-base-content/30'"
                ></i>
                <span class="min-w-0 flex-1 truncate">Fillers: {{ $voice.fillers?.enabled ? 'on' : 'off' }} · edit phrases</span>
              </button>
              <button class="voice-menu-item" @click="openLanguageFromMenu">
                <i class="w-4 text-[11px] text-secondary fa-solid fa-language"></i>
                <span class="min-w-0 flex-1 truncate">Language: {{ currentLanguageLabel }}</span>
              </button>
              <button class="voice-menu-item" @click="openSwitchFromMenu">
                <i class="w-4 text-[11px] fa-solid fa-right-left"></i>
                <span class="min-w-0 flex-1 truncate">Switch conversation</span>
              </button>
              <button
                v-if="!$voice.isOnCallChat && $chats.activeChat"
                class="voice-menu-item"
                @click="bringCallHereFromMenu"
              >
                <i class="w-4 text-[11px] text-info fa-solid fa-arrow-right-to-bracket"></i>
                <span class="min-w-0 flex-1 truncate">Move call to this chat</span>
              </button>
              <button class="voice-menu-item" @click="openCallChatFromMenu">
                <i class="w-4 text-[11px] fa-regular fa-comments"></i>
                <span class="min-w-0 flex-1 truncate">Open chat</span>
              </button>
            </div>
          </footer>
        </template>

        <!-- ═════════════ ENDED SUMMARY ═════════════ -->
        <template v-else-if="isEndedSummary">
          <header class="flex items-center justify-between gap-3 border-b border-base-content/10 px-5 py-4">
            <div class="flex items-center gap-3">
              <img
                src="/assistant-icon.png"
                alt=""
                class="h-11 w-11 rounded-2xl object-cover ring-1 ring-base-content/10 opacity-80"
                draggable="false"
              />
              <div>
                <h2 class="text-base font-semibold">Call ended</h2>
                <p class="text-xs text-base-content/60">{{ callChatName }} · {{ elapsedLabel }}</p>
              </div>
            </div>
            <button class="btn btn-ghost btn-sm btn-circle" aria-label="Close" @click="$voice.close()">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>
          <div class="space-y-4 px-5 py-4">
            <p class="text-sm text-base-content/70">
              The conversation is saved in the chat. You can continue it as text, resume the call, or start a new one.
            </p>
            <div class="flex flex-wrap gap-2">
              <button class="btn btn-primary btn-sm" @click="$voice.resumeSession($voice.session)">
                <i class="fa-solid fa-phone"></i> Resume call
              </button>
              <button class="btn btn-outline btn-sm" @click="$voice.startNewConversation()">
                <i class="fa-solid fa-plus"></i> New conversation
              </button>
              <button class="btn btn-ghost btn-sm" @click="openCallChat">
                <i class="fa-regular fa-comments"></i> Open chat
              </button>
              <button class="btn btn-ghost btn-sm ml-auto" @click="$voice.close()">Close</button>
            </div>
          </div>
        </template>
      </section>
    </div>

    <!-- ── Switch chat dialog ────────────────────────────────────────── -->
    <div
      v-if="showSwitch"
      class="fixed inset-0 z-[95] flex items-center justify-center bg-base-300/70 p-4 backdrop-blur-sm"
      @click.self="showSwitch = false"
    >
      <div class="flex max-h-[80vh] w-full max-w-md flex-col overflow-hidden rounded-2xl border border-base-content/10 bg-base-100 shadow-2xl">
        <div class="flex items-center justify-between border-b border-base-content/10 px-4 py-3">
          <h3 class="text-sm font-semibold">Switch voice conversation</h3>
          <button class="btn btn-ghost btn-xs btn-circle" @click="showSwitch = false">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
        <div class="px-4 py-3">
          <input
            v-model="switchSearch"
            class="input input-bordered input-sm w-full"
            placeholder="Search chats…"
            autofocus
          />
          <p class="mt-2 text-[11px] text-base-content/50">
            You can also say “switch to &lt;chat name&gt;” during the call.
          </p>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          <button
            v-for="chat in filteredSwitchChats"
            :key="chat.id"
            class="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left hover:bg-base-200"
            @click="switchTo(chat)"
          >
            <i class="fa-regular fa-comment text-base-content/40"></i>
            <span class="min-w-0 flex-1 truncate text-sm">{{ chat.name || chat.id }}</span>
            <span class="text-[10px] text-base-content/40">{{ formatDate(chat.updated_at) }}</span>
          </button>
          <div v-if="!filteredSwitchChats.length" class="py-6 text-center text-xs text-base-content/50">
            No other chats found.
          </div>
        </div>
      </div>
    </div>

    <!-- ── Conversation language dialog ──────────────────────────────── -->
    <div
      v-if="showLanguage"
      class="fixed inset-0 z-[95] flex items-center justify-center bg-base-300/70 p-4 backdrop-blur-sm"
      @click.self="showLanguage = false"
    >
      <div class="flex max-h-[80vh] w-full max-w-sm flex-col overflow-hidden rounded-2xl border border-base-content/10 bg-base-100 shadow-2xl">
        <div class="flex items-center justify-between border-b border-base-content/10 px-4 py-3">
          <div>
            <h3 class="text-sm font-semibold">Conversation language</h3>
            <p class="text-[11px] text-base-content/50">Applies to what you say and hear in this call.</p>
          </div>
          <button class="btn btn-ghost btn-xs btn-circle" @click="showLanguage = false">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto p-2">
          <button
            v-for="option in speechLanguageOptions"
            :key="option.value"
            class="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-base-200"
            :class="option.value === $voice.language && 'bg-secondary/10 text-secondary'"
            @click="chooseLanguage(option.value)"
          >
            <i
              class="w-4 text-[11px]"
              :class="option.value === $voice.language ? 'fa-solid fa-check' : 'fa-solid fa-language opacity-40'"
            ></i>
            <span class="min-w-0 flex-1 truncate">{{ option.label }}</span>
          </button>
        </div>
      </div>
    </div>

    <!-- ── Conversation fillers dialog ──────────────────────────────── -->
    <div
      v-if="showFillers"
      class="fixed inset-0 z-[95] flex items-center justify-center bg-base-300/70 p-4 backdrop-blur-sm"
      @click.self="showFillers = false"
    >
      <div class="flex max-h-[85vh] w-full max-w-md flex-col overflow-hidden rounded-2xl border border-base-content/10 bg-base-100 shadow-2xl">
        <div class="flex items-center justify-between border-b border-base-content/10 px-4 py-3">
          <div>
            <h3 class="text-sm font-semibold">Conversation fillers</h3>
            <p class="text-[11px] text-base-content/50">
              Short phrases while the assistant waits: one per turn, only when the answer takes a moment.
            </p>
          </div>
          <button class="btn btn-ghost btn-xs btn-circle" @click="showFillers = false">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
        <div v-if="fillerDraft" class="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
          <label class="flex items-center gap-2 text-sm">
            <input v-model="fillerDraft.enabled" type="checkbox" class="checkbox checkbox-sm" />
            <span>Say fillers during the call</span>
          </label>
          <div v-for="moment in fillerMoments" :key="moment">
            <p class="text-[11px] font-semibold uppercase tracking-wide text-base-content/50">
              {{ fillerMomentLabel(moment) }}
            </p>
            <textarea
              v-model="fillerDraft.moments[moment]"
              rows="3"
              class="textarea textarea-bordered mt-1 w-full text-sm"
              placeholder="One phrase per line"
              :disabled="!fillerDraft.enabled"
            ></textarea>
          </div>
          <p class="text-[11px] text-base-content/50">
            One phrase per line, in {{ fillerFamilyLabel }}. The list follows the call language;
            fillers are never queued in front of a real answer.
          </p>
        </div>
        <div class="flex items-center justify-between gap-2 border-t border-base-content/10 px-4 py-3">
          <button class="btn btn-ghost btn-sm" @click="resetFillers">Reset defaults</button>
          <button class="btn btn-primary btn-sm" @click="saveFillers">Save</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script>
import { languageLabel, SPEECH_LANGUAGE_OPTIONS } from '@/config/languages'
import {
  captionList,
  captionScrollTarget,
  captionsSignature
} from '@/utils/voice/captions'
import {
  orbBarsActive,
  orbMood as resolveOrbMood,
  orbPulses
} from '@/utils/voice/orb'
import {
  FILLER_MOMENT_LABELS,
  FILLER_MOMENTS,
  defaultFillerSettings,
  fillerLanguage,
  normalizeFillerSettings
} from '@/utils/voice/filler'
import {
  VOICE_DOCK_WIDTH,
  VOICE_FLOATING_SIZE,
  clampFloatingPosition,
  defaultFloatingPosition,
  normalizeVoicePlacement,
  readFloatingPosition,
  viewportSize,
  writeFloatingPosition
} from '@/utils/voice/placement'

export default {
  props: {
    /**
     * `auto` (default) follows the placement the user chose for the desktop
     * (`$ui.voicePlacement`). `tab` is the assistant's own dockview tab: it
     * renders the same panel, embedded and full size (see
     * components/voice/VoiceAssistantTab.vue).
     */
    variant: { type: String, default: 'auto' }
  },
  data() {
    return {
      typedText: '',
      switchSearch: '',
      showSwitch: false,
      showLanguage: false,
      showFillers: false,
      // Editable copy of the filler lists (one phrase per line, per moment).
      fillerDraft: null,
      showMore: false,
      // Last position of the UNDOCKED window (desktop). Clamped to the viewport
      // on every use so it can never be left off screen.
      floatPosition: { x: 0, y: 0 },
      // Live drag of the undocked window (pointer origin + where it started).
      dragState: null
    }
  },
  created() {
    this.fillerDraft = this.fillerDraftFromSettings()
    this.floatPosition = this.initialFloatPosition()
  },
  computed: {
    isCallRunning() {
      return Boolean(this.$voice.session && this.$voice.session.status === 'active')
    },
    isConnecting() {
      return this.$voice.status === 'connecting' && !this.isCallRunning
    },
    isEndedSummary() {
      return Boolean(this.$voice.session && this.$voice.session.status === 'ended')
    },
    setupChat() {
      return this.$voice.setupChat || this.$chats.activeChat
    },
    setupChatName() {
      return this.setupChat?.name || 'A new conversation'
    },
    callChat() {
      return this.$voice.chat
    },
    callChatName() {
      return this.callChat?.name || this.$voice.session?.title || 'codx-junior assistant'
    },
    callTitle() {
      return this.callChat?.name || this.$voice.session?.title || this.callChatName
    },
    elapsedLabel() {
      return this.formatDuration(this.$voice.elapsed)
    },
    currentLanguageLabel() {
      return languageLabel(this.$voice.language) || this.$voice.language
    },
    fillerMoments() {
      return FILLER_MOMENTS
    },
    fillerFamilyLabel() {
      return fillerLanguage(this.$voice.language) === 'es' ? 'Spanish' : 'English'
    },
    // Single caption line of the call, present only while the text messages are
    // hidden (the store resolves it from the status, the user's interim
    // transcription and the words handed to the speaker).
    liveCaption() {
      return this.$voice.liveCaption || null
    },
    captionSpeaker() {
      const caption = this.liveCaption
      if (!caption) return ''
      return caption.role === 'user' ? 'You' : (this.$voice.profileName || 'codx-junior')
    },
    captionMessages() {
      // Newest first: the voice window shows the latest exchange at the top and
      // the older ones are reached by scrolling down.
      return captionList(this.$voice.callMessages)
    },
    // Shape of the caption list, used to keep the reading position stable when
    // a new message is inserted at the top.
    captionSignature() {
      return captionsSignature(this.captionMessages, this.$voice.interim)
    },
    filteredSwitchChats() {
      const query = (this.switchSearch || '').toLowerCase().trim()
      const chats = this.$voice.switchChats || []
      return query
        ? chats.filter(chat => (chat.name || '').toLowerCase().includes(query))
        : chats
    },
    statusBadgeClass() {
      const tone = this.$voice.statusTone
      if (tone === 'success') return 'badge-success'
      if (tone === 'warning') return 'badge-warning'
      if (tone === 'info') return 'badge-info'
      if (tone === 'error') return 'badge-error'
      return 'badge-ghost'
    },
    // Motion of the assistant orb (utils/voice/orb.js): it pulses when it hears
    // the user and when it speaks. Muting the mic removes the "hearing" half
    // only — the assistant keeps working, so it keeps speaking on screen.
    mood() {
      return resolveOrbMood({
        status: this.$voice.status,
        responding: this.$voice.responding,
        muted: this.$voice.muted,
        interim: this.$voice.interim,
        level: this.$voice.level
      })
    },
    barsActive() {
      return orbBarsActive(this.mood)
    },
    orbClass() {
      const byMood = {
        speaking: 'bg-info/10 text-info voice-orb-speaking',
        working: 'bg-warning/10 text-warning voice-orb-thinking',
        error: 'bg-error/10 text-error',
        hearing: 'bg-success/20 text-success voice-orb-hearing',
        listening: 'bg-success/10 text-success voice-orb-listening',
        muted: 'bg-base-content/5 text-base-content/40',
        ready: 'bg-success/10 text-success voice-orb-listening'
      }
      return byMood[this.mood] || byMood.ready
    },
    orbPulseClass() {
      return orbPulses(this.mood) ? 'animate-ping' : ''
    },
    orbIcon() {
      if (this.mood === 'speaking') return 'fa-solid fa-volume-high'
      if (this.mood === 'working') return 'fa-solid fa-spinner fa-spin'
      if (this.mood === 'error') return 'fa-solid fa-triangle-exclamation'
      if (this.mood === 'muted') return 'fa-solid fa-microphone-slash'
      return 'fa-solid fa-microphone'
    },
    orbHint() {
      if (this.mood === 'speaking') return 'speaking'
      if (this.mood === 'working') return this.$voice.interim ? 'hearing you' : 'working'
      if (this.mood === 'error') return 'check mic'
      if (this.mood === 'hearing') return this.$voice.interim ? 'hearing you' : 'listening'
      if (this.mood === 'listening') return 'listening'
      if (this.mood === 'muted') return 'mic off'
      return 'ready'
    },
    typedPlaceholder() {
      if (!this.$voice.canListen) return 'Type your instruction (voice input unavailable)…'
      return 'Or type here…'
    },
    canCaptureAtAll() {
      return Boolean(
        this.$voice.support.speechRecognition ||
        (this.$voice.support.microphone &&
          this.$voice.support.mediaRecorder &&
          this.$voice.capabilities?.transcription?.available)
      )
    },
    speechLanguageOptions() {
      const options = SPEECH_LANGUAGE_OPTIONS.map(option => ({ ...option }))
      const current = this.$voice.language
      if (current && !options.some(option => option.value === current)) {
        options.unshift({ value: current, label: languageLabel(current) })
      }
      return options
    },
    profileOptions() {
      try {
        return this.$storex?.profiles?.profiles || []
      } catch (error) {
        return []
      }
    },
    visualRouteTitle() {
      const route = this.$voice.visualRoute
      if (!route) return ''
      return `This answer is shown with the ${route.profile} profile (${route.reason}). It is a prototype, not the live product.`
    }
  },
  watch: {
    '$voice.open'(open) {
      if (open) this.ensureProfiles()
    },
    // New rows are inserted ABOVE the visible ones (newest first). When the user
    // has scrolled down into the history, compensate by the grown height so the
    // message being read does not jump. At the top nothing is compensated: the
    // new message is exactly what must be seen.
    captionSignature() {
      const list = this.$refs.captions
      if (!list) return
      const scrollTop = list.scrollTop
      const scrollHeight = list.scrollHeight
      if (scrollTop <= 0) return
      this.$nextTick(() => {
        const node = this.$refs.captions
        if (!node) return
        const next = captionScrollTarget({
          scrollTop,
          scrollHeight,
          nextScrollHeight: node.scrollHeight
        })
        if (next !== null) node.scrollTop = next
      })
    },
    // --- Placement: which surface the assistant is rendered on (desktop) ----
    placement() {
      if (this.variant === 'tab') return 'tab'
      // Phones are untouched: they keep the full-screen overlay they always had.
      if (this.$storex?.ui?.isMobile) return 'modal'
      return normalizeVoicePlacement(this.$storex?.ui?.voicePlacement)
    },
    isModal() {
      return this.placement === 'modal'
    },
    isDocked() {
      return this.placement === 'docked'
    },
    isFloating() {
      return this.placement === 'floating'
    },
    isTab() {
      return this.placement === 'tab'
    },
    // Docked and tab surfaces render IN PLACE: no teleport, no backdrop.
    isEmbedded() {
      return this.isDocked || this.isTab
    },
    // The keyboard shortcuts belong to the surface that holds the live panel, so
    // the docked instance does not answer while the tab owns the assistant.
    isActiveSurface() {
      return this.isTab === (this.$storex?.ui?.voiceAssistantPlacement === 'tab')
    },
    panelVisible() {
      return Boolean(this.$storex?.voice?.open)
    },
    showPill() {
      return Boolean(
        this.$storex?.voice?.minimized &&
        this.$storex?.voice?.session?.status === 'active'
      )
    },
    showChrome() {
      return !this.isModal
    },
    overlayClass() {
      if (this.isModal) {
        // Unchanged full-screen dialog: phones and full-screen routes.
        return 'fixed inset-0 z-[90] flex items-end justify-center bg-base-300/70 p-0 backdrop-blur-sm sm:items-center sm:p-6'
      }
      if (this.isDocked) {
        return 'relative flex h-full min-h-0 shrink-0 flex-col border-r border-base-content/5 bg-base-100'
      }
      if (this.isFloating) {
        // The container never catches the pointer: the workspace behind stays
        // fully usable and only the window itself is interactive.
        return 'pointer-events-none fixed z-[90]'
      }
      return 'relative flex h-full min-h-0 w-full flex-col bg-base-100'
    },
    overlayStyle() {
      if (this.isDocked) return { width: `${VOICE_DOCK_WIDTH}px` }
      if (this.isFloating) {
        return {
          left: `${this.floatPosition.x}px`,
          top: `${this.floatPosition.y}px`,
          width: `${VOICE_FLOATING_SIZE.width}px`,
          height: `${VOICE_FLOATING_SIZE.height}px`
        }
      }
      return null
    },
    panelClass() {
      if (this.isModal) return ''
      if (this.isFloating) {
        return 'voice-panel-floating pointer-events-auto h-full max-h-full max-w-none rounded-2xl'
      }
      if (this.isTab) {
        return 'voice-panel-tab h-full max-h-full max-w-none rounded-none border-0 shadow-none'
      }
      return 'voice-panel-docked h-full max-h-full max-w-none rounded-none border-0 shadow-none'
    },
    // `data-ui` anchor of the surface, used by the UI actions and the tests.
    panelAnchor() {
      if (this.isDocked) return 'voice-assistant-docked'
      if (this.isFloating) return 'voice-assistant-floating'
      if (this.isTab) return 'voice-assistant-tab'
      return 'voice-assistant-modal'
    }
  },
  mounted() {
    window.addEventListener('keydown', this.onKeyDown)
    window.addEventListener('resize', this.onViewportResize)
    this.ensureProfiles()
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this.onKeyDown)
    window.removeEventListener('resize', this.onViewportResize)
    this.stopDragging()
  },
  methods: {
    // --- Placement controls (desktop) -------------------------------------
    /** A backdrop only exists on the modal surface; nothing else closes on it. */
    onOverlayClick() {
      if (this.isModal) this.$voice.close()
    },
    dockAssistant() {
      return this.$storex.ui.dockVoiceAssistant()
    },
    undockAssistant() {
      return this.$storex.ui.undockVoiceAssistant()
    },
    openAssistantTab() {
      return this.$storex.ui.openVoiceAssistantTab()
    },
    // --- Dragging the undocked window --------------------------------------
    initialFloatPosition() {
      const viewport = viewportSize(window)
      const saved = readFloatingPosition(window.localStorage)
      if (!saved) return defaultFloatingPosition({ viewport })
      return clampFloatingPosition({ ...saved, viewport })
    },
    onViewportResize() {
      if (!this.isFloating) return
      this.floatPosition = clampFloatingPosition({
        ...this.floatPosition,
        viewport: viewportSize(window)
      })
    },
    onChromePointerDown(event) {
      if (!this.isFloating) return
      // The buttons of the bar are controls, never a drag handle.
      if (event?.target?.closest?.('button, input, textarea, select, a')) return
      this.dragState = {
        startX: event.clientX,
        startY: event.clientY,
        originX: this.floatPosition.x,
        originY: this.floatPosition.y
      }
      window.addEventListener('pointermove', this.onDragMove)
      window.addEventListener('pointerup', this.onDragEnd)
      window.addEventListener('pointercancel', this.onDragEnd)
    },
    onDragMove(event) {
      if (!this.dragState) return
      const { startX, startY, originX, originY } = this.dragState
      this.floatPosition = clampFloatingPosition({
        x: originX + (event.clientX - startX),
        y: originY + (event.clientY - startY),
        viewport: viewportSize(window)
      })
    },
    onDragEnd() {
      if (!this.dragState) return
      this.stopDragging()
      writeFloatingPosition(window.localStorage, this.floatPosition)
    },
    stopDragging() {
      this.dragState = null
      window.removeEventListener('pointermove', this.onDragMove)
      window.removeEventListener('pointerup', this.onDragEnd)
      window.removeEventListener('pointercancel', this.onDragEnd)
    },
    async ensureProfiles() {
      const project = this.$storex?.projects?.activeProject
      if (!project) return []
      try {
        return await this.$storex.profiles.loadProjectProfiles(project)
      } catch (error) {
        console.warn('[voice] could not load profiles', error)
        return []
      }
    },
    onKeyDown(event) {
      if (!this.isActiveSurface) return
      if (event.key !== 'Escape') return
      const tag = String(event.target?.tagName || '').toUpperCase()
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return
      if (this.showMore) {
        this.showMore = false
        return
      }
      if (this.showFillers) {
        this.showFillers = false
        return
      }
      if (this.showSwitch) {
        this.showSwitch = false
        return
      }
      if (this.showLanguage) {
        this.showLanguage = false
        return
      }
      if (this.$voice.open) this.$voice.close()
    },
    startHere() {
      return this.$voice.startCall({ chat: this.setupChat })
    },
    sendTyped() {
      const value = this.typedText.trim()
      if (!value) return
      this.typedText = ''
      return this.$voice.sendTyped(value)
    },
    speakLast() {
      if (this.$voice.responding || this.$voice.status === 'speaking') {
        return this.$voice.stopSpeaking()
      }
      if (['thinking', 'transcribing', 'switching'].includes(this.$voice.status)) return
      const last = this.$voice.lastReply
      const fallback = String(this.$voice.language || '').toLowerCase().startsWith('es')
        ? 'Todavía no hay nada que repetir.'
        : 'There is nothing to repeat yet.'
      return this.$voice.speak({ text: last?.content || fallback, force: true })
    },
    /** Hang up: the call ends and the conversation stays in the chat. */
    endCall() {
      return this.$voice.endCall({ reason: 'ended by user', announce: true })
    },
    /**
     * Finish the task: stop whatever the assistant is still doing, end the call
     * and land on the chat so the work continues as text.
     */
    async finishTask() {
      this.showMore = false
      const chatId = this.$voice.session?.chat_id
      const chatName = this.callChatName
      try {
        if (
          this.$voice.responding ||
          ['thinking', 'transcribing', 'speaking'].includes(this.$voice.status)
        ) {
          await this.$voice.interruptTurn({
            reason: 'task finished from the voice bar',
            startListening: false
          })
        }
      } catch (error) {
        console.warn('[voice] could not interrupt the turn', error)
      }
      await this.$voice.endCall({ reason: 'task finished from the voice bar', announce: false })
      if (chatId) this.$ui.openChat({ id: chatId, name: chatName })
      return this.$voice.close()
    },
    // Overflow-menu helpers: the menu closes before the action runs, so the
    // dialog or the state change it triggers is fully visible.
    toggleMuteFromMenu() {
      this.showMore = false
      return this.$voice.toggleMute()
    },
    toggleCaptionsFromMenu() {
      this.showMore = false
      return this.$voice.toggleCaptions()
    },
    speakLastFromMenu() {
      this.showMore = false
      return this.speakLast()
    },
    openLanguageFromMenu() {
      this.showMore = false
      this.showLanguage = true
    },
    openFillersFromMenu() {
      this.showMore = false
      this.fillerDraft = this.fillerDraftFromSettings()
      this.showFillers = true
    },
    fillerMomentLabel(moment) {
      return FILLER_MOMENT_LABELS[moment] || moment
    },
    /** Editable copy of the filler lists of the current call language. */
    fillerDraftFromSettings() {
      const settings = normalizeFillerSettings(this.$voice.fillers)
      const family = fillerLanguage(this.$voice.language)
      const lists = settings.lists[family] || settings.lists.en
      const moments = {}
      for (const moment of FILLER_MOMENTS) {
        moments[moment] = (lists[moment] || []).join('\n')
      }
      return { enabled: settings.enabled, family, moments }
    },
    resetFillers() {
      const defaults = defaultFillerSettings()
      const family = fillerLanguage(this.$voice.language)
      const moments = {}
      for (const moment of FILLER_MOMENTS) {
        moments[moment] = ((defaults.lists[family] || {})[moment] || []).join('\n')
      }
      this.fillerDraft = { enabled: true, family, moments }
    },
    async saveFillers() {
      const draft = this.fillerDraft
      if (!draft) return
      const lists = {}
      for (const moment of FILLER_MOMENTS) {
        lists[moment] = String(draft.moments[moment] || '')
          .split('\n')
          .map(text => text.trim())
          .filter(Boolean)
      }
      this.showFillers = false
      return this.$voice.saveFillers({
        enabled: draft.enabled,
        lists: { [draft.family]: lists }
      })
    },
    openSwitchFromMenu() {
      this.showMore = false
      this.showSwitch = true
    },
    bringCallHereFromMenu() {
      this.showMore = false
      return this.bringCallHere()
    },
    openCallChatFromMenu() {
      this.showMore = false
      return this.openCallChat()
    },
    bringCallHere() {
      const chat = this.$chats.activeChat
      if (!chat?.id) return
      return this.$voice.switchToChat({ chat, reason: 'moved to the chat I am viewing' })
    },
    openCallChat() {
      if (!this.$voice.session) return
      this.$ui.openChat({
        id: this.$voice.session.chat_id,
        name: this.callChatName
      })
    },
    async switchTo(chat) {
      this.showSwitch = false
      return this.$voice.switchToChat({ chat, reason: 'switched from the voice panel' })
    },
    async chooseLanguage(language) {
      this.showLanguage = false
      if (language === this.$voice.language) return true
      return this.$voice.setLanguage(language)
    },
    shortText(text) {
      const value = String(text || '').replace(/\s+/g, ' ').trim()
      return value.length > 280 ? `${value.slice(0, 277)}…` : value
    },
    formatDuration(totalSeconds) {
      const seconds = Math.max(0, Math.floor(Number(totalSeconds) || 0))
      const minutes = Math.floor(seconds / 60)
      return `${minutes}:${String(seconds % 60).padStart(2, '0')}`
    },
    formatDate(value) {
      if (!value) return ''
      try {
        return new Date(value).toLocaleString(undefined, {
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit'
        })
      } catch (error) {
        return ''
      }
    }
  }
}
</script>

<style scoped>
/* Caption list: fixed maximum height with internal scrolling. `min-height`
   guarantees that at least the last two exchanges are visible without
   scrolling; older ones are reached scrolling down. Newest message on top. */
.voice-captions {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  max-height: 45vh;
  min-height: 8.5rem;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
  -webkit-overflow-scrolling: touch;
}

@media (max-width: 640px) {
  .voice-captions {
    max-height: 38vh;
    min-height: 7.5rem;
  }
}

/* Mobile: once the text messages are visible the call takes the whole screen
   (`100dvh`, no rounded corners, safe area respected) so nothing is clipped and
   the page behind never scrolls. */
@media (max-width: 639px) {
  .voice-overlay {
    height: 100dvh;
  }
  .voice-panel-fullscreen {
    height: 100dvh;
    max-height: 100dvh;
    border-width: 0;
    border-radius: 0;
    padding-bottom: env(safe-area-inset-bottom, 0px);
  }
}

/* Secondary menu rows of the minimal assistant bar. */
.voice-menu-item {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem;
  text-align: left;
  font-size: 0.875rem;
}
.voice-menu-item:hover {
  background-color: rgba(127, 127, 127, 0.14);
}

.voice-orb {
  border: 1px solid currentColor;
  transition: background-color 0.2s ease, color 0.2s ease;
}
.voice-orb-listening {
  animation: voice-breathe 2.4s ease-in-out infinite;
}
.voice-orb-speaking {
  animation: voice-breathe 1.1s ease-in-out infinite;
}
.voice-orb-thinking {
  animation: voice-breathe 1.8s ease-in-out infinite;
}
/* Words are coming in: the fastest breath plus the ping ring of `orbPulses`. */
.voice-orb-hearing {
  animation: voice-breathe 0.9s ease-in-out infinite;
}
@keyframes voice-breathe {
  0%, 100% { transform: scale(1); box-shadow: 0 0 0 0 currentColor; }
  50% { transform: scale(1.04); box-shadow: 0 0 24px 2px currentColor; }
}
@media (prefers-reduced-motion: reduce) {
  .voice-orb,
  .voice-orb-hearing,
  .voice-orb-listening,
  .voice-orb-speaking,
  .voice-orb-thinking {
    animation: none;
  }
}
</style>
