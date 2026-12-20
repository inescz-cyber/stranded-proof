"""Direct-mode tests for StrandedProof.

LLM mock is DOUBLE-ENCODED (gltest 0.30 auto-parses JSON mocks to dict;
v0.4 stdlib exec_prompt json mode expects text) — same fix as
AppealableBountyJudge tests.
"""

import json

import pytest

from tests.direct.conftest import to_hex

CONTRACT = "contracts/StrandedProof.py"
# Real trap figures (micro): balance 0.044416, settled 0, gate 0.425,
# cheapest session 0.46.
STRANDED = {"found": 1, "identity_match": 1, "balance_micro": 44416,
            "settled_micro": 0, "gate_micro": 425000,
            "min_session_micro": 460000}
FUNDED = {"found": 1, "identity_match": 1, "balance_micro": 2000000,
          "settled_micro": 500000, "gate_micro": 425000,
          "min_session_micro": 460000}
MISSING = {"found": 0, "identity_match": 0, "balance_micro": 0,
           "settled_micro": 0, "gate_micro": 0, "min_session_micro": 0}


def _register(vm, contract, sender):
    vm.sender = sender
    return contract.register_case(
        "FLOP testnet", "5FHcExampleAgent",
        "https://faucet.example.com/limits",
        "https://explorer.example.com/agent/5FHcExampleAgent",
        44416, 0, 425000, 460000,
    )


def _mock(vm, figures):
    vm.mock_web(r".*example\.com.*",
                {"status": 200, "body": "balance 0.044416 settled 0 gate 0.425 session 0.46"})
    vm.mock_llm(r".*extract figures.*", json.dumps(json.dumps(figures)))


