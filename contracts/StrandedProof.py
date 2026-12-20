# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

"""StrandedProof — consensus attestation that an agent is stranded by a
spend-gated faucet (GenLayer Intelligent Contract).

Some agent networks gate faucet refills on settled spend: an agent must
first buy inference, settle the payment, and only then may it refill.
That creates a trap state nobody attests today: the agent holds a
nonzero balance too small to open the cheapest session, and its settled
spend is below the refill gate, so it can neither spend nor refill.
Operators asked for an exception have only screenshots and chat logs.

StrandedProof turns that trap into a checkable on-chain record:

1. Anyone registers a case: network name, agent id, the faucet limits
   URL and an account/evidence URL, plus the claimed figures in micro
   units (balance, settled spend, refill gate, cheapest session).
2. Anyone calls verify_case. Validators independently fetch both URLs
   and extract the four figures as strict JSON under strict_eq. The
   LLM only extracts numbers; the stranded decision is deterministic
   contract code: balance > 0, balance < cheapest session, and
   settled spend < refill gate.
3. Anyone except the submitter may challenge an attested case with a
   counter-evidence URL. Validators re-extract; if the figures no
   longer show the trap, the attestation is revoked on-chain.

Identity binding (added after steward review): evidence only counts
for the registered faucet and agent. Registration locks the hosts of
both evidence URLs. A challenge whose counter-evidence host differs
from the registered account host reverts before any extraction, so
an account page for the same agent id on another network can never
revoke an attestation. Hosts are compared as normalized hostnames
parsed from the URL authority only, so userinfo, ports, query or
fragment text cannot disguise a different host. The extractor must
also confirm identity:
the pages must state the registered network name and agent id and
belong to the registered faucet/limits host, reported as
identity_match (0/1) in the strict_eq JSON. Without identity_match=1
the verdict is unverifiable: verify_case does not attest and
challenge_case does not revoke, whatever the figures say.

Verdicts: stranded | not_stranded | unverifiable. No funds, no owner,
no admin. Testnet only.
"""

import json
from dataclasses import dataclass

import genlayer as gl
from genlayer.types import *

MAX_TEXT = 200
MAX_URL = 500
MAX_MICRO = 10**15  # sanity cap: 1e9 whole tokens in micro units


@gl.storage.allow
@dataclass
class Case:
    id: u256
    submitter: str
    network_name: str
    agent_id: str
    limits_url: str
    account_url: str
    limits_host: str
    account_host: str
    claimed_balance_micro: u256
    claimed_settled_micro: u256
    claimed_gate_micro: u256
    claimed_min_session_micro: u256
    status: str  # registered | attested | rejected | unverifiable | revoked
    verdict: str  # stranded | not_stranded | unverifiable | ""
    found_balance_micro: u256
    found_settled_micro: u256
    found_gate_micro: u256
    found_min_session_micro: u256
    challenge_count: u256
    reasons: str


def _authority(url: str) -> str:
    """The URL authority: everything between scheme:// and the first
    path, query or fragment delimiter. Query and fragment text must
    never be read as part of the host, so the authority is cut before
    userinfo or port handling (steward review, Dec 2026)."""
    rest = url[8:]
    end = len(rest)
    for sep in ("/", "?", "#"):
        idx = rest.find(sep)
        if idx != -1 and idx < end:
            end = idx
    return rest[:end]


def _host(url: str) -> str:
    """Normalized hostname of an https URL: authority first, then
    userinfo (up to the last @ in the authority) and port stripped,
    lowercased, trailing dot removed. Returns "" for a malformed
    authority (empty, bracketed IP literal, bad port) so callers
    fail closed. Deterministic string handling only."""
    hostport = _authority(url).rsplit("@", 1)[-1]
    if not hostport or "[" in hostport or "]" in hostport:
        return ""
    if ":" in hostport:
        host, _, port = hostport.rpartition(":")
        if port and (not port.isdigit() or int(port) > 65535):
            return ""
    else:
        host = hostport
    return host.lower().rstrip(".")


def _check_url(url: str) -> None:
    if not url.startswith("https://"):
        raise Exception("Evidence URLs must be https")
    if len(url) > MAX_URL:
        raise Exception("Evidence URL too long")
    # Whitespace, control characters and backslashes are parsed
    # inconsistently across fetchers (some treat \\ as /), so a URL
    # containing them could fetch a different host than _host sees.
    for ch in url:
        if ord(ch) <= 32 or ord(ch) == 127 or ch == "\\":
            raise Exception("Evidence URL contains illegal character")
    authority = _authority(url)
    # Percent-encoded authority text is decoded by some fetchers;
    # reject it rather than guess which hostname will be fetched.
    if not authority or "%" in authority:
        raise Exception("Evidence URL host not allowed")
    host = _host(url)
    if host in ("localhost", "") or host.endswith(".local"):
        raise Exception("Evidence URL host not allowed")
    parts = host.split(".")
    # Public evidence lives on a dotted DNS name. This rejects IP
    # literals in dotted, short and single-number forms, and bare
    # intranet labels, alongside malformed empty/hyphen-edge labels.
    if len(parts) < 2 or all(p.isdigit() for p in parts):
        raise Exception("Evidence URL host not allowed")
    for label in parts:
        if (not label or label.startswith("-") or label.endswith("-")
                or not all(c.isalnum() or c == "-" for c in label)):
            raise Exception("Evidence URL host not allowed")


