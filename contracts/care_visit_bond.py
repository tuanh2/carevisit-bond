# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""CareVisit Bond — home-care visit adherence adjudication on GenLayer.

A family (or agency) funds a sequence of home-care visits against a
commitment-locked care plan. After each visit the caregiver submits a
structured visit note. Validators judge, under the Equivalence Principle,
whether the note shows the plan's required tasks were done and whether any
escalation trigger in the plan was present and reported. The verdict moves
real GEN: COMPLETE pays the visit in full, PARTIAL pays half, MISSED and
ESCALATION_IGNORED pay nothing and refund the family. AMBIGUOUS and
ANALYSIS_LIMIT_EXCEEDED fail closed: no money moves and the visit may be
resubmitted.

This contract adjudicates adherence to a written care plan. It does not
diagnose, treat, or replace professional judgement. Care plans and visit
notes are stored on-chain and are public: use pseudonymous aliases and
never put real medical records or identifying details in them.
"""

import hashlib
import json

from genlayer import *

MAX_PROMPT_CHARS = 50000
MAX_VISITS = 60
MAX_TASKS = 24
MAX_TRIGGERS = 12
BPS_FULL = 10000
BPS_PARTIAL = 5000

VERDICTS = (
    "COMPLETE",
    "PARTIAL",
    "MISSED",
    "ESCALATION_IGNORED",
    "AMBIGUOUS",
    "ANALYSIS_LIMIT_EXCEEDED",
)
FINAL_VERDICTS = ("COMPLETE", "PARTIAL", "MISSED", "ESCALATION_IGNORED")


@gl.evm.contract_interface
class _Recipient:
    class View:
        pass

    class Write:
        pass


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _is_hex64(text) -> bool:
    if not isinstance(text, str) or len(text) != 64:
        return False
    for ch in text.lower():
        if ch not in "0123456789abcdef":
            return False
    return True


def _validate_care_plan(plan) -> None:
    if not isinstance(plan, dict):
        raise gl.vm.UserError("INVALID_CARE_PLAN")
    alias = plan.get("recipient_alias")
    if not isinstance(alias, str) or not alias.strip() or len(alias) > 80:
        raise gl.vm.UserError("INVALID_CARE_PLAN: recipient_alias")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or len(tasks) == 0 or len(tasks) > MAX_TASKS:
        raise gl.vm.UserError("INVALID_CARE_PLAN: tasks")
    seen = []
    required = 0
    for task in tasks:
        if not isinstance(task, dict):
            raise gl.vm.UserError("INVALID_CARE_PLAN: task")
        task_id = task.get("id")
        label = task.get("label")
        if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 40:
            raise gl.vm.UserError("INVALID_CARE_PLAN: task.id")
        if task_id in seen:
            raise gl.vm.UserError("INVALID_CARE_PLAN: duplicate task.id")
        seen.append(task_id)
        if not isinstance(label, str) or not label.strip() or len(label) > 300:
            raise gl.vm.UserError("INVALID_CARE_PLAN: task.label")
        if task.get("required") is True:
            required += 1
    if required == 0:
        raise gl.vm.UserError("INVALID_CARE_PLAN: no required tasks")
    triggers = plan.get("escalation_triggers")
    if not isinstance(triggers, list) or len(triggers) > MAX_TRIGGERS:
        raise gl.vm.UserError("INVALID_CARE_PLAN: escalation_triggers")
    for trigger in triggers:
        if not isinstance(trigger, str) or not trigger.strip() or len(trigger) > 300:
            raise gl.vm.UserError("INVALID_CARE_PLAN: escalation_trigger")


def _validate_visit_note(note) -> None:
    if not isinstance(note, dict):
        raise gl.vm.UserError("INVALID_VISIT_NOTE")
    for field in ("visit_date", "arrived", "departed", "observations"):
        value = note.get(field)
        if not isinstance(value, str) or len(value) > 4000:
            raise gl.vm.UserError("INVALID_VISIT_NOTE: " + field)
    done = note.get("tasks_done")
    if not isinstance(done, list) or len(done) > MAX_TASKS:
        raise gl.vm.UserError("INVALID_VISIT_NOTE: tasks_done")
    for task_id in done:
        if not isinstance(task_id, str) or len(task_id) > 40:
            raise gl.vm.UserError("INVALID_VISIT_NOTE: tasks_done entry")
    if not isinstance(note.get("escalation_reported"), bool):
        raise gl.vm.UserError("INVALID_VISIT_NOTE: escalation_reported")
    detail = note.get("escalation_detail", "")
    if not isinstance(detail, str) or len(detail) > 4000:
        raise gl.vm.UserError("INVALID_VISIT_NOTE: escalation_detail")


def _required_task_ids(plan) -> list:
    return [t["id"] for t in plan["tasks"] if t.get("required") is True]


def _canonicalize_result(raw, plan, note, digest_verified, full_coverage) -> dict:
    """Deterministic cross-field normalization.

    Called INSIDE evaluate() before prompt_comparative compares validator
    outputs, and again post-consensus as defense in depth. The verdict is
    always re-derived from the consequential counts, never trusted as-is.
    """
    required_ids = _required_task_ids(plan)
    required_total = len(required_ids)
    if not isinstance(raw, dict):
        raw = {}
    done_ids = raw.get("required_done_ids")
    if not isinstance(done_ids, list):
        done_ids = []
    clean_done = []
    for task_id in done_ids:
        if task_id in required_ids and task_id not in clean_done:
            clean_done.append(task_id)
    required_done = len(clean_done)
    if required_done == 0 and isinstance(raw.get("required_done"), int):
        # Re-canonicalizing an already-canonical consensus result, which
        # carries the count rather than the id list. Preserve the count,
        # clamped to the plan, so post-consensus normalization is idempotent.
        required_done = max(0, min(required_total, raw["required_done"]))
    missing = required_total - required_done
    escalation_present = raw.get("escalation_present") is True
    escalation_reported = note.get("escalation_reported") is True
    findings = raw.get("findings")
    if not isinstance(findings, list):
        findings = []
    clean_findings = []
    for item in findings:
        if isinstance(item, str) and item.strip() and item.strip().lower() not in (
            "no issues found",
            "no conflicts found",
            "none",
            "n/a",
        ):
            clean_findings.append(item.strip()[:300])
    if not full_coverage:
        verdict = "ANALYSIS_LIMIT_EXCEEDED"
    elif not digest_verified:
        verdict = "AMBIGUOUS"
    elif escalation_present and not escalation_reported:
        verdict = "ESCALATION_IGNORED"
    elif required_done == required_total:
        verdict = "COMPLETE"
    elif required_done == 0:
        verdict = "MISSED"
    else:
        verdict = "PARTIAL"
    if verdict == "COMPLETE":
        clean_findings = []
        payout_bps = BPS_FULL
    elif verdict == "PARTIAL":
        payout_bps = BPS_PARTIAL
    else:
        payout_bps = 0
    reason = raw.get("reason")
    if not isinstance(reason, str):
        reason = ""
    return {
        "verdict": verdict,
        "required_total": required_total,
        "required_done": required_done,
        "missing_count": missing,
        "escalation_present": escalation_present,
        "escalation_reported": escalation_reported,
        "payout_bps": payout_bps,
        "digest_verified": bool(digest_verified),
        "full_coverage_verified": bool(full_coverage),
        "findings": clean_findings,
        "reason": reason.strip()[:600],
    }


class CareVisitBond(gl.Contract):
    owner: Address
    total_plans: u256
    plans: TreeMap[str, str]
    visits: TreeMap[str, str]
    claimable: TreeMap[str, u256]

    def __init__(self):
        self.owner = gl.message.sender_address
        self.total_plans = u256(0)

    # ---- internal helpers -------------------------------------------------
    def _sender_hex(self) -> str:
        return gl.message.sender_address.as_hex.lower()

    def _load_plan(self, plan_id: str) -> dict:
        raw = self.plans.get(plan_id, "")
        if not raw:
            raise gl.vm.UserError("PLAN_NOT_FOUND")
        return json.loads(raw)

    def _save_plan(self, plan: dict) -> None:
        self.plans[plan["plan_id"]] = _canonical_json(plan)

    def _credit(self, address_hex: str, amount: int) -> None:
        if amount <= 0:
            return
        current = self.claimable.get(address_hex, u256(0))
        self.claimable[address_hex] = u256(int(current) + amount)

    # ---- writes ------------------------------------------------------------
    @gl.public.write.payable
    def create_plan(
        self,
        caregiver: str,
        care_plan_json: str,
        expected_commitment: str,
        total_visits: u256,
        visit_amount_wei: u256,
    ) -> str:
        """Fund a care plan. Attached GEN must equal visits * visit amount."""
        visits_count = int(total_visits)
        visit_amount = int(visit_amount_wei)
        if visits_count < 1 or visits_count > MAX_VISITS:
            raise gl.vm.UserError("INVALID_TOTAL_VISITS")
        if visit_amount <= 0:
            raise gl.vm.UserError("INVALID_VISIT_AMOUNT")
        if int(gl.message.value) != visits_count * visit_amount:
            raise gl.vm.UserError("EXACT_VALUE_REQUIRED")
        caregiver_hex = caregiver.strip().lower()
        if len(caregiver_hex) != 42 or not caregiver_hex.startswith("0x"):
            raise gl.vm.UserError("INVALID_CAREGIVER_ADDRESS")
        try:
            Address(caregiver_hex)
        except Exception:
            raise gl.vm.UserError("INVALID_CAREGIVER_ADDRESS")
        if caregiver_hex == self._sender_hex():
            raise gl.vm.UserError("CAREGIVER_MUST_DIFFER_FROM_FAMILY")
        if not _is_hex64(expected_commitment):
            raise gl.vm.UserError("INVALID_COMMITMENT")
        if _sha256_hex(care_plan_json) != expected_commitment.lower():
            raise gl.vm.UserError("PROVENANCE_MISMATCH")
        try:
            plan_doc = json.loads(care_plan_json)
        except Exception:
            raise gl.vm.UserError("INVALID_CARE_PLAN: not json")
        _validate_care_plan(plan_doc)
        plan_id = str(int(self.total_plans))
        self.total_plans = u256(int(self.total_plans) + 1)
        plan = {
            "plan_id": plan_id,
            "family": self._sender_hex(),
            "caregiver": caregiver_hex,
            "care_plan_json": care_plan_json,
            "commitment": expected_commitment.lower(),
            "total_visits": visits_count,
            "visit_amount_wei": str(visit_amount),
            "escrow_wei": str(visits_count * visit_amount),
            "next_visit": 1,
            "status": "ACTIVE",
            "revoked": False,
        }
        self._save_plan(plan)
        return plan_id

    @gl.public.write
    def submit_visit(
        self,
        plan_id: str,
        visit_index: u256,
        visit_note_json: str,
        expected_note_commitment: str,
    ) -> str:
        """Caregiver submits a visit note; validators judge adherence."""
        plan = self._load_plan(plan_id)
        if plan["status"] != "ACTIVE" or plan["revoked"]:
            raise gl.vm.UserError("PLAN_NOT_ACTIVE")
        if self._sender_hex() != plan["caregiver"]:
            raise gl.vm.UserError("UNAUTHORIZED_CALLER")
        index = int(visit_index)
        if index != plan["next_visit"] or index < 1 or index > plan["total_visits"]:
            raise gl.vm.UserError("VISIT_OUT_OF_SEQUENCE")
        if not _is_hex64(expected_note_commitment):
            raise gl.vm.UserError("INVALID_COMMITMENT")
        try:
            note_doc = json.loads(visit_note_json)
        except Exception:
            raise gl.vm.UserError("INVALID_VISIT_NOTE: not json")
        _validate_visit_note(note_doc)
        plan_doc = json.loads(plan["care_plan_json"])
        care_plan_json = plan["care_plan_json"]
        commitment = plan["commitment"]
        note_commitment = expected_note_commitment.lower()

        def evaluate() -> str:
            digest_verified = (
                _sha256_hex(care_plan_json) == commitment
                and _sha256_hex(visit_note_json) == note_commitment
            )
            full_coverage = (
                len(care_plan_json) + len(visit_note_json) <= MAX_PROMPT_CHARS
            )
            if not full_coverage or not digest_verified:
                # Fail closed without spending an LLM round on partial input.
                result = _canonicalize_result(
                    {}, plan_doc, note_doc, digest_verified, full_coverage
                )
                return _canonical_json(result)
            prompt = (
                "You are a neutral home-care visit adherence reviewer. "
                "Judge ONLY whether the visit note shows the care plan's "
                "required tasks were done, and whether any escalation "
                "trigger from the plan is present in the observations. "
                "Do not diagnose or give medical advice. A task counts as "
                "done only if the note gives concrete evidence it happened; "
                "a bare checklist claim contradicted by the observations "
                "does not count.\n\n"
                "CARE PLAN (commitment-locked):\n" + care_plan_json + "\n\n"
                "VISIT NOTE:\n" + visit_note_json + "\n\n"
                "Respond with ONLY a JSON object, no markdown:\n"
                '{"required_done_ids": ["task-id", ...], '
                '"escalation_present": true or false, '
                '"findings": ["short factual finding", ...], '
                '"reason": "one or two sentences"}'
            )
            raw_text = gl.nondet.exec_prompt(prompt)
            if isinstance(raw_text, dict):
                raw = raw_text
            else:
                try:
                    raw = json.loads(raw_text)
                except Exception:
                    raw = {}
            result = _canonicalize_result(
                raw, plan_doc, note_doc, digest_verified, full_coverage
            )
            return _canonical_json(result)

        consensus_text = gl.eq_principle.prompt_comparative(
            evaluate,
            principle=(
                "Both outputs are equivalent only if verdict, required_total, "
                "required_done, missing_count, escalation_present, "
                "escalation_reported, payout_bps, digest_verified and "
                "full_coverage_verified are all exactly equal. Wording of "
                "reason and findings may differ."
            ),
        )
        if isinstance(consensus_text, dict):
            parsed = consensus_text
        else:
            try:
                parsed = json.loads(consensus_text)
            except Exception:
                parsed = {}
        # Defense in depth: re-canonicalize post-consensus. A positive
        # payout additionally requires the full safety gate below.
        digest_verified = (
            _sha256_hex(care_plan_json) == commitment
            and _sha256_hex(visit_note_json) == note_commitment
        )
        full_coverage = len(care_plan_json) + len(visit_note_json) <= MAX_PROMPT_CHARS
        result = _canonicalize_result(
            parsed, plan_doc, note_doc, digest_verified, full_coverage
        )
        visit_key = plan_id + ":" + str(index)
        prior_raw = self.visits.get(visit_key, "")
        attempts = 1
        if prior_raw:
            prior = json.loads(prior_raw)
            if prior["verdict"] in FINAL_VERDICTS:
                raise gl.vm.UserError("VISIT_ALREADY_FINALIZED")
            attempts = int(prior.get("attempts", 1)) + 1
        record = {
            "plan_id": plan_id,
            "visit_index": index,
            "attempts": attempts,
            "note_commitment": note_commitment,
            "verdict": result["verdict"],
            "required_total": result["required_total"],
            "required_done": result["required_done"],
            "missing_count": result["missing_count"],
            "escalation_present": result["escalation_present"],
            "escalation_reported": result["escalation_reported"],
            "payout_bps": result["payout_bps"],
            "digest_verified": result["digest_verified"],
            "full_coverage_verified": result["full_coverage_verified"],
            "findings": result["findings"],
            "reason": result["reason"],
            "payout_wei": "0",
            "refund_wei": "0",
        }
        if result["verdict"] in FINAL_VERDICTS:
            visit_amount = int(plan["visit_amount_wei"])
            safety_gate = (
                result["digest_verified"]
                and result["full_coverage_verified"]
                and not plan["revoked"]
                and _sha256_hex(care_plan_json) == commitment
            )
            payout = 0
            if safety_gate and result["verdict"] in ("COMPLETE", "PARTIAL"):
                payout = visit_amount * result["payout_bps"] // BPS_FULL
            refund = visit_amount - payout
            record["payout_wei"] = str(payout)
            record["refund_wei"] = str(refund)
            self._credit(plan["caregiver"], payout)
            self._credit(plan["family"], refund)
            plan["escrow_wei"] = str(int(plan["escrow_wei"]) - visit_amount)
            plan["next_visit"] = index + 1
            if plan["next_visit"] > plan["total_visits"]:
                plan["status"] = "COMPLETED"
            self._save_plan(plan)
        self.visits[visit_key] = _canonical_json(record)
        return _canonical_json(record)

    @gl.public.write
    def revoke_plan(self, plan_id: str) -> str:
        """Family, caregiver, or contract owner ends a plan early.

        Remaining escrow for unjudged visits is refunded to the family;
        amounts already earned stay claimable by whoever earned them.
        """
        plan = self._load_plan(plan_id)
        caller = self._sender_hex()
        if caller not in (plan["family"], plan["caregiver"], self.owner.as_hex.lower()):
            raise gl.vm.UserError("UNAUTHORIZED_CALLER")
        if plan["status"] != "ACTIVE":
            raise gl.vm.UserError("PLAN_NOT_ACTIVE")
        remaining = int(plan["escrow_wei"])
        plan["escrow_wei"] = "0"
        plan["status"] = "REVOKED"
        plan["revoked"] = True
        self._save_plan(plan)
        self._credit(plan["family"], remaining)
        return _canonical_json(plan)

    @gl.public.write
    def withdraw(self) -> str:
        """Pull-pattern payout of the caller's claimable GEN."""
        caller = self._sender_hex()
        amount = int(self.claimable.get(caller, u256(0)))
        if amount <= 0:
            raise gl.vm.UserError("NOTHING_TO_WITHDRAW")
        self.claimable[caller] = u256(0)
        _Recipient(Address(caller)).emit_transfer(value=u256(amount))
        return str(amount)

    # ---- views -------------------------------------------------------------
    @gl.public.view
    def get_owner(self) -> str:
        return self.owner.as_hex.lower()

    @gl.public.view
    def get_total_plans(self) -> u256:
        return self.total_plans

    @gl.public.view
    def get_plan(self, plan_id: str) -> str:
        raw = self.plans.get(plan_id, "")
        if not raw:
            return ""
        plan = json.loads(raw)
        plan.pop("care_plan_json", None)
        return _canonical_json(plan)

    @gl.public.view
    def get_care_plan(self, plan_id: str) -> str:
        raw = self.plans.get(plan_id, "")
        if not raw:
            return ""
        return json.loads(raw)["care_plan_json"]

    @gl.public.view
    def get_visit(self, plan_id: str, visit_index: u256) -> str:
        return self.visits.get(plan_id + ":" + str(int(visit_index)), "")

    @gl.public.view
    def get_claimable(self, address: str) -> u256:
        return self.claimable.get(address.strip().lower(), u256(0))

    @gl.public.view
    def is_visit_payable(
        self, plan_id: str, visit_index: u256, expected_commitment: str
    ) -> bool:
        """Consumer gate: true only for a final, fully verified payout."""
        raw_plan = self.plans.get(plan_id, "")
        raw_visit = self.visits.get(plan_id + ":" + str(int(visit_index)), "")
        if not raw_plan or not raw_visit:
            return False
        plan = json.loads(raw_plan)
        visit = json.loads(raw_visit)
        return bool(
            plan["commitment"] == expected_commitment.lower()
            and visit["verdict"] in ("COMPLETE", "PARTIAL")
            and visit["digest_verified"] is True
            and visit["full_coverage_verified"] is True
            and int(visit["payout_wei"]) > 0
        )
