<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { API } from '@/api/api'
import { $storex } from '@/store'

/**
 * Optional project sandbox.
 *
 * A sandbox is a company coworking space with the project mounted plus a shared
 * desktop where the project can be run and tested. This wizard suggests a
 * desktop image from the project's stack (AI when configured, deterministic
 * fallback otherwise), lets the user leave notes/feedback, and creates the
 * space and the machine. It never creates anything without an explicit click.
 */
const props = defineProps({
  project: { type: Object, default: null },
  open: { type: Boolean, default: false }
})
const emit = defineEmits(['close', 'done'])

const step = ref('welcome')
const loading = ref(false)
const creating = ref(false)
const error = ref('')
const ai = ref({ configured: false })
const catalog = ref([])
const suggestion = ref(null)
const selectedId = ref('')
const customSelected = ref(false)
const notes = ref('')
const space = ref(null)
const session = ref(null)
const existing = ref(null)
const company = ref(null)
const customPrompt = ref('')

const projectName = computed(() => props.project?.project_name || 'project')

// A scaffolded custom definition is not a built image: the sandbox starts on
// the default desktop, so the space always has a machine to open.
const FALLBACK_DESKTOP_IMAGE = 'lscr.io/linuxserver/webtop:debian-kde'

const images = computed(() => {
  const seen = new Set()
  return catalog.value.filter((item) => {
    if (!item?.id || seen.has(item.id)) return false
    seen.add(item.id)
    return true
  }).slice(0, 24)
})
const selected = computed(() => images.value.find((item) => item.id === selectedId.value) || null)
const needsCustom = computed(() => customSelected.value || (!selected.value && Boolean(suggestion.value?.needs_custom)))
const aiReady = computed(() => ai.value?.configured === true)

/**
 * Resolve the company the sandbox space hangs from.
 *
 * A coworking space belongs to a company document, and the list is PROJECT
 * SCOPED (the API answers only the documents attached to the wizard's project).
 * It is read here — and not only on load — so the last step never bails out
 * silently: a missing document becomes a message the user can act on.
 */
async function resolveCompany() {
  const companies = await API.companies.list().catch(() => [])
  const list = Array.isArray(companies) ? companies : (companies?.companies || [])
  company.value = list.find((item) => item.is_default) || list[0] || null
  if (!company.value) {
    throw new Error(
      `No company workspace is available for ${projectName.value}. ` +
      'Create the project company (project menu → Company) and retry.'
    )
  }
  return company.value
}

function resetForProject() {
  step.value = 'welcome'
  catalog.value = []
  suggestion.value = null
  selectedId.value = ''
  customSelected.value = false
  notes.value = ''
  space.value = null
  session.value = null
  existing.value = null
  company.value = null
  customPrompt.value = ''
  error.value = ''
}

async function load() {
  if (!props.project?.project_id) return
  loading.value = true
  error.value = ''
  try {
    const status = await API.get('/api/setup/status').catch(() => null)
    ai.value = status?.ai || { configured: false }
    // The image catalog is project scoped: make the wizard's project active
    // before asking for it, including when the sandbox is offered at the end of
    // the installation wizard (before "Open workspace").
    if ($storex.projects.activeProject?.project_id !== props.project.project_id) {
      await $storex.projects.activeProjectChanged(props.project).catch(() => {})
    }
    const response = await API.computers.imageCatalog({ type: 'desktop' }).catch(() => null)
    catalog.value = response?.images || response?.items || response?.catalog || []
    // A missing company is reported, never a silent stop: `create()` resolves it
    // again on the last step and explains why when it cannot.
    try {
      const current = await resolveCompany()
      const spaces = await API.companies.spaces(current.id).catch(() => [])
      existing.value = (spaces || []).find((item) =>
        (item.project_ids || []).map(String).includes(String(props.project.project_id)) &&
        /sandbox/i.test(item.name || '')
      )
      if (existing.value) step.value = 'existing'
    } catch (companyEx) {
      error.value = companyEx?.message || 'Cannot read the company workspace.'
    }
  } catch (ex) {
    error.value = ex?.message || 'Cannot read the sandbox options.'
  } finally {
    loading.value = false
  }
}

