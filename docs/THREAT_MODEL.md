# Threat Model
- **Checkbox gaming:** caregiver claims tasks without evidence. Mitigation:
  prompt requires concrete evidence; observations contradicting the checklist
  do not count; counts are canonicalized deterministically.
- **Plan swapping:** family or caregiver alters the plan after funding.
  Mitigation: SHA-256 commitment locked at creation, recomputed in evaluate().
- **Note swapping / replay:** commitment per note; sequential visit index;
  final verdicts immutable; resubmission only after fail-closed verdicts.
- **Escalation suppression:** warning sign in observations but not reported.
  Mitigation: ESCALATION_IGNORED overrides task completion, zero payout.
- **Oversized / truncated evidence:** hard 50,000-char cap, fail closed,
  never slice input before the prompt.
- **Unauthorized actors:** only the named caregiver submits; only family,
  caregiver, or owner revokes; exact-value funding; caregiver != family.
- **Fund lockup:** every funded nonterminal state has a bounded exit —
  revoke refunds remaining escrow to family; earned amounts stay claimable;
  withdraw is pull-pattern so a failing recipient cannot block settlement.
- **Privacy:** all payloads are public on-chain. Aliases only; no real names,
  addresses, or medical records. UI warns before creation.
- **LLM manipulation via note text:** prompt instructs judging adherence
  only; consequential fields are counts/flags re-derived in code, so injected
  prose cannot mint a payout without credited required tasks.
- **Frontend:** no dangerouslySetInnerHTML; contract strings render as text;
  external links are fixed https explorer URLs; no keys in env or repo.
