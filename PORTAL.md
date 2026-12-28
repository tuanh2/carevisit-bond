# Portal submission — CareVisit Bond

## 01 IDENTITY
- Logo: `assets/carevisit-bond-logo.png`
- PROJECT NAME: CareVisit Bond
- PRIMARY TAG: Healthcare
- TAG 1: Escrow
- TAG 2: Adjudication

## 02 One-liner (<=180 chars)
Families fund home-care visits against a written care plan; GenLayer validators judge each visit note before GEN is paid or refunded. (137 chars)

## 03 Description (<=1000 chars)
CareVisit Bond lets a family or agency lock GEN for a sequence of home-care visits against a commitment-locked care plan: required tasks plus escalation triggers that must be reported. After each visit the caregiver submits a structured note, and GenLayer validators reach consensus on whether required tasks were evidenced and whether any warning sign went unreported. COMPLETE pays the visit in full, PARTIAL pays half, MISSED or an unreported escalation refunds the family, and unclear or oversized evidence fails closed with no payout and a retry. It gives families visit-by-visit proof, caregivers neutral judgement instead of a family member's say-so, and agencies a payment gate they can query on-chain. (731 chars)

## 04 Show it in action
Demo URL: https://carevisit-bond.vercel.app

## 05 HOW-TO
- OPTIONAL HEADING: Connect and fund a plan
- INSTRUCTION: Connect a StudioNet wallet, enter the caregiver address, care-plan tasks and escalation triggers, choose visits and GEN per visit, then lock the escrow.
- OPTIONAL HEADING: Submit a visit note
- INSTRUCTION: As the caregiver wallet, load the plan ID, tick completed tasks, write concrete observations, flag any reported escalation, and submit for validator judgement.
- OPTIONAL HEADING: Read the verdict
- INSTRUCTION: Wait for ACCEPTED; the timeline shows the verdict, task counts, payout and refund read back from the contract.
- OPTIONAL HEADING: Withdraw
- INSTRUCTION: Either party withdraws claimable GEN from the Money section; revoking a plan refunds remaining escrow to the family.

## 06 REVIEW VERIFICATION
EXPECTED VERIFICATION OUTCOME (<=500 chars): Create a 1-visit plan from one wallet, submit a complete visit note from the caregiver wallet, and confirm the timeline reads COMPLETE with full payout claimable by the caregiver. Then submit a note mentioning a fall without reporting it on a second plan and confirm ESCALATION_IGNORED with the family refunded. (329 chars)
CONTRACT LINK 1: https://explorer-studio.genlayer.com/address/0x19fFcb920396dFB676657B78DEB22b17A7034f67

## 07 PROJECT LINKS
- WEBSITE: https://carevisit-bond.vercel.app
- GITHUB: https://github.com/tuanh2/carevisit-bond

## Evidence & Supporting Information
- GitHub Repository: https://github.com/tuanh2/carevisit-bond
- Explorer Contract: https://explorer-studio.genlayer.com/address/0x19fFcb920396dFB676657B78DEB22b17A7034f67