async function suggest() {
  if (!aiReady.value) {
    error.value = 'Sandbox image suggestions need an AI model. Connect one in Settings → AI Models.'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const result = await API.post('/api/setup/sandbox/suggest', {
      project_id: props.project.project_id,
      catalog: images.value.map((item) => ({
        id: item.id,
        name: item.name,
        image: item.image,
        kind: item.kind,
        provider: item.provider,
        tags: item.tags,
        description: item.description
      })),
      notes: notes.value.trim() || null
    })
    suggestion.value = result || null
    selectedId.value = result?.image_id || ''
    customSelected.value = !selectedId.value
    step.value = 'image'
  } catch (ex) {
    error.value = ex?.response?.data?.detail || ex?.message || 'Cannot suggest an image.'
  } finally {
    loading.value = false
  }
}

function choose(imageId) {
  selectedId.value = imageId
  customSelected.value = !imageId
  error.value = ''
}

function nextFromImage() {
  if (!selected.value && !needsCustom.value && images.value.length) {
    error.value = 'Choose an image, or let the wizard suggest a custom one.'
    return
  }
  step.value = 'notes'
}

async function create() {
  creating.value = true
  error.value = ''
  try {
    // Never a silent no-op: the space hangs from the company document, so it is
    // resolved here again (the list can fail, or be empty, when the wizard
    // opens) and a missing one is reported on the button the user just pressed.
    const target = company.value || await resolveCompany()
    if ($storex.projects.activeProject?.project_id !== props.project.project_id) {
      await $storex.projects.activeProjectChanged(props.project)
    }
    const linked = (target.project_ids || []).map(String)
    if (!linked.includes(String(props.project.project_id))) {
      await API.companies.linkProject(target.id, {
        project_id: props.project.project_id
      }).catch(() => {})
    }
    space.value = await API.companies.createSpace(target.id, {
      name: `Sandbox — ${projectName.value}`,
      description: notes.value.trim() || `Sandbox for ${projectName.value}: run and test the project in a coworking desktop.`,
      project_ids: [props.project.project_id],
      icon: 'fa-solid fa-cube',
      color: '#6366f1'
    })
    // A sandbox always ends up with a machine to open: when no catalog image was
    // picked (the stack matched nothing) the project image is scaffolded instead
    // of leaving a space with nothing inside it.
    if (needsCustom.value || !selected.value) {
      const image = await API.computers.createCoworkingImage({
        name: `${projectName.value}-sandbox`,
        description: notes.value.trim() || `Sandbox image for ${projectName.value}`,
        source: 'dockerfile',
        base_image: 'lscr.io/linuxserver/webtop:ubuntu-kde',
        tags: ['sandbox', projectName.value],
        visibility: 'project',
        scaffold: true
      })
      customPrompt.value = image?.assistant_prompt || ''
      // The definition still has to be built: start the default desktop so the
      // sandbox has a machine now, and finish the image from CoWorking.
      session.value = await $storex.browsers.createSession({
        name: `Sandbox — ${projectName.value}`,
        description: notes.value.trim() || `Sandbox for ${projectName.value}`,
        kind: 'linux',
        image: FALLBACK_DESKTOP_IMAGE,
        image_provider: 'linuxserver',
        share_project: true,
        background: true
      })
    } else {
      const image = selected.value
      session.value = await $storex.browsers.createSession({
        name: `Sandbox — ${projectName.value}`,
        description: notes.value.trim() || `Sandbox for ${projectName.value}`,
        kind: image.kind === 'browser' ? 'browser' : 'linux',
        image: image.image,
        image_provider: image.provider || image.image_provider || null,
        share_project: true,
        background: true
      })
    }
    step.value = 'done'
  } catch (ex) {
    error.value = ex?.response?.data?.detail || ex?.message || 'Cannot create the sandbox.'
  } finally {
    creating.value = false
  }
}

function openCoworking() {
  $storex.ui.openApp('browser-sessions')
  emit('done', { space: space.value, session: session.value, existing: existing.value })
  emit('close')
}

function close() {
  emit('close')
}