def test_register_and_views(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    cid = _register(direct_vm, c, direct_alice)
    assert cid == 0
    assert c.get_case_count() == 1
    case = c.get_case(0)
    assert case["status"] == "registered"
    assert case["limits_host"] == "faucet.example.com"
    assert case["account_host"] == "explorer.example.com"
    assert case["submitter"] == to_hex(direct_alice)
    assert c.is_stranded(0) is False


def test_verify_stranded_attests(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, STRANDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    case = c.get_case(0)
    assert case["status"] == "attested"
    assert case["verdict"] == "stranded"
    assert case["found_balance_micro"] == 44416
    assert c.is_stranded(0) is True


def test_verify_funded_rejected(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, FUNDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    assert c.get_case(0)["status"] == "rejected"
    assert c.is_stranded(0) is False


def test_verify_missing_unverifiable(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, MISSING)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    assert c.get_case(0)["status"] == "unverifiable"


def test_zero_balance_not_stranded(direct_vm, direct_deploy, direct_alice):
    # Zero balance has a starter path; the trap is nonzero-but-too-small.
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, {**STRANDED, "balance_micro": 0})
    direct_vm.sender = direct_alice
    c.verify_case(0)
    assert c.get_case(0)["status"] == "rejected"


def test_double_verify_reverts(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, STRANDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    with direct_vm.expect_revert("Case is not awaiting verification"):
        c.verify_case(0)


def test_challenge_revokes_when_funded(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, STRANDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    direct_vm.clear_mocks()
    _mock(direct_vm, FUNDED)
    direct_vm.sender = direct_bob
    c.challenge_case(0, "https://explorer.example.com/agent/5FHcExampleAgent")
    case = c.get_case(0)
    assert case["status"] == "revoked"
    assert case["challenge_count"] == 1
    assert c.is_stranded(0) is False


def test_challenge_keeps_attestation_when_still_stranded(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, STRANDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    direct_vm.sender = direct_bob
    c.challenge_case(0, "https://explorer.example.com/agent/5FHcExampleAgent")
    case = c.get_case(0)
    assert case["status"] == "attested"
    assert case["challenge_count"] == 1


def test_submitter_cannot_challenge_own(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, STRANDED)
    direct_vm.sender = direct_alice
    c.verify_case(0)
    with direct_vm.expect_revert("Submitter cannot challenge own case"):
        c.challenge_case(0, "https://explorer.example.com/x")


def test_challenge_unverified_reverts(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    direct_vm.sender = direct_bob
    with direct_vm.expect_revert("Only an attested case can be challenged"):
        c.challenge_case(0, "https://explorer.example.com/x")


def test_bad_urls_rejected(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    for bad in ("http://faucet.example.com/limits",
                "https://localhost/limits",
                "https://127.0.0.1/limits",
                "https://10.0.0.5/limits",
                # Query/fragment text must not disguise the real host:
                # these fetch localhost / a private IP / a .local name
                # while the old parser read the @-suffix as the host.
                "https://localhost?x=@faucet.example.com",
                "https://127.0.0.1?x=@faucet.example.com",
                "https://nas.local#@faucet.example.com",
                "https://[::1]/limits",
                "https://127.1/limits",
                "https://intranet/limits",
                "https://?x=faucet.example.com",
                "https:///limits",
                "https://faucet.example.com:abc/limits",
                "https://faucet.example.com:99999/limits",
                "https://%66aucet.example.com/limits",
                "https://evil.example.org\\@faucet.example.com",
                "https://faucet..example.com/limits"):
        with direct_vm.expect_revert("Evidence URL"):
            c.register_case("Net", "agent", bad,
                            "https://explorer.example.com/a", 1, 0, 2, 3)


def test_zero_gate_rejected(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Gate and cheapest session must be positive"):
        c.register_case("Net", "agent", "https://faucet.example.com/limits",
                        "https://explorer.example.com/a", 1, 0, 0, 3)


def test_unknown_case_reverts(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Case does not exist"):
        c.verify_case(7)
    with direct_vm.expect_revert("Case does not exist"):
        c.get_case(7)


def _attested(vm, deploy, alice):
    c = deploy(CONTRACT)
    _register(vm, c, alice)
    _mock(vm, STRANDED)
    vm.sender = alice
    c.verify_case(0)
    assert c.get_case(0)["status"] == "attested"
    vm.clear_mocks()
    return c


def test_challenge_other_network_host_cannot_revoke(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    # Steward case exactly: same agent id, account page on another
    # network showing a balance above the session minimum.
    c = _attested(direct_vm, direct_deploy, direct_alice)
    _mock(direct_vm, FUNDED)
    direct_vm.sender = direct_bob
    with direct_vm.expect_revert("Counter-evidence host does not match"):
        c.challenge_case(
            0, "https://other-network.example.org/agent/5FHcExampleAgent")
    case = c.get_case(0)
    assert case["status"] == "attested"
    assert case["challenge_count"] == 0
    assert c.is_stranded(0) is True


def test_challenge_same_host_identity_mismatch_cannot_revoke(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    c = _attested(direct_vm, direct_deploy, direct_alice)
    _mock(direct_vm, {**FUNDED, "identity_match": 0})
    direct_vm.sender = direct_bob
    c.challenge_case(0, "https://explorer.example.com/agent/5FHcExampleAgent")
    case = c.get_case(0)
    assert case["status"] == "attested"
    assert case["challenge_count"] == 1
    assert c.is_stranded(0) is True


def test_challenge_same_host_identity_match_funded_revokes(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    c = _attested(direct_vm, direct_deploy, direct_alice)
    _mock(direct_vm, FUNDED)
    direct_vm.sender = direct_bob
    c.challenge_case(0, "https://explorer.example.com/agent/5FHcExampleAgent")
    case = c.get_case(0)
    assert case["status"] == "revoked"
    assert case["challenge_count"] == 1
    assert "Identity match 1" in case["reasons"]
    assert c.is_stranded(0) is False


def test_verify_identity_mismatch_unverifiable(
        direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    _register(direct_vm, c, direct_alice)
    _mock(direct_vm, {**STRANDED, "identity_match": 0})
    direct_vm.sender = direct_alice
    c.verify_case(0)
    case = c.get_case(0)
    assert case["status"] == "unverifiable"
    assert case["verdict"] == "unverifiable"
    assert c.is_stranded(0) is False


# --- Steward rejection (reviewed 19 Dec 2026): parse the URL
# authority before stripping userinfo/ports, compare the normalized
# hostname, never text that can include the query. ---

SPOOFED_COUNTER_URLS = (
    # Real host evil.example.org; registered host only in query.
    "https://evil.example.org?x=@explorer.example.com",
    "https://evil.example.org?next=https://explorer.example.com/agent/x",
    # Real host evil.example.org; registered host only in fragment.
    "https://evil.example.org#@explorer.example.com",
    # Userinfo spoof: registered host is the userinfo, not the host.
    "https://explorer.example.com@evil.example.org/agent/x",
    "https://explorer.example.com:443@evil.example.org/agent/x",
    # Subdomain / suffix spoofs of the registered host.
    "https://explorer.example.com.evil.example.org/agent/x",
    "https://fakeexplorer.example.com/agent/x",
    "https://sub.explorer.example.com/agent/x",
)


def test_challenge_spoofed_host_cannot_revoke(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    c = _attested(direct_vm, direct_deploy, direct_alice)
    _mock(direct_vm, FUNDED)
    direct_vm.sender = direct_bob
    for spoof in SPOOFED_COUNTER_URLS:
        with direct_vm.expect_revert("Counter-evidence host does not match"):
            c.challenge_case(0, spoof)
    case = c.get_case(0)
    assert case["status"] == "attested"
    assert case["challenge_count"] == 0
    assert c.is_stranded(0) is True


@pytest.mark.parametrize("counter_url", (
    "https://explorer.example.com/agent/5FHcExampleAgent",
    # Same normalized hostname: case, trailing dot, port, userinfo.
    "https://EXPLORER.EXAMPLE.COM/agent/5FHcExampleAgent",
    "https://explorer.example.com./agent/5FHcExampleAgent",
    "https://explorer.example.com:8443/agent/5FHcExampleAgent",
    "https://someone@explorer.example.com/agent/5FHcExampleAgent",
    # @ in path/query/fragment is not authority text and must not
    # shift the compared hostname away from the real one.
    "https://explorer.example.com/@evil.example.org",
    "https://explorer.example.com/agent/x?next=@evil.example.org",
    "https://explorer.example.com/agent/x#@evil.example.org",
    "https://explorer.example.com?agent=5FHcExampleAgent",
))
def test_challenge_same_normalized_host_revokes(
        direct_vm, direct_deploy, direct_alice, direct_bob, counter_url):
    c = _attested(direct_vm, direct_deploy, direct_alice)
    _mock(direct_vm, FUNDED)
    # The shared web mock is case-sensitive; the uppercase-host
    # variant needs its own pattern.
    direct_vm.mock_web(r"(?i).*example\.com.*",
                       {"status": 200, "body": "funded"})
    direct_vm.sender = direct_bob
    c.challenge_case(0, counter_url)
    case = c.get_case(0)
    assert case["status"] == "revoked"
    assert case["challenge_count"] == 1


def test_register_normalizes_hosts_from_authority(
        direct_vm, direct_deploy, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    c.register_case(
        "FLOP testnet", "5FHcExampleAgent",
        "https://someone@FAUCET.example.com.:8443/limits?x=@evil.example.org",
        "https://explorer.example.com?agent=5FHcExampleAgent",
        44416, 0, 425000, 460000,
    )
    case = c.get_case(0)
    assert case["limits_host"] == "faucet.example.com"
    assert case["account_host"] == "explorer.example.com"
