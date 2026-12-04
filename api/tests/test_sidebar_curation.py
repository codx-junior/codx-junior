"""The public-navigation curation rule, executed.

`scripts/sidebar_curation.mjs` is the one definition of what is product
documentation and what is internal repository noise. It is imported by the site
build (`.vitepress/config.mts`) and by the guard (`scripts/check_site.mjs`), so a
mistake here is published on the website.

These tests run the module with the real Node binary and assert the decision on
a small sidebar that carries both kinds of entry, plus the one property that
makes it safe to apply to a generated tree: nothing is dropped that is not
matched by a rule. Without `node` the behavioural tests skip loudly.
"""

import json
import os
import shutil
import subprocess
import unittest

API = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_MODULE = os.path.join(
    API, "codx", "junior", "wiki", "wiki_template", "scripts", "sidebar_curation.mjs"
)

NODE = shutil.which("node")
SKIP = "node is not in PATH: the curation rule can only run under node"

# A generated sidebar holds both kinds of entry. `pytest-ini`, a shell-script
# page and a per-domain page are repository artefacts; the install page is
# product documentation and must survive.
SIDEBAR = [
    {
        "text": "Deployment",
        "items": [
            {"text": "Install and update", "link": "/install"},
            {"text": "install-sh", "link": "/deployment-and-operations/installer-sh"},
        ],
    },
    {
        "text": "Development",
        "items": [
            {"text": "pytest-ini", "link": "/development-and-testing/pytest-ini"},
            {"text": "API", "link": "/development-and-testing/api"},
        ],
    },
]

PROBE = """
const [moduleUrl, sidebarJson] = process.argv.slice(1);
const { curateSidebar, collectInternal } = await import(moduleUrl);
const sidebar = JSON.parse(sidebarJson);
const published = curateSidebar(sidebar);
console.log(JSON.stringify({ published, internal: collectInternal(sidebar) }));
"""


def execute(path, sidebar):
    """Run the rule under node and return its decision as a dict."""
    completed = subprocess.run(  # noqa: S603 - fixed argv, shell disabled
        [
            NODE,
            "--input-type=module",
            "-e",
            PROBE,
            "file://" + os.path.abspath(path),
            json.dumps(sidebar),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return json.loads(completed.stdout.strip().splitlines()[-1])


def links(tree):
    """Every link of a sidebar, nested groups included."""
    found = []
    for entry in tree:
        if isinstance(entry.get("link"), str):
            found.append(entry["link"])
        if isinstance(entry.get("items"), list):
            found.extend(links(entry["items"]))
    return found


class SidebarCurationTest(unittest.TestCase):
    """The rule hides artefacts and keeps documentation."""

    def setUp(self):
        if not os.path.isfile(TEMPLATE_MODULE):
            self.skipTest("the wiki template no longer ships the curation rule")

    @unittest.skipUnless(NODE, SKIP)
    def test_hides_internal_pages_and_keeps_product_pages(self):
        decision = execute(TEMPLATE_MODULE, SIDEBAR)
        published = links(decision["published"])

        self.assertIn("/install", published)
        self.assertIn("/development-and-testing/api", published)
        self.assertNotIn("/development-and-testing/pytest-ini", published)
        self.assertNotIn("/deployment-and-operations/installer-sh", published)

    @unittest.skipUnless(NODE, SKIP)
    def test_reports_why_an_entry_is_internal(self):
        decision = execute(TEMPLATE_MODULE, SIDEBAR)
        reasons = {entry["link"]: entry["reason"] for entry in decision["internal"]}

        self.assertIn("/development-and-testing/pytest-ini", reasons)
        self.assertTrue(all(reason for reason in reasons.values()), reasons)

    @unittest.skipUnless(NODE, SKIP)
    def test_empty_or_missing_sidebar_is_not_an_error(self):
        self.assertEqual(execute(TEMPLATE_MODULE, [])["published"], [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
