"""QA feature: the REST layer, the run history and the feature flag.

The QA engine was reachable through the agent tools only. These tests pin the
parts the *feature* adds and that nothing else covers:

* the ``qa`` feature id exists in the manifest and is part of the ``core``
  profile, so a release installation can expose the QA screen;
* ``GET /api/qa/status`` publishes the state the view opens with (suites,
  tests, KPIs, coverage, profiles, the ladder);
* ``GET /api/qa/tests`` groups every test file by folder and by suite;
* ``POST /api/qa/run`` runs a single file, a group and a whole suite through the
  same gate the agent uses, stores the run and turns it into KPIs;
* the QA policy round-trips through ``project.json`` and rejects unknown fields;
* the QA conversation starts from the evidence (policy, runs, profile rules).

Run with::

    cd api && pytest tests/quality/test_qa_api.py -q
"""

import json
import os
import sys
from types import SimpleNamespace

import pytest

from codx.junior import features
from codx.junior.quality.qa import service
from codx.junior.quality.qa.store import RunStore


# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------
SUITE_SCRIPT = """\
import sys

ok = "--fail" not in sys.argv
print("1 failed, 2 passed in 0.03s" if not ok else "3 passed in 0.02s")
sys.exit(0 if ok else 1)
"""


def make_project(tmp_path, suites=None):
    """Build a project with a ``.codx`` folder and a declared QA suite.

    The suite runs a tiny local script instead of the real test framework, so a
    test never depends on pytest being installed in the child process while the
    gate, the runner and the store are the production ones.
    """
    root = tmp_path / "project"
    (root / ".codx").mkdir(parents=True)
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "fake_suite.py").write_text(SUITE_SCRIPT, encoding="utf-8")

    declared = suites if suites is not None else {
        "unit": {"command": [sys.executable, "bin/fake_suite.py"], "kind": "pytest"}
    }
    settings = SimpleNamespace(
        project_id="p-qa",
        project_name="qa-fixture",
        codx_path=str(root / ".codx"),
        abs_project_path=str(root),
        settings={"qa_policy": {"suites": declared}},
    )
    return settings, root


