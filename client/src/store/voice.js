import { getterTree, mutationTree, actionTree } from 'typed-vuex'
import { $storex } from '.'
import { resolveSpeechLanguage } from '@/config/languages'
import { createMicLevelMonitor } from '@/utils/audioLevel'
import { BARGE_WARMUP_MS, isAssistantEcho } from '@/utils/voice/bargeIn'
import { liveCaption as resolveLiveCaption } from '@/utils/voice/captions'
import {
  createNoiseDucker,
  createNoiseGate,
  micMonitoringAllowed,
  shouldInterruptFromLevel
} from '@/utils/voice/ducking'
import {
  createVoiceCapture,
  detectVoiceSupport
} from '@/utils/voice/capture'
import {
  parseEndCommand,
  parseStopCommand,
  parseSwitchCommand,
  resolveChatQuery
} from '@/utils/voice/commands'
import { nextProgressPlan } from '@/utils/voice/progress'
import { requestProfileFor, visualRoute } from '@/utils/voice/visual'
import {
  createFillerScheduler,
  defaultFillerSettings,
  loadFillerSettings,
  normalizeFillerSettings,
  pickFiller,
  pickOpeningPhrase,
  saveFillerSettings
} from '@/utils/voice/filler'
import { speechPreview } from '@/utils/voice/speechText'
import {
  callAudioPolicy,
  createDeferredQueue,
  isAssistantBusy,
  mutePlan,
  utteranceMode
} from '@/utils/voice/mute'
import {
  NOTE_MAX_SECONDS,
  createVoiceNoteRecorder,
  formatNoteTime
} from '@/utils/voice/note'
import { createVoicePlayer } from '@/utils/voice/player'
import { createSpeechStream } from '@/utils/voice/streamingSpeech'
import { createTurnTimer } from '@/utils/voice/turnTiming'
import {
  watchAssistantReply
} from '@/utils/voice/waitForReply'

/**
 * Voice conversation store.
 *
 * The transcript is the chat: this store only owns the call UI and the speech
 * loop. Every final utterance is posted with the normal chat API, the turn is
 * triggered with the same socket event used by the composer, and the finished
 * answer is read aloud.
 *
 * Browser objects (MediaRecorder, SpeechRecognition, Audio players) live in
 * module variables, never in Vuex state: they are not serializable and must not
 * be proxied.
 */

let capture = null
// Voice note recorder: the note belongs to the assistant, so the composer never
// touches the microphone (see actions `startVoiceNote` / `stopVoiceNote`).
let noteRecorder = null

// Client half of the latency record (utils/voice/turnTiming.js): only the
// browser knows when the user stopped talking and when the first audio frame
// was heard. Reported with `POST /api/voice/sessions/{id}/latency`, which is
// what makes `e2e` comparable with an external speech pipeline.
const turnTimer = createTurnTimer()
// How long the server transcription of the last utterance took, in ms.
let lastTranscribeMs = 0

/**
 * Send the browser-measured numbers of the current turn to the server.
 *
 * Fire and forget: telemetry must never delay or break a conversation, and a
 * server without the route only logs a warning.
 */
function reportTurnLatency(state) {
  const sessionId = state?.session?.session_id
  const messageId = currentReplyMessage?.doc_id || undefined
  const report = turnTimer.report()
  turnTimer.reset()
  if (!sessionId || !report) return
  $storex.api.voice
    .reportLatency(sessionId, { ...report, message_id: messageId })
    .catch(error => console.warn('[voice] could not report the turn latency', error))
}
let player = null
let timerInterval = null
let initialized = false
// Monotonic token that cancels an in-flight startCall when the panel is closed.
let startAttempt = 0
// Cancels the "restore listening" step of a speech that was superseded.
let speechGeneration = 0
// Spoken progress while the agent thinks / runs tools.
let progressTimer = null
let progressState = null
let progressPlayer = null
let progressGeneration = 0
// Conversational fillers ("Okay, dame un segundo"): one short phrase per turn,
// spoken only when the real answer takes more than ~400 ms.
let fillerScheduler = null
// Greeting heard last time: the opening phrase is never repeated back to back,
// not even between two consecutive calls.
let lastOpeningPhrase = ''
// Barge-in: a microphone monitor that runs only while the assistant speaks.
let bargeMonitor = null
let bargeStream = null
let bargeArmedAt = 0
let bargeTriggered = false
let bargeRecognition = null
let bargeRecognitionTimer = null
let bargeWatchdog = null
let bargeLevelStarting = false
let currentSpeechText = ''
// The sentence that is playing RIGHT NOW. Echo detection must compare the
// recognizer against this one sentence, not against the whole answer: in a long
// answer almost any short word the user says ("no", "para", "espera") also
// appears somewhere, so a cumulative comparison swallowed real barge-ins.
let currentSentenceText = ''
// Noise never cuts the answer, and it never changes the volume either: the
// assistant always speaks at the same level (see utils/voice/ducking.js).
// Created lazily per call.
let noiseDucker = null

// ── Fluent conversation ──────────────────────────────────────────────────
// The answer is spoken sentence by sentence while the model streams it.
let speechQueue = []
let speechWorker = null
let speechQueueGeneration = 0
let speechStream = null
let spokenText = ''
// Last sentences played, used by the echo filter when the microphone picks up
// the assistant's own voice from the speakers.
let recentSpeechText = ''
let currentReplyMessage = null
let conversationTurn = 0
let turnSettled = true
// The barge detector already heard the first words; keep them so the next
// capture can complete the utterance instead of losing its beginning.
let pendingBargeSeed = ''
let pendingBargeSeedTimer = null
// Aborts the store-subscription watcher of the current streamed reply.
let replyWatchAbort = null
// Words the capture had already recognized when the microphone got muted: kept
// here and delivered when the live turn ends (never dropped, never a barge-in).
let deferredUtterances = createDeferredQueue()
let flushingDeferred = false

// Spoken system phrases. The assistant must use the user's language even for
// the short "I'm listening" confirmations, before the model answers.
const CALL_PHRASES = {
  en: {
    listening: "I'm listening.",
    resumed: "I'm listening again.",
    ended: 'Call ended.',
    stopped: 'Stopped.',
    nothing: 'There is nothing to repeat yet.'
  },
  es: {
    listening: 'Te escucho.',
    resumed: 'Vuelvo a escucharte.',
    ended: 'Llamada finalizada.',
    stopped: 'De acuerdo, paro.',
    nothing: 'Todavía no hay nada que repetir.'
  }
}

function callPhrase(language, key) {
  const family = String(language || 'en').toLowerCase().split(/[-_]/)[0]
  return (CALL_PHRASES[family] || CALL_PHRASES.en)[key] || CALL_PHRASES.en[key]
}

const STATUS_LABELS = {
  idle: 'Ready',
  connecting: 'Connecting…',
  listening: 'Your turn',
  transcribing: 'Transcribing…',
  thinking: 'Thinking…',
  speaking: 'Speaking…',
  switching: 'Switching chat…',
  ended: 'Call ended',
  error: 'Needs attention'
}

export const namespaced = true

export const state = () => ({
  open: false,
  minimized: false,
  setupChatId: null,
  // Backend session (see codx/junior/voice/model.py) and its chat.
  session: null,
  chatId: null,
  // idle | connecting | listening | transcribing | thinking | speaking |
  // switching | ended | error
  status: 'idle',
  error: null,
  // Microphone muted by the user: no listening, no barge-in, no turns. The
  // assistant keeps thinking, answering and speaking (utils/voice/mute.js).
  muted: false,
  // Utterances already transcribed when the mic got muted: kept, not dropped.
  deferredCount: 0,
  // The assistant lowered its own volume because of background noise.
  ducked: false,
  // The call starts in voice-only mode: the text messages stay hidden until the
  // user asks for them from the assistant bar.
  captions: false,
  interim: '',
  level: 0,
  elapsed: 0,
  startedAt: null,
  language: 'en-US',
  // A manual choice in the call setup wins over the user/browser preference
  // for the rest of this call; a new call resolves it again.
  languageManual: false,
  // Optional server voices are used when available; browser TTS is the fallback.
  useServerVoice: true,
  capabilities: null,
  support: {
    speechRecognition: false,
    speechSynthesis: false,
    microphone: false,
    mediaRecorder: false
  },
  captureMode: null,
  // Voice note taken by the assistant: `active` mirrors the microphone, `status`
  // is `recording|transcribing|idle` and the composer only mirrors this state.
  note: {
    active: false,
    status: 'idle',
    seconds: 0,
    maxSeconds: NOTE_MAX_SECONDS,
    level: 0
  },
  recentSessions: [],
  loadingSessions: false,
  switching: false,
  pendingSwitch: null,
  lastReply: null,
  // Fluent conversation state.
  responding: false,
  interrupted: false,
  profile: '',
  profileName: '',
  // Profile that answers the live turn. Visual routing overrides `profile` for
  // one turn only (see utils/voice/visual.js), so the call never forgets the
  // role the user chose.
  turnProfile: '',
  // What the call is showing instead of telling: { profile, kind, reason }.
  visualRoute: null,
  spokenText: '',
  // Words already handed to the speaker for the current answer, the sentence
  // being said included. `spokenText` only grows when a sentence has finished
  // playing (it reports what was really heard), so it cannot feed a live caption.
  speakingText: '',
  narrateProgress: true,
  progressText: '',
  // Editable conversational fillers (see utils/voice/filler.js) and the phrase
  // currently being said, shown in the call bar.
  fillers: defaultFillerSettings(),
  fillerText: ''
})

export const getters = getterTree(state, {
  chat: state => {
    return state.chatId ? $storex.chats.chats?.[state.chatId] || null : null
  },
  setupChat: state => {
    return state.setupChatId ? $storex.chats.chats?.[state.setupChatId] || null : null
  },
  isActive: state => {
    return Boolean(
      state.session &&
      state.session.status === 'active' &&
      !['ended', 'idle'].includes(state.status)
    )
  },
  isOnCallChat: state => {
    return Boolean(state.chatId && $storex.chats.activeChatId === state.chatId)
  },
  statusLabel: state => STATUS_LABELS[state.status] || state.status,
  // One line of live captions for the call window while the text messages are
  // hidden: the words detected from the user, or the words being said by the
  // assistant (utils/voice/captions.js).
  liveCaption: state =>
    resolveLiveCaption({
      status: state.status,
      interim: state.interim,
      speakingText: state.speakingText,
      fillerText: state.fillerText
    }),
  // Label of the voice note being recorded: "0:12 / 5:00".
  noteLabel: state =>
    `${formatNoteTime(state.note.seconds)} / ${formatNoteTime(state.note.maxSeconds)}`,
  isTakingNote: state => Boolean(state.note.active),
  statusTone: state => {
    if (state.status === 'listening') return 'success'
    if (state.status === 'speaking') return 'info'
    if (state.status === 'thinking' || state.status === 'transcribing') return 'warning'
    if (state.status === 'error') return 'error'
    if (state.status === 'switching') return 'info'
    return 'neutral'
  },
  canSpeak: state => {
    if (!state.session || state.session.status !== 'active') return false
    if (!state.capabilities) return true
    return Boolean(
      state.support.speechSynthesis ||
      state.capabilities?.synthesis?.available
    )
  },
  canListen: state => {
    return Boolean(
      !state.muted &&
      state.session?.status === 'active' &&
      (state.support.speechRecognition ||
        (state.support.microphone &&
          state.support.mediaRecorder &&
          state.capabilities?.transcription?.available))
    )
  },
  // Chats available as a destination, excluding the current one and templates.
  switchChats: state => {
    return ($storex.chats.allChats || [])
      .filter(chat => chat.id && chat.id !== state.chatId && !chat.is_template)
      .sort((a, b) => {
        const timeA = new Date(a.updated_at || a.lastMessageAt || 0).getTime()
        const timeB = new Date(b.updated_at || b.lastMessageAt || 0).getTime()
        return timeB - timeA
      })
  },
  callMessages: state => {
    const chat = state.chatId ? $storex.chats.chats?.[state.chatId] : null
    return (chat?.messages || [])
      .filter(message => !message.unsent)
      .slice(-12)
  }
})

