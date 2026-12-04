<script setup>
import ModelSelector from '@/components/ai_settings/ModelSelector.vue'
import MCPServerListEditor from '@/components/project_settings/MCPServerListEditor.vue'
import TraefikRulesPanel from '@/components/traefik/TraefikRulesPanel.vue'
import ProjectDependenciesEditor from '@/components/project_settings/ProjectDependenciesEditor.vue'
import SettingsDocsPanel from '@/components/project_settings/SettingsDocsPanel.vue'
import SettingsAssistant from '@/components/settings/SettingsAssistant.vue'
import ProjectFilePicker from '@/components/project/ProjectFilePicker.vue'
</script>

<template>
  <div class="w-full h-full container" v-if="settings">
    <div class="w-full h-full flex gap-0">
      <!-- Desktop collapsible settings bar: full bar (icons + labels) or,
           when collapsed, a narrow icon rail. The state is persisted in the
           ui store so the choice survives reloads. -->
      <aside
        class="flex shrink-0 bg-base-200 border-r border-base-100 flex-col transition-all duration-200"
        :class="settingsBarCollapsed ? 'w-16' : 'w-64'"
        :data-collapsed="settingsBarCollapsed ? 'true' : 'false'"
      >
        <div class="border-b border-base-100" :class="settingsBarCollapsed ? 'px-2 py-4' : 'p-6'">
          <!-- Collapsed: expand control + project icon -->
          <div v-if="settingsBarCollapsed" class="flex flex-col items-center gap-2">
            <button
              class="btn btn-ghost btn-sm btn-circle"
              title="Expand settings bar"
              aria-label="Expand settings bar"
              :aria-expanded="String(!settingsBarCollapsed)"
              @click="toggleSettingsBar"
            >
              <i class="fa-solid fa-angle-right text-sm"></i>
            </button>
            <img
              v-if="project.project_icon"
              :src="project.project_icon"
              alt=""
              class="h-8 w-8 rounded-full"
            />
          </div>
          <!-- Expanded: project name + collapse control -->
          <div v-else class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <h1 class="text-lg font-bold text-base-content truncate">{{ project.project_name }}</h1>
              <p class="text-xs text-base-content/60 mt-1">Project Settings</p>
            </div>
            <button
              class="btn btn-ghost btn-xs btn-circle shrink-0"
              title="Collapse settings bar"
              aria-label="Collapse settings bar"
              :aria-expanded="String(!settingsBarCollapsed)"
              @click="toggleSettingsBar"
            >
              <i class="fa-solid fa-angle-left text-xs"></i>
            </button>
          </div>
        </div>

        <nav class="flex-1 overflow-y-auto overflow-x-hidden" :class="settingsBarCollapsed ? 'p-2 space-y-1' : 'p-4 space-y-2'">
          <button
            v-for="item in visibleNavItems"
            :key="item.id"
            @click="activeTab = item.id"
            :title="settingsBarCollapsed ? item.label : null"
            :aria-label="item.label"
            :aria-current="activeTab === item.id ? 'page' : null"
            :class="[
              'w-full rounded-lg transition-colors duration-200',
              'flex items-center',
              settingsBarCollapsed ? 'justify-center px-0 py-3' : 'text-left px-4 py-3 gap-3',
              activeTab === item.id
                ? 'bg-primary text-primary-content font-medium'
                : 'text-base-content/70 hover:bg-base-300 hover:text-base-content'
            ]"
          >
            <i :class="`fa-solid ${item.icon} w-4 text-center`"></i>
            <span v-if="!settingsBarCollapsed" class="text-sm">{{ item.label }}</span>
          </button>
        </nav>

        <!-- Desktop Footer Actions -->
        <div
          class="border-t border-base-100"
          :class="settingsBarCollapsed ? 'p-2 flex flex-col items-center gap-2' : 'p-4 space-y-2'"
        >
          <!-- codx-junior assistant for THIS project's settings: it reads them and
               its changes wait for approval in the panel. -->
          <SettingsAssistant scope="project" :style="{ display: 'contents' }" @applied="reloadSettings" />
          <button
            @click="reloadSettings"
            :title="settingsBarCollapsed ? 'Reload' : null"
            aria-label="Reload"
            :class="settingsBarCollapsed ? 'btn btn-sm btn-ghost btn-circle' : 'w-full btn btn-sm btn-ghost justify-start gap-2'"
          >
            <i class="fa-solid fa-arrow-rotate-right text-xs"></i>
            <span v-if="!settingsBarCollapsed">Reload</span>
          </button>
          <button
            @click="saveSettings"
            :title="settingsBarCollapsed ? 'Save changes' : null"
            aria-label="Save changes"
            :class="settingsBarCollapsed ? 'btn btn-sm btn-primary btn-circle' : 'w-full btn btn-sm btn-primary justify-start gap-2'"
          >
            <i class="fa-solid fa-floppy-disk text-xs"></i>
            <span v-if="!settingsBarCollapsed">Save Changes</span>
          </button>
        </div>
      </aside>

      <!-- Desktop Main Content -->
      <main class="flex flex-1 flex-col overflow-hidden min-w-0">
        <div class="shrink-0 border-b border-base-100 px-4 sm:px-8 py-4 bg-base-100">
          <h2 class="text-2xl font-bold text-base-content">
            {{ getActiveLabel() }}
          </h2>
          <p class="text-sm text-base-content/60 mt-1">{{ getActiveDescription() }}</p>
        </div>

        <!-- Settings form + its in-screen documentation. The panel explains every
             field and its special behaviour (the dependency lists above all) so a
             setting can be understood without leaving the screen. -->
        <div class="flex-1 flex overflow-hidden min-w-0">
        <div class="flex-1 overflow-y-auto p-4 sm:p-8">
          <div v-if="activeTab === 'general'">
            <div class="font-bold mb-4 text-lg">Project</div>
            <div class="space-y-6 mb-8">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Project name</label>
                  <p class="text-xs text-base-content/60">The display name of your project.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.project_name" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Project icon</label>
                  <p class="text-xs text-base-content/60">
                    Image URL, or the path of a file inside the project. Use the folder button to
                    choose it from the project tree.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <div class="flex gap-2 items-center">
                    <input
                      v-model="iconValue"
                      type="text"
                      class="input input-bordered flex-1"
                      placeholder="https://... or assets/logo.png"
                      data-ui="project-icon-input"
                    />
                    <button
                      type="button"
                      class="btn btn-sm shrink-0"
                      title="Choose a file of the project"
                      aria-label="Choose a file of the project"
                      data-ui="project-icon-picker"
                      @click="showIconPicker = true"
                    >
                      <i class="fa-solid fa-folder-open"></i>
                    </button>
                    <img
                      v-if="iconPreview"
                      :src="iconPreview"
                      alt="Icon preview"
                      class="w-10 h-10 rounded-full"
                      data-ui="project-icon-preview"
                    />
                  </div>
                  <p class="text-xs text-base-content/60 mt-1" v-if="iconIsPath">
                    Served from the project file {{ iconValue }}
                  </p>
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Project path</label>
                  <p class="text-xs text-base-content/60">Absolute path: {{ settings.abs_project_path }}</p>
                  <p class="text-xs text-base-content/60">Project location: {{ settings.codx_path }}</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.project_path" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Generate wiki</label>
                  <p class="text-xs text-base-content/60">Enable automatic wiki generation for this project.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.project_wiki" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Wiki path</label>
                  <p class="text-xs text-base-content/60">Project's wiki folder.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.project_wiki_path" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Dependencies</label>
                  <p class="text-xs text-base-content/60">
                    Projects searched together with this one (legacy, search only). Their
                    knowledge, wiki and files are included in every search. Use the linked
                    project lists below to grant file access.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <ProjectDependenciesEditor v-model="settings.project_dependencies" />
                </div>
              </div>

              <div class="pt-2">
                <label class="label-text block font-semibold mb-2">Linked projects</label>
                <p class="text-xs text-base-content/60">
                  Projects outside this tree that are searched with it. The list also decides
                  whether the AI may read only, or read and write, their files.
                </p>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Read-only linked projects</label>
                  <p class="text-xs text-base-content/60">
                    Listed, read and searched by the AI, but never modified.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <ProjectDependenciesEditor
                    v-model="settings.read_project_dependencies"
                    placeholder="Add a project the AI may read"
                    empty-text="No read-only projects."
                    :blocked-names="readWriteDependencyNames"
                  />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Read &amp; write linked projects</label>
                  <p class="text-xs text-base-content/60">
                    Read, searched and writable: files, changes and git staging.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <ProjectDependenciesEditor
                    v-model="settings.read_write_project_dependencies"
                    placeholder="Add a project the AI may read and write"
                    empty-text="No read/write projects."
                    :blocked-names="readDependencyNames"
                  />
                </div>
              </div>
            </div>
          </div>

          <div v-if="activeTab === 'git'">
            <div class="font-bold mb-4 text-lg">Commit author</div>
            <div class="space-y-6">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">User name</label>
                  <p class="text-xs text-base-content/60">Author name used for commits created by codx-junior.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="globalGit.username" type="text" placeholder="codx-junior" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Email</label>
                  <p class="text-xs text-base-content/60">Author email used for commits created by codx-junior.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="globalGit.email" type="email" placeholder="codx-junior@localhost" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Repository user</label>
                  <p class="text-xs text-base-content/60">
                    User sent with the access token (HTTP Basic auth). Most hosts accept any
                    non-empty user and only check the token; set it when the remote (or a proxy)
                    needs the real account name. Supports the
                    <code v-pre>{{secret:REPOSITORY_USER}}</code> reference so the name stays out
                    of <code>project.json</code>. Empty uses <code>x-access-token</code>.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <input
                    v-model="settings.git_username"
                    type="text"
                    class="input input-bordered w-full"
                    placeholder="x-access-token"
                  />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Project Access Token</label>
                  <p class="text-xs text-base-content/60">
                    Personal Access Token used for this project's fetch, pull and push. The Git
                    view stores it here after a successful push when "store this token" is ticked.
                    Leave it empty to fall back to the global token and environment. Supports
                    <code>${ENV_VAR}</code> references and the
                    <code v-pre>{{secret:REPOSITORY_TOKEN}}</code> secret handle, so the token can
                    stay out of <code>project.json</code>.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <input
                    v-model="settings.git_access_token"
                    type="text"
                    class="input input-bordered w-full"
                    placeholder="ghp_… / glpat_… / PAT"
                  />
                </div>
              </div>
            </div>

            <div class="divider"></div>

            <div class="font-bold mb-4 text-lg">Local PR branches</div>
            <div class="space-y-6">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">PR branch prefix</label>
                  <p class="text-xs text-base-content/60">
                    Prefix used when codx-junior generates PR branch names, e.g. <code>codx-junior/fix-login-timeout</code>.
                    Leave empty to use the default <code>codx-junior</code>.
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.git_pr_branch_prefix" type="text" placeholder="codx-junior" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Worktrees path</label>
                  <p class="text-xs text-base-content/60">
                    Folder where PR worktrees are created. Absolute when it starts with <code>/</code>, otherwise relative to the project path.
                  </p>
                  <p class="text-xs text-base-content/60 mt-1">
                    A path inside the repository is ignored: git cannot create worktrees inside the repository, so the default below is used.
                  </p>
                  <p class="text-xs text-base-content/60 mt-1">
                    Leave empty to use the default: <code>{{ defaultWorktreesPath }}</code>
                  </p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.git_worktrees_path" type="text" :placeholder="defaultWorktreesPath" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Isolate autonomous agent tasks</label>
                  <p class="text-xs text-base-content/60">
                    Run autonomy shifts and harness/orchestration steps in an isolated git worktree.
                    Actors reuse one stable <code>agent/shift/&lt;actor&gt;</code> branch; other task
                    trees keep a <code>codx/task/…</code> branch. Interactive chats are never isolated.
                  </p>
                </div>
                <div class="w-full sm:w-96 flex justify-end">
                  <input v-model="settings.task_workspace_isolation" type="checkbox" class="toggle toggle-primary" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Merge successful shifts</label>
                  <p class="text-xs text-base-content/60">
                    Merge the stable actor branch into the base branch when a shift succeeds, then
                    reset the actor checkout. A conflict keeps the single branch for review. Disable
                    to review every shift branch manually from the Git view.
                  </p>
                </div>
                <div class="w-full sm:w-96 flex justify-end">
                  <input v-model="settings.task_workspace_auto_merge" type="checkbox" class="toggle toggle-primary" />
                </div>
              </div>
            </div>

            <div class="divider"></div>

            <div class="font-bold mb-4 text-lg">Project branches</div>
            <div class="space-y-4">
              <p class="text-xs text-base-content/60">Project branches are copies of the project's files to allow working in parallel</p>
              <button @click="addBranch" class="btn btn-sm btn-outline">
                <i class="fa-solid fa-plus"></i>
                Add branch
              </button>
              <div v-for="(branch, index) in settings.project_branches" :key="index" class="flex gap-3 items-center">
                <button @click="removeBranch(index)" class="btn btn-sm btn-error">
                  <i class="fa-solid fa-minus"></i>
                </button>
                <input v-model="settings.project_branches[index]" type="text" class="input input-bordered flex-1" />
              </div>
            </div>
          </div>

          <div v-if="activeTab === 'ai'">
            <div class="space-y-6">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Wiki model</label>
                  <p class="text-xs text-base-content/60">Model used for wiki generation.</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.wiki_model" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Embeddings model</label>
                  <p class="text-xs text-base-content/60">Model for generating document embeddings.</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.embeddings_model" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Knowledge search</label>
                  <p class="text-xs text-base-content/60">RAG model for knowledge retrieval.</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.rag_model" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Reasoning model</label>
                  <p class="text-xs text-base-content/60">Main LLM for reasoning and generation.</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.llm_model" />
                </div>
              </div>

              <div class="divider"></div>

              <div class="font-bold mb-4 text-lg">Image Models</div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Image generation model</label>
                  <p class="text-xs text-base-content/60">Model for generating images from text prompts (e.g., DALL-E 3).</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.image_generation_model" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Image vision model</label>
                  <p class="text-xs text-base-content/60">Model for analyzing and describing images (e.g., GPT-4 Vision).</p>
                </div>
                <div class="w-full sm:w-96">
                  <ModelSelector v-model="settings.image_vision_model" />
                </div>
              </div>
            </div>
          </div>

          <div v-if="activeTab === 'mcp'">
            <MCPServerListEditor v-model="settings.mcp_servers" />
          </div>

          <div v-if="activeTab === 'knowledge'">
            <div class="space-y-6">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Use knowledge</label>
                  <p class="text-xs text-base-content/60">Enable/Disable context enhancement with project files.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.use_knowledge" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Training datasets</label>
                  <p class="text-xs text-base-content/60">Enable/Disable generating training datasets for this project.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_generate_training_dataset" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Watching</label>
                  <p class="text-xs text-base-content/60">Monitor project files for changes.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.watching" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="divider"></div>

              <div class="bg-base-200 p-6 rounded-lg">
                <h3 class="font-semibold mb-3">Context Settings</h3>
                <p class="text-xs text-base-content/60 mb-3">RAG engine search settings for context enhancement. Scoring knowledge helps finding the best resources to enrich AI context.</p>
                <ul class="text-xs text-base-content/60 space-y-2 pl-4">
                  <li><strong>RAG distance (0-1):</strong> Filters after reading from RAG engine</li>
                  <li><strong>AI score (0-1):</strong> Post filter using AI to return a score based on how much value will add this document to the context</li>
                </ul>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">RAG distance</label>
                  <p class="text-xs text-base-content/60">Distance threshold (0-1)</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_context_rag_distance" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Cutoff Relevance score</label>
                  <p class="text-xs text-base-content/60">Relevance score threshold (0-1)</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_context_cutoff_relevance_score" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Document count</label>
                  <p class="text-xs text-base-content/60">Number of documents to retrieve</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_search_document_count" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">HNSW M</label>
                  <p class="text-xs text-base-content/60">HNSW algorithm parameter</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_hnsw_M" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="divider"></div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Query subprojects</label>
                  <p class="text-xs text-base-content/60">Include subproject knowledge in search.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_query_subprojects" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Enrich documents</label>
                  <p class="text-xs text-base-content/60">Enhance documents with additional metadata.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_enrich_documents" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Extract document tags</label>
                  <p class="text-xs text-base-content/60">Automatically extract tags from documents.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_extract_document_tags" type="checkbox" class="toggle" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">External folders</label>
                  <p class="text-xs text-base-content/60">Comma-separated list of external folders to index.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_external_folders" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">File ignore patterns</label>
                  <p class="text-xs text-base-content/60">Patterns for files to exclude from knowledge.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_file_ignore" type="text" class="input input-bordered w-full" />
                </div>
              </div>

              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Search type</label>
                  <p class="text-xs text-base-content/60">Knowledge search algorithm.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.knowledge_search_type" type="text" class="input input-bordered w-full" />
                </div>
              </div>
            </div>
          </div>

          <div v-if="activeTab === 'traefik' && isAdmin">
            <TraefikRulesPanel
              scope="project"
              :project-id="settings.project_id"
              :project-name="settings.project_name"
              v-model:rules="settings.traefik_rules"
            />
          </div>

          <div v-if="activeTab === 'secrets'">
            <SecretsEditor scope="all" default-scope="project" />
          </div>

          <div v-if="activeTab === 'miscellaneous'">
            <div class="space-y-6">
              <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
                <div class="flex-1">
                  <label class="label-text block font-semibold mb-2">Save file mentions as tasks</label>
                  <p class="text-xs text-base-content/60">Enable/Disable saving file mentions as tasks in the "mentions" board.</p>
                </div>
                <div class="w-full sm:w-96">
                  <input v-model="settings.save_mentions" type="checkbox" class="toggle" />
                </div>
              </div>
            </div>
          </div>

          <div v-if="activeTab === 'danger'">
            <div class="bg-error/10 border border-error rounded-lg p-6">
              <h3 class="text-lg font-bold text-error mb-4">Delete project</h3>
              <p class="text-sm text-base-content/70 mb-2">
                Removes <strong>{{ deleteTargetName }}</strong> from the platform: its control plane
                (chats, boards, profiles, knowledge) is deleted. The code of the project is left
                on disk.
              </p>
              <p class="text-sm text-error mb-4" v-if="deleteError" data-ui="delete-project-error">{{ deleteError }}</p>
              <button class="btn btn-error" :disabled="deleting" @click="toggleConfirmDelete" data-ui="delete-project">
                <template v-if="confirmDelete">
                  <i class="fa-solid fa-triangle-exclamation"></i>
                  <span>Confirm delete?</span>
                  <span class="hover:underline cursor-pointer" data-ui="delete-project-confirm" @click.stop="deleteProject">YES</span>
                  <span>/</span>
                  <span class="hover:underline cursor-pointer" @click.stop="confirmDelete = false">NO</span>
                </template>
                <template v-else>
                  <i class="fa-solid fa-trash"></i>
                  <span>Delete project</span>
                </template>
              </button>
              <p class="text-xs text-base-content/60 mt-3" v-if="deleting">Deleting...</p>
            </div>
          </div>
        </div>
        <SettingsDocsPanel :tab="activeTab" />
        </div>
      </main>
    </div>

    <!-- Icon file explorer: an icon may be a file of the project, so it is
         chosen from the project tree instead of typed as a URL. -->
    <ProjectFilePicker
      v-if="showIconPicker"
      @select="onIconSelected"
      @close="showIconPicker = false"
    />
  </div>
