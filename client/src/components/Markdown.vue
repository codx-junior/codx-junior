<script setup>
import Code from './Code.vue'
import YoutubeViewer from './YoutubeViewer.vue'
import { full as emoji } from 'markdown-it-emoji'
import MarkdownIt from 'markdown-it'
</script>

<template>
  <div class="w-full h-full flex gap-2">
    <div
      v-bind="$attrs"
      class="text-md text-wrap max-w-full w-full overflow-y-auto prose leading-tight"
    >
      <div v-html="html"></div>
      <YoutubeViewer
        v-for="(url, index) in youtubeLinks"
        :key="index"
        :youtubeUrl="url"
      />
    </div>

    <Code
      v-for="code in codeBlocks"
      class="code-block"
      :key="code"
      :code="code"
      :files="files"
      :chat="chat"
      :message="message"
      @generate-code="$emit('generate-code', $event)"
      @reload-file="$emit('reload-file', $event)"
      @open-file="$emit('open-file', $event)"
      @save-file="$emit('save-file', $event)"
      @add-file="$emit('add-file', $event)"
      @edit-message="$emit('edit-message', $event)"
      @text-changed="onBlockTextChanged"
    />
  </div>
</template>

<script>
import hljs from '@/utils/highlight'
import { filePathFromHref, markdownFileLinks } from '@/utils/markdownFileLinks'

const md = new MarkdownIt({
  html: true,
  linkify: true,
  typographer: true,
  highlight: function (str, lang, file) {
    lang = lang || "txt"
    const render = body =>
      `<pre><code class="hljs language-${lang}" data-file="${file}">${body}</code></pre>`
    try {
      return render(hljs.highlight(str, { language: lang, ignoreIllegals: true }).value)
    } catch (ex) {
      console.error("Error rendering markdown", { ex, str, lang, file })
    }
    return render(md.utils.escapeHtml(str))
  }
})

md.use(emoji)
// File references (`./coolify-install.sh`, `src/App.vue`, `install.sh`) become
// .file-link anchors that open the in-app FileViewer (see captureFileLinks).
md.use(markdownFileLinks)

export default {
  inheritAttrs: false,
  props: ['chat', 'message', 'text', 'mentionList', 'files'],
  emits: ['generate-code', 'reload-file', 'open-file', 'save-file', 'add-file', 'edit-message', 'text-changed'],
  data() {
    return {
      // localText is the mutable working copy of the markdown source
      localText: null,
      codeBlocks: [],
      showDoc: false,
      youtubeLinks: [],
    }
  },
  mounted() {
    this.localText = this.text
    this.initializeComponent()
  },
  beforeUnmount() {
    this.releaseFileLinks()
  },
  computed: {
    html() {
      if (this.showDoc) return this.showDocPreview
      try {
        return md.render(this.sanitizedText)
      } catch (ex) {
        console.error("Message can't be rendered", this.localText)
      }
      return ''
    },
    showDocPreview() {
      return md.render("```json\n" + JSON.stringify(this.localText, null, 2) + "\n```")
    },
    sanitizedText() {
      let text = (this.localText || "").trim()
      const lines = text.split("\n")
      const firstLine = lines[0]
      const isMdFence = !!["```", "```md", "```markdown"].find(p => firstLine.trim() === p)

      if (isMdFence) {
        lines.splice(0, 1)
        const ix = lines.findLastIndex(l => l === '```')
        if (ix !== -1) lines.splice(ix, 1)
        text = lines.join("\n")
      }
      return text.replace("```thymeleaf", "```html")
    }
  },
  watch: {
    text(val) {
      this.localText = val
      this.codeBlocks = []
      this.youtubeLinks = []
      requestAnimationFrame(() => this.initializeComponent())
    }
  },
  methods: {
    initializeComponent() {
      this.updateCodeBlocks()
      this.captureLinks()
      this.extractYoutubeLinks()
      this.captureFileLinks()
    },
    captureLinks() {
      // File references have their own handler (captureFileLinks) that opens the
      // FileViewer instead of bubbling the click as a plain link.
      const linkBlocks = [...this.$el.querySelectorAll('a')]
        .filter(a => !a.classList.contains('file-link'))
      linkBlocks.forEach(a => a.onclick = ev => {
        ev.preventDefault()
        const url = a.attributes["href"].value
        // A link that points at a file of the project (`[install](./install.sh)`)
        // opens the FileViewer (a panel on desktop, the dialog in single mode)
        // instead of handing a relative path to the browser, which would
        // resolve it against the app route and land on a 404.
        const filePath = filePathFromHref(url)
        if (filePath) {
          this.openFile(filePath)
          return
        }
        this.$emit('link', { a, url, text: a.innerText })
      })
    },
    updateCodeBlocks() {
      const codeBlocks = [...this.$el.querySelectorAll('code[class*="language-"]')]
        .filter(cb => cb.innerText.trim().length > 40 && !this.codeBlocks.includes(cb))
      if (codeBlocks.length) {
        this.codeBlocks = [...this.codeBlocks, ...codeBlocks]
      }
    },
    extractYoutubeLinks() {
      const youtubeRegex = /https?:\/\/(www\.)?youtube\.com\/watch\?v=[\w-]+/g
      this.youtubeLinks = this.localText?.match(youtubeRegex) || []
    },
    // One delegated listener on the container: the anchors are re-created on
    // every render (v-html), so per-element handlers would go stale.
    captureFileLinks() {
      if (this._fileLinkHandler) return
      this._fileLinkHandler = ev => {
        const link = ev.target?.closest?.('.file-link')
        if (!link || !this.$el.contains(link)) return
        ev.preventDefault()
        ev.stopPropagation()
        this.openFile(link.dataset.file || link.getAttribute('href'))
      }
      this.$el.addEventListener('click', this._fileLinkHandler)
    },
    releaseFileLinks() {
      if (!this._fileLinkHandler) return
      this.$el?.removeEventListener('click', this._fileLinkHandler)
      this._fileLinkHandler = null
    },
    // Open a referenced file in the FileViewer: a new panel/tab on desktop, a
    // dialog over the current screen in single mode (see $ui.openFileViewer).
    openFile(reference) {
      if (!reference) return
      this.$ui.openFileViewer(reference)
    },

    // A Code block reported its content changed; patch localText and bubble up
    onBlockTextChanged({ block, newContent }) {
      this.localText = this.replaceBlockInText(this.localText, block, newContent)
      this.$emit('text-changed', this.localText)
    },

    // Replace only the matching fenced block inside the full markdown source
    replaceBlockInText(fullText, block, newContent) {
      const lang = block.language || ''
      const fileHint = block.file ? ` ${block.file}` : ''
      const openFence = `\`\`\`${lang}${fileHint}`

      const lines = fullText.split('\n')
      let insideFence = false
      let fenceStart = -1
      const result = []

      for (let i = 0; i < lines.length; i++) {
        if (!insideFence && lines[i].startsWith(openFence)) {
          insideFence = true
          fenceStart = i
          result.push(lines[i])
          continue
        }
        if (insideFence && lines[i].startsWith('```') && lines[i].trim() === '```') {
          // Replace everything between the fences with newContent
          result.splice(fenceStart + 1)
          newContent.split('\n').forEach(l => result.push(l))
          result.push('```')
          insideFence = false
          fenceStart = -1
          continue
        }
        if (!insideFence) result.push(lines[i])
      }

      return result.join('\n')
    }
  }
}
</script>