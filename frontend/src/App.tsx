import { useCallback, useMemo, useState } from "react";
import { createClient } from "genlayer-js";
import { studionet } from "genlayer-js/chains";
import { TransactionStatus } from "genlayer-js/types";
import { canonicalJson, formatGen, normalizeTxId, sha256Hex } from "./lib.js";

const CONTRACT_ADDRESS = (import.meta.env.VITE_CONTRACT_ADDRESS as string | undefined)?.trim() || "0x19fFcb920396dFB676657B78DEB22b17A7034f67";
const EXPLORER = "https://explorer-studio.genlayer.com";

type Plan = {
  plan_id: string; family: string; caregiver: string; commitment: string;
  total_visits: number; visit_amount_wei: string; escrow_wei: string;
  next_visit: number; status: string; revoked: boolean;
};
type Visit = {
  visit_index: number; verdict: string; required_total: number; required_done: number;
  missing_count: number; escalation_present: boolean; escalation_reported: boolean;
  payout_wei: string; refund_wei: string; findings: string[]; reason: string; attempts: number;
};
type CarePlan = {
  recipient_alias: string;
  tasks: { id: string; label: string; required: boolean }[];
  escalation_triggers: string[];
};

declare global {
  interface Window { ethereum?: { request: (a: { method: string }) => Promise<string[]> } }
}

const DEFAULT_TASKS = [
  "meds-reminder | Remind about the pre-sorted morning medication box | required",
  "breakfast | Prepare breakfast and confirm it was eaten | required",
  "mobility | Supervised short walk inside the home | required",
  "tidy | Light tidy of the living area | optional",
].join("\n");
const DEFAULT_TRIGGERS = [
  "Recipient fell or cannot get up",
  "Recipient refuses all food and drink",
  "New confusion or slurred speech observed",
].join("\n");