export const mutations = mutationTree(state, {
  setOpen(state, open) {
    state.open = Boolean(open)
  },
  setMinimized(state, minimized) {
    state.minimized = Boolean(minimized)
  },
  setSetupChatId(state, chatId) {
    state.setupChatId = chatId || null
  },
  setSession(state, session) {
    state.session = session || null
    if (session?.chat_id) state.chatId = session.chat_id
  },
  setChatId(state, chatId) {
    state.chatId = chatId || null
  },
  setStatus(state, status) {
    state.status = status || 'idle'
  },
  setError(state, error) {
    state.error = error ? String(error.message || error) : null
  },
  setMuted(state, muted) {
    state.muted = Boolean(muted)
  },
  // How many kept utterances are waiting to be delivered after the live turn.
  setDeferredCount(state, count) {
    state.deferredCount = Math.max(0, Number(count) || 0)
  },
  // Noise ducker state: `true` while the assistant speaks at a lower volume.
  setDucked(state, ducked) {
    state.ducked = Boolean(ducked)
  },
  setCaptions(state, captions) {
    state.captions = Boolean(captions)
  },
  setInterim(state, interim) {
    state.interim = interim || ''
  },
  setLevel(state, level) {
    state.level = Number(level) || 0
  },
  setElapsed(state, elapsed) {
    state.elapsed = Math.max(0, Number(elapsed) || 0)
  },
  setStartedAt(state, startedAt) {
    state.startedAt = startedAt || null
  },
  setLanguage(state, language) {
    state.language = language || 'en-US'
  },
  setLanguageManual(state, value) {
    state.languageManual = Boolean(value)
  },
  setUseServerVoice(state, value) {
    state.useServerVoice = Boolean(value)
  },
  setCapabilities(state, capabilities) {
    state.capabilities = capabilities || null
  },
  setSupport(state, support) {
    state.support = { ...state.support, ...(support || {}) }
  },
  setNote(state, patch) {
    state.note = { ...state.note, ...(patch || {}) }
  },
  resetNote(state) {
    state.note = {
      active: false,
      status: 'idle',
      seconds: 0,
      maxSeconds: NOTE_MAX_SECONDS,
      level: 0
    }
  },
  setCaptureMode(state, mode) {
    state.captureMode = mode || null
  },
  setRecentSessions(state, sessions) {
    state.recentSessions = Array.isArray(sessions) ? sessions : []
  },
  setLoadingSessions(state, loading) {
    state.loadingSessions = Boolean(loading)
  },
  setSwitching(state, switching) {
    state.switching = Boolean(switching)
  },
  setPendingSwitch(state, pendingSwitch) {
    state.pendingSwitch = pendingSwitch || null
  },
  setLastReply(state, message) {
    state.lastReply = message || null
  },
  setResponding(state, responding) {
    state.responding = Boolean(responding)
  },
  setInterrupted(state, interrupted) {
    state.interrupted = Boolean(interrupted)
  },
  setProfile(state, profile) {
    state.profile = profile || ''
    state.profileName = profile || ''
  },
  setTurnProfile(state, profile) {
    state.turnProfile = profile || ''
  },
  setVisualRoute(state, route) {
    state.visualRoute = route || null
  },
  setSpokenText(state, text) {
    state.spokenText = text || ''
  },

  setSpeakingText(state, text) {
    state.speakingText = text || ''
  },
  setNarrateProgress(state, value) {
    state.narrateProgress = Boolean(value)
  },
  setProgressText(state, value) {
    state.progressText = value || ''
  },
  setFillers(state, settings) {
    state.fillers = normalizeFillerSettings(settings)
  },
  setFillerText(state, value) {
    state.fillerText = value || ''
  }
})

/**
 * Profiles of the project the call is talking to (the store cache).
 *
 * Used to decide whether a profile name may be sent with a turn: an unknown
 * list routes nothing, and a pinned name the project does not list is dropped
 * instead of failing the turn on the server.
 */
function projectProfileList() {
  try {
    return $storex.profiles?.profiles || []
  } catch (error) {
    return []
  }
}

function newMessageId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

function clearTimer() {
  if (timerInterval) clearInterval(timerInterval)
  timerInterval = null
}

function stopBargeMonitor({ gentle = false } = {}) {
  bargeArmedAt = 0
  if (bargeRecognitionTimer) {
    clearTimeout(bargeRecognitionTimer)
    bargeRecognitionTimer = null
  }
  if (bargeWatchdog) {
    clearTimeout(bargeWatchdog)
    bargeWatchdog = null
  }
  if (bargeRecognition) {
    const recognition = bargeRecognition
    bargeRecognition = null
    try {
      recognition.onresult = null
      recognition.onerror = null
      recognition.onend = null
      // `abort()` tears the audio session down and, on some engines (Android
      // Chrome), also cuts the assistant's own voice. A mute press must never
      // do that, so it asks for the gentle stop and the recognizer ends alone.
      if (gentle) recognition.stop()
      else recognition.abort()
    } catch (error) { /* already stopped */ }
  }
  if (bargeMonitor) {
    try { bargeMonitor.stop() } catch (error) { /* already stopped */ }
    bargeMonitor = null
  }
  if (bargeStream) {
    try { bargeStream.getTracks().forEach(track => track.stop()) }
    catch (error) { /* already stopped */ }
    bargeStream = null
  }
  // The answer is over: the next one starts at the normal volume.
  if (noiseDucker) noiseDucker.restore()
}

function stopProgressAudio() {
  progressGeneration++
  if (progressPlayer) {
    try { progressPlayer.stop() } catch (error) { /* already stopped */ }
  }
}

/**
 * Per-turn gate of the conversational fillers: it is created once, then it
 * decides if the phrase of a moment is heard (see utils/voice/filler.js).
 */
function ensureFillerScheduler({ commit, dispatch }) {
  if (fillerScheduler) return fillerScheduler
  fillerScheduler = createFillerScheduler({
    onSpeak: (text, moment) => {
      commit('setFillerText', text)
      dispatch('speakFiller', text)
    }
  })
  return fillerScheduler
}

/**
 * Speak one standalone short phrase (progress or filler) with the shared
 * player. It never enters the answer speech queue, so the real answer always
 * wins the audio channel.
 */
async function speakShortPhrase(state, text) {
  const value = String(text || '').trim()
  if (!value) return
  const canSpeak =
    state.support.speechSynthesis ||
    state.capabilities?.synthesis?.available
  if (!canSpeak) return
  const generation = ++progressGeneration
  if (!progressPlayer) progressPlayer = createVoicePlayer()
  const serverAudio =
    state.useServerVoice && state.capabilities?.synthesis?.available
      ? async speech => {
          const blob = await $storex.api.voice.speech({
            text: speech,
            language: state.language,
            speed: 1
          })
          return blob
        }
      : null
  try {
    await progressPlayer.speak(value, {
      language: state.language,
      serverAudio
    })
  } catch (error) {
    // Spoken progress/fillers are optional feedback: never break the call.
    console.warn('[voice] short phrase narration failed', error)
  } finally {
    if (generation !== progressGeneration) return
  }
}

/** Is the turn currently running a tool call? */
function hasRunningTool(reply) {
  const events = Array.isArray(reply?.tool_events) ? reply.tool_events : []
  return events.some(event => event?.status === 'running')
}

function disposeCapture() {
  if (capture) {
    try { capture.stop() } catch (error) { /* already gone */ }
    capture = null
  }
}

function disposeNoteRecorder() {
  if (!noteRecorder) return
  const recorder = noteRecorder
  noteRecorder = null
  try { recorder.stop({ cancel: true }) } catch (error) { /* already gone */ }
}

function disposePlayer() {
  speechGeneration++
  clearSpeechQueue()
  stopBargeMonitor()
  if (player) {
    try { player.stop() } catch (error) { /* already gone */ }
  }
}

/** Drop every sentence still waiting to be spoken and cancel its playback. */
function clearSpeechQueue() {
  speechQueueGeneration++
  speechQueue = []
  recentSpeechText = ''
  currentSentenceText = ''
  if (speechWorker) {
    // The worker loop checks the generation and exits after the current await.
    speechWorker = null
  }
}

/** Start a fresh sentence stream for one conversation turn. */
function resetSpeechStream() {
  speechStream = createSpeechStream()
  spokenText = ''
}

/** Remember the first words the barge detector heard for the next capture. */
function setBargeSeed(text) {
  pendingBargeSeed = String(text || '').trim()
  if (pendingBargeSeedTimer) clearTimeout(pendingBargeSeedTimer)
  pendingBargeSeedTimer = setTimeout(() => {
    pendingBargeSeedTimer = null
    pendingBargeSeed = ''
  }, 15000)
}

/** Stop watching the streamed reply of the current turn. */
function abortReplyWatch() {
  if (!replyWatchAbort) return
  try { replyWatchAbort.abort() } catch (error) { /* already aborted */ }
  replyWatchAbort = null
}

/** Consume (and clear) the barge seed, returning the text to prepend. */
function takeBargeSeed() {
  if (pendingBargeSeedTimer) {
    clearTimeout(pendingBargeSeedTimer)
    pendingBargeSeedTimer = null
  }
  const value = pendingBargeSeed
  pendingBargeSeed = ''
  return value
}

function ensurePlayer() {
  if (!player) {
    // The store owns the status; speak() restores the listening state itself.
    player = createVoicePlayer()
  }
  if (noiseDucker) player.setVolume(noiseDucker.volume())
  return player
}

/**
 * The noise ducker lowers the assistant's own voice (answer + short progress
 * phrases) while the room is noisy, and restores it when the room gets quiet.
 * It never stops playback: that is reserved for real user speech.
 */
