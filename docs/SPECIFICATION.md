# CareVisit Bond — Specification

## Problem
Families paying for recurring home-care visits cannot verify, visit by visit,
whether the agreed care plan was followed or whether warning signs were
reported. A checklist checkbox is trivially gamed; a human reviewer for every
visit does not scale and is not neutral between family and caregiver.

## Roles
- **Family / agency** funds the plan and receives refunds for unmet visits.
- **Caregiver** submits a structured note after each visit and earns per-visit payout.
- **Validators** judge adherence under the Equivalence Principle.

## Ground truth
Commitment-locked on-chain payloads. The care plan JSON and each visit note
JSON are canonicalized (sorted keys, compact separators) and bound by
SHA-256 commitments supplied at creation/submission and recomputed inside
`evaluate()`. Schema validation is deterministic (task ids unique, at least
one required task, bounded counts/lengths).

## Lifecycle
```
create_plan (payable, exact value = visits x visit amount)
  ACTIVE --submit_visit--> verdict
             COMPLETE            -> 100% caregiver claimable
             PARTIAL             ->  50% caregiver / 50% family claimable
             MISSED              -> 100% family claimable
             ESCALATION_IGNORED  -> 100% family claimable
             AMBIGUOUS           -> no movement, visit retryable
             ANALYSIS_LIMIT_EXCEEDED -> no movement, visit retryable
  ACTIVE --revoke_plan (family/caregiver/owner)--> REVOKED, remaining escrow refunded to family
  ACTIVE --last visit finalized--> COMPLETED
claimable --withdraw()--> GEN to caller (pull pattern, checks-effects-interactions)
```
Visits are strictly sequential. Final verdicts are immutable.

## Consensus invariants
- `_canonicalize_result()` runs **inside** `evaluate()` before
  `prompt_comparative`, and again post-consensus (idempotent).
- The verdict is re-derived from counts, never trusted from the LLM:
  escalation present + unreported overrides everything; COMPLETE requires
  every required task credited; benign findings normalize to `[]`.
- Equivalence binds verdict, counts, escalation flags, payout_bps,
  `digest_verified`, and `full_coverage_verified` exactly.
- No silent truncation: plan + note over 50,000 chars fails closed to
  `ANALYSIS_LIMIT_EXCEEDED` with `full_coverage_verified = False`.
- Positive payout requires the safety gate: digest verified, full coverage,
  plan not revoked, commitment match.
- Malformed LLM output credits no tasks; it can never fabricate COMPLETE.

## Consumer gate
`is_visit_payable(plan_id, visit_index, expected_commitment)` is true only
for a final COMPLETE/PARTIAL visit with both verification flags true and a
positive payout — usable by agencies/insurers as a payment proof.

## Non-goals
No diagnosis, treatment, medication decisions, or emergency response.
Escalation triggers are family-defined reporting duties, not medical advice.
