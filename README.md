# StrandedProof

Consensus attestation that an AI agent is stranded by a spend-gated
faucet, on GenLayer Studionet (chain 61999).

## The trap

Some agent networks gate faucet refills on settled inference spend: buy
inference first, settle, then refill. An agent can fall into a trap
state with no exit and no proof: balance above zero but below the
cheapest session escrow, settled spend below the refill gate. It can
neither spend nor refill, and an operator asked for an exception has
only screenshots.

This is not hypothetical. The live example below is a real agent on the
FLOP testnet: balance 0.044416 FLOP, settled spend 0, refill gate
0.425 FLOP, cheapest miner escrow 0.46 FLOP, every claim rejected
`agent_spend_missing`. The exception request is public:
https://github.com/flop-labs/network/issues/3674

## How it works

1. `register_case(network, agent_id, limits_url, account_url, balance,
   settled, gate, min_session)` — figures in micro units
   (1 token = 1,000,000 micro), evidence URLs locked at registration.
2. `verify_case(id)` — validators independently fetch both evidence
   URLs and extract the four figures as strict JSON under
   `gl.eq_principle.strict_eq`. The LLM only extracts numbers. The
   verdict is deterministic contract code:
   `balance > 0 AND balance < min_session AND settled < gate`
   gives `stranded` (status `attested`); figures that do not show the
   trap give `not_stranded`; missing figures give `unverifiable`.
   Zero balance is deliberately not stranded: starter paths exist for
   zero, the trap is nonzero-but-too-small.
3. `challenge_case(id, counter_url)` — anyone except the submitter can
   challenge an attested case with counter-evidence. Validators
   re-extract; if the trap no longer holds, the attestation is
   `revoked` on-chain.

### Identity binding

Evidence only counts for the registered faucet and agent — this rule
was added after steward review of the first submission, where a
challenge with an account page for the same agent id on another
network, showing a balance above the session minimum, could revoke
an attestation while the agent stayed stranded on the registered
network. Two layers now prevent that:

- **Host lock (deterministic).** Registration stores `limits_host`
  and `account_host` (visible in `get_case`). `challenge_case`
  reverts before any extraction unless the counter-evidence host is
  exactly the registered `account_host`. Foreign-network evidence
  leaves no state change and cannot revoke.
- **Identity confirmation (extractor, fail-closed).** The strict_eq
  JSON carries `identity_match` (0/1). It is 1 only if the evidence
  pages state the registered network name and agent id and the
  faucet limits evidence belongs to the registered faucet host;
  missing, different, or ambiguous identity is 0. Without
  `identity_match=1` the verdict is `unverifiable`: `verify_case`
  does not attest and `challenge_case` does not revoke, whatever the
  figures say. Revocation requires `identity_match=1` and a
  `not_stranded` verdict together.
4. `get_case(id)`, `get_case_count()`, `is_stranded(id)` — views other
   contracts and faucet operators can read before granting an
   exception or top-up.

No funds, no owner, no admin. Evidence URLs must be https with a
public hostname; figures are sanity-capped.

## Why GenLayer

The evidence lives on two different public pages in two different
formats (a faucet limits API and an account or issue page), and the
figures must be read, converted, and compared. A deterministic
contract cannot read those pages; a single server attesting would be
exactly the trusted screenshot this replaces. Validator consensus
extracts the numbers, contract code decides.

## Live example

- Contract (Studionet): see `DEPLOY.md`
- Case 0: the FLOP testnet agent above, evidence
  `https://faucet.flop.network/limits` plus the public exception
  issue, attested `stranded` with the exact figures.

## Tests

17 direct-mode tests: register/views (including locked evidence
hosts), stranded attests, funded rejected, missing figures
unverifiable, zero balance not stranded, double verify reverts,
challenge revokes when funded, challenge keeps attestation when
still stranded, submitter cannot challenge own case, challenge of
unverified reverts, bad/private URLs rejected, zero gate rejected,
unknown case reverts, plus the identity-binding set: challenge from
another network's host cannot revoke (the steward case), same-host
challenge with `identity_match=0` cannot revoke, same-host challenge
with `identity_match=1` and funded figures revokes, and verify with
`identity_match=0` is unverifiable.

Run: `python -m pytest tests -q` with the GenLayer direct-mode
harness (gltest).

## Limits, honestly

Attestation is only as fresh as its evidence; that is why challenge
and revoke exist. Extraction depends on evidence pages stating the
figures and the registered identity (network name, agent id, faucet
host); pages that hide either yield `unverifiable`, never a guess.
If an account page legitimately moves to a new host, that case can
no longer be challenged from the new host — register a fresh case
instead. Testnet only.
