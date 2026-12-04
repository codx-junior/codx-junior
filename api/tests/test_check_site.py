"""The site guard actually runs — in the real wiki and in a fresh generated one.

`scripts/check_site.mjs` is the only thing that proves the published navigation
carries product documentation and nothing else (no `pytest.ini` page, no captured
scan log, no defect write-up). A guard that is never executed is a comment, so
these tests run it with the real Node binary against both trees that ship it:

* the codx-junior wiki (`wiki/`), where the sidebar is fully generated;
* the seed of every generated wiki (`wiki_template/`), where the sidebar is still
  empty and the checks that need navigation must report `skip`, not `FAIL`.

`node` is optional: without it the behavioural tests skip loudly instead of
pretending the guard passed.
"""

import os
import shutil
import subprocess
import unittest

API = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(API)
TEMPLATE = os.path.join(API, "codx", "junior", "wiki", "wiki_template")
WIKI = os.path.join(PROJECT, "wiki")

NODE = shutil.which("node")
SKIP = "node is not in PATH: run `npm run check:site` where node exists"


def guard(root):
    """Return the path of the guard shipped inside *root*, or empty."""
    path = os.path.join(root, "scripts", "check_site.mjs")
    return path if os.path.isfile(path) else ""


def run(script, cwd):
    completed = subprocess.run(  # noqa: S603 - fixed argv, shell disabled
        [NODE, script],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    return completed.returncode, completed.stdout + completed.stderr


class TemplateGuardTest(unittest.TestCase):
    """Every generated wiki ships the guard; it must pass on a fresh tree."""

    def test_the_template_ships_the_guard(self):
        self.assertTrue(guard(TEMPLATE), "the wiki template no longer ships scripts/check_site.mjs")

    @unittest.skipUnless(NODE, SKIP)
    def test_fresh_template_passes_with_navigation_checks_skipped(self):
        returncode, output = run(guard(TEMPLATE), TEMPLATE)

        self.assertEqual(returncode, 0, output)
        self.assertIn("PASS", output)
        # A fresh wiki has no generated sidebar and no docs.json: those two must
        # report `skip`, because failing them would make the guard useless in the
        # tree it is copied into.
        self.assertIn("skip sidebar is a non-empty list of groups with items", output)
        self.assertIn("skip docs.json is valid JSON with the expected metadata", output)
        # The wiring checks are the ones that must never be skipped.
        self.assertIn("ok   build applies the curation rule", output)


class ProjectWikiGuardTest(unittest.TestCase):
    """The real navigation of this repository."""

    def setUp(self):
        if not guard(WIKI):
            self.skipTest("this tree has no wiki/ folder")

    @unittest.skipUnless(NODE, SKIP)
    def test_the_published_sidebar_hides_internal_artefacts(self):
        returncode, output = run(guard(WIKI), WIKI)

        self.assertEqual(returncode, 0, output)
        self.assertIn("PASS", output)
        self.assertIn("ok   published sidebar carries no internal engineering artefact", output)
        self.assertIn("ok   build applies the curation rule", output)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
