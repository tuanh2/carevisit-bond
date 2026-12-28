# Verification
## Local (done 2026-12-28)
- `genvm-lint check contracts/care_visit_bond.py` — lint + validation passed,
  11 methods (7 view, 4 write). Runner header pinned per playbook
  (`v0.2.16` / `py-genlayer:1jb45aa...`); linter notes a newer runner exists.
- Direct-mode pytest: **16 passed** (lifecycle + adversarial/security),
  with `GENVM_VERSION=v0.3.0-rc7` and `genlayer-test==0.29.2`.
  Note: genlayer-test 0.30.2 failed to load even a minimal contract in this
  environment ("unexpected end of memory"); 0.29.2 + rc7 is the pinned combo.
- Frontend: `npm test` 4 passed, `npm run build` exit 0.
  `npm audit --omit=dev` could not run: registry policy denied the audit
  endpoint in this environment. Re-run before public deploy.
## Live (deployed 2026-12-28)
- Contract: `0x19fFcb920396dFB676657B78DEB22b17A7034f67`, deploy tx
  `0xd8bfe11a247143e879bb9bfd434c4192aad1160e44187007318cbdf5bf9259de` (ACCEPTED).
- `get_owner` readback: `0x6a6916cfe543a8eca9fc62981c407d4eb997d775` (main-deployer).
- GitHub: https://github.com/tuanh2/carevisit-bond · Vercel: https://carevisit-bond.vercel.app (HTTP 200).
- Still pending: two-wallet live flow (create plan -> submit note -> verdict -> withdraw).
## Live checklist
1. Deploy to StudioNet with `main-deployer` (scripts/deploy_guide.py),
   record address + tx in deployments/studionet.json, confirm ACCEPTED.
2. `genlayer call <addr> get_owner` / `get_total_plans` readback.
3. Sync VITE_CONTRACT_ADDRESS (frontend env, README, Vercel), deploy frontend.
4. Two-wallet flow: family creates a 2-visit plan -> caregiver submits a
   complete note -> ACCEPTED -> timeline shows COMPLETE + payout ->
   caregiver withdraws -> reload persists state -> explorer matches.
5. Negative live check: submit a note with an unreported fall observation,
   expect ESCALATION_IGNORED and family refund.