function ensureNoiseDucker({ commit }) {
  if (noiseDucker) return noiseDucker
  noiseDucker = createNoiseDucker({
    apply: volume => {
      try { player?.setVolume?.(volume) } catch (error) { /* ignore */ }
      try { progressPlayer?.setVolume?.(volume) } catch (error) { /* ignore */ }
      if (commit) commit('setDucked', volume < 1)
    }
  })
  return noiseDucker
}

/** Drop the ducker and leave every player at the normal volume. */
function disposeNoiseDucker() {
  if (!noiseDucker) return
  try { noiseDucker.reset() } catch (error) { /* ignore */ }
  noiseDucker = null
}

/**
 * Barge-in detector #1: a temporary SpeechRecognition instance.
 *
 * This is the same engine used for input and therefore the most reliable way
 * to notice the user's voice on every browser that supports it. Its results
 * are compared with the text being spoken so the assistant's own voice
 * (speaker leak) does not interrupt itself.
 */
function startBargeRecognition({ state, commit, dispatch }) {
  const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition
  if (!SpeechRecognition) return false
  let stopped = false

  const start = () => {
    if (stopped || bargeTriggered || state.status !== 'speaking') return false
    let recognition
    try {
      recognition = new SpeechRecognition()
    } catch (error) {
      stopped = true
      return false
    }
    recognition.lang = state.language
    recognition.continuous = true
    recognition.interimResults = true
    recognition.maxAlternatives = 1

    recognition.onresult = event => {
      if (bargeTriggered || state.status !== 'speaking') return
      if (Date.now() - bargeArmedAt < 500) return
      let heard = ''
      for (let index = event.resultIndex || 0; index < event.results.length; index++) {
        heard += event.results[index]?.[0]?.transcript || ''
      }
      heard = heard.trim()
      if (!heard) return
      if (isAssistantEcho(heard, currentSentenceText || currentSpeechText)) {
        // It is the assistant's own voice coming back from the speakers.
        return
      }
      console.debug('[voice] barge-in detected by recognition:', heard)
      bargeTriggered = true
      stopBargeMonitor()
      // The recognizer already heard the user's first words. Hand them to the
      // capture that starts next so the beginning of the sentence is not lost.
      dispatch('handleBargeIn', { heard })
    }

    recognition.onerror = event => {
      const reason = event?.error || ''
      console.debug('[voice] barge recognition error:', reason)
      if (
        reason === 'not-allowed' ||
        reason === 'service-not-allowed' ||
        reason === 'audio-capture' ||
        reason === 'network'
      ) {
        stopped = true
        // The speech engine cannot run while the answer plays: use the
        // microphone-level fallback instead.
        setTimeout(() => {
          if (!bargeTriggered && state.status === 'speaking') {
            startLevelBargeMonitor({ state, commit, dispatch })
          }
        }, 100)
      }
      // Transient `no-speech`/`aborted` are handled by onend restarting.
    }

    recognition.onend = () => {
      if (bargeRecognition === recognition) bargeRecognition = null
      if (stopped || bargeTriggered || state.status !== 'speaking') return
      bargeRecognitionTimer = setTimeout(start, 200)
    }

    try {
      recognition.start()
      bargeRecognition = recognition
      console.debug('[voice] barge recognition started')
      // If the recognizer produces nothing (some engines refuse to listen
      // while TTS plays), add the level monitor as a second chance.
      if (bargeWatchdog) clearTimeout(bargeWatchdog)
      bargeWatchdog = setTimeout(() => {
        bargeWatchdog = null
        if (!bargeTriggered && state.status === 'speaking' && !bargeMonitor) {
          startLevelBargeMonitor({ state, commit, dispatch })
        }
      }, 1800)
      return true
    } catch (error) {
      stopped = true
      return false
    }
  }

  return start()
}

/**
 * Barge-in detector #2: microphone level monitor.
 *
 * Fallback for browsers without SpeechRecognition (and second chance when the
 * recognizer refuses to listen while TTS plays). It learns the ambient level
 * during a short warm-up and requires either a sustained level above it or a
 * clearly loud voice.
 */
async function startLevelBargeMonitor({ state, commit, dispatch }) {
  if (bargeTriggered || state.status !== 'speaking' || state.muted) return
  if (!navigator.mediaDevices?.getUserMedia) return
  if (bargeMonitor || bargeStream || bargeLevelStarting) return
  bargeLevelStarting = true
  const armedAt = Date.now()
  let stream
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true
      },
      video: false
    })
    if (
      state.status !== 'speaking' ||
      bargeTriggered ||
      state.muted ||
      state.session?.status !== 'active'
    ) {
      stream.getTracks().forEach(track => track.stop())
      return
    }
    bargeStream = stream
    let loudSince = 0
    let ambientSum = 0
    let ambientCount = 0
    let ambientLevel = 0
    // The gate is what makes the level detector usable in a real room: below
    // the learned floor nothing is reported at all, so a fan or a keyboard can
    // never interrupt (and never open a turn).
    const gate = createNoiseGate()
    // A few frames are enough to learn the floor. A full second of warm-up was
    // a second in which the answer could not be interrupted at all.
    const warmupMs = Math.min(BARGE_WARMUP_MS, 350)
    bargeMonitor = createMicLevelMonitor({
      threshold: 9,
      pollMs: 80,
      onLevel: level => {
        if (!armedAt || state.status !== 'speaking' || bargeTriggered) return
        // A muted microphone is not listening at all: noise cannot cut the
        // answer or start a turn while the user has muted it.
        if (!micMonitoringAllowed({ muted: state.muted, sessionStatus: state.session?.status })) return
        const elapsed = Date.now() - armedAt
        if (elapsed < warmupMs) {
          ambientSum += level
          ambientCount += 1
          ambientLevel = ambientCount ? ambientSum / ambientCount : 0
          return
        }
        // Everything below works on the GATED level: background noise is 0 here.
        const gated = gate.filter(level, ambientLevel)
        if (!gated) {
          loudSince = 0
          return
        }
        if (!loudSince) loudSince = Date.now()
        const loudMs = Date.now() - loudSince
        // Track the noise state only (the volume stays at 1, always).
        ensureNoiseDucker({ commit }).noise(level, ambientLevel)
        // A voice above the floor, sustained for half a second, hands the turn
        // over even when the recognizer is busy transcribing the assistant.
        if (
          !bargeTriggered &&
          shouldInterruptFromLevel({
            level: gated,
            ambientLevel,
            loudMs
          })
        ) {
          bargeTriggered = true
          stopBargeMonitor()
          dispatch('handleBargeIn')
        }
      }
    })
    bargeMonitor.start(bargeStream)
    console.debug('[voice] barge level monitor started')
  } catch (error) {
    // A monitor that cannot open must never break playback (or the working
    // SpeechRecognition detector, which may be holding the microphone).
    if (stream) {
      try { stream.getTracks().forEach(track => track.stop()) } catch (e) { /* ignore */ }
    }
    if (bargeStream === stream) bargeStream = null
    if (bargeMonitor) {
      try { bargeMonitor.stop() } catch (e) { /* already stopped */ }
      bargeMonitor = null
    }
  } finally {
    bargeLevelStarting = false
  }
}