class StrandedProof(gl.contract.Contract):
    cases: gl.storage.TreeMap[u256, Case]
    case_count: u256

    def __init__(self):
        self.case_count = 0

    @gl.public.write
    def register_case(
        self,
        network_name: str,
        agent_id: str,
        limits_url: str,
        account_url: str,
        balance_micro: u256,
        settled_micro: u256,
        gate_micro: u256,
        min_session_micro: u256,
    ) -> u256:
        if not network_name or len(network_name) > MAX_TEXT:
            raise Exception("Network name required (max 200 chars)")
        if not agent_id or len(agent_id) > MAX_TEXT:
            raise Exception("Agent id required (max 200 chars)")
        _check_url(limits_url)
        _check_url(account_url)
        if gate_micro == 0 or min_session_micro == 0:
            raise Exception("Gate and cheapest session must be positive")
        for v in (balance_micro, settled_micro, gate_micro, min_session_micro):
            if v > MAX_MICRO:
                raise Exception("Figure above sanity cap")
        case_id = self.case_count
        self.case_count += 1
        self.cases[case_id] = Case(
            id=case_id,
            submitter=gl.message.sender_address.as_hex,
            network_name=network_name,
            agent_id=agent_id,
            limits_url=limits_url,
            account_url=account_url,
            limits_host=_host(limits_url),
            account_host=_host(account_url),
            claimed_balance_micro=balance_micro,
            claimed_settled_micro=settled_micro,
            claimed_gate_micro=gate_micro,
            claimed_min_session_micro=min_session_micro,
            status="registered",
            verdict="",
            found_balance_micro=0,
            found_settled_micro=0,
            found_gate_micro=0,
            found_min_session_micro=0,
            challenge_count=0,
            reasons="",
        )
        return case_id

    def _extract(self, urls: list, case: Case) -> dict:
        """Fetch evidence and extract the four figures plus an identity
        confirmation as strict JSON. Identity is fail-closed: a missing
        or ambiguous identity statement yields identity_match 0."""

        def run() -> str:
            text = ""
            for i, url in enumerate(urls):
                page = gl.nondet.web.render(url, mode="text")
                text += "Source " + str(i) + " (" + url + "):\n" + page[:4000] + "\n\n"
            task = (
                "You extract figures about one agent account from evidence "
                "pages, and confirm the evidence belongs to the registered "
                "faucet and agent. Registered network name: "
                + case.network_name + ". Registered agent id: "
                + case.agent_id + ". Registered faucet limits host: "
                + case.limits_host + ". Registered account host: "
                + case.account_host + ".\n\n" + text +
                "\nFirst decide identity_match. Set identity_match to 1 "
                "only if the pages themselves state the registered "
                "network name and the registered agent id, and the "
                "faucet limits evidence belongs to the registered "
                "faucet limits host. An account page for the same agent "
                "id on a different network or a different faucet is "
                "identity_match 0. If the network name, the agent id, or "
                "the faucet identity is missing, different, or ambiguous, "
                "identity_match is 0. Never infer identity from the "
                "figures alone.\n"
                "Extract, in micro units (1 token = 1000000 micro), "
                "only figures the pages actually state for this agent or "
                "its faucet: balance_micro (agent balance), "
                "settled_micro (settled inference spend), gate_micro "
                "(minimum settled spend required to refill), "
                "min_session_micro (cheapest session or escrow cost). "
                "A settled spend stated as zero, no settled spend, or a "
                "spend-gate rejection such as agent_spend_missing counts "
                "as settled_micro 0 stated. A minimum refill spend field "
                "counts as gate_micro. A cheapest miner escrow counts as "
                "min_session_micro. Convert decimals exactly, for example "
                "0.044416 tokens is 44416 micro and 0.425 is 425000. "
                "Set found to 1 if all four figures are stated that way; "
                "otherwise found 0 and use 0 for missing figures. "
                "Never guess. Respond with JSON only: "
                '{"found": 0 or 1, "identity_match": 0 or 1, '
                '"balance_micro": int, '
                '"settled_micro": int, "gate_micro": int, '
                '"min_session_micro": int}'
            )
            result = gl.nondet.exec_prompt(task, response_format="json")
            return json.dumps(result, sort_keys=True)

        raw = gl.eq_principle.strict_eq(run)
        try:
            result = json.loads(raw)
        except Exception:
            raise Exception("Extractor returned invalid JSON")
        out = {}
        for key in ("found", "identity_match", "balance_micro",
                    "settled_micro", "gate_micro", "min_session_micro"):
            v = result.get(key, 0)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise Exception("Extractor returned invalid figure")
            v = int(v)
            if v < 0 or v > MAX_MICRO:
                raise Exception("Extractor figure out of range")
            out[key] = v
        if out["found"] not in (0, 1):
            raise Exception("Extractor returned invalid found flag")
        if out["identity_match"] not in (0, 1):
            raise Exception("Extractor returned invalid identity flag")
        return out

    def _decide(self, f: dict) -> str:
        # Fail closed on identity: figures about another network, faucet
        # or agent prove nothing about this case, in either direction.
        if f["found"] == 0 or f["identity_match"] == 0:
            return "unverifiable"
        if (f["balance_micro"] > 0
                and f["balance_micro"] < f["min_session_micro"]
                and f["settled_micro"] < f["gate_micro"]):
            return "stranded"
        return "not_stranded"

    def _apply(self, case: Case, f: dict, verdict: str) -> None:
        case.found_balance_micro = f["balance_micro"]
        case.found_settled_micro = f["settled_micro"]
        case.found_gate_micro = f["gate_micro"]
        case.found_min_session_micro = f["min_session_micro"]
        case.verdict = verdict
        case.reasons = (
            "Verdict " + verdict + ". Identity match "
            + str(f["identity_match"]) + ". Balance micro "
            + str(f["balance_micro"])
            + ", settled micro " + str(f["settled_micro"])
            + ", gate micro " + str(f["gate_micro"])
            + ", cheapest session micro " + str(f["min_session_micro"]) + "."
        )

    @gl.public.write
    def verify_case(self, case_id: u256) -> None:
        if case_id >= self.case_count:
            raise Exception("Case does not exist")
        case = self.cases[case_id]
        if case.status != "registered":
            raise Exception("Case is not awaiting verification")
        f = self._extract([case.limits_url, case.account_url], case)
        verdict = self._decide(f)
        self._apply(case, f, verdict)
        if verdict == "stranded":
            case.status = "attested"
        elif verdict == "not_stranded":
            case.status = "rejected"
        else:
            case.status = "unverifiable"
        self.cases[case_id] = case

    @gl.public.write
    def challenge_case(self, case_id: u256, counter_url: str) -> None:
        if case_id >= self.case_count:
            raise Exception("Case does not exist")
        case = self.cases[case_id]
        if case.status != "attested":
            raise Exception("Only an attested case can be challenged")
        if gl.message.sender_address.as_hex == case.submitter:
            raise Exception("Submitter cannot challenge own case")
        _check_url(counter_url)
        # Identity binding, deterministic layer: counter-evidence must
        # come from the registered account host. A page for the same
        # agent id on another network reverts here, before any
        # extraction, so it cannot revoke and leaves no state change.
        if _host(counter_url) != case.account_host:
            raise Exception(
                "Counter-evidence host does not match registered "
                "account host")
        f = self._extract([case.limits_url, counter_url], case)
        verdict = self._decide(f)
        case.challenge_count += 1
        if verdict == "not_stranded":
            # _decide only returns not_stranded with identity_match=1,
            # so revocation always has confirmed identity.
            self._apply(case, f, verdict)
            case.status = "revoked"
        else:
            case.reasons = (
                "Challenge did not revoke: verdict " + verdict
                + ", identity match " + str(f["identity_match"])
                + ". Attestation unchanged.")
        self.cases[case_id] = case

    @gl.public.view
    def get_case(self, case_id: u256) -> dict:
        if case_id >= self.case_count:
            raise Exception("Case does not exist")
        c = self.cases[case_id]
        return {
            "id": c.id,
            "submitter": c.submitter,
            "network_name": c.network_name,
            "agent_id": c.agent_id,
            "limits_url": c.limits_url,
            "account_url": c.account_url,
            "limits_host": c.limits_host,
            "account_host": c.account_host,
            "claimed_balance_micro": c.claimed_balance_micro,
            "claimed_settled_micro": c.claimed_settled_micro,
            "claimed_gate_micro": c.claimed_gate_micro,
            "claimed_min_session_micro": c.claimed_min_session_micro,
            "status": c.status,
            "verdict": c.verdict,
            "found_balance_micro": c.found_balance_micro,
            "found_settled_micro": c.found_settled_micro,
            "found_gate_micro": c.found_gate_micro,
            "found_min_session_micro": c.found_min_session_micro,
            "challenge_count": c.challenge_count,
            "reasons": c.reasons,
        }

    @gl.public.view
    def get_case_count(self) -> u256:
        return self.case_count

    @gl.public.view
    def is_stranded(self, case_id: u256) -> bool:
        if case_id >= self.case_count:
            raise Exception("Case does not exist")
        return self.cases[case_id].status == "attested"
