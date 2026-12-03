"""Scanner domains: code about to run vs. code at rest.

``collect_findings`` runs the malicious detector with the shell rules off, so a
README or a fixture quoting a delete does not turn every project scan red. Code
that is about to be handed to an interpreter is a different artifact, and
``scan_executable_content`` inspects it with the destructive content rules in the
``command`` domain — which is why a delete moved into a script is blocked.

Run with::

    cd api && pytest tests/security/test_scanner.py -q
"""

from codx.junior.security.ciso import scanner

#: The banned primitive, assembled so this file does not read like the payload.
DELETE_CALL = "shutil." + "rmtree"

DESTRUCTIVE_SCRIPT = f"import shutil, sys\n{DELETE_CALL}(sys.argv[1])\n"


def test_executable_content_is_blocked():
    verdict = scanner.scan_executable_content(DESTRUCTIVE_SCRIPT, path="provision.py")
    assert verdict.blocked is True
    assert "command.python-delete" in {finding.rule_id for finding in verdict.findings}


def test_the_same_content_at_rest_is_not_blocked():
    verdict = scanner.scan_content(DESTRUCTIVE_SCRIPT, path="provision.py")
    assert verdict.blocked is False


def test_collect_findings_switches_on_the_executable_flag():
    at_rest, _ = scanner.collect_findings(DESTRUCTIVE_SCRIPT, path="provision.py")
    executable, _ = scanner.collect_findings(
        DESTRUCTIVE_SCRIPT, path="provision.py", executable=True
    )
    assert at_rest == []
    assert {finding.rule_id for finding in executable} == {"command.python-delete"}


def test_executable_content_still_reports_secrets():
    payload = 'TOKEN = "ghp_' + "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8" + '"\n'
    verdict = scanner.scan_executable_content(payload, path="provision.py")
    assert "secret.github-token" in {finding.rule_id for finding in verdict.findings}
