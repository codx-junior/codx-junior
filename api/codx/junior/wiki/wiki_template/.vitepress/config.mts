import config from './config.json' with {type: 'json'};
import { defineConfig } from 'vitepress'
import { curateSidebar } from '../scripts/sidebar_curation.mjs'

const {
  project: {
    name: title,
    description,
    icon,
    repository
  },
  sidebar,
  base
} = config as any

const socialLinks = []
if (repository) {
  socialLinks.push({ icon: 'github', link: repository })
}

// The generated wiki is deployable as its own website. `base` is written by
// the site builder (`/` for standalone deployments, a sub-path when hosted
// under codx-junior).
//
// `sidebar` is the raw generated tree; `curateSidebar` is the public-navigation
// rule of `scripts/sidebar_curation.mjs`. The build and `scripts/check_site.mjs`
// import the same module, so the guard can never disagree with what is
// published. Internal pages stay in the tree and remain reachable by URL.
export default defineConfig({
  title,
  description,
  base: base || '/',
  ignoreDeadLinks: true,
  head: [
    ['meta', { name: 'theme-color', content: '#550e57' }]
  ],
  themeConfig: {
    search: { provider: 'local' },
    logo: icon,
    nav: [{ text: 'Home', link: '/' }],
    sidebar: curateSidebar(sidebar),
    socialLinks
  }
})
