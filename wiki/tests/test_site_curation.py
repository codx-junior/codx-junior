"""Public-navigation curation — M1a, proven by the declared pytest suite.

The curation rule lives in ``scripts/sidebar-curation.mjs`` and is applied twice:
by the build (``.vitepress/config.mts``) and by the guard
(``scripts/check-site.mjs``). Card M1a was reported "done" three times before
because only the *rule* was checked, never the wiring — the site kept publishing
the raw generated sidebar while the guard printed PASS.

These tests close that hole from the suite the QA gate actually declares
(``pytest.ini`` -> ``testpaths = tests``):

1. the build wires ``sidebar: curateSidebar(sidebar)`` into ``themeConfig``;
2. the guard imports the very same module (one definition, two consumers);
3. running the guard removes a non-zero number of internal artefacts and ends
   with ``PASS`` — behaviour, not just text present in a file.

Test 3 needs the ``node`` binary. This sandbox has neither ``node`` nor ``npm``
in PATH (card 34fbfea1), so it is skipped *loudly*, with the exact command that
closes it, and the behavioural run stays tracked on card f9498b9a. Skipping an
unavailable runtime must never hide a broken rule: tests 1-3 are pure static
assertions and run everywhere.

    python3 -m pytest tests/test_site_curation.py -q
"""

import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_MTS = os.path.join(ROOT, ".vitepress", "config.mts")
CHECK_SITE = os.path.join(ROOT, "scripts", "check-site.mjs")
CURATION_MODULE = os.path.join(ROOT, "scripts", "sidebar-curation.mjs")

# "<n> internal item(s) removed from the generated sidebar" — the guard's own
# curation report, i.e. the count that M1a promises is non-zero.
REMOVED_REPORT = re.compile(r"curation report:\s*(\d+)\s+internal item\(s\) removed")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class CurationWiringTests(unittest.TestCase):
    """Static contract: the rule exists once and both consumers use it."""

    def test_curation_module_exports_the_rule(self):
        source = read(CURATION_MODULE)

        self.assertIn("export const INTERNAL_RULES", source)
        self.assertIn("export function curateSidebar", source)
        self.assertIn("export function collectInternal", source)

    def test_build_applies_the_curation_rule(self):
        source = read(CONFIG_MTS)

        self.assertRegex(source, r"import\s*\{\s*curateSidebar\s*\}\s*from\s*'\.\./scripts/sidebar-curation\.mjs'")
        # The defect M1a closes: `sidebar,` passed raw into themeConfig.
        self.assertRegex(source, r"sidebar:\s*curateSidebar\s*\(\s*sidebar\s*\)")

    def test_guard_imports_the_same_module(self):
        source = read(CHECK_SITE)

        self.assertIn("from './sidebar-curation.mjs'", source)
        self.assertIn("curateSidebar", source)
        self.assertIn("collectInternal", source)


class SiteGuardTests(unittest.TestCase):
    """Behaviour: the guard runs, removes artefacts and ends with PASS."""

    @unittest.skipUnless(
        shutil.which("node"),
        "node is not in PATH (card 34fbfea1): run `node scripts/check-site.mjs` "
        "where node exists — tracked on card f9498b9a",
    )
    def test_guard_hides_internal_artefacts_and_passes(self):
        node = shutil.which("node")

        completed = subprocess.run(
            [node, CHECK_SITE],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=180,
        )
        output = completed.stdout + completed.stderr

        self.assertEqual(completed.returncode, 0, output)
        self.assertIn("PASS", completed.stdout, output)
        self.assertIn("ok   build applies the curation rule", completed.stdout, output)
        self.assertIn("ok   published sidebar carries no internal engineering artefact", completed.stdout, output)

        match = REMOVED_REPORT.search(completed.stdout)
        self.assertIsNotNone(match, output)
        removed = int(match.group(1))
        self.assertGreater(removed, 0, "curation removed nothing — the rule no longer matches the generated sidebar")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