watch(() => props.open, (value) => {
  if (value) {
    resetForProject()
    step.value = 'welcome'
    load()
  }
})
watch(() => props.project?.project_id, () => {
  if (props.open) {
    resetForProject()
    step.value = 'welcome'
    load()
  }
})
onMounted(() => { if (props.open) load() })
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-[140] flex items-start justify-center overflow-y-auto bg-base-100/90 p-2 backdrop-blur-sm sm:p-6">
    <div class="my-auto flex w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-base-300 bg-base-100 shadow-2xl">
      <header class="flex items-center gap-3 border-b border-base-300 px-4 py-3 sm:px-6">
        <div class="grid h-9 w-9 place-items-center rounded-xl bg-primary/10 text-primary">
          <i class="fa-solid fa-cube"></i>
        </div>
        <div class="min-w-0 flex-1">
          <h2 class="truncate text-base font-extrabold">Sandbox for {{ projectName }}</h2>
          <p class="truncate text-[11px] text-base-content/55">A coworking space to run and test the project.</p>
        </div>
        <button class="btn btn-ghost btn-xs btn-circle" aria-label="Close sandbox wizard" @click="close">
          <i class="fa-solid fa-xmark"></i>
        </button>
      </header>

      <div class="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
        <div v-if="error" class="alert alert-warning mb-4 py-2 text-xs">
          <i class="fa-solid fa-triangle-exclamation"></i><span>{{ error }}</span>
        </div>

        <div v-if="loading" class="flex items-center justify-center gap-2 py-10 text-sm text-base-content/60">
          <span class="loading loading-spinner loading-sm"></span> Reading the project…
        </div>

        <template v-else-if="step === 'welcome'">
          <div class="rounded-2xl border border-base-300 bg-base-200/30 p-4">
            <h3 class="text-lg font-extrabold">Run it before you trust it</h3>
            <p class="mt-2 text-sm leading-relaxed text-base-content/70">
              The sandbox is a coworking space with the project mounted in a shared
              desktop. Use it to install dependencies, run the test suite and try
              the app without changing your host.
            </p>
            <ul class="mt-3 space-y-2 text-sm">
              <li class="flex gap-2"><i class="fa-solid fa-image mt-1 text-primary"></i><span>The wizard suggests a desktop image from the project's files.</span></li>
              <li class="flex gap-2"><i class="fa-solid fa-pen mt-1 text-primary"></i><span>Leave notes or feedback at any step.</span></li>
              <li class="flex gap-2"><i class="fa-solid fa-folder-tree mt-1 text-primary"></i><span>It appears in CoWorking and can be opened again later.</span></li>
            </ul>
            <p v-if="!aiReady" class="mt-3 rounded-lg border border-warning/30 bg-warning/10 p-2 text-xs text-warning">
              Sandbox suggestions need an AI model. Connect one in Settings → AI Models, or create a sandbox later from CoWorking.
            </p>
          </div>
          <div class="mt-4 flex flex-wrap justify-end gap-2">
            <button class="btn btn-ghost btn-sm" @click="close">Not now</button>
            <button class="btn btn-primary btn-sm" :disabled="!aiReady" @click="suggest">
              Suggest an image <i class="fa-solid fa-arrow-right"></i>
            </button>
          </div>
        </template>

        <template v-else-if="step === 'image'">
          <div class="flex items-start gap-2 rounded-xl border border-primary/25 bg-primary/5 p-3">
            <i class="fa-solid fa-wand-magic-sparkles mt-0.5 text-primary"></i>
            <div class="min-w-0">
              <p class="text-xs font-semibold text-primary">{{ suggestion?.source === 'ai' ? 'AI suggestion' : 'Stack suggestion' }}</p>
              <p class="mt-0.5 text-sm text-base-content/75">{{ suggestion?.reason || 'Choose an image that includes the project toolchain.' }}</p>
            </div>
          </div>

          <div v-if="images.length" class="mt-4 grid gap-2 sm:grid-cols-2">
            <button
              v-for="image in images"
              :key="image.id"
              type="button"
              class="flex items-start gap-2 rounded-xl border p-3 text-left transition"
              :class="selectedId === image.id ? 'border-primary bg-primary/5' : 'border-base-300 hover:border-primary/40'"
              @click="choose(image.id)"
            >
              <i class="fa-solid fa-desktop mt-0.5 text-primary"></i>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-sm font-semibold">{{ image.name || image.id }}</span>
                <span class="block truncate text-[11px] text-base-content/50">{{ image.description || image.image }}</span>
                <span class="mt-1 block truncate text-[10px] text-base-content/40">kind: {{ image.kind || 'desktop' }}</span>
              </span>
              <i v-if="selectedId === image.id" class="fa-solid fa-circle-check text-primary"></i>
            </button>
          </div>

          <button
            type="button"
            class="mt-3 flex w-full items-start gap-3 rounded-xl border p-3 text-left transition"
            :class="!selectedId ? 'border-primary bg-primary/5' : 'border-base-300 hover:border-primary/40'"
            @click="choose('')"
          >
            <i class="fa-solid fa-hammer mt-0.5 text-warning"></i>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">None match — create a custom image</span>
              <span class="block text-[11px] text-base-content/50">The AI will scaffold a project-specific coworking image for you to finish.</span>
            </span>
            <i v-if="!selectedId" class="fa-solid fa-circle-check text-primary"></i>
          </button>

          <div class="mt-4 flex flex-wrap justify-end gap-2">
            <button class="btn btn-ghost btn-sm" @click="step = 'welcome'">Back</button>
            <button class="btn btn-primary btn-sm" @click="nextFromImage">Continue <i class="fa-solid fa-arrow-right"></i></button>
          </div>
        </template>

        <template v-else-if="step === 'notes'">
          <h3 class="text-lg font-extrabold">Anything the sandbox should know?</h3>
          <p class="mt-1 text-sm text-base-content/60">Optional notes or feedback: how to run the project, which tests matter, or what to install.</p>
          <textarea
            v-model="notes"
            class="textarea textarea-bordered mt-3 min-h-[140px] w-full text-sm"
            placeholder="Example: run `pnpm test`; the API needs Postgres; the app starts on port 3000…"
          ></textarea>
          <div class="mt-4 flex flex-wrap justify-end gap-2">
            <button class="btn btn-ghost btn-sm" @click="step = 'image'">Back</button>
            <button class="btn btn-ghost btn-sm" :disabled="loading" @click="suggest">
              Update suggestion
            </button>
            <button class="btn btn-primary btn-sm" :disabled="creating" @click="create">
              <span v-if="creating" class="loading loading-spinner loading-xs"></span>
              Create sandbox
            </button>
          </div>
        </template>

        <template v-else-if="step === 'existing'">
          <div class="rounded-2xl border border-success/30 bg-success/5 p-4">
            <h3 class="text-lg font-extrabold">This project already has a sandbox</h3>
            <p class="mt-1 text-sm text-base-content/70">{{ existing?.name }} · {{ existing?.description }}</p>
          </div>
          <div class="mt-4 flex justify-end gap-2">
            <button class="btn btn-ghost btn-sm" @click="close">Close</button>
            <button class="btn btn-primary btn-sm" @click="openCoworking">Open CoWorking <i class="fa-solid fa-arrow-right"></i></button>
          </div>
        </template>

        <template v-else>
          <div class="rounded-2xl border border-success/30 bg-success/5 p-4">
            <h3 class="text-lg font-extrabold">Sandbox ready</h3>
            <p class="mt-1 text-sm text-base-content/70">
              The coworking space exists and the sandbox is available in CoWorking.
              Open it to install dependencies, run the tests and try the app.
            </p>
            <p v-if="customPrompt" class="mt-3 rounded-xl border border-base-300 bg-base-100 p-3 text-xs text-base-content/70">
              The custom image definition was created. Ask the AI in CoWorking to finish it:
              <span class="mt-1 block font-mono text-[11px]">{{ customPrompt }}</span>
            </p>
            <p v-else-if="session" class="mt-3 text-xs text-base-content/60">
              The desktop is starting in the background. Open CoWorking to follow it.
            </p>
          </div>
          <div class="mt-4 flex justify-end gap-2">
            <button class="btn btn-ghost btn-sm" @click="close">Close</button>
            <button class="btn btn-primary btn-sm" @click="openCoworking">Open CoWorking <i class="fa-solid fa-arrow-right"></i></button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
