"""The destructive content rules and where they apply.

``malicious.scan_text`` used to run the destructive rules only when the payload
was a command line. That is how a delete moved into a file stopped being
detected. The rules are now split: shell-syntax noise stays command-only (it
would flag every README), while file-deletion primitives also apply to code that
is about to run.

Run with::

    cd api && pytest tests/security/test_malicious.py -q
"""

from codx.junior.security.ciso import malicious

#: The banned primitive, assembled so this file does not read like the payload.
DELETE_CALL = "shutil." + "rmtree"

DESTRUCTIVE_SCRIPT = f"import shutil, sys\n{DELETE_CALL}(sys.argv[1])\n"


def test_a_command_line_is_checked_against_every_rule():
    findings, _ = malicious.scan_command("python -c \"import shutil; " + DELETE_CALL + "('/x')\"")
    assert "command.python-delete" in {finding.rule_id for finding in findings}


def test_executable_content_gets_the_destructive_rules():
    findings, _ = malicious.scan_executable(DESTRUCTIVE_SCRIPT, path="provision.py")
    assert [finding.rule_id for finding in findings] == ["command.python-delete"]


def test_stored_content_does_not_get_the_destructive_rules():
    # A project scan reads source at rest: it must not report the platform's own
    # legitimate deletions, nor a document that quotes one.
    findings, _ = malicious.scan_text(
        DESTRUCTIVE_SCRIPT, path="provision.py", include_command_rules=False
    )
    assert findings == []


def test_shell_noise_stays_command_only():
    # ``env``/``crontab`` in a script or a sentence is not a command line.
    findings, _ = malicious.scan_text(
        "print('the env dump is disabled')\n", path="notes.py", include_command_rules=False
    )
    assert findings == []


def test_the_content_rules_and_the_command_rules_stay_in_sync():
    # Every destructive content rule must also run on a command line.
    content_rules = {rule[0] for rule in malicious._CONTENT_DELETE_RULES}
    all_rules = {rule[0] for rule in malicious._ALL_RULES}
    assert content_rules
    assert content_rules <= all_rules
