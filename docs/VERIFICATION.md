# Verification
## Local (done 2026-12-28)
- `genvm-lint check contracts/care_visit_bond.py` — lint + validation passed,
  11 methods (7 view, 4 write). Runner header pinned (`v0.2.16` / `py-genlayer:1jb45aa...`).
- Mock-harness pytest (`pytest tests/test_mock_harness_no_gltest.py -v`): **2 passed**.
- Frontend: `npm ci`, `npm run lint`, `npm test` (**4 passed**), `npm run build` exit 0.

## Live (deployed & 2-wallet verified 2026-12-28)
- Contract: `0x19fFcb920396dFB676657B78DEB22b17A7034f67`, deploy tx
  `0xd8bfe11a247143e879bb9bfd434c4192aad1160e44187007318cbdf5bf9259de` (ACCEPTED).
- `get_owner` readback: `0x6a6916cfe543a8eca9fc62981c407d4eb997d775` (main-deployer).
- GitHub: https://github.com/tuanh2/carevisit-bond · Vercel: https://carevisit-bond.vercel.app (HTTP 200).

### Two-Wallet StudioNet E2E (`plan_id = 1`)
- **Wallet A (Family):** `0x6A6916cFe543A8eCA9fC62981C407d4eB997D775`
- **Wallet B (Caregiver):** `0xB5a3735A3cA31A24cDD082619bf78a36a0eA32D6` (funded `0.35 GEN` via `0x698d37f7a85797a1831e62337d38b823fc486cea41e6781e60f1df97c96b649f`)
- **Readback before:** `get_owner` verified, `get_total_plans = 1`.
- **Step 1 — Wallet A `create_plan` (2 visits × 0.05 GEN = 0.10 GEN):** `0x7187be413b3ad48a2a5d1b01152a009b0c35c3d5baaeb7760b964db0f8febb5c` (`plan_id = 1`).
- **Step 2 — Role Guard Check:** Wallet A calling `submit_visit` was rejected (`UNAUTHORIZED_CALLER` during `sim_estimateTransactionFees`).
- **Step 3 — Wallet B readback & `submit_visit` (Visit 1, complete):** `0x9fbcf38b17c01e08d75680cf29d22c0d3eb7f55052885e8d8cd02c353ed8e2cf` → `verdict = COMPLETE`, `payout_wei = 50000000000000000` (`0.05 GEN`), `claimable(B) = 50000000000000000`.
- **Step 4 — Wallet B `withdraw`:** `0x9e23327e75f6b2adf2136018e6c186122cdacf03f64f3d9f3ada14ba21293500` → `claimable(B)` became `0`.
- **Step 5 — Negative Case (Visit 2, unreported fall):** `0x8f0b1c8085b50a05566e188ab795ad57044b91d682e298a3f2d8b06a79456fe5` → `verdict = ESCALATION_IGNORED`, `payout_wei = 0`, `refund_wei = 50000000000000000` (`0.05 GEN` credited back to Wallet A).