</template>

<script>
import SecretsEditor from '@/components/secrets/SecretsEditor.vue'
import { isRenderableIcon, projectIconUrl } from '@/utils/projectIcon'

export default {
  components: {
    MCPServerListEditor,
    SecretsEditor
  },
  data() {
    return {
      activeTab: 'general',
      settings: null,
      globalGit: { username: '', email: '' },
      confirmDelete: false,
      // Icon as STORED in `project.json` (a URL or the path of a project
      // file). `settings.project_icon` is the renderable URL.
      iconValue: '',
      showIconPicker: false,
      deleting: false,
      deleteError: null,
      navItems: [
        { id: 'general', label: 'General', icon: 'fa-sliders' },
        { id: 'git', label: 'Git', icon: 'fa-code-branch' },
        { id: 'ai', label: 'AI Models', icon: 'fa-brain' },
        { id: 'mcp', label: 'MCP Servers', icon: 'fa-server' },
        { id: 'knowledge', label: 'Knowledge', icon: 'fa-lightbulb' },
        { id: 'secrets', label: 'Secrets', icon: 'fa-user-secret' },
        { id: 'traefik', label: 'Traefik', icon: 'fa-route' },
        { id: 'miscellaneous', label: 'Miscellaneous', icon: 'fa-ellipsis' },
        { id: 'danger', label: 'Delete', icon: 'fa-trash' }
      ]
    }
  },
  mounted() {
    this.collapseBarOnNarrowScreen()
    this.reloadSettings()
  },
  computed: {
    project() {
      return this.$project
    },
    isAdmin() {
      return Boolean(
        this.$users?.isAdmin ||
        this.$storex?.api?.permissions?.isAdmin
      )
    },
    /** Icon preview: a project file path is served by the files endpoint. */
    iconPreview() {
      return projectIconUrl(this.project || this.settings, this.iconValue)
    },
    /** Whether the icon points to a file of the project instead of a URL. */
    iconIsPath() {
      return Boolean(this.iconValue) && !isRenderableIcon(this.iconValue)
    },
    /** Name shown in the delete confirmation (settings may be the only source). */
    deleteTargetName() {
      return this.project?.project_name || this.settings?.project_name || 'this project'
    },
    visibleNavItems() {
      // The Traefik endpoints are admin-only; project admins still see the
      // rest of the project settings but not a tab that would return 403.
      return (this.navItems || []).filter(item => item.id !== 'traefik' || this.isAdmin)
    },
    // The settings bar collapses to an icon rail. The flag lives in the ui
    // store (persisted uiState) so the layout survives a reload.
    settingsBarCollapsed() {
      return Boolean(this.$storex?.ui?.projectSettingsCollapsed)
    },
    defaultWorktreesPath() {
      const repoPath = (this.settings?.abs_project_path || this.project?.abs_project_path || '').replace(/\/+$/, '')
      const index = repoPath.lastIndexOf('/')
      if (index <= 0) {
        return repoPath ? `${repoPath}-worktrees` : ''
      }
      return `${repoPath.substring(0, index)}/${repoPath.substring(index + 1)}-worktrees`
    },
    /** Names already granted read+write, hidden from the read-only picker. */
    readWriteDependencyNames() {
      return this.splitDependencyNames(this.settings?.read_write_project_dependencies)
    },
    /** Names already granted read-only, hidden from the read+write picker. */
    readDependencyNames() {
      return this.splitDependencyNames(this.settings?.read_project_dependencies)
    }
  },
  watch: {
    project() {
      this.reloadSettings()
    }
  },
  methods: {
    /** Comma separated permission list → trimmed project names. */
    splitDependencyNames(value) {
      return `${value || ''}`
        .split(',')
        .map(name => name.trim())
        .filter(name => name)
    },
    async reloadSettings() {
      this.settings = await this.$project?.$api.settings.read()
      if (this.settings && !this.settings.mcp_servers) {
        this.settings.mcp_servers = []
      }
      if (this.settings && !Array.isArray(this.settings.traefik_rules)) {
        this.settings.traefik_rules = []
      }
      if (this.settings && this.settings.git_pr_branch_prefix === undefined) {
        this.settings.git_pr_branch_prefix = ''
      }
      if (this.settings && this.settings.git_worktrees_path === undefined) {
        this.settings.git_worktrees_path = ''
      }
      if (this.settings && this.settings.task_workspace_isolation === undefined) {
        this.settings.task_workspace_isolation = true
      }
      if (this.settings && this.settings.task_workspace_auto_merge === undefined) {
        this.settings.task_workspace_auto_merge = true
      }
      // The file permission lists are optional strings: start them as `''` so the
      // dependency editors render an empty list instead of `null`.
      ;['read_project_dependencies', 'read_write_project_dependencies'].forEach(
        key => {
          if (this.settings && !this.settings[key]) {
            this.settings[key] = ''
          }
        }
      )
      await this.loadGlobalGitSettings()
      // The icon input edits the STORED value: `project_icon` is the renderable
      // URL (a project file is served by the files endpoint) while
      // `project_icon_path` keeps what `project.json` holds.
      this.iconValue = this.settings?.project_icon_path ?? this.settings?.project_icon ?? ''
      this.confirmDelete = false
      this.deleteError = null
    },
    async loadGlobalGitSettings() {
      let git = {}
      try {
        git = await this.$storex.api.settings.global.section('git')
      } catch (ex) {
        console.error('Error loading global git settings', ex)
      }
      this.globalGit = {
        ...(git || {}),
        username: git?.username || '',
        email: git?.email || ''
      }
    },
    async saveGlobalGitSettings() {
      if (!this.globalGit) {
        return
      }
      await this.$storex.api.settings.global.saveSection('git', this.globalGit)
    },
    async saveSettings() {
      // `project_icon` is sent as STORED (a URL or a project file path): the
      // renderable URL of the settings object must never reach project.json.
      const { project_icon_path, $api, $state, ...payload } = this.settings
      payload.project_icon = this.iconValue
      const saved = await this.$project.$api.settings.save(payload)
      await this.saveGlobalGitSettings()
      // The saved settings ARE the catalogue item of the project: refresh the
      // stored project so the new name and icon are rendered everywhere (menus,
      // project lists, tabs) without a full reload of the page.
      await this.$storex.projects.applyProjectSettings(saved)
      await this.reloadSettings()
      this.$ui.addNotification({ text: 'Settings saved successfully' })
    },
    onIconSelected(path) {
      this.iconValue = String(path || '')
      this.showIconPicker = false
    },
    toggleConfirmDelete() {
      if (this.confirmDelete) {
        this.deleteProject()
        return
      }
      this.confirmDelete = true
    },
    async deleteProject() {
      if (this.deleting) return
      const projectId = this.project?.project_id || this.settings?.project_id
      const codxPath = this.project?.codx_path || this.settings?.codx_path
      if (!projectId) return
      this.deleting = true
      this.deleteError = null
      try {
        await this.$storex.api.projects.delete(codxPath)
        // The project is gone: drop it from the catalogue before leaving the
        // screen so no other view keeps rendering a ghost project.
        this.$storex.projects.removeProject(projectId)
        this.$storex.projects.clearActiveProject()
        await this.$storex.projects.loadAllProjects()
        this.$ui.addNotification({ text: 'Project deleted' })
        this.$storex.ui.openApp('projects')
      } catch (ex) {
        this.deleteError = ex?.response?.data?.detail || ex?.message || 'Could not delete the project'
      } finally {
        this.deleting = false
        this.confirmDelete = false
      }
    },
    // On a phone width the bar starts as the icon rail so the settings content
    // keeps its room. The user can still expand it and the choice is persisted.
    collapseBarOnNarrowScreen() {
      if (typeof window === 'undefined') return
      if (this.settingsBarCollapsed) return
      if (!window.matchMedia?.('(max-width: 767px)')?.matches) return
      this.$storex?.ui?.setProjectSettingsCollapsed?.(true)
    },
    // Collapse / expand the settings bar (icon rail <-> icons + labels).
    toggleSettingsBar() {
      this.$storex?.ui?.setProjectSettingsCollapsed?.(!this.settingsBarCollapsed)
    },
    getActiveLabel() {
      return this.navItems.find(item => item.id === this.activeTab)?.label || 'Settings'
    },
    getActiveDescription() {
      const descriptions = {
        general: 'Configure project name, path and wiki',
        git: 'Configure commit author, PR branches and worktrees',
        ai: 'Select AI models for different project tasks',
        mcp: 'Configure Model Context Protocol servers',
        knowledge: 'Configure knowledge base and RAG settings',
        secrets: 'Add this project\'s credentials. A project secret overrides a global one with the same name; values are never shown.',
        traefik: 'Manage this project\'s Traefik routes. Rules are stored with the project.',
        miscellaneous: 'Other project settings and preferences',
        danger: 'Remove this project from the platform'
      }
      return descriptions[this.activeTab] || ''
    },
    addBranch() {
      if (!this.settings.project_branches) {
        this.settings.project_branches = []
      }
      this.settings.project_branches.push('')
    },
    removeBranch(index) {
      this.settings.project_branches.splice(index, 1)
    }
  }
}
</script>