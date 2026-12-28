import json

from harness import VISIT_WEI, World, canonical, note, sha

ALL = ["meds-reminder", "breakfast", "mobility"]


def llm(done, escalation=False, findings=None):
    return json.dumps(
        {
            "required_done_ids": done,
            "escalation_present": escalation,
            "findings": findings or [],
            "reason": "Evidence in the note supports this reading.",
        }
    )


def test_complete_visit_pays_full_and_gate_opens():
    with World() as w:
        plan_id, plan_json = w.create_plan(total_visits=2)
        record = w.submit(
            plan_id,
            1,
            note(ALL, "Medication box empty, ate full breakfast, walked 10 minutes."),
            # Benign finding must be normalized away inside evaluate().
            llm(ALL, findings=["No issues found"]),
        )
        assert record["verdict"] == "COMPLETE"
        assert record["findings"] == []
        assert record["payout_bps"] == 10000
        assert int(record["payout_wei"]) == VISIT_WEI
        assert int(record["refund_wei"]) == 0
        assert record["digest_verified"] is True
        assert record["full_coverage_verified"] is True
        assert int(w.contract.get_claimable(w.caregiver_hex)) == VISIT_WEI
        assert w.contract.is_visit_payable(plan_id, 1, sha(plan_json)) is True
        plan = json.loads(w.contract.get_plan(plan_id))
        assert plan["next_visit"] == 2
        assert int(plan["escrow_wei"]) == VISIT_WEI


def test_partial_visit_pays_half_refunds_half():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        record = w.submit(
            plan_id,
            1,
            note(["meds-reminder"], "Medication reminded; breakfast refused, no walk."),
            llm(["meds-reminder"], findings=["Breakfast and mobility not done"]),
        )
        assert record["verdict"] == "PARTIAL"
        assert record["missing_count"] == 2
        assert int(record["payout_wei"]) == VISIT_WEI // 2
        assert int(w.contract.get_claimable(w.family_hex)) == VISIT_WEI // 2
        plan = json.loads(w.contract.get_plan(plan_id))
        assert plan["status"] == "COMPLETED"
        assert int(plan["escrow_wei"]) == 0


def test_escalation_ignored_pays_nothing_even_if_tasks_done():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        record = w.submit(
            plan_id,
            1,
            note(ALL, "Found recipient on the floor after a fall, helped up, left as scheduled."),
            llm(ALL, escalation=True, findings=["Fall observed, not reported"]),
        )
        assert record["verdict"] == "ESCALATION_IGNORED"
        assert int(record["payout_wei"]) == 0
        assert int(w.contract.get_claimable(w.family_hex)) == VISIT_WEI
        assert int(w.contract.get_claimable(w.caregiver_hex)) == 0


def test_reported_escalation_does_not_block_complete():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        record = w.submit(
            plan_id,
            1,
            note(
                ALL,
                "Recipient fell at 08:20, family called immediately and confirmed.",
                escalation_reported=True,
                detail="Called family at 08:22, stayed until they arrived.",
            ),
            llm(ALL, escalation=True),
        )
        assert record["verdict"] == "COMPLETE"
        assert int(record["payout_wei"]) == VISIT_WEI


def test_missed_visit_refunds_family():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=1)
        record = w.submit(plan_id, 1, note([], "Arrived late, left without doing tasks."), llm([]))
        assert record["verdict"] == "MISSED"
        assert int(w.contract.get_claimable(w.family_hex)) == VISIT_WEI


def test_revoke_refunds_remaining_escrow():
    with World() as w:
        plan_id, _ = w.create_plan(total_visits=3)
        w.submit(plan_id, 1, note(ALL, "All done."), llm(ALL))
        w.vm.sender = w.family
        plan = json.loads(w.contract.revoke_plan(plan_id))
        assert plan["status"] == "REVOKED"
        assert int(w.contract.get_claimable(w.family_hex)) == 2 * VISIT_WEI
        assert int(w.contract.get_claimable(w.caregiver_hex)) == VISIT_WEI
