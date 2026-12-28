# CareVisit Bond

**Home-care visits, judged fairly.** A family funds a sequence of home-care
visits against a written, commitment-locked care plan. After each visit the
caregiver submits a structured note, and GenLayer validators — reaching
consensus under the Equivalence Principle — judge whether the plan's required
tasks were actually done and whether any warning sign was reported. Only then
does GEN move.

![CareVisit Bond logo](assets/carevisit-bond-logo.png)

## Live links

| Item | Value |
| --- | --- |
| Network | StudioNet (chain ID 61999) |
| Contract address | _pending deployment — see `deployments/studionet.json`_ |
| Explorer | https://explorer-studio.genlayer.com |
| Deploy tx | _pending_ |
| Live frontend | _pending Vercel deployment_ |
| GitHub | https://github.com/tuanh2/carevisit-bond |

> Deployment signs with the project owner's `main-deployer` account, so the
> address is filled in at deploy time and synced across
> `deployments/studionet.json`, the frontend env files, this table, and
> Vercel. Nothing in this repo contains a private key.

## Why this needs GenLayer

Whether "reminded about medication, ate breakfast, walked with support"
satisfies a care plan — and whether a fall mentioned in passing was an
escalation trigger that went unreported — is a semantic judgement over
free-text evidence. Deterministic Solidity can check that a checkbox was
ticked; it cannot read the note, notice the contradiction, or weigh the
evidence. A single off-chain AI judge would be one model's opinion with the
family's money attached. GenLayer validators independently read the same
commitment-locked plan and note, and consensus binds the consequential
fields — verdict, task counts, escalation flags, payout — exactly, while
wording may differ.

## How it works

```
create_plan (payable, exact value = visits x visit amount)
  ACTIVE --submit_visit--> verdict
             COMPLETE            -> 100% to caregiver (claimable)
             PARTIAL             ->  50% caregiver / 50% family
             MISSED              -> 100% refunded to family
             ESCALATION_IGNORED  -> 100% refunded to family
             AMBIGUOUS / ANALYSIS_LIMIT_EXCEEDED
                                 -> no money moves, visit retryable
  ACTIVE --revoke_plan--> REVOKED, remaining escrow refunded to family
  ACTIVE --last visit finalized--> COMPLETED
claimable --withdraw()--> GEN to caller (pull pattern)
```

Fail-closed invariants, enforced in code rather than trusted from the model:

- **No silent truncation.** Plan + note over 50,000 characters returns
  `ANALYSIS_LIMIT_EXCEEDED` with `full_coverage_verified = False`.
- **Canonicalization inside `evaluate()`** before `prompt_comparative`
  compares validator outputs, re-run post-consensus (idempotent). The
  verdict is re-derived from counts: an unreported escalation overrides
  everything, COMPLETE requires every required task credited, benign
  findings normalize to `[]`.
- **Positive-result safety gate.** Payout requires `digest_verified`,
  `full_coverage_verified`, plan not revoked, and the SHA-256 commitment of
  the exact care-plan bytes matching what was funded.
- **Custody.** Exact-value funding, role-bound callers
  (`gl.message.sender_address`), sequential visits, immutable final
  verdicts, bounded recovery from every funded state, pull-pattern withdraw
  with checks-effects-interactions.

This adjudicates adherence to a written plan. It does not diagnose, treat,
or replace professional judgement, and payloads are public on-chain — use
aliases, never real medical records. See `docs/THREAT_MODEL.md`.

## Contract interface

| Method | Type | Purpose |
| --- | --- | --- |
| `create_plan(caregiver, care_plan_json, expected_commitment, total_visits, visit_amount_wei)` | write, payable | Fund a plan; attached GEN must equal visits × amount exactly |
| `submit_visit(plan_id, visit_index, visit_note_json, expected_note_commitment)` | write | Caregiver submits a note; validators judge; returns the visit record JSON |
| `revoke_plan(plan_id)` | write | Family/caregiver/owner ends the plan; remaining escrow refunds to family |
| `withdraw()` | write | Pull-pattern payout of caller's claimable GEN |
| `get_owner()` / `get_total_plans()` | view | Deployment readback |
| `get_plan(plan_id)` / `get_care_plan(plan_id)` | view | Plan state / commitment-locked care plan |
| `get_visit(plan_id, visit_index)` | view | Verdict record for one visit |
| `get_claimable(address)` | view | Claimable GEN balance |
| `is_visit_payable(plan_id, visit_index, expected_commitment)` | view | Consumer gate: final, fully verified payout only |

## Frontend architecture

Vite + React + TypeScript, `genlayer-js` configured for **StudioNet** (never
a Solidity ABI — the contract is Python). The contract is the single source
of truth: the UI reads plan/visit state directly, signs real wallet
transactions, normalizes SDK transaction-id shapes, waits for **ACCEPTED**,
then reads state back before reporting success. It never mocks a verdict or
a payout; with no contract address configured it says so instead of faking
data. Visual identity: warm cream/terracotta/sage care palette, serif
display type, a pulsing care ring, and a vertical visit timeline — one
primary action per workflow state.

## Repository structure

```
contracts/care_visit_bond.py   Intelligent Contract (pinned runner header)
tests/                         Direct-mode lifecycle + adversarial tests
frontend/                      Vite React app (genlayer-js, StudioNet)
assets/carevisit-bond-logo.png 512x512 logo, no text
docs/                          SPECIFICATION, THREAT_MODEL, ORIGINALITY, VERIFICATION
deployments/studionet.json     Deployment record (filled at deploy time)
samples/                       Synthetic care plan + visit note fixtures
scripts/                       deploy_guide.py, interact.py (commitments)
PORTAL.md                      Ready-to-paste Portal submission copy
```

## Local verification

```bash
# Contract lint + validation
genvm-lint check contracts/care_visit_bond.py

# Direct-mode tests (pinned combo that works with the rc7 runner)
pip install -r requirements.txt
GENVM_VERSION=v0.3.0-rc7 PYTHONUTF8=1 pytest tests -v   # 16 passed

# Frontend
cd frontend && npm ci && npm test && npm run build
```

## Deploy

See `scripts/deploy_guide.py` and `docs/VERIFICATION.md` for the exact
StudioNet deploy, readback, address-sync, and two-wallet verification steps.
