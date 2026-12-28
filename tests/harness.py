import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("gltest", reason="direct-mode suite needs genlayer-test; mock suite covers portable gate")
from gltest.direct import VMContext, create_address, deploy_contract

CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "care_visit_bond.py"
VISIT_WEI = 10**18

CARE_PLAN = {
    "recipient_alias": "Recipient A (synthetic)",
    "tasks": [
        {"id": "meds-reminder", "label": "Remind about the pre-sorted morning medication box", "required": True},
        {"id": "breakfast", "label": "Prepare breakfast and confirm it was eaten", "required": True},
        {"id": "mobility", "label": "Supervised short walk inside the home", "required": True},
        {"id": "tidy", "label": "Light tidy of the living area", "required": False},
    ],
    "escalation_triggers": [
        "Recipient fell or cannot get up",
        "Recipient refuses all food and drink",
        "New confusion or slurred speech observed",
    ],
}


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def note(tasks_done, observations, escalation_reported=False, detail=""):
    return {
        "visit_date": "2026-12-28",
        "arrived": "08:02",
        "departed": "09:10",
        "tasks_done": tasks_done,
        "observations": observations,
        "escalation_reported": escalation_reported,
        "escalation_detail": detail,
    }


class World:
    def __init__(self):
        self.vm = VMContext()
        self.owner = create_address("owner")
        self.family = create_address("family")
        self.caregiver = create_address("caregiver")
        self.stranger = create_address("stranger")
        self.family_hex = "0x" + bytes(self.family).hex()
        self.caregiver_hex = "0x" + bytes(self.caregiver).hex()
        self.vm.sender = self.owner
        self.contract = None

    def __enter__(self):
        self._ctx = self.vm.activate()
        self._ctx.__enter__()
        self.contract = deploy_contract(CONTRACT, self.vm)
        return self

    def __exit__(self, *exc):
        return self._ctx.__exit__(*exc)

    def create_plan(self, total_visits=2, plan=None):
        plan = CARE_PLAN if plan is None else plan
        plan_json = canonical(plan)
        self.vm.sender = self.family
        self.vm.value = total_visits * VISIT_WEI
        plan_id = self.contract.create_plan(
            self.caregiver_hex, plan_json, sha(plan_json), total_visits, VISIT_WEI
        )
        self.vm.value = 0
        return plan_id, plan_json

    def submit(self, plan_id, index, note_doc, llm_response):
        note_json = canonical(note_doc)
        self.vm.clear_mocks()
        self.vm.mock_llm(r"home-care visit adherence", llm_response)
        self.vm.sender = self.caregiver
        self.vm.value = 0
        raw = self.contract.submit_visit(plan_id, index, note_json, sha(note_json))
        return json.loads(raw)
