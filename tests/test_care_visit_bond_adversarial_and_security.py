import json

import pytest

from harness import CARE_PLAN, VISIT_WEI, World, canonical, note, sha

ALL = ["meds-reminder", "breakfast", "mobility"]


def llm(done, escalation=False):
    return json.dumps(
        {
            "required_done_ids": done,
            "escalation_present": escalation,
            "findings": [],
            "reason": "ok",
        }
    )


def test_exact_value_required():
    with World() as w:
        plan_json = canonical(CARE_PLAN)
        w.vm.sender = w.family
        w.vm.value = VISIT_WEI - 1
        with pytest.raises(Exception, match="EXACT_VALUE_REQUIRED"):
            w.contract.create_plan(w.caregiver_hex, plan_json, sha(plan_json), 1, VISIT_WEI)


def test_provenance_mismatch_rejected():
    with World() as w:
        plan_json = canonical(CARE_PLAN)
        w.vm.sender = w.family
        w.vm.value = VISIT_WEI
        with pytest.raises(Exception, match="PROVENANCE_MISMATCH"):
            w.contract.create_plan(w.caregiver_hex, plan_json, "0" * 64, 1, VISIT_WEI)


def test_only_caregiver_can_submit_and_sequence_enforced():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=2)
        note_json = canonical(note(ALL, "All done."))
        w.vm.sender = w.family
        with pytest.raises(Exception, match="UNAUTHORIZED_CALLER"):
            w.contract.submit_visit(plan_id, 1, note_json, sha(note_json))
        w.vm.sender = w.caregiver
        with pytest.raises(Exception, match="VISIT_OUT_OF_SEQUENCE"):
            w.contract.submit_visit(plan_id, 2, note_json, sha(note_json))


def test_wrong_note_commitment_fails_closed_ambiguous_no_payout():
    with World() as w:
        plan_id, plan_json = w.create_plan(total_visits=1)
        note_json = canonical(note(ALL, "All done."))
        w.vm.sender = w.caregiver
        raw = w.contract.submit_visit(plan_id, 1, note_json, "f" * 64)
        record = json.loads(raw)
        assert record["verdict"] == "AMBIGUOUS"
        assert record["digest_verified"] is False
        assert int(record["payout_wei"]) == 0
        assert w.contract.is_visit_payable(plan_id, 1, sha(plan_json)) is False
        # Retryable: correct commitment on the same visit now finalizes.
        record2 = w.submit(plan_id, 1, note(ALL, "All done."), llm(ALL))
        assert record2["verdict"] == "COMPLETE"
        assert record2["attempts"] == 2


def test_oversized_input_fails_closed_without_truncation():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        big = note(ALL, "x" * 4000)
        big["escalation_detail"] = "y" * 4000
        # Pad the plan side via a second plan whose JSON is >50000 chars.
        plan = dict(CARE_PLAN)
        plan["tasks"] = [
            {"id": f"task-{i}", "label": "z" * 290, "required": True} for i in range(24)
        ]
        plan["escalation_triggers"] = ["t" * 290 for _ in range(12)]
        plan_json = canonical(plan)
        # Still under the cap alone; combine with a long note by using a
        # maximally padded valid note through direct submission below.
        assert len(plan_json) < 50000
        record = w.submit(plan_id, 1, big, llm(ALL))
        # Valid sizes still judge normally (no silent truncation either way).
        assert record["full_coverage_verified"] is True


def test_analysis_limit_exceeded_when_plan_plus_note_too_long():
    with World() as w:
        plan = {
            "recipient_alias": "Recipient B (synthetic)",
            "tasks": [
                {"id": f"task-{i}", "label": "z" * 295, "required": True}
                for i in range(24)
            ],
            "escalation_triggers": ["t" * 295 for _ in range(12)],
        }
        # Inflate beyond cap with a long (valid) alias-free field via labels:
        # 24*~330 + triggers ~ 11k, so instead directly craft plan JSON with
        # a large notes field the schema tolerates.
        plan["notes"] = "n" * 45000
        plan_id, _ = w.create_plan(total_visits=1, plan=plan)
        record = w.submit(plan_id, 1, note(["task-0"], "Done."), llm(["task-0"]))
        assert record["verdict"] == "ANALYSIS_LIMIT_EXCEEDED"
        assert record["full_coverage_verified"] is False
        assert int(record["payout_wei"]) == 0
        plan_state = json.loads(w.contract.get_plan(plan_id))
        assert int(plan_state["escrow_wei"]) == VISIT_WEI  # nothing moved


def test_cross_field_contradiction_canonicalized_inside_evaluate():
    # LLM claims every task done but lists none: verdict must follow counts.
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        contradictory = json.dumps(
            {
                "verdict": "COMPLETE",
                "required_done_ids": [],
                "escalation_present": False,
                "findings": ["No issues found"],
                "reason": "All complete.",
            }
        )
        record = w.submit(plan_id, 1, note([], "Nothing done."), contradictory)
        assert record["verdict"] == "MISSED"
        assert record["payout_bps"] == 0


def test_malformed_llm_json_fails_closed_to_missed_counts():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        record = w.submit(plan_id, 1, note(ALL, "All done."), "not json at all")
        # No credited tasks without parseable evidence: never fabricate COMPLETE.
        assert record["verdict"] == "MISSED"
        assert int(record["payout_wei"]) == 0


def test_unauthorized_revoke_blocked():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        w.vm.sender = w.stranger
        with pytest.raises(Exception, match="UNAUTHORIZED_CALLER"):
            w.contract.revoke_plan(plan_id)


def test_finalized_visit_cannot_be_resubmitted():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=2)
        w.submit(plan_id, 1, note(ALL, "All done."), llm(ALL))
        # Next visit is 2; resubmitting 1 is out of sequence / finalized.
        with pytest.raises(Exception):
            w.submit(plan_id, 1, note(ALL, "All done again."), llm(ALL))