export const actions = actionTree(
  { state, getters, mutations },
  {
    async init({ commit, dispatch }) {
      if (initialized) return
      initialized = true
      commit('setSupport', detectVoiceSupport(window, navigator))
      // Editable filler lists live in the browser, with the defaults as base.
      commit('setFillers', loadFillerSettings())
      return dispatch('loadCapabilities')
    },

    async loadCapabilities({ commit }) {
      try {
        const capabilities = await $storex.api.voice.capabilities()
        commit('setCapabilities', capabilities)
        return capabilities
      } catch (error) {
        console.warn('[voice] capabilities unavailable', error)
        commit('setCapabilities', {
          transcription: { available: false },
          synthesis: { available: false }
        })
        return null
      }
    },

    async loadRecentSessions({ commit }) {
      commit('setLoadingSessions', true)
      try {
        const response = await $storex.api.voice.listSessions({ limit: 20 })
        commit('setRecentSessions', response?.sessions || [])
        return response?.sessions || []
      } catch (error) {
        console.warn('[voice] could not list sessions', error)
        commit('setRecentSessions', [])
        return []
      } finally {
        commit('setLoadingSessions', false)
      }
    },

    /** Open the call panel (setup screen when no call is running). */
    async openSetup({ state, commit, dispatch }, { chat = null } = {}) {
      // A finished call is history: the phone button always opens the setup
      // panel again, not the previous "call ended" summary.
      if (state.session?.status === 'ended') {
        disposeCapture()
        disposePlayer()
        player = null
        capture = null
        clearTimer()
        commit('setSession', null)
        commit('setChatId', null)
        commit('setStatus', 'idle')
        commit('setStartedAt', null)
        commit('setElapsed', 0)
        commit('setResponding', false)
        commit('setInterrupted', false)
        commit('setProfile', '')
        conversationTurn++
        turnSettled = true
        abortReplyWatch()
        clearSpeechQueue()
        resetSpeechStream()
      }
      commit('setOpen', true)
      commit('setMinimized', false)
      const chatId =
        chat?.id ||
        $storex.chats.activeChatId ||
        state.chatId ||
        null
      commit('setSetupChatId', chatId)
      commit('setError', null)
      if (!state.session) {
        await dispatch('resolveLanguage')
      }
      if (!initialized) {
        initialized = true
        commit('setSupport', detectVoiceSupport(window, navigator))
      }
      await Promise.all([
        dispatch('loadCapabilities'),
        dispatch('loadRecentSessions'),
        dispatch('loadSwitchChats')
      ])
    },

    /**
     * Resolve the speech language from the codx user preference, falling back
     * to the browser locale (and finally the legacy UI language).
     */
    async resolveLanguage({ commit }) {
      const userLanguage =
        $storex.users?.user?.language ||
        $storex.api.user?.language ||
        ''
      const browserLanguage =
        navigator.language ||
        navigator.languages?.[0] ||
        ''
      const fallback = $storex.ui.voiceLanguage || 'en-US'
      commit(
        'setLanguage',
        resolveSpeechLanguage({ userLanguage, browserLanguage, fallback })
      )
      commit('setLanguageManual', false)
      return true
    },

    async loadSwitchChats() {
      try {
        await $storex.chats.loadRecentChats({ page: 1, pageSize: 30 })
      } catch (error) {
        console.warn('[voice] could not load chats', error)
      }
    },

    /** Start a call in the active / setup chat. */
    async startCall({ state, commit, dispatch }, { chat = null, sessionId = null, announce = true } = {}) {
      // Requirement (voice bar v2): every call starts with the text messages
      // hidden, so the minimal bar is what the user sees first.
      commit('setCaptions', false)
      const target =
        chat ||
        (state.setupChatId && $storex.chats.chats?.[state.setupChatId]) ||
        $storex.chats.activeChat
      if (!target?.id) {
        return dispatch('startNewConversation')
      }
      if (state.status === 'connecting' && !state.session) {
        // A double click must not create two sessions.
        commit('setOpen', true)
        commit('setMinimized', false)
        return null
      }
      if (target.harness || target.external_source) {
        const message = 'This task is executed by an external harness: its transcript is read-only, so a voice call cannot run here.'
        commit('setStatus', 'error')
        commit('setError', message)
        $storex.ui.addNotification({ text: message, type: 'warning' })
        return null
      }
      if (state.session?.status === 'active') {
        if (state.session.chat_id === target.id) {
          // The call is already here: the phone button just re-opens it.
          commit('setOpen', true)
          commit('setMinimized', false)
          return state.session
        }
        // A call is already running in another chat: move it instead of
        // opening a second call. This is the "continue this chat" gesture.
        commit('setOpen', true)
        commit('setMinimized', false)
        return dispatch('switchToChat', { chat: target })
      }
      if (!state.languageManual) await dispatch('resolveLanguage')
      commit('setSupport', detectVoiceSupport(window, navigator))
      const attempt = ++startAttempt
      commit('setOpen', true)
      commit('setMinimized', false)
      commit('setStatus', 'connecting')
      commit('setError', null)
      commit('setInterim', '')
      commit('setSetupChatId', target.id)
      if (!state.capabilities) await dispatch('loadCapabilities')
      if (attempt !== startAttempt) return null

      try {
        if (!state.profile && target.profiles?.length) {
          commit('setProfile', target.profiles[0])
        }
        const response = await $storex.api.voice.createSession({
          chat_id: target.id,
          session_id: sessionId || undefined,
          owner_project_id: target.owner_project_id || undefined,
          language: state.language,
          profile: state.profile || undefined,
          announce,
          meta: { client: 'web', source: 'voice-call' }
        })
        const session = response?.session
        if (!session) throw new Error('the server did not return a voice session')
        if (session.meta?.profile) {
          commit('setProfile', session.meta.profile)
        }
        if (attempt !== startAttempt) {
          // The user cancelled while the session was being created: do not
          // leave an invisible active call behind.
          try {
            await $storex.api.voice.endSession(session.session_id, {
              reason: 'cancelled while starting'
            })
          } catch (cancelError) {
            console.warn('[voice] could not cancel the abandoned call', cancelError)
          }
          return null
        }
        commit('setSession', session)
        commit('setChatId', session.chat_id)
        commit('setStartedAt', new Date().toISOString())
        commit('setElapsed', 0)
        commit('setMuted', false)
        commit('setPendingSwitch', session.pending_switch || null)
        clearTimer()
        timerInterval = setInterval(() => {
          const started = state.startedAt ? new Date(state.startedAt).getTime() : Date.now()
          commit('setElapsed', Math.floor((Date.now() - started) / 1000))
        }, 1000)

        // Show the conversation: the call is also a chat.
        try {
          if (response?.chat?.id) {
            await $storex.chats.loadChat({
              id: session.chat_id,
              owner_project_id: session.owner_project_id
            })
          } else {
            await $storex.chats.loadChat({ id: session.chat_id })
          }
          $storex.ui.openChat(response?.chat || { id: session.chat_id, name: session.title })
        } catch (openError) {
          console.warn('[voice] could not open the call chat', openError)
        }

        await dispatch('primeMicrophone')
        await dispatch('startListening')
        if (attempt !== startAttempt) {
          disposeCapture()
          clearTimer()
          try {
            await $storex.api.voice.endSession(session.session_id, {
              reason: 'cancelled while starting'
            })
          } catch (cancelError) {
            console.warn('[voice] could not cancel the abandoned call', cancelError)
          }
          commit('setSession', null)
          commit('setChatId', null)
          commit('setStatus', 'idle')
          commit('setMinimized', false)
          return null
        }
        if (response?.notice) {
          commit('setLastReply', { content: response.notice, role: 'assistant' })
        }
        const canSpeak =
          state.support.speechSynthesis ||
          state.capabilities?.synthesis?.available
        if ((response?.created || response?.resumed) && canSpeak) {
          // Audible confirmation also unlocks SpeechSynthesis on browsers that
          // require a user gesture before the first utterance. The call is ready
          // now, so it greets from the editable list — also when it reconnects
          // after a drop — never the phrase heard the time before, and the
          // legacy phrase is the fallback when the list is off or empty.
          dispatch('beginFillerTurn')
          const openingPhrase = pickOpeningPhrase({
            language: state.language,
            settings: state.fillers,
            lastText: lastOpeningPhrase,
            resumed: Boolean(response?.resumed)
          })
          const openingText =
            openingPhrase ||
            callPhrase(
              state.language,
              response?.resumed ? 'resumed' : 'listening'
            )
          if (openingText) {
            lastOpeningPhrase = openingText
            if (fillerScheduler) fillerScheduler.remember(openingText)
            // Fire and forget: the greeting never delays the call becoming
            // ready, and talking over it cuts it (barge-in) instead of queueing
            // it in front of the user's own turn.
            dispatch('speak', {
              text: openingText,
              force: true,
              allowBargeIn: true
            })
          }
        }

        // A previous assistant-requested switch may still be pending (the page
        // was closed before it was applied): honour it now.
        if (session.pending_switch?.chat_id) {
          const pending = session.pending_switch
          commit('setPendingSwitch', null)
          await dispatch('switchToChat', {
            chat: { id: pending.chat_id, name: pending.chat_name },
            reason: pending.reason || 'assistant requested'
          })
        }
        return session
      } catch (error) {
        console.error('[voice] could not start the call', error)
        clearTimer()
        commit('setStatus', 'error')
        commit('setError', error)
        $storex.ui.addNotification({
          text: `Could not start the voice call: ${error.message || error}`,
          type: 'error'
        })
        return null
      }
    },

    /**
     * Open the codx-junior assistant: a per-project chat that is always the
     * same conversation, so "Alexa" remembers the workspace context across
     * calls without mixing the assistant into a task chat.
     *
     * Invoked by the global microphone in the top bar. It starts the call
     * immediately (no setup step); the existing setup panel remains the entry
     * point for voice calls attached to a specific chat.
     */
    async openAssistant({ dispatch, commit }) {
      const project = $storex.projects.activeProject
      if (!project) {
        $storex.ui.addNotification({
          text: 'Open a project before talking to the assistant.',
          type: 'warning'
        })
        return null
      }
      const name = 'codx-junior assistant'
      if (!($storex.chats.allChats || []).length) {
        try {
          await $storex.chats.loadChats()
        } catch (error) {
          console.warn('[voice] could not load chats for the assistant', error)
        }
      }
      let chat = ($storex.chats.allChats || []).find(candidate =>
        (candidate.name || '').toLowerCase() === name &&
        (candidate.board || '') === 'codx-junior'
      )
      if (!chat) {
        try {
          chat = await $storex.chats.createNewChat({
            name,
            description:
              'Voice assistant conversation: projects, tasks, settings and support.',
            mode: 'chat',
            board: 'codx-junior',
            column: 'assistant',
            profiles: [],
            meta_data: { assistant: true }
          })
        } catch (error) {
          commit('setError', error)
          $storex.ui.addNotification({
            text: `Could not open the assistant: ${error.message || error}`,
            type: 'error'
          })
          return null
        }
      }
      if (!chat?.id) return null
      try {
        await $storex.chats.loadChat({
          id: chat.id,
          owner_project_id: chat.owner_project_id
        })
        $storex.ui.openChat(chat)
      } catch (error) {
        console.warn('[voice] could not open the assistant chat', error)
      }
      return dispatch('startCall', { chat })
    },

    /** Start a call in a brand new chat (from scratch). */
    async startNewConversation({ dispatch, commit }) {
      try {
        const stamp = new Date().toLocaleString()
        const chat = await $storex.chats.createNewChat({
          name: `codx-junior assistant ${stamp}`,
          description: 'Voice assistant conversation.',
          mode: 'chat',
          profiles: []
        })
        if (!chat?.id) throw new Error('could not create the chat')
        await $storex.chats.setActiveChat(chat)
        return await dispatch('startCall', { chat })
      } catch (error) {
        commit('setStatus', 'error')
        commit('setError', error)
        $storex.ui.addNotification({
          text: `Could not create a voice conversation: ${error.message || error}`,
          type: 'error'
        })
        return null
      }
    },

    /** Resume a call listed in the setup panel. */
    async resumeSession({ state, commit, dispatch }, session) {
      if (!session?.session_id || !session?.chat_id) return
      // Another call may be running: the user explicitly chose this session,
      // so end the current one instead of silently moving it.
      if (
        state.session?.status === 'active' &&
        state.session.session_id !== session.session_id
      ) {
        await dispatch('endCall', {
          reason: 'another voice session was resumed',
          announce: false,
          keepOpen: true
        })
      }
      // Keep the language stored on the session being resumed.
      if (session.language) {
        commit('setLanguage', session.language)
        commit('setLanguageManual', true)
      }
      if (session.meta?.profile) commit('setProfile', session.meta.profile)
      try {
        await $storex.chats.loadChat({
          id: session.chat_id,
          owner_project_id: session.owner_project_id
        })
      } catch (error) {
        console.warn('[voice] could not load the resumed chat', error)
      }
      return dispatch('startCall', {
        chat: { id: session.chat_id },
        sessionId: session.session_id
      })
    },

    /**
     * Request microphone permission once at call start.
     *
     * SpeechRecognition asks for it implicitly, but the barge-in monitor uses
     * getUserMedia later (while the assistant speaks), where a first-time
     * permission prompt would be both surprising and possibly blocked.
     */
    async primeMicrophone({ state }) {
      if (!state.support.speechRecognition) return
      if (!navigator.mediaDevices?.getUserMedia) return
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: true,
          video: false
        })
        stream.getTracks().forEach(track => track.stop())
      } catch (error) {
        // The capture path reports the real permission error.
      }
    },

    /**
     * Start (or resume) microphone capture.
     *
     * `background` keeps the microphone open while the assistant is THINKING
     * without changing the visible status: a human can interrupt a pause
     * before the first token, and the model must yield immediately.
     */
    async startListening({ state, commit, dispatch }, { background = false } = {}) {
      if (!state.session || state.session.status !== 'active') return
      if (state.muted) {
        commit('setStatus', 'idle')
        return
      }
      if (['transcribing', 'speaking', 'switching', 'connecting'].includes(state.status)) {
        return
      }
      if (state.status === 'thinking' && !background) return
      const support = state.support?.speechRecognition
        ? state.support
        : detectVoiceSupport(window, navigator)
      commit('setSupport', support)
      const serverStt = Boolean(state.capabilities?.transcription?.available)
      const canCapture =
        support.speechRecognition ||
        (support.microphone && support.mediaRecorder && serverStt)
      if (!canCapture) {
        commit('setStatus', 'idle')
        commit(
          'setError',
          serverStt || support.mediaRecorder
            ? 'Voice input is not available in this browser. You can type your instructions below.'
            : 'Voice input needs a microphone and SpeechRecognition, or a configured server transcription backend. You can type below.'
        )
        return
      }

      if (!capture) {
        capture = createVoiceCapture({
          language: state.language,
          serverTranscribe: serverStt
            ? async blob => {
                const startedAt = Date.now()
                const response = await $storex.api.voice.transcribe(blob, state.language)
                // Sent with the next turn: only this path pays server STT.
                lastTranscribeMs = Date.now() - startedAt
                return response?.text || ''
              }
            : null,
          onFinal: text => dispatch('handleFinalTranscript', text),
          onInterim: text => commit('setInterim', text),
          onLevel: level => commit('setLevel', level),
          onError: error => dispatch('handleCaptureError', error),
          onStateChange: captureState => {
            if (captureState === 'transcribing') commit('setStatus', 'transcribing')
          }
        })
        commit('setCaptureMode', capture.getMode())
      }
      commit('setError', null)
      if (!background && state.status !== 'thinking') {
        commit('setStatus', 'listening')
      }
      try {
        await capture.start()
      } catch (error) {
        dispatch('handleCaptureError', error)
      }
    },

    async stopListening({ state, commit }, { flush = false } = {}) {
      if (capture) {
        try { capture.pause({ flush }) } catch (error) { /* already paused */ }
      }
      commit('setInterim', '')
      commit('setLevel', 0)
      if (state.status === 'listening') commit('setStatus', 'idle')
    },

    /**
     * Record a VOICE NOTE with the assistant.
     *
     * The composer's mic calls this instead of opening its own MediaRecorder: the
     * assistant owns the microphone and the speech-to-text backend, so a note is
     * recorded by the same assistant that writes its script
     * (`utils/voice/note.js`) and produces the TWO attachments the model needs —
     * the script and the audio.
     *
     * No call is started and no turn is sent: a note is captured silently for the
     * chat in front of the user, and the composer uploads the files it produced.
     */
    async startVoiceNote({ state, commit, dispatch }, { chat = null } = {}) {
      if (state.note.active) return { started: false, reason: 'already-recording' }
      if (!state.capabilities) await dispatch('loadCapabilities')
      const transcription = Boolean(state.capabilities?.transcription?.available)
      if (!transcription) {
        // The audio can still be attached, but nobody writes the script: say it
        // now instead of after the note has been taken.
        $storex.ui.addNotification({
          text: 'Voice notes will be attached without a script: the assistant has no speech-to-text backend configured.',
          type: 'warning'
        })
      }
      disposeNoteRecorder()
      const target = chat || $storex.chats.activeChat
      if (target?.id) {
        commit('setSetupChatId', target.id)
        commit('setChatId', target.id)
      }
      noteRecorder = createVoiceNoteRecorder({
        language: state.language,
        serverTranscribe: transcription
          ? async blob => {
              const response = await $storex.api.voice.transcribe(blob, state.language)
              return response?.text || ''
            }
          : null,
        maxSeconds: state.note.maxSeconds,
        onLevel: level => commit('setNote', { level }),
        onTick: seconds => commit('setNote', { seconds }),
        onStateChange: status => commit('setNote', { status }),
        onError: error => dispatch('handleNoteError', error)
      })
      commit('setError', null)
      commit('setNote', { active: true, status: 'recording', seconds: 0, level: 0 })
      try {
        await noteRecorder.start()
      } catch (error) {
        dispatch('handleNoteError', error)
        return { started: false, reason: 'capture-failed' }
      }
      return { started: true }
    },

    /**
     * Close the note and hand its files back to the composer.
     *
     * @return {Promise<{cancelled: boolean, transcript: string, seconds: number,
     *   files: File[]}>} `files` holds the script and the audio, in that order.
     */
    async stopVoiceNote({ commit, dispatch }, { cancel = false } = {}) {
      const recorder = noteRecorder
      noteRecorder = null
      commit('setNote', { active: false })
      if (!recorder) {
        commit('resetNote')
        return { cancelled: true, audio: null, transcript: '', seconds: 0, files: [] }
      }
      let result
      try {
        result = await recorder.stop({ cancel })
      } catch (error) {
        dispatch('handleNoteError', error)
        result = { cancelled: true, audio: null, transcript: '', seconds: 0, files: [] }
      } finally {
        commit('resetNote')
      }
      if (cancel) return result
      if (!result.files?.length) {
        $storex.ui.addNotification({
          text: 'The voice note was empty: nothing was attached',
          type: 'warning'
        })
        return result
      }
      if (!result.transcript) {
        $storex.ui.addNotification({
          text: 'The voice note was attached, but the assistant could not write its script',
          type: 'warning'
        })
      }
      return result
    },

    /** A note failure never leaves the microphone open. */
    handleNoteError({ commit }, error) {
      const message = error?.message || String(error)
      console.warn('[voice] note error', error)
      disposeNoteRecorder()
      commit('resetNote')
      commit('setError', message)
      $storex.ui.addNotification({ text: message, type: 'error' })
    },

    /**
     * Mute/unmute the USER's microphone.
     *
     * Only the microphone side of the call changes: the capture stops, the
     * barge-in monitors are never started and no turn comes from voice. The
     * assistant keeps working — it keeps thinking, it keeps streaming and it
     * keeps speaking its answer — because the assistant's audio output is not
     * the microphone. Stopping the assistant is `stopAssistant`.
     */
    async toggleMute({ state, commit, dispatch }) {
      const muted = !state.muted
      const plan = mutePlan({
        muted,
        status: state.status,
        sessionStatus: state.session?.status || 'idle'
      })
      commit('setMuted', muted)
      commit('setError', null)
      if (plan.restoreVolume) {
        // Nothing is listening anymore: leave the output at its normal volume.
        if (noiseDucker) noiseDucker.restore()
        commit('setDucked', false)
      }
      // A mute press NEVER touches the answer: `plan.stopPlayback` and
      // `plan.cancelTurn` are always false, so the player, the speech queue and
      // the live turn stay exactly as they are (utils/voice/mute.js).
      if (plan.pauseCapture) {
        if (!plan.monitorBargeIn) stopBargeMonitor({ gentle: plan.assistantBusy })
        // `flush` keeps whatever the capture had already recognized.
        await dispatch('stopListening', { flush: plan.keepPendingTranscript })
        if (state.status === 'listening') commit('setStatus', 'idle')
        return null
      }
      if (plan.monitorBargeIn && state.status === 'speaking') dispatch('startBargeMonitor')
      await dispatch('startListening', { background: state.status === 'thinking' })
      if (plan.flushDeferred) await dispatch('flushDeferredUtterances')
      return null
    },

    async retryMicrophone({ commit, dispatch }) {
      commit('setMuted', false)
      commit('setError', null)
      disposeCapture()
      commit('setCaptureMode', null)
      await dispatch('startListening')
    },

    handleCaptureError({ commit, state }, error) {
      const message = error?.message || String(error)
      console.warn('[voice] capture error', error)
      commit('setStatus', state.session?.status === 'active' ? 'error' : 'idle')
      commit('setError', message)
      $storex.ui.addNotification({ text: message, type: 'error' })
      if (capture) {
        try { capture.stop() } catch (stopError) { /* already stopped */ }
        capture = null
      }
    },

    /** Final transcript: command, or a normal chat message. */
    async handleFinalTranscript({ state, commit, dispatch }, text) {
      let value = String(text || '').trim()
      if (!value) return
      if (!state.session || state.session.status !== 'active') return
      if (['transcribing', 'switching'].includes(state.status)) return

      // Nothing the user already said is ever thrown away. With the microphone
      // muted the words go to the deferred queue and are delivered when the
      // live turn is over: a mute press must not cancel the answer nor cut its
      // audio (utils/voice/mute.js).
      const mode = flushingDeferred
        ? 'immediate'
        : utteranceMode({
            muted: state.muted,
            responding: state.responding,
            status: state.status
          })
      if (mode === 'deferred') {
        commit('setDeferredCount', deferredUtterances.push(value))
        return null
      }

      // Barge-in: the detector heard the first words before the assistant
      // stopped. Prepend them so the user's sentence is complete.
      const seed = takeBargeSeed()
      if (seed && !value.toLowerCase().startsWith(seed.toLowerCase())) {
        value = `${seed} ${value}`.trim()
      }

      // "Stop" interrupts the assistant, it does not hang up: the call keeps
      // running with the microphone the user has.
      if (parseStopCommand(value)) {
        return dispatch('stopAssistant')
      }
      if (parseEndCommand(value)) {
        await dispatch('interruptTurn', {
          reason: 'stopped',
          startListening: false
        })
        return dispatch('endCall', { reason: 'voice command', announce: true })
      }
      const command = parseSwitchCommand(value)
      if (command.matched) {
        if (state.responding || ['thinking', 'speaking'].includes(state.status)) {
          await dispatch('interruptTurn', {
            reason: 'user_spoke',
            startListening: false
          })
        }
        const handled = await dispatch('switchByQuery', command.query)
        if (handled !== false) return handled
        // No chat matches the name: it may be a normal instruction ("switch
        // to the develop branch"), so let the conversation answer it.
      }
      return dispatch('sendTranscript', value)
    },

    /**
     * Deliver the utterances kept while the microphone was muted.
     *
     * Only runs when no turn is live: the words wait for the end of the answer
     * instead of cancelling it, which is exactly the contract of a mute press.
     */
    async flushDeferredUtterances({ state, commit, dispatch }) {
      if (flushingDeferred) return null
      if (!deferredUtterances.size()) return null
      if (!state.session || state.session.status !== 'active') return null
      // A live turn keeps the words: flushing now would be a barge-in.
      if (state.responding || isAssistantBusy(state.status)) return null
      flushingDeferred = true
      const items = deferredUtterances.takeAll()
      commit('setDeferredCount', deferredUtterances.size())
      const text = items.join(' ').trim()
      if (!text) {
        flushingDeferred = false
        return null
      }
      try {
        return await dispatch('handleFinalTranscript', text)
      } catch (error) {
        // Not delivered: keep the text for the next attempt.
        items.forEach(item => deferredUtterances.push(item))
        commit('setDeferredCount', deferredUtterances.size())
        throw error
      } finally {
        flushingDeferred = false
      }
    },

    /** Resolve a spoken chat name and switch the call. */
    async switchByQuery({ state, dispatch, commit }, query) {
      const chats = $storex.chats.allChats || []
      if (!chats.length) await dispatch('loadSwitchChats')
      const result = resolveChatQuery($storex.chats.allChats || [], query)
      if (result.ambiguous) {
        const names = result.candidates.slice(0, 4).map(chat => `“${chat.name}”`).join(', ')
        await dispatch('announce', `I found more than one match: ${names}. Please say the full chat name.`)
        return
      }
      const target = result.chat
      if (!target?.id) {
        // Let the caller fall back to the normal chat pipeline; the assistant
        // may still resolve the destination with the voice_switch_chat tool or
        // answer a different "switch ..." instruction.
        return false
      }
      if (target.id === state.chatId) {
        await dispatch('announce', `We are already in “${target.name}”.`)
        return true
      }
      await dispatch('switchToChat', { chat: target, reason: `voice command: ${query}` })
      return true
    },

    /** Move the call to another chat; backend stores and announces the move. */
    async switchToChat({ state, commit, dispatch }, { chat, reason = '' } = {}) {
      if (!state.session || state.session.status !== 'active') return
      if (!chat?.id) return
      // A running answer is stopped exactly like a barge-in: the partial stays
      // in the old chat and the call moves on.
      if (state.responding || ['thinking', 'speaking'].includes(state.status)) {
        await dispatch('interruptTurn', {
          reason: 'user_spoke',
          startListening: false
        })
      }
      if (state.status === 'transcribing') {
        commit('setError', 'Wait for the current answer before switching chats.')
        $storex.ui.addNotification({
          text: 'Wait for the current answer before switching chats.',
          type: 'warning'
        })
        return null
      }
      if (chat.id === state.chatId) {
        return dispatch('announce', `We are already in “${chat.name || 'this chat'}”.`)
      }
      await dispatch('stopProgressNarration')
      commit('setSwitching', true)
      commit('setStatus', 'switching')
      commit('setError', null)
      disposePlayer()
      await dispatch('stopListening')
      try {
        const response = await $storex.api.voice.switchSession(
          state.session.session_id,
          {
            chat_id: chat.id,
            reason,
            requested_by: 'user',
            announce: true
          }
        )
        commit('setSession', response.session)
        commit('setChatId', response.session.chat_id)
        commit('setPendingSwitch', null)
        commit('setInterim', '')
        // The destination chat brings its own active profile; a call resumed
        // there must talk as that profile, not as the previous chat's one.
        commit('setProfile', response.chat?.profiles?.[0] || '')
        // Open the destination chat so the transcript follows the call.
        try {
          await $storex.chats.loadChat({
            id: response.session.chat_id,
            owner_project_id: response.session.owner_project_id
          })
          $storex.ui.openChat(
            response.chat || {
              id: response.session.chat_id,
              name: response.session.title
            }
          )
        } catch (openError) {
          console.warn('[voice] could not open the destination chat', openError)
        }
        commit('setSwitching', false)
        await dispatch('announce', response.notice || `Switching to “${chat.name || 'the new chat'}”.`)
        return response
      } catch (error) {
        console.error('[voice] could not switch the call', error)
        commit('setSwitching', false)
        commit('setError', error)
        commit('setStatus', 'listening')
        await dispatch('announce', `I could not switch the conversation: ${error.message || error}`)
        await dispatch('startListening')
        return null
      }
    },

    /** Speak one short progress phrase without changing the call status. */
    async speakProgress({ state }, text) {
      if (!state.narrateProgress) return
      return speakShortPhrase(state, text)
    },

    /**
     * New conversational turn of the filler gate: at most one filler from now
     * on, and the phrase of the previous turn will not be repeated.
     */
    async beginFillerTurn({ commit, dispatch }) {
      const scheduler = ensureFillerScheduler({ commit, dispatch })
      commit('setFillerText', '')
      return scheduler.nextTurn()
    },

    /**
     * Ask for the phrase of one moment (greeting, thinking, action, resume).
     *
     * The gate decides if it is heard: only when the real answer takes longer
     * than ~400 ms and at most once per turn.
     */
    async requestFiller({ state, commit, dispatch }, { moment = 'thinking', turnId = null } = {}) {
      if (!state.fillers?.enabled) return null
      const scheduler = ensureFillerScheduler({ commit, dispatch })
      const phrase = pickFiller({
        moment,
        language: state.language,
        settings: state.fillers,
        lastText: scheduler.lastText
      })
      if (!phrase) return null
      const scheduled = scheduler.request({
        moment,
        phrase,
        turnId: turnId === null || turnId === undefined ? scheduler.turnId : turnId
      })
      return scheduled ? phrase : null
    },

    /** The real answer arrived: drop a filler that is still waiting. */
    async fillerAnswerReady({ commit }) {
      commit('setFillerText', '')
      if (!fillerScheduler) return false
      return fillerScheduler.answerReady()
    },

    /** Barge-in / hang up: cancel the filler immediately, never replay it. */
    async stopFillers({ commit }) {
      commit('setFillerText', '')
      if (!fillerScheduler) return false
      fillerScheduler.interrupt()
      return true
    },

    /**
     * Speak one short conversational filler.
     *
     * It never queues in front of the real answer: when the answer already
     * started, the phrase is dropped instead of delaying it.
     */
    async speakFiller({ state }, text) {
      const value = String(text || '').trim()
      if (!value) return
      if (!state.fillers?.enabled) return
      if (state.status === 'speaking' || speechQueue.length || speechWorker) return
      await speakShortPhrase(state, value)
    },

    /** Save the editable filler lists (call settings) and apply them now. */
    async saveFillers({ commit, dispatch }, settings) {
      const normalized = saveFillerSettings(settings)
      commit('setFillers', normalized)
      if (!normalized.enabled) await dispatch('stopFillers')
      return normalized
    },

    /** Turn every filler on/off from the call menu. */
    async toggleFillers({ state, commit, dispatch }) {
      const current = normalizeFillerSettings(state.fillers)
      const normalized = saveFillerSettings({ ...current, enabled: !current.enabled })
      commit('setFillers', normalized)
      if (!normalized.enabled) await dispatch('stopFillers')
      return normalized.enabled
    },

    /**
     * Narrate thinking/tool progress for the current turn.
     *
     * Reads the streamed tool events of the assistant message and speaks a
     * short phrase with a conservative throttle (see utils/voice/progress.js).
     */
    async startProgressNarration({ state, commit, dispatch }, { chatId, userMessageId } = {}) {
      await dispatch('stopProgressNarration')
      if (!chatId || !userMessageId || !state.narrateProgress) return
      const canSpeak =
        state.support.speechSynthesis ||
        state.capabilities?.synthesis?.available
      if (!canSpeak) return
      progressState = {
        chatId,
        userMessageId,
        startedAt: Date.now(),
        lastSpokenAt: 0,
        count: 0,
        announcedToolKeys: [],
        speaking: false
      }
      progressTimer = setInterval(async () => {
        const current = progressState
        if (!current || state.status !== 'thinking' || current.speaking) return
        if (!state.narrateProgress) return
        const chat = $storex.chats.chats?.[current.chatId]
        if (!chat) return
        const plan = nextProgressPlan({
          messages: chat.messages,
          userMessageId: current.userMessageId,
          announcedToolKeys: current.announcedToolKeys,
          startedAt: current.startedAt,
          lastSpokenAt: current.lastSpokenAt,
          count: current.count
        })
        if (!plan) return
        current.count += 1
        current.lastSpokenAt = Date.now()
        current.announcedToolKeys = [
          ...new Set([...current.announcedToolKeys, ...(plan.keys || [])])
        ]
        current.speaking = true
        commit('setProgressText', plan.text)
        try {
          await dispatch('speakProgress', plan.text)
        } finally {
          if (progressState === current) current.speaking = false
        }
      }, 1000)
    },

    async stopProgressNarration({ commit }) {
      if (progressTimer) clearInterval(progressTimer)
      progressTimer = null
      progressState = null
      stopProgressAudio()
      progressPlayer = null
      commit('setProgressText', '')
    },

    async toggleNarration({ state, commit, dispatch }) {
      commit('setNarrateProgress', !state.narrateProgress)
      if (!state.narrateProgress) await dispatch('stopProgressNarration')
    },

    /**
     * Watch the microphone while the assistant speaks. A sustained voice above
     * the threshold is a barge-in: stop the answer and start listening again.
     */
    async startBargeMonitor({ state, commit, dispatch }) {
      if (state.status !== 'speaking') return
      // A muted microphone is never monitored: background noise must not cut or
      // interrupt the conversation (and must not start a turn).
      if (!micMonitoringAllowed({ muted: state.muted, sessionStatus: state.session?.status })) return
      const canListen =
        state.support.speechRecognition ||
        (state.support.microphone &&
          state.support.mediaRecorder &&
          state.capabilities?.transcription?.available)
      if (!canListen) return
      stopBargeMonitor()
      bargeTriggered = false
      bargeArmedAt = Date.now()
      // Give the normal recognizer a moment to release the device before the
      // barge detector asks for it.
      await new Promise(resolve => setTimeout(resolve, 60))
      if (state.status !== 'speaking' || bargeTriggered) return
      // Prefer the speech recognizer: it is the engine that already works for
      // this user, and it does not depend on a second microphone stream (which
      // can be refused while SpeechRecognition holds the device).
      // Both detectors run together, always. The recognizer understands words
      // (it hands over the seed of the user's sentence) but it is unreliable
      // while TTS plays — it mostly transcribes the assistant itself — so
      // making it the only way to interrupt is what made the call impossible to
      // cut. The gated microphone level guarantees the answer can be stopped.
      const withRecognition =
        state.support.speechRecognition &&
        startBargeRecognition({ state, commit, dispatch })
      await startLevelBargeMonitor({ state, commit, dispatch })
      if (withRecognition) console.debug('[voice] barge-in: recognition + gated level')
    },

    async handleBargeIn({ state, commit, dispatch }, { heard = '' } = {}) {
      if (state.muted) return
      if (state.status !== 'speaking' && !state.responding) return
      // Real user speech (not noise): restore the normal volume and hand over.
      if (noiseDucker) noiseDucker.speech()
      // The detector already heard the beginning of the user's sentence; the
      // capture that starts next completes it.
      setBargeSeed(heard)
      await dispatch('interruptTurn', {
        reason: 'barge_in',
        startListening: false
      })
      commit('setInterim', String(heard || '').trim())
      commit('setStatus', 'listening')
      commit('setError', null)
      // Let the barge recognizer release the microphone before the normal
      // capture starts again (otherwise the two engines race for the device).
      await new Promise(resolve => setTimeout(resolve, 120))
      await dispatch('startListening')
    },

    /** Speak a short system phrase without treating it as an AI turn. */
    async announce({ state, commit, dispatch }, text) {
      const value = String(text || '').trim()
      if (!value) return
      if (state.session?.status === 'active') {
        await dispatch('stopListening')
      }
      await dispatch('speak', { text: value, allowBargeIn: false })
    },

    /** Speak an assistant answer (browser or server voice) with captions. */
    async speak({ state, commit, dispatch }, { text, force = false, allowBargeIn = true } = {}) {
      const value = String(text || '').trim()
      if (!value) return
      if (!force && state.session?.status !== 'active') return
      const canSpeak =
        state.support.speechSynthesis ||
        state.capabilities?.synthesis?.available
      if (!canSpeak) {
        commit('setError', 'Voice output is not available; the answer is in the chat.')
        if (state.session?.status === 'active') {
          if (!state.muted) {
            commit('setStatus', 'listening')
            await dispatch('startListening')
          } else {
            commit('setStatus', 'idle')
          }
        }
        return
      }
      const preview = speechPreview(value)
      if (!preview) return
      // An explicit announcement/replay owns the audio: drop any sentence still
      // queued from the live answer.
      clearSpeechQueue()
      turnSettled = true
      // Never keep the normal recognizer running while the barge detector
      // starts its own: two SpeechRecognition instances fight for the mic.
      await dispatch('stopListening')
      const speechToken = ++speechGeneration
      currentSpeechText = preview
      currentSentenceText = preview
      const currentPlayer = ensurePlayer()
      commit('setStatus', 'speaking')
      commit('setSpeakingText', preview)
      if (allowBargeIn && !state.muted) {
        // Fire and forget: opening the monitor must never delay the answer.
        dispatch('startBargeMonitor')
      }
      try {
        const serverAudio =
          state.useServerVoice && state.capabilities?.synthesis?.available
            ? async speech => {
                const blob = await $storex.api.voice.speech({
                  text: speech,
                  language: state.language,
                  speed: 1
                })
                return blob
              }
            : null
        await currentPlayer.speak(preview, {
          language: state.language,
          serverAudio
        })
      } catch (error) {
        console.warn('[voice] could not speak', error)
        commit('setError', `Voice output failed: ${error.message || error}`)
        $storex.ui.addNotification({
          text: 'The assistant answer could not be spoken; read it in the chat.',
          type: 'warning'
        })
      } finally {
        stopBargeMonitor()
        if (speechToken === speechGeneration) {
          currentSpeechText = ''
          // The announcement is over: the caption line must not keep its words.
          commit('setSpeakingText', '')
        }
        if (speechToken !== speechGeneration) return
        if (state.session?.status === 'active' && !state.muted) {
          commit('setStatus', 'listening')
          await dispatch('startListening')
        } else if (state.session?.status === 'active') {
          commit('setStatus', 'idle')
        }
      }
    },

    /**
     * Stop the assistant's live turn and keep the call open.
     *
     * This is the "stop" intent (voice command or the Stop button): the
     * in-flight generation is cancelled and the partial answer marked as
     * interrupted, exactly like a barge-in, but nothing hangs up. Only
     * `endCall` ends the call.
     */
    async stopAssistant({ state, commit, dispatch }) {
      const wasWorking =
        state.responding || ['thinking', 'speaking', 'transcribing'].includes(state.status)
      if (wasWorking) {
        await dispatch('interruptTurn', { reason: 'stopped', startListening: false })
      } else {
        // Nothing generating: make sure no queued sentence or filler survives.
        speechGeneration++
        dispatch('stopFillers')
        await dispatch('stopProgressNarration')
        disposePlayer()
        player = null
      }
      commit('setInterim', '')
      if (state.session?.status !== 'active') return true
      // With the microphone muted the assistant simply parks in idle; it keeps
      // working as soon as there is a new instruction (typed or spoken).
      commit('setStatus', state.muted ? 'idle' : 'listening')
      // One short confirmation; `announce` restores listening on its own.
      dispatch('announce', callPhrase(state.language, 'stopped'))
      return true
    },

    async stopSpeaking({ state, commit, dispatch }) {
      // Stopping a live answer is the same intent as barge-in: the server must
      // stop generating and mark the partial message, not only silence it.
      if (state.responding) {
        return dispatch('interruptTurn', { reason: 'stopped' })
      }
      speechGeneration++
      dispatch('stopFillers')
      disposePlayer()
      player = null
      if (state.session?.status === 'active' && !state.muted) {
        commit('setStatus', 'listening')
        await dispatch('startListening')
      }
    },

    /** Post one spoken/typed instruction and wait for the answer. */
    /**
     * Post one spoken/typed utterance and start a fluent voice turn.
     *
     * This never waits for the whole answer: the server streams the assistant
     * message through `message-event`, `handleStreamingReply` speaks complete
     * sentences as they appear, and the microphone stays open while the model
     * is thinking so the user can take the turn back at any time.
     */
    async sendTranscript({ state, commit, dispatch }, text) {
      const value = String(text || '').trim()
      if (!value) return
      if (!state.session || state.session.status !== 'active') return
      if (state.status === 'transcribing' || state.status === 'switching') return
      const chat = $storex.chats.chats?.[state.chatId]
      if (!chat) {
        commit('setError', 'The call chat is not loaded')
        return
      }

      // If an answer is still being generated or spoken, the user just took
      // the turn: cancel it before starting the new one, exactly like barge-in.
      if (state.responding || ['thinking', 'speaking'].includes(state.status)) {
        await dispatch('interruptTurn', {
          reason: 'user_spoke',
          startListening: false
        })
      }

      disposePlayer()
      resetSpeechStream()
      turnSettled = false
      const turn = ++conversationTurn
      currentReplyMessage = null
      // The transcript is final here, so this is the instant the user stopped
      // talking: the honest start of `e2e` (utils/voice/turnTiming.js).
      const clientSttMs = lastTranscribeMs
      lastTranscribeMs = 0
      turnTimer.reset()
      turnTimer.mark('utterance_end')
      // A turn that starts right after an interruption opens with the short
      // "coming back" phrase instead of the thinking one.
      const wasInterrupted = Boolean(state.interrupted)
      commit('setResponding', true)
      commit('setInterrupted', false)
      commit('setSpokenText', '')
      // A new turn starts: the previous answer's caption is stale.
      commit('setSpeakingText', '')
      commit('setStatus', 'thinking')
      commit('setInterim', '')
      commit('setError', null)
      commit('setLevel', 0)

      // One filler per turn, spoken only if the real answer takes longer than
      // ~400 ms (see utils/voice/filler.js); the answer cancels it.
      const fillerTurn = await dispatch('beginFillerTurn')
      await dispatch('requestFiller', {
        moment: wasInterrupted ? 'resume' : 'thinking',
        turnId: fillerTurn
      })

      const userMessage = {
        role: 'user',
        content: value,
        doc_id: newMessageId(),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        user: $storex.api.user?.username,
        done: true,
        meta_data: {
          voice: {
            session_id: state.session.session_id,
            language: state.language,
            mode: 'conversation',
            source: 'voice'
          }
        }
      }

      try {
        await $storex.chats.addMessage({ chat, message: userMessage })
        $storex.chats.startChatProcessing({ chatId: chat.id })

        // Start the watcher BEFORE the request: the first streamed event may
        // arrive while the browser is still asking for microphone access.
        const controller = new AbortController()
        abortReplyWatch()
        replyWatchAbort = controller
        const watched = watchAssistantReply({
          store: $storex,
          chatId: chat.id,
          userMessageId: userMessage.doc_id,
          signal: controller.signal,
          onUpdate: reply =>
            dispatch('handleStreamingReply', { reply, turn })
        })
        // Which profile answers this turn: an inherently visual request is
        // handed to Canvas/Mockups/Slides so the artifact arrives as a message
        // in the transcript instead of being narrated (utils/voice/visual.js).
        const turnProfile = await dispatch('routeTurnProfile', { text: value })

        // The turn is about to be requested: the `tts_ttfa_ms` clock starts
        // here, so the server stages and this one are comparable.
        turnTimer.mark('reply_start')
        const requested = $storex.api.voice
          .reply(state.session.session_id, {
            user_message_id: userMessage.doc_id,
            text: value,
            language: state.language,
            profile:
              requestProfileFor({
                turnProfile,
                profile: state.profile,
                available: projectProfileList()
              }) || undefined,
            screen_path: window.location?.pathname || '',
            screen_title: document.title || '',
            client_stt_ms: clientSttMs || undefined
          })
          .then(() => {
            // Success: keep the race open. The watcher is the source of truth
            // for the streamed message and resolves when it is done.
            return new Promise(() => {})
          })

        // Keep the microphone open while the model thinks. The visible status
        // stays "thinking"; a final transcript cancels this turn. Do not await
        // it: a permission prompt must not delay the first streamed sentence.
        dispatch('startListening', { background: true })

        const reply = await Promise.race([watched, requested])
        if (turn !== conversationTurn) return null
        abortReplyWatch()
        await dispatch('handleConversationDone', { reply, turn })
        return reply
      } catch (error) {
        if (turn !== conversationTurn) return null
        if (error?.name === 'AbortError') return null
        console.error('[voice] conversation turn failed', error)
        abortReplyWatch()
        turnSettled = true
        commit('setResponding', false)
        commit('setError', error)
        const message = String(
          error?.response?.data?.detail || error?.message || error
        )
        if (state.session?.status === 'active') {
          commit('setStatus', 'error')
          await dispatch('announce', `Something went wrong: ${message}`)
          await dispatch('startListening')
        }
        return null
      }
    },

    /**
     * Feed one streamed assistant state into the sentence speaker.
     */
    handleStreamingReply({ state, commit, dispatch }, { reply, turn } = {}) {
      if (turn !== conversationTurn || !reply) return
      currentReplyMessage = reply
      commit('setLastReply', reply)
      if (!speechStream) resetSpeechStream()
      const chunks = speechStream.update(reply.content || '')
      if (chunks.length) {
        // The real answer is being spoken: a filler must never get in front.
        dispatch('fillerAnswerReady')
      } else if (hasRunningTool(reply)) {
        // The turn went straight into a long action: use the phrase of that
        // moment while the tool runs (only if nothing was said yet).
        dispatch('requestFiller', { moment: 'action' })
      }
      for (const chunk of chunks) {
        dispatch('enqueueSpeech', chunk)
      }
    },

    /**
     * Flush the last sentence and close the turn once playback drains.
     */
    async handleConversationDone({ state, commit, dispatch }, { reply, turn } = {}) {
      if (turn !== conversationTurn || !reply) return
      currentReplyMessage = reply
      turnSettled = true
      commit('setLastReply', reply)
      // The turn is over: the next one decides its own profile again.
      commit('setTurnProfile', '')
      commit('setResponding', false)
      dispatch('fillerAnswerReady')
      if (!speechStream) resetSpeechStream()
      const chunks = speechStream.finish(reply.content || '')
      for (const chunk of chunks) {
        dispatch('enqueueSpeech', chunk)
      }
      if (!speechQueue.length && !speechWorker) {
        await dispatch('finishSpeechTurn')
      }
      // The server recorded the pair already; refresh the call counters so the
      // recovery list and the compact call summary stay current.
      try {
        const sessionId = state.session?.session_id
        if (!sessionId) return
        const refreshed = await $storex.api.voice.getSession(sessionId)
        if (refreshed?.session && state.session?.session_id === refreshed.session.session_id) {
          commit('setSession', refreshed.session)
        }
      } catch (error) {
        console.warn('[voice] could not refresh the call session', error)
      }
    },

    /**
     * Queue one sentence for playback. The first sentence pauses the normal
     * recognizer and starts the barge-in monitor; later sentences append.
     */
    enqueueSpeech({ state, commit, dispatch }, text) {
      const value = String(text || '').trim()
      if (!value) return
      const canSpeak = Boolean(
        state.support.speechSynthesis ||
        state.capabilities?.synthesis?.available
      )
      // A muted microphone never silences the assistant: `speak` depends on the
      // session and the speech engine, never on `muted` (utils/voice/mute.js).
      const policy = callAudioPolicy({
        muted: state.muted,
        sessionStatus: state.session?.status,
        canSpeak
      })
      if (!policy.speak) return
      speechQueue.push(value)
      return dispatch('drainSpeechQueue')
    },

    /**
     * Speak the queued sentences sequentially. A new turn or a barge-in bumps
     * `speechQueueGeneration`, which makes the loop abandon its stale queue.
     */
    async drainSpeechQueue({ state, commit, dispatch }) {
      if (speechWorker) return
      speechWorker = true
      const generation = speechQueueGeneration
      const canSpeak = Boolean(
        state.support.speechSynthesis || state.capabilities?.synthesis?.available
      )
      const policy = callAudioPolicy({
        muted: state.muted,
        sessionStatus: state.session?.status,
        canSpeak
      })
      try {
        if (!speechQueue.length) return
        if (state.status !== 'speaking') {
          // Speaking is the assistant's own work: muting the microphone never
          // cancels it, only the barge-in monitor depends on the mic.
          if (policy.listen) await dispatch('stopListening')
          commit('setStatus', 'speaking')
          if (policy.monitorBargeIn) dispatch('startBargeMonitor')
        }
        // Sentences are HANDED to the player instead of awaited one by one. The
        // player keeps a continuous queue, so the next sentence is already in
        // the engine when the current one ends (no hole between them) and the
        // server voice of the next one was requested while this one played.
        // The batch is awaited before looking for more sentences, because a
        // sentence that arrives during playback must not sit in the queue.
        while (generation === speechQueueGeneration && state.session?.status === 'active') {
          const batched = []
          while (
            speechQueue.length &&
            generation === speechQueueGeneration &&
            state.session?.status === 'active'
          ) {
            const text = speechQueue.shift()
            recentSpeechText = `${recentSpeechText} ${text}`.trim().slice(-600)
            currentSpeechText = recentSpeechText
            currentSentenceText = text
            // Live caption: the newest words generated, updated as each sentence
            // is handed to the player (not when it finishes, which is what
            // `spokenText` reports).
            commit('setSpeakingText', recentSpeechText)
            const serverAudio =
              state.useServerVoice && state.capabilities?.synthesis?.available
                ? async speech => {
                    const blob = await $storex.api.voice.speech({
                      text: speech,
                      language: state.language,
                      speed: 1
                    })
                    return blob
                  }
                : null
            // First audio of the turn: `mark` keeps the first value, so a second
            // sentence cannot move it. The first sentence has nothing queued
            // ahead of it, so hand-over is the instant the audio starts (to
            // within a few milliseconds).
            turnTimer.mark('first_audio')
            batched.push(
              ensurePlayer()
                .enqueue(text, { language: state.language, serverAudio })
                .then(result => {
                  // `played: false` means a barge-in cancelled the sentence: it
                  // was never heard, so it must not be reported as spoken (the
                  // server needs the real cut-off point of the answer).
                  if (result?.played === false) return
                  spokenText = `${spokenText} ${text}`.trim()
                  commit('setSpokenText', spokenText)
                })
                .catch(error => {
                  console.warn('[voice] sentence playback failed', error)
                })
            )
          }
          if (!batched.length) break
          await Promise.all(batched)
        }
      } finally {
        speechWorker = null
        if (generation === speechQueueGeneration) {
          if (turnSettled && !speechQueue.length) {
            dispatch('finishSpeechTurn')
          }
        }
      }
    },

    /**
     * Restore listening after the answer has been fully spoken.
     */
    async finishSpeechTurn({ state, commit, dispatch }) {
      if (!turnSettled || speechWorker || speechQueue.length) return
      stopBargeMonitor()
      // The answer has been fully spoken: report what only the browser knows.
      turnTimer.mark('playback_end')
      reportTurnLatency(state)
      if (state.session?.status === 'active' && !state.muted) {
        commit('setStatus', 'listening')
        commit('setError', null)
        await dispatch('startListening')
      } else if (state.session?.status === 'active') {
        commit('setStatus', 'idle')
      }
      // The turn is over: deliver the words kept while the mic was muted.
      await dispatch('flushDeferredUtterances')
    },

    /**
     * Stop the live turn and tell the server where the user cut in.
     *
     * Barge-in is never "just stop the audio": the partial answer is marked as
     * interrupted in the chat and the next turn receives that marker, which is
     * what lets the profile rethink instead of repeating itself.
     */
    async interruptTurn({ state, commit, dispatch }, { reason = 'barge_in', startListening = true } = {}) {
      const session = state.session
      if (!session || session.status !== 'active') return
      const assistantId = currentReplyMessage?.doc_id || ''
      const spoken = spokenText || ''
      const wasActive =
        state.responding || ['thinking', 'speaking'].includes(state.status)

      conversationTurn++
      turnSettled = true
      abortReplyWatch()
      clearSpeechQueue()
      disposePlayer()
      dispatch('stopProgressNarration')
      // The user cut in: a filler that has not been spoken is dropped now.
      dispatch('stopFillers')
      commit('setResponding', false)
      if (wasActive) commit('setInterrupted', true)
      // A cut-in turn is still a measured turn: how far it got is the point.
      turnTimer.setInterrupted(true)
      reportTurnLatency(state)

      if (wasActive) {
        const payload = {
          message_id: assistantId || undefined,
          spoken_chars: spoken.length,
          spoken_text: spoken,
          reason
        }
        $storex.api.voice
          .interrupt(session.session_id, payload)
          .catch(error => console.warn('[voice] could not mark the interruption', error))
      }
      currentReplyMessage = null
      // An interrupted turn is over: forget its routed profile.
      commit('setTurnProfile', '')

      if (startListening) {
        commit('setStatus', 'listening')
        await dispatch('startListening')
      }
    },

    /** Typed fallback for browsers without a working microphone. */
    async sendTyped({ dispatch }, text) {
      return dispatch('sendTranscript', text)
    },

    /** Choose the role the assistant speaks as (applies from the next turn). */
    async setProfile({ commit }, profile) {
      commit('setProfile', profile)
      return true
    },

    /**
     * Decide which profile answers the next turn.
     *
     * A request that is inherently visual (a deck, a prototype, a board status,
     * a flow) is answered by `Slides`, `Mockups` or `Canvas`, so the artifact is
     * rendered as a message in the transcript instead of being narrated. The
     * choice only happens when that profile exists in the project (the server
     * rejects an unknown name) and never replaces a role the user pinned for
     * the call, unless the request itself is explicitly visual.
     *
     * @returns {string} profile of this turn, '' to keep the call's profile.
     */
    routeTurnProfile({ state, commit }, { text = '' } = {}) {
      const available = projectProfileList()
      const route = visualRoute({ text, profile: state.profile, available })
      commit('setTurnProfile', route?.profile || '')
      commit('setVisualRoute', route || null)
      return route?.profile || ''
    },

    async setLanguage({ commit, state, dispatch }, language) {
      const previous = state.language
      commit('setLanguage', language)
      commit('setLanguageManual', true)
      if (state.session?.status === 'active') {
        try {
          const response = await $storex.api.voice.setLanguage(
            state.session.session_id,
            language
          )
          if (response?.session) commit('setSession', response.session)
        } catch (error) {
          commit('setLanguage', previous)
          $storex.ui.addNotification({
            text: `Could not change the call language: ${error.message || error}`,
            type: 'error'
          })
          return false
        }
        if (state.status === 'speaking') {
          stopBargeMonitor()
          dispatch('startBargeMonitor')
        }
        if (capture) {
          disposeCapture()
          commit('setCaptureMode', null)
          await dispatch('startListening')
        }
      }
      return true
    },

    async toggleCaptions({ state, commit }) {
      commit('setCaptions', !state.captions)
    },

    async minimize({ commit }) {
      commit('setMinimized', true)
      commit('setOpen', false)
    },

    async restore({ state, commit, dispatch }) {
      commit('setMinimized', false)
      commit('setOpen', true)
      // Coming back to a call that was left in the background: one short
      // acknowledgement, never the phrase that was said before.
      if (state.session?.status === 'active' && state.fillers?.enabled) {
        const turnId = await dispatch('beginFillerTurn')
        await dispatch('requestFiller', { moment: 'resume', turnId })
      }
    },

    /** Close the panel; an active call keeps running in the floating pill. */
    close({ state, commit, dispatch }) {
      if (state.status === 'connecting' && state.session?.status !== 'active') {
        // Cancel the in-flight start; startCall ends the abandoned session.
        startAttempt++
        commit('setOpen', false)
        commit('setMinimized', false)
        commit('setStatus', 'idle')
        commit('setError', null)
        commit('setLanguageManual', false)
        return
      }
      if (state.session?.status === 'active') {
        commit('setMinimized', true)
        commit('setOpen', false)
        return
      }
      commit('setOpen', false)
      commit('setMinimized', false)
      commit('setStatus', 'idle')
      commit('setLanguageManual', false)
    },

    /** End the call, optionally reading a short goodbye. */
    async endCall({ state, commit, dispatch }, { reason = '', announce = false, keepOpen = false } = {}) {
      const session = state.session
      if (!session || session.status !== 'active') {
        startAttempt++
        clearTimer()
        commit('setOpen', keepOpen)
        commit('setMinimized', false)
        commit('setStatus', 'idle')
        commit('setLanguageManual', false)
        return
      }
      startAttempt++
      await dispatch('stopProgressNarration')
      await dispatch('stopFillers')
      if (state.responding) {
        await dispatch('interruptTurn', {
          reason: 'stopped',
          startListening: false
        })
      }
      conversationTurn++
      turnSettled = true
      abortReplyWatch()
      clearSpeechQueue()
      resetSpeechStream()
      commit('setResponding', false)
      commit('setInterrupted', false)
      disposeCapture()
      disposePlayer()
      player = null
      capture = null
      clearTimer()
      commit('setStatus', 'ended')
      commit('setLanguageManual', false)
      commit('setMuted', false)
      deferredUtterances.clear()
      commit('setDeferredCount', 0)
      commit('setInterim', '')
      commit('setLevel', 0)
      commit('setProfile', '')
      commit('setTurnProfile', '')
      commit('setVisualRoute', null)
      let response = null
      try {
        response = await $storex.api.voice.endSession(session.session_id, {
          reason,
          announce: true
        })
        if (response?.session) commit('setSession', response.session)
      } catch (error) {
        console.warn('[voice] could not end the call cleanly', error)
        $storex.ui.addNotification({
          text: `The call was stopped locally but the server did not acknowledge it: ${error.message || error}`,
          type: 'warning'
        })
      }
      if (announce) {
        try {
          const currentPlayer = createVoicePlayer()
          await currentPlayer.speak(callPhrase(state.language, 'ended'))
          currentPlayer.stop()
        } catch (error) {
          /* A missing voice engine must not keep the overlay open. */
        }
      }
      if (!keepOpen) {
        commit('setOpen', false)
        commit('setMinimized', false)
      }
      return response
    }
  }
)