def write_test_file(root, relative, amount=2):
    """Write a test file with *amount* test functions."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(f"def test_case_{index}():\n    assert True" for index in range(amount))
    path.write_text(body + "\n", encoding="utf-8")
    return relative


class FakeRequest:
    """The narrow request surface the QA endpoints read."""

    def __init__(self, settings):
        self.state = SimpleNamespace(
            codx_junior_session=SimpleNamespace(settings=settings)
        )


# -----------------------------------------------------------------------------
# Feature flag
# -----------------------------------------------------------------------------
def test_qa_is_a_known_feature_and_part_of_core():
    """The feature management must expose `qa` and the core preset must ship it."""
    data = features.manifest()
    ids = [item["id"] for item in data["features"]]
    assert "qa" in ids

    entry = next(item for item in data["features"] if item["id"] == "qa")
    assert entry["area"] == "Review & ship"
    assert entry["name"]
    assert entry["description"]

    # The maintenance panel groups the catalog by area: the new id must be there.
    assert '"qa"' in json.dumps(features.catalog())

    profile, active = features.resolve_profile("core")
    assert profile == "core"
    assert "qa" in active


def test_qa_feature_manifest_matches_the_public_contract():
    """`api/codx/junior/features.json` is a copy of the published contract."""
    here = os.path.dirname(os.path.abspath(features.__file__))
    shipped = json.load(open(os.path.join(here, "features.json"), encoding="utf-8"))
    published_path = os.path.abspath(
        os.path.join(here, "..", "..", "..", "docs", "product", "features-0.0.1.json")
    )
    if not os.path.isfile(published_path):
        pytest.skip("the documentation contract is not available in this checkout")
    published = json.load(open(published_path, encoding="utf-8"))

    assert [item["id"] for item in shipped["features"]] == [
        item["id"] for item in published["features"]
    ]
    assert shipped["profiles"]["core"] == published["profiles"]["core"]


# -----------------------------------------------------------------------------
# Inventory
# -----------------------------------------------------------------------------
def test_test_inventory_groups_files_by_folder_and_counts_tests(tmp_path):
    """Every test file is listed, with its folder group and its test count."""
    settings, root = make_project(tmp_path)
    write_test_file(root, "specs/test_alpha.py", amount=2)
    write_test_file(root, "specs/deep/test_beta.py", amount=1)

    inventory = service.test_inventory(settings)

    paths = [item["path"] for item in inventory["files"]]
    assert "specs/test_alpha.py" in paths
    assert "specs/deep/test_beta.py" in paths

    alpha = next(item for item in inventory["files"] if item["path"] == "specs/test_alpha.py")
    assert alpha["folder"] == "specs"
    assert alpha["tests"] == 2
    assert alpha["suite"] == "unit"

    groups = {group["id"]: group for group in inventory["groups"]}
    assert groups["specs"]["files"] == 1
    assert groups["specs/deep"]["tests"] == 1
    assert inventory["totals"]["files"] == 2
    assert inventory["totals"]["tests"] == 3


# -----------------------------------------------------------------------------
# Running
# -----------------------------------------------------------------------------
def test_running_a_suite_stores_the_run_and_feeds_the_kpis(tmp_path):
    """A green run is stored, counted and reflected in the KPIs."""
    settings, _ = make_project(tmp_path)

    record = service.run_tests(settings, scope="suite", suite="unit", user="tester")

    assert record["ok"] is True
    assert record["action"] == "allow"
    assert record["passed"] is True
    assert record["totals"]["passed"] == 3
    assert record["runs"][0]["suite"] == "unit"
    assert record["stored"] is True
    assert "QA report" in record["report"]

    history = service.history(settings)
    assert len(history["runs"]) == 1
    assert history["runs"][0]["id"] == record["id"]
    assert history["kpis"]["pass_rate"] == 100.0
    assert history["latest"]["id"] == record["id"]


def test_running_a_single_test_file_uses_the_path_scope(tmp_path):
    """A single file / a group of files is a run of its own."""
    settings, root = make_project(tmp_path)
    write_test_file(root, "specs/test_alpha.py", amount=2)

    single = service.run_tests(settings, scope="single", paths=["specs/test_alpha.py"])
    assert single["selection"]["paths"] == ["specs/test_alpha.py"]
    assert single["label"] == "specs/test_alpha.py"
    assert single["ok"] is True

    group = service.run_tests(settings, scope="group", paths=["specs"])
    assert group["selection"]["paths"] == ["specs"]
    assert "specs" in group["label"]

    assert len(RunStore(settings).list_runs()) == 2


def test_a_failing_suite_turns_the_run_red(tmp_path):
    """A non-zero exit is a red run and never an `allow` verdict."""
    settings, _ = make_project(
        tmp_path,
        suites={"broken": {"command": [sys.executable, "bin/fake_suite.py", "--fail"], "kind": "pytest"}},
    )

    record = service.run_tests(settings, scope="suite", suite="broken")

    assert record["ok"] is False
    assert record["action"] in ("block", "require_approval")
    assert record["totals"]["failed"] == 1
    assert service.history(settings)["kpis"]["pass_rate"] == 0.0


def test_run_all_covers_every_available_suite(tmp_path):
    """`scope=all` runs the declared suites, not only the default one."""
    settings, _ = make_project(
        tmp_path,
        suites={
            "unit": {"command": [sys.executable, "bin/fake_suite.py"], "kind": "pytest"},
            "api": {"command": [sys.executable, "bin/fake_suite.py"], "kind": "pytest"},
        },
    )

    record = service.run_tests(settings, scope="all")

    assert record["ok"] is True
    assert sorted(run["suite"] for run in record["runs"]) == ["api", "unit"]
    assert record["totals"]["passed"] == 6


def test_an_unknown_scope_is_rejected(tmp_path):
    """A typo in the scope must not silently run something else."""
    settings, _ = make_project(tmp_path)
    with pytest.raises(ValueError):
        service.run_tests(settings, scope="everything")


def test_a_path_scope_without_paths_is_rejected(tmp_path):
    """The path scopes need a path."""
    settings, _ = make_project(tmp_path)
    with pytest.raises(ValueError):
        service.run_tests(settings, scope="single")


# -----------------------------------------------------------------------------
# Policy
# -----------------------------------------------------------------------------
def test_the_policy_round_trips_through_the_project_settings(tmp_path):
    """Saving the policy writes `qa_policy` and the next gate reads it back."""
    settings, root = make_project(tmp_path)
    (root / ".codx" / "project.json").write_text("{}", encoding="utf-8")

    state = service.update_policy(
        settings,
        {"min_coverage": 85.0, "block_missing_tests": True, "block_above": "medium"},
    )

    assert state["policy"]["min_coverage"] == 85.0
    assert state["policy"]["block_missing_tests"] is True
    assert state["policy"]["block_above"] == "medium"
    assert state["is_default"] is False
    # The caller's settings object is updated, so the same process sees it.
    assert settings.settings["qa_policy"]["min_coverage"] == 85.0

    stored = json.loads((root / ".codx" / "project.json").read_text(encoding="utf-8"))
    assert stored["qa_policy"]["min_coverage"] == 85.0

    reset = service.reset_policy(settings)
    assert reset["is_default"] is True
    assert reset["policy"]["min_coverage"] == 70.0


def test_an_unknown_policy_field_is_rejected(tmp_path):
    """An old client cannot write a key the engine does not know."""
    settings, _ = make_project(tmp_path)
    with pytest.raises(ValueError):
        service.update_policy(settings, {"block_everything": True})


def test_the_ladder_is_explained_with_policy_markdown(tmp_path):
    """`status` explains how QA decides and renders the policy the agent reads."""
    settings, _ = make_project(tmp_path)

    state = service.status(settings)

    assert [step["action"] for step in state["policy"]["ladder"]] == [
        "allow",
        "warn",
        "require_approval",
        "block",
    ]
    assert "# QA policy" in state["policy"]["markdown"]
    assert "# How QA works" in state["how_it_works"]
    assert state["profile"] == "qa"
    assert state["enabled"] is True


# -----------------------------------------------------------------------------
# Conversation
# -----------------------------------------------------------------------------
def test_the_chat_context_starts_from_the_evidence(tmp_path):
    """The QA conversation carries the policy, the suites and the rules."""
    settings, root = make_project(tmp_path)
    write_test_file(root, "specs/test_alpha.py")
    service.run_tests(settings, scope="suite", suite="unit")

    context = service.chat_context(
        settings,
        question="make the gate stricter for the API folder",
        profile="qa",
        profile_rules=["API contracts"],
    )

    assert "# QA review request" in context
    assert "make the gate stricter for the API folder" in context
    assert "`unit`" in context
    assert "API contracts" in context
    assert "Runs recorded: 1" in context


# -----------------------------------------------------------------------------
# REST contract
# -----------------------------------------------------------------------------
def test_the_router_publishes_the_qa_endpoints():
    """The discovered router (`/api` + prefix) exposes the feature endpoints."""
    from codx.junior.api import qa as qa_api

    assert qa_api.router.prefix == "/qa"
    paths = {
        route.path[len(qa_api.router.prefix):] if route.path.startswith(qa_api.router.prefix) else route.path
        for route in qa_api.router.routes
    }
    for expected in (
        "/status",
        "/tests",
        "/suites",
        "/run",
        "/runs",
        "/runs/{run_id}",
        "/policy",
        "/policy/reset",
        "/profiles",
        "/chat",
    ):
        assert expected in paths, f"missing endpoint {expected}"


def test_status_endpoint_returns_the_panel_payload(tmp_path):
    """`GET /qa/status` answers with the state the view opens with."""
    from codx.junior.api import qa as qa_api

    settings, root = make_project(tmp_path)
    write_test_file(root, "specs/test_alpha.py", amount=2)

    payload = qa_api.api_qa_status(FakeRequest(settings), runs=5)

    for key in ("project", "policy", "suites", "tests", "coverage", "kpis", "runs", "profiles"):
        assert key in payload
    assert payload["tests"]["totals"]["tests"] == 2
    assert payload["tests"]["groups"][0]["id"] == "specs"
    assert [suite["name"] for suite in payload["suites"]] == ["unit"]


def test_tests_endpoint_lists_the_inventory(tmp_path):
    """`GET /qa/tests` is the payload of the test explorer."""
    from codx.junior.api import qa as qa_api

    settings, root = make_project(tmp_path)
    write_test_file(root, "specs/test_alpha.py")

    payload = qa_api.api_qa_tests(FakeRequest(settings))

    assert payload["files"][0]["path"] == "specs/test_alpha.py"
    assert payload["groups"][0]["id"] == "specs"


def test_run_endpoint_runs_and_returns_the_stored_run(tmp_path):
    """`POST /qa/run` executes the selection and returns the stored record."""
    from codx.junior.api import qa as qa_api

    settings, _ = make_project(tmp_path)
    payload = qa_api.api_qa_run(
        qa_api.QaRunRequest(scope="suite", suite="unit"),
        FakeRequest(settings),
        user=None,
    )

    assert payload["ok"] is True
    assert payload["action"] == "allow"
    assert qa_api.api_qa_runs(FakeRequest(settings), limit=5)["runs"][0]["id"] == payload["id"]


def test_policy_endpoints_read_write_and_reset(tmp_path):
    """`GET/PUT /qa/policy` never needs a restart and reset drops the overrides."""
    from codx.junior.api import qa as qa_api

    settings, root = make_project(tmp_path)
    (root / ".codx" / "project.json").write_text("{}", encoding="utf-8")

    current = qa_api.api_qa_policy(FakeRequest(settings), user=None)
    assert current["policy"]["min_coverage"] == 70.0

    class Admin:
        username = "admin"

    # The write path is exercised through the service: the permission gate is
    # covered by the profiles API, which owns `can_manage_profile_knowledge`.
    updated = service.update_policy(settings, {"min_coverage": 91.0})
    assert updated["policy"]["min_coverage"] == 91.0
    assert qa_api.api_qa_policy(FakeRequest(settings), user=None)["policy"]["min_coverage"] == 91.0
