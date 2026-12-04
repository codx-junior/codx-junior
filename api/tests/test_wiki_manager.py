"""The generated wiki shell must publish product docs only.

`.vitepress/config.json` is written by the site builder (it carries the
`last_update` epoch and is regenerated wholesale), so the public-navigation
curation rule cannot live there — a hand edit is erased on the next build. The
rule lives in `scripts/sidebar_curation.mjs`, which `.vitepress/config.mts`
imports at build time and `scripts/check_site.mjs` imports as the guard.

That design only holds when the three files actually ship. This test pins them
together and proves `ensure_wiki_structure` migrates a wiki folder that already
exists (the case of every deployed wiki), not just a fresh one.
"""

import os
import re
import tempfile
import unittest

from codx.junior.wiki import wiki_manager
from codx.junior.wiki.wiki_manager import MANAGED_WIKI_TEMPLATE_FILES, WikiManager

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(wiki_manager.__file__)), "wiki_template")
TEMPLATE_CONFIG = os.path.join(TEMPLATE, ".vitepress", "config.mts")
CURATION_SOURCES = ("scripts/sidebar_curation.mjs", "scripts/check_site.mjs")
WIRED = re.compile(r"sidebar:\s*curateSidebar\s*\(")
IMPORTED = re.compile(r"from\s+'\.\./scripts/sidebar_curation\.mjs'")


class WikiTemplateCurationTest(unittest.TestCase):
    """Curation is shipped by the template, not only by the codx-junior wiki."""

    def test_template_ships_the_rule_and_the_guard(self):
        for relative in CURATION_SOURCES:
            with self.subTest(file=relative):
                self.assertTrue(
                    os.path.isfile(os.path.join(TEMPLATE, relative)),
                    f"{relative} is missing from the wiki template",
                )

    def test_template_config_applies_the_rule(self):
        with open(TEMPLATE_CONFIG, encoding="utf-8") as handle:
            source = handle.read()
        self.assertRegex(
            source,
            IMPORTED,
            "the template config does not import scripts/sidebar_curation.mjs",
        )
        self.assertRegex(
            source,
            WIRED,
            "the template config does not wire `sidebar: curateSidebar(sidebar)`",
        )

    def test_curation_files_are_managed(self):
        """Kept in sync on existing wikis, not only copied on creation."""
        for relative in CURATION_SOURCES + (".vitepress/config.mts",):
            with self.subTest(file=relative):
                self.assertIn(relative, MANAGED_WIKI_TEMPLATE_FILES)

    def _ensure(self, wiki: str) -> None:
        os.makedirs(wiki, exist_ok=True)
        with open(os.path.join(wiki, "home.md"), "w", encoding="utf-8") as handle:
            handle.write("# Home\n")
        manager = WikiManager.__new__(WikiManager)  # no settings/db needed here
        manager.wiki_path = wiki
        manager.wiki_home_path = os.path.join(wiki, "home.md")
        manager.ensure_wiki_structure()

    def test_existing_wiki_is_updated_to_curate_and_gains_the_scripts(self):
        with tempfile.TemporaryDirectory() as root:
            wiki = os.path.join(root, "wiki")
            old_config = os.path.join(wiki, ".vitepress", "config.mts")
            os.makedirs(os.path.dirname(old_config))
            with open(old_config, "w", encoding="utf-8") as handle:
                handle.write("sidebar,\n")  # pre-curation shell: raw generated sidebar

            self._ensure(wiki)

            with open(old_config, encoding="utf-8") as handle:
                self.assertRegex(handle.read(), WIRED, "the existing config.mts was not migrated")
            for relative in CURATION_SOURCES:
                self.assertTrue(
                    os.path.isfile(os.path.join(wiki, relative)),
                    f"{relative} was not copied into the existing wiki",
                )

    def test_existing_wiki_keeps_its_own_pages(self):
        with tempfile.TemporaryDirectory() as root:
            wiki = os.path.join(root, "wiki")
            page = os.path.join(wiki, "install.md")
            os.makedirs(wiki)
            with open(page, "w", encoding="utf-8") as handle:
                handle.write("# Install\n")

            self._ensure(wiki)

            with open(page, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "# Install\n")


if __name__ == "__main__":
    unittest.main()
