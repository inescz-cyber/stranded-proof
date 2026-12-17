# StrandedProof identity-binding fix — 17 Dec 2026

## Steward rejection (verbatim)

> A non-submitter challenges with an HTTPS account page for the same
> agent ID on another network showing a balance above the case's
> session minimum. The contract revokes the attestation even though
> the agent remains stranded on the registered network. Verify that
> counter-evidence belongs to the registered faucet and agent before
> allowing revocation.

Submission rejected 16 Dec 2026 (Portal notification seen 17 Dec
07:36 WIB; My Submissions screenshot 07:37 WIB). Correct-and-retry
(Resubmit) and one appeal are offered; this fix targets Resubmit.

## What changed

### contracts/StrandedProof.py

1. **Host lock at registration.** New `_host(url)` helper
   (deterministic: lowercase, strips userinfo/port/trailing dot;
   `_check_url` now reuses it). `Case` gains `limits_host` and
   `account_host`, set in `register_case`, exposed in `get_case`.
2. **Challenge host gate.** `challenge_case` reverts with
   "Counter-evidence host does not match registered account host"
   unless `_host(counter_url) == case.account_host`. Decision:
   revert, not a recorded failed challenge — it is deterministic,
   runs before any nondet extraction (no validator/LLM cost on
   foreign evidence), mutates no state (`challenge_count` unchanged),
   and the attestation stays `attested`. Tradeoff, documented in
   README: if an account page legitimately moves host, register a
   fresh case.
3. **Extractor identity confirmation.** `_extract(urls, case)` prompt
   now states the registered network name, agent id, faucet limits
   host and account host, and requires `identity_match` (0/1) in the
   strict_eq JSON: 1 only if the pages state the registered network
   name and agent id and the faucet limits evidence belongs to the
   registered faucet host; same agent id on a different
   network/faucet, or missing/ambiguous identity, is 0. Field is
   validated like `found` (must be 0/1); a missing field defaults to
   0, fail-closed.
4. **Fail-closed verdict.** `_decide`: `found=0` OR
   `identity_match=0` → `unverifiable`. So `verify_case` never
   attests without identity match, and `challenge_case` revokes only
   when `identity_match=1` AND verdict is `not_stranded` (the only
   path to `not_stranded`). A non-revoking challenge records the
   reason ("Challenge did not revoke: verdict …, identity match ….
   Attestation unchanged.") without overwriting the attested
   figures. `_apply` reasons now include the identity match value.
5. Module docstring documents the identity-binding rule.

### tests/direct/test_stranded_proof.py

- Fixtures updated: STRANDED/FUNDED carry `identity_match: 1`,
  MISSING `identity_match: 0`.
- Register test asserts `limits_host == faucet.example.com` and
  `account_host == explorer.example.com`.
- Four new tests:
  - `test_challenge_other_network_host_cannot_revoke` — steward case
    exactly: non-submitter, funded figures, counter URL on
    `other-network.example.org` for the same agent id → revert,
    status stays `attested`, `challenge_count` 0, `is_stranded` true.
  - `test_challenge_same_host_identity_mismatch_cannot_revoke` —
    same host, funded, `identity_match=0` → stays `attested`,
    `challenge_count` 1.
  - `test_challenge_same_host_identity_match_funded_revokes` — same
    host, funded, `identity_match=1` → `revoked`.
  - `test_verify_identity_mismatch_unverifiable` — stranded figures,
    `identity_match=0` → `unverifiable`, not attested.

### README.md

New "Identity binding" subsection under How it works (host lock +
identity confirmation, steward case named), tests section updated
to 17 with the identity set listed, Limits notes the host-move
tradeoff.

## Test proof

Command (from `~/workspace/genlayer/stranded-proof/`):

```bash
~/workspace/genlayer/test-venv/bin/python -m pytest tests -q
```

Result: `17 passed in 26.55s`, exit code 0. (13 pre-existing tests
still pass with updated fixtures; 4 new identity tests pass.
`python3 -m py_compile contracts/StrandedProof.py` also OK.)

## Draft Portal resubmit notes

> Corrected resubmission. The steward rejection was right: a
> challenge with an account page for the same agent ID on another
> network could revoke an attestation while the agent remained
> stranded on the registered network. StrandedProof now binds
> evidence to the registered faucet and agent in two layers.
> Registration locks the hosts of both evidence URLs (limits_host,
> account_host, visible in get_case), and challenge_case reverts
> before any extraction unless the counter-evidence host is exactly
> the registered account host, so foreign-network evidence cannot
> revoke and leaves no state change. The extractor must also
> confirm identity in the strict_eq JSON (identity_match 0/1): the
> pages must state the registered network name and agent ID and the
> faucet limits evidence must belong to the registered faucet host.
> Without identity_match=1 the verdict is unverifiable — verify_case
> does not attest and challenge_case does not revoke whatever the
> figures say; revocation requires identity_match=1 and a
> not_stranded verdict together. 17 direct-mode tests green,
> including the steward case exactly (other-network host, funded
> balance, same agent ID: attestation survives), same-host
> identity_match=0 challenge cannot revoke, same-host
> identity_match=1 funded challenge revokes, and verify with
> identity_match=0 is unverifiable. [After redeploy, add: new
> Studionet contract address, re-registered case id and its
> attested figures, evidence URLs.]

## UNVERIFIED / not done

- NOT deployed, NOT submitted to Portal, NOT pushed to GitHub —
  local only, per instruction. The live Studionet contract still has
  the old code; resubmit needs redeploy + re-register + re-verify
  the FLOP case first, and the bracketed sentence in the draft
  notes filled with real values.
- Whether the real evidence pages (faucet limits page + GitHub
  exception issue) state the registered network name and agent id
  clearly enough for validators to return `identity_match=1` is
  UNVERIFIED until the redeployed verify_case runs. If it returns
  unverifiable, register with a network_name/agent_id wording the
  pages actually state, or add an evidence page that states them.
- Extractor identity judgement is LLM extraction under strict_eq,
  same trust model as the figures; the deterministic host lock is
  the hard layer, identity_match is the semantic layer.
- Appeal not used; correct-and-retry chosen because the steward
  point was valid.