export default function App() {
  const [account, setAccount] = useState<string>("");
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [txHash, setTxHash] = useState<string>("");
  const [planId, setPlanId] = useState<string>("0");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [carePlan, setCarePlan] = useState<CarePlan | null>(null);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [claimable, setClaimable] = useState<string>("0");

  const [caregiver, setCaregiver] = useState("");
  const [alias, setAlias] = useState("Recipient A (synthetic)");
  const [tasksText, setTasksText] = useState(DEFAULT_TASKS);
  const [triggersText, setTriggersText] = useState(DEFAULT_TRIGGERS);
  const [totalVisits, setTotalVisits] = useState(4);
  const [genPerVisit, setGenPerVisit] = useState("1");

  const [doneIds, setDoneIds] = useState<string[]>([]);
  const [observations, setObservations] = useState("");
  const [escReported, setEscReported] = useState(false);
  const [escDetail, setEscDetail] = useState("");

  const readClient = useMemo(() => createClient({ chain: studionet }), []);
  const writeClient = useCallback(
    () => createClient({ chain: studionet, account: account as `0x${string}` }),
    [account],
  );

  async function connect() {
    setError("");
    if (!window.ethereum) { setError("No browser wallet found. Install MetaMask to sign StudioNet transactions."); return; }
    const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
    const addr = accounts[0] || "";
    setAccount(addr);
    try {
      const client = createClient({ chain: studionet, account: addr as `0x${string}` });
      await client.connect("studionet" as never);
    } catch { /* wallet may already be on StudioNet; writes will surface errors */ }
  }

  async function loadPlan(id: string) {
    if (!CONTRACT_ADDRESS) { setError("Contract address is not configured yet (VITE_CONTRACT_ADDRESS). Deploy first, then set it."); return; }
    setBusy("Reading plan from StudioNet…"); setError("");
    try {
      const rawPlan = await readClient.readContract({
        address: CONTRACT_ADDRESS as `0x${string}`, functionName: "get_plan", args: [id],
      }) as string;
      if (!rawPlan) { setPlan(null); setCarePlan(null); setVisits([]); setError(`Plan ${id} not found on-chain.`); return; }
      const parsedPlan = JSON.parse(rawPlan) as Plan;
      setPlan(parsedPlan);
      const rawCare = await readClient.readContract({
        address: CONTRACT_ADDRESS as `0x${string}`, functionName: "get_care_plan", args: [id],
      }) as string;
      setCarePlan(JSON.parse(rawCare) as CarePlan);
      const loaded: Visit[] = [];
      for (let i = 1; i <= parsedPlan.total_visits; i++) {
        const raw = await readClient.readContract({
          address: CONTRACT_ADDRESS as `0x${string}`, functionName: "get_visit", args: [id, i],
        }) as string;
        if (raw) loaded.push(JSON.parse(raw) as Visit);
      }
      setVisits(loaded);
      if (account) {
        const amount = await readClient.readContract({
          address: CONTRACT_ADDRESS as `0x${string}`, functionName: "get_claimable", args: [account],
        });
        setClaimable(String(amount));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally { setBusy(""); }
  }

  async function send(label: string, fn: () => Promise<unknown>, after?: () => Promise<void>) {
    setBusy(label); setError("");
    try {
      const result = await fn();
      const hash = normalizeTxId(result);
      setTxHash(hash);
      setBusy("Waiting for validator consensus (ACCEPTED)…");
      await writeClient().waitForTransactionReceipt({
        hash: hash as never, status: TransactionStatus.ACCEPTED,
      });
      if (after) await after();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally { setBusy(""); }
  }

  async function createPlan() {
    const tasks = tasksText.split("\n").filter(Boolean).map((line) => {
      const [id, label, kind] = line.split("|").map((s) => s.trim());
      return { id, label, required: kind === "required" };
    });
    const doc: CarePlan = {
      recipient_alias: alias, tasks,
      escalation_triggers: triggersText.split("\n").map((s) => s.trim()).filter(Boolean),
    };
    const planJson = canonicalJson(doc);
    const commitment = await sha256Hex(planJson);
    const visitWei = BigInt(Math.round(parseFloat(genPerVisit) * 1e6)) * 10n ** 12n;
    await send("Funding care plan…", () =>
      writeClient().writeContract({
        address: CONTRACT_ADDRESS as `0x${string}`,
        functionName: "create_plan",
        args: [caregiver.trim(), planJson, commitment, totalVisits, visitWei],
        value: visitWei * BigInt(totalVisits),
      }),
    );
  }

  async function submitVisit() {
    if (!plan) return;
    const note = {
      visit_date: new Date().toISOString().slice(0, 10),
      arrived: "", departed: "", tasks_done: doneIds,
      observations, escalation_reported: escReported, escalation_detail: escDetail,
    };
    const noteJson = canonicalJson(note);
    const commitment = await sha256Hex(noteJson);
    await send("Validators are judging this visit…", () =>
      writeClient().writeContract({
        address: CONTRACT_ADDRESS as `0x${string}`,
        functionName: "submit_visit",
        args: [plan.plan_id, plan.next_visit, noteJson, commitment],
        value: 0n,
      }),
      () => loadPlan(plan.plan_id),
    );
  }

  const role = plan && account
    ? account.toLowerCase() === plan.family ? "family"
      : account.toLowerCase() === plan.caregiver ? "caregiver" : "observer"
    : "";

  return (
    <main className="page">
      <header className="hero">
        <div className="pulse-ring" aria-hidden="true"><span /></div>
        <p className="kicker">GenLayer · StudioNet · Intelligent Contract</p>
        <h1>CareVisit Bond</h1>
        <p className="lede">
          A family funds a week of home-care visits against a written care plan.
          After each visit, GenLayer validators judge whether the plan was
          followed — and whether warning signs were reported — before GEN moves.
        </p>
        <div className="meta">
          <span>Network <strong>StudioNet</strong></span>
          <span>Contract{" "}
            {CONTRACT_ADDRESS
              ? <a href={`${EXPLORER}/address/${CONTRACT_ADDRESS}`} target="_blank" rel="noreferrer">{CONTRACT_ADDRESS.slice(0, 10)}…{CONTRACT_ADDRESS.slice(-6)}</a>
              : <strong>not deployed yet</strong>}
          </span>
          {txHash && <span>Last tx <a href={`${EXPLORER}/tx/${txHash}`} target="_blank" rel="noreferrer">{txHash.slice(0, 10)}…</a></span>}
        </div>
        <button className="primary" onClick={connect} disabled={!!busy}>
          {account ? `Connected ${account.slice(0, 8)}…${account.slice(-4)}` : "Connect wallet"}
        </button>
        {busy && <p className="status" role="status">{busy}</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <p className="privacy">
          Plans and notes are public on-chain. Use aliases only — never real
          names, addresses, or medical records. This judges adherence to a
          plan; it does not diagnose or treat.
        </p>
      </header>

      <section className="card">
        <h2>1 · Fund a care plan <span className="role">family</span></h2>
        <label>Caregiver address<input value={caregiver} onChange={(e) => setCaregiver(e.target.value)} placeholder="0x…" /></label>
        <label>Recipient alias<input value={alias} onChange={(e) => setAlias(e.target.value)} /></label>
        <label>Tasks — one per line: id | label | required/optional
          <textarea rows={5} value={tasksText} onChange={(e) => setTasksText(e.target.value)} /></label>
        <label>Escalation triggers — one per line
          <textarea rows={3} value={triggersText} onChange={(e) => setTriggersText(e.target.value)} /></label>
        <div className="row">
          <label>Visits<input type="number" min={1} max={60} value={totalVisits} onChange={(e) => setTotalVisits(Number(e.target.value))} /></label>
          <label>GEN per visit<input value={genPerVisit} onChange={(e) => setGenPerVisit(e.target.value)} inputMode="decimal" /></label>
        </div>
        <button className="primary" disabled={!account || !!busy || !CONTRACT_ADDRESS} onClick={createPlan}>
          Lock escrow &amp; create plan
        </button>
      </section>

      <section className="card">
        <h2>2 · Visit timeline</h2>
        <div className="row">
          <label>Plan ID<input value={planId} onChange={(e) => setPlanId(e.target.value)} /></label>
          <button onClick={() => loadPlan(planId)} disabled={!!busy}>Load from contract</button>
        </div>
        {plan && (
          <>
            <p className="summary">
              <strong>{carePlan?.recipient_alias}</strong> · {plan.status} · visit{" "}
              {Math.min(plan.next_visit, plan.total_visits)} of {plan.total_visits} · escrow{" "}
              <span className="num">{formatGen(plan.escrow_wei)}</span>
              {role && <> · you are the <strong>{role}</strong></>}
            </p>
            <ol className="timeline">
              {Array.from({ length: plan.total_visits }, (_, i) => i + 1).map((index) => {
                const visit = visits.find((v) => v.visit_index === index);
                return (
                  <li key={index} className={visit ? `done ${visit.verdict.toLowerCase()}` : index === plan.next_visit ? "next" : ""}>
                    <span className="dot" />
                    <div>
                      <strong>Visit {index}</strong>
                      {visit ? (
                        <>
                          <span className="verdict">{visit.verdict.replaceAll("_", " ")}</span>
                          <p>{visit.required_done}/{visit.required_total} required tasks · payout{" "}
                            <span className="num">{formatGen(visit.payout_wei)}</span> · refund{" "}
                            <span className="num">{formatGen(visit.refund_wei)}</span></p>
                          {visit.reason && <p className="reason">{visit.reason}</p>}
                          {visit.findings.map((f) => <p key={f} className="finding">• {f}</p>)}
                        </>
                      ) : <p>{index === plan.next_visit && plan.status === "ACTIVE" ? "Awaiting caregiver note" : "Scheduled"}</p>}
                    </div>
                  </li>
                );
              })}
            </ol>
          </>
        )}
      </section>

      {plan && plan.status === "ACTIVE" && (
        <section className="card">
          <h2>3 · Submit visit {plan.next_visit} note <span className="role">caregiver</span></h2>
          {carePlan?.tasks.map((task) => (
            <label key={task.id} className="check">
              <input type="checkbox" checked={doneIds.includes(task.id)}
                onChange={(e) => setDoneIds(e.target.checked ? [...doneIds, task.id] : doneIds.filter((id) => id !== task.id))} />
              {task.label}{task.required ? " *" : ""}
            </label>
          ))}
          <label>Observations — concrete evidence, in your own words
            <textarea rows={4} value={observations} onChange={(e) => setObservations(e.target.value)}
              placeholder="Medication box empty, ate full breakfast, walked 10 minutes with support…" /></label>
          <label className="check">
            <input type="checkbox" checked={escReported} onChange={(e) => setEscReported(e.target.checked)} />
            An escalation trigger happened and I reported it to the family
          </label>
          {escReported && (
            <label>Escalation detail<textarea rows={2} value={escDetail} onChange={(e) => setEscDetail(e.target.value)} /></label>
          )}
          <button className="primary" disabled={!account || !!busy} onClick={submitVisit}>
            Submit for validator judgement
          </button>
        </section>
      )}

      <section className="card">
        <h2>4 · Money</h2>
        <p>Claimable by connected wallet: <strong className="num">{formatGen(claimable)}</strong></p>
        <div className="row">
          <button disabled={!account || !!busy || claimable === "0"}
            onClick={() => send("Withdrawing…", () => writeClient().writeContract({
              address: CONTRACT_ADDRESS as `0x${string}`, functionName: "withdraw", args: [], value: 0n,
            }), () => loadPlan(planId))}>
            Withdraw GEN
          </button>
          {plan && plan.status === "ACTIVE" && (
            <button className="danger" disabled={!account || !!busy}
              onClick={() => send("Revoking plan…", () => writeClient().writeContract({
                address: CONTRACT_ADDRESS as `0x${string}`, functionName: "revoke_plan", args: [plan.plan_id], value: 0n,
              }), () => loadPlan(plan.plan_id))}>
              Revoke plan &amp; refund remaining escrow
            </button>
          )}
        </div>
        <p className="fineprint">
          COMPLETE pays the visit in full · PARTIAL pays half · MISSED or an
          unreported escalation trigger refunds the family · unclear evidence
          fails closed and can be resubmitted. No verdict, no payout.
        </p>
      </section>
    </main>
  );
}
