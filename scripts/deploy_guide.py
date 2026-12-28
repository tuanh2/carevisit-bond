"""Print the exact StudioNet deploy + verification commands.

Deployment signs with the owner's own account (main-deployer). This script
never handles private keys.
"""
print("""
# 1. Select network and account (owner's machine / account)
genlayer network set studionet
genlayer account use main-deployer

# 2. Lint, then deploy
genvm-lint check contracts/care_visit_bond.py
genlayer deploy --contract contracts/care_visit_bond.py
# Record contractAddress + transactionHash (must reach ACCEPTED).
# If deploy errors with Unexpected token '<' after printing a tx hash,
# do NOT redeploy: run `genlayer receipt <txHash>` and read `recipient`.

# 3. Live readback
genlayer call <contractAddress> get_owner
genlayer call <contractAddress> get_total_plans

# 4. Sync the address everywhere
# deployments/studionet.json, frontend/.env.local, frontend/.env.production,
# README live-links table, Vercel env VITE_CONTRACT_ADDRESS. Then redeploy
# the frontend and run the two-wallet flow in docs/VERIFICATION.md.
""")
