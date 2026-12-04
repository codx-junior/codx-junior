<script setup>
import { computed, ref } from 'vue'

/**
 * In-screen documentation for the project settings.
 *
 * It lives next to the settings form (right-hand panel) so a setting can be
 * understood without leaving the screen. The content is keyed by the settings
 * tab id and every entry documents the real behaviour of the field, not just
 * its name: which values are stored, what the runtime does with them and how
 * they interact with the other fields (the three dependency lists are the
 * clearest example of that).
 */
const props = defineProps({
  /** Active settings tab id (`general`, `git`, `ai`, ...). */
  tab: {
    type: String,
    default: 'general'
  }
})

const open = ref(true)

/** The same tab ids declared by the settings navigation. */
const TABS = {
  general: {
    label: 'General',
    intro: 'Identity of the project, where it lives on disk, its wiki and the projects it is linked to.',
    fields: [
      {
        name: 'project_name',
        title: 'Project name',
        help: 'Display name used by the menus, the boards and the `@` mentions of the project. It is also the name the other projects use to reference this one as a dependency.'
      },
      {
        name: 'project_icon',
        title: 'Project icon',
        help: 'Image shown in the project list and in the navigation: a URL or the path of a file inside the project. Use the folder button to pick the file from the project tree; a path is stored relative to the project, so the icon keeps working when the project folder moves. An empty value renders the cube icon.'
      },
      {
        name: 'project_path',
        title: 'Project path',
        help: 'Location of the code on disk. A relative value is resolved against the parent folder, an absolute value is used as is. The read-only line above the input shows the resolved absolute path and the control plane folder.'
      },
      {
        name: 'project_wiki',
        title: 'Generate wiki',
        help: 'Keeps a generated wiki for this project. When enabled the wiki is rebuilt in the background after the project has been quiet for a while.'
      },
      {
        name: 'project_wiki_path',
        title: 'Wiki path',
        help: 'Folder of the wiki inside the project. Empty means the default documentation folder.'
      },
      {
        name: 'project_dependencies',
        title: 'Dependencies',
        help: 'Comma separated project names searched together with this one. Their knowledge, wiki and files are added to every search, but this list alone grants no file access.'
      },
      {
        name: 'read_project_dependencies',
        title: 'Linked projects (read only)',
        help: 'Projects the AI and the file tools may read and search, but never modify.'
      },
      {
        name: 'read_write_project_dependencies',
        title: 'Linked projects (read and write)',
        help: 'Projects the AI may read, search and also write: file changes and git staging are allowed there.'
      }
    ],
    notes: [
      {
        title: 'How the three dependency lists differ',
        body:
          'Dependencies is the legacy search/RAG declaration: it only widens the search. ' +
          'The two linked-project lists are permissions: read only allows reading and searching, ' +
          'read and write allows editing files and staging git changes. A project linked only as a ' +
          'dependency stays searchable but is never opened by the file tools.'
      },
      {
        title: 'One project, one list',
        body:
          'A project can be in only one of the two permission lists. If a name is already granted ' +
          'read and write it is hidden from the read-only picker, and the other way round: remove it ' +
          'from the first list before adding it to the second.'
      },
      {
        title: 'Rules the pickers enforce',
        body:
          'A project cannot depend on itself and duplicates are rejected. Names are stored as a comma ' +
          'separated string, so they must match the project name exactly. An entry that no longer ' +
          'matches a known project is kept and flagged in yellow instead of being dropped silently, ' +
          'so a rename never removes a link without the user noticing.'
      },
      {
        title: 'Child and parent projects',
        body:
          'Projects nested inside this folder (a `.codx` control plane inside the tree) are discovered ' +
          'automatically and do not need to be listed. The projects that contain this one are resolved ' +
          'from their own control plane, so they are not declared here either.'
      }
    ]
  },
  git: {
    label: 'Git',
    intro: 'Commit identity, pull request branches, worktrees and repository credentials.',
    fields: [
      {
        name: 'project_branches',
        title: 'Branches',
        help: 'Branches the assistant works with for this project. Add one entry per branch; the first one is the default.'
      },
      {
        name: 'git_pr_branch_prefix',
        title: 'PR branch prefix',
        help: 'Prefix of the local pull-request branches. Empty uses the default `codx-junior/` prefix.'
      },
      {
        name: 'git_worktrees_path',
        title: 'Worktrees path',
        help: 'Folder where the isolated worktrees of the agent runs are created. Empty uses the sibling `<project>-worktrees` folder.'
      },
      {
        name: 'git_username / git_user_name / git_user_email',
        title: 'Commit identity',
        help: 'Author used for the commits created by the platform. When they are empty the global git settings below are used.'
      },
      {
        name: 'git_access_token',
        title: 'Access token',
        help: 'Token used to push and to talk to the remote. It is stored with the project and never returned by the API in clear text.'
      }
    ],
    notes: [
      {
        title: 'Global versus project git settings',
        body:
          'The author and email at the bottom of this tab are global. A project value always wins; the global one is the fallback for every project without its own identity.'
      }
    ]
  },
  ai: {
    label: 'AI Models',
    intro: 'Model used for each kind of task. An empty value inherits the default model of the provider.',
    fields: [
      {
        name: 'llm_model',
        title: 'Chat model',
        help: 'Model that answers the chats and drives the tools of this project.'
      },
      {
        name: 'wiki_model',
        title: 'Wiki model',
        help: 'Model used to generate and update the wiki documents.'
      },
      {
        name: 'embeddings_model',
        title: 'Embeddings model',
        help: 'Model that vectorises the documents of the knowledge base. Changing it invalidates the existing index, which is rebuilt in the background.'
      },
      {
        name: 'guardrail_model',
        title: 'Guardrail model',
        help: 'Small model that classifies the prompts before they reach the main model.'
      }
    ],
    notes: [
      {
        title: 'Cost and fallback',
        body:
          'A model override only affects this project. If the selected model is not available the platform falls back to the project default and reports it in the logs instead of failing the request.'
      }
    ]
  },
  mcp: {
    label: 'MCP Servers',
    intro: 'Model Context Protocol servers that add tools to the assistant for this project.',
    fields: [
      {
        name: 'mcp_servers',
        title: 'MCP servers',
        help: 'Each server declares its command or URL and the tools it exposes. A broken server is skipped with a warning: it never blocks the chat or the profile list.'
      }
    ],
    notes: [
      {
        title: 'Tool names',
        body:
          'Tools discovered from a server are named `mcp_<server>_<tool>`, so a profile grants them exactly like a built-in tool.'
      }
    ]
  },
  knowledge: {
    label: 'Knowledge',
    intro: 'What is indexed for search and how much of the related projects is included.',
    fields: [
      {
        name: 'search_related_projects',
        title: 'Search related projects',
        help: 'Runs the searches over this project plus its children and its dependencies. Disable it to keep every search local to this project.'
      },
      {
        name: 'wiki_search_children / wiki_search_depth',
        title: 'Wiki search scope',
        help: 'Whether the wiki search walks the child projects and how deep it goes.'
      },
      {
        name: 'project_atlas_enabled',
        title: 'Project atlas',
        help: 'Keeps the symbol/route index of the project used by the discovery tools. Disabling it forces the slower filesystem search.'
      }
    ],
    notes: [
      {
        title: 'Related projects and permissions',
        body:
          'The search scope and the file permissions are independent: a project can be searched without being readable by the file tools. Use the linked-project lists in General to grant access.'
      }
    ]
  },
  secrets: {
    label: 'Secrets',
    intro: 'Credentials of this project.',
    fields: [
      {
        name: 'secrets',
        title: 'Project secrets',
        help: 'A value stored here overrides a global secret with the same name. Values are never shown back; only the name is listed.'
      }
    ],
    notes: [
      {
        title: 'Never paste a secret in a chat',
        body:
          'Chats are stored and indexed. Declare the secret here (or in the global settings) and reference it by name with the `{{secret:NAME}}` handle.'
      }
    ]
  },
  traefik: {
    label: 'Traefik',
    intro: 'HTTP routes published for this project.',
    fields: [
      {
        name: 'traefik_rules',
        title: 'Routing rules',
        help: 'Rules stored with the project and published to the proxy. They are refreshed on save, so a change is visible without waiting for the next discovery scan.'
      }
    ],
    notes: [
      {
        title: 'Administrators only',
        body:
          'This tab is only rendered for administrators, because the proxy endpoints reject any other user with 403.'
      }
    ]
  },
  miscellaneous: {
    label: 'Miscellaneous',
    intro: 'Behaviour of the workspaces, the mentions and the background maintenance.',
    fields: [
      {
        name: 'task_workspace_isolation',
        title: 'Isolate task workspaces',
        help: 'Each task works on its own worktree so parallel runs never touch the same checkout.'
      },
      {
        name: 'task_workspace_auto_merge',
        title: 'Auto merge task workspaces',
        help: 'Merges the worktree back into the base branch when the task finishes.'
      },
      {
        name: 'save_mentions',
        title: 'Save mentions',
        help: 'Keeps the `@` mentions of a message as part of its context so the follow-up turns resolve them again.'
      },
      {
        name: 'wiki_auto_update / wiki_update_debounce_seconds',
        title: 'Wiki maintenance',
        help: 'Updates the wiki in the background once the project has been quiet for the debounce window, capped by a maximum delay so a long session still refreshes it.'
      }
    ],
    notes: []
  },
  danger: {
    label: 'Delete',
    intro: 'Remove this project from the platform.',
    fields: [
      {
        name: 'delete_project',
        title: 'Delete project',
        help: 'Removes the project from the platform: its control plane (chats, boards, profiles, knowledge and its settings) is deleted and the project disappears from every list. The confirmation is required twice on purpose: the first click only arms the button.'
      }
    ],
    notes: [
      {
        title: 'The code is not deleted',
        body:
          'Deleting a project removes its control plane and its registration. The files on disk are left untouched.'
      },
      {
        title: 'The project is gone immediately',
        body:
          'The project leaves the catalogue as soon as the deletion finishes, so the project list and every selector '
          + 'stop offering it without a reload. Adding the folder again creates a fresh project with new chats and boards.'
      }
    ]
  }
}

const doc = computed(() => TABS[props.tab] || { label: '', intro: '', fields: [], notes: [] })

// On a narrow screen the panel would steal the room of the form: start closed.
if (typeof window !== 'undefined' && window.matchMedia?.('(max-width: 1279px)')?.matches) {
  open.value = false
}
</script>

<template>
  <aside
    class="shrink-0 border-l border-base-100 bg-base-200 flex flex-col transition-all duration-200"
    :class="open ? 'w-80' : 'w-12'"
    :data-collapsed="open ? 'false' : 'true'"
    data-ui="settings-docs-panel"
    aria-label="Settings documentation"
  >
    <div class="border-b border-base-100 flex items-center gap-2" :class="open ? 'px-4 py-3 justify-between' : 'p-2 justify-center'">
      <div v-if="open" class="min-w-0">
        <h3 class="text-sm font-bold text-base-content flex items-center gap-2">
          <i class="fa-solid fa-circle-info text-primary"></i>
          <span>About these settings</span>
        </h3>
        <p class="text-xs text-base-content/60 mt-0.5 truncate">{{ doc.label }}</p>
      </div>
      <button
        class="btn btn-ghost btn-xs btn-circle shrink-0"
        :title="open ? 'Hide documentation' : 'Show documentation'"
        :aria-label="open ? 'Hide documentation' : 'Show documentation'"
        :aria-expanded="String(open)"
        data-ui="settings-docs-toggle"
        @click="open = !open"
      >
        <i class="fa-solid" :class="open ? 'fa-angle-right' : 'fa-angle-left'"></i>
      </button>
    </div>

    <div v-if="open" class="flex-1 overflow-y-auto p-4 space-y-5 text-xs leading-relaxed">
      <p v-if="doc.intro" class="text-base-content/70">{{ doc.intro }}</p>

      <div v-for="field in doc.fields" :key="field.name" class="space-y-1">
        <div class="flex items-baseline gap-2 flex-wrap">
          <span class="font-semibold text-base-content">{{ field.title }}</span>
          <code class="badge badge-ghost badge-sm font-mono text-[10px]">{{ field.name }}</code>
        </div>
        <p class="text-base-content/60">{{ field.help }}</p>
      </div>

      <div v-if="doc.notes.length" class="space-y-3">
        <div class="font-semibold text-base-content/80 uppercase tracking-wide text-[10px]">
          Special behaviour
        </div>
        <div
          v-for="note in doc.notes"
          :key="note.title"
          class="rounded-lg border border-base-300 bg-base-100 p-3"
          data-ui="settings-docs-note"
        >
          <div class="font-semibold text-base-content mb-1">
            <i class="fa-solid fa-triangle-exclamation text-warning mr-1"></i>
            {{ note.title }}
          </div>
          <p class="text-base-content/60">{{ note.body }}</p>
        </div>
      </div>
    </div>
  </aside>
</template>
