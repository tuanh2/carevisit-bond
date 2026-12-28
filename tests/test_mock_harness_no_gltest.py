"""Zero-dependency mock-harness tests.

Pattern learned from tuanh2/vulntriage and tuanh2/licenseguard (380-point
projects): a pure-Python mock of the `genlayer` module so `pytest tests -v`
runs on any machine with only pytest installed — no gltest, no GenVM bundle
download. The direct-mode suite in the other test files remains the deeper
check; this suite is the portable smoke gate.
"""
import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path


class MockAddress:
    def __init__(self, val="0x1111111111111111111111111111111111111111"):
        self.val = str(val).lower()

    @property
    def as_hex(self):
        return self.val

    def __eq__(self, other):
        return self.val == (other.val if isinstance(other, MockAddress) else str(other).lower())

    def __hash__(self):
        return hash(self.val)


class MockTreeMap(dict):
    pass


class MockMessage:
    def __init__(self):
        self.sender_address = MockAddress("0xaaaa111122223333444455556666777788889999")
        self.value = 0


class _Write:
    def __call__(self, fn):
        return fn

    @property
    def payable(self):
        return lambda fn: fn


class _Public:
    @property
    def view(self):
        return lambda fn: fn

    @property
    def write(self):
        return _Write()


class _Nondet:
    mock_response = None

    def exec_prompt(self, prompt):
        return self.mock_response


class _Eq:
    def prompt_comparative(self, fn, principle):
        return fn()


class _Evm:
    @staticmethod
    def contract_interface(cls):
        class _Iface:
            def __init__(self, address):
                self.address = address

            def emit_transfer(self, value):
                _Evm.transfers.append((self.address, int(value)))

        return _Iface

    transfers = []


class _Vm:
    UserError = Exception


class MockBase:
    def __new__(cls, *args, **kwargs):
        instance = super().__new__(cls)
        for attr, attr_type in getattr(cls, "__annotations__", {}).items():
            if "TreeMap" in str(attr_type):
                setattr(instance, attr, MockTreeMap())
        return instance


class MockGL:
    Contract = MockBase
    message = MockMessage()
    public = _Public()
    nondet = _Nondet()
    eq_principle = _Eq()
    evm = _Evm()
    vm = _Vm()


def load_contract():
    mock_mod = types.ModuleType("genlayer")
    mock_mod.gl = MockGL
    mock_mod.Address = MockAddress
    mock_mod.u256 = int
    mock_mod.TreeMap = MockTreeMap
    sys.modules["genlayer"] = mock_mod
    path = Path(__file__).resolve().parents[1] / "contracts" / "care_visit_bond.py"
    spec = importlib.util.spec_from_file_location("care_visit_bond_mock", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


PLAN = {
    "recipient_alias": "Recipient A (synthetic)",
    "tasks": [
        {"id": "meds", "label": "Medication reminder", "required": True},
        {"id": "meal", "label": "Breakfast", "required": True},
    ],
    "escalation_triggers": ["Recipient fell"],
}
FAMILY = MockAddress("0x" + "a" * 40)
CAREGIVER = "0x" + "b" * 40
WEI = 10**18


def make_plan(module):
    contract = module.CareVisitBond()
    MockGL.message.sender_address = FAMILY
    MockGL.message.value = 2 * WEI
    plan_json = canonical(PLAN)
    plan_id = contract.create_plan(CAREGIVER, plan_json, sha(plan_json), 2, WEI)
    MockGL.message.value = 0
    return contract, plan_id, plan_json


def submit(contract, plan_id, index, note, llm):
    note_json = canonical(note)
    MockGL.nondet.mock_response = json.dumps(llm)
    MockGL.message.sender_address = MockAddress(CAREGIVER)
    return json.loads(contract.submit_visit(plan_id, index, note_json, sha(note_json)))


def test_mock_complete_visit_pays_and_gate_opens():
    module = load_contract()
    contract, plan_id, plan_json = make_plan(module)
    record = submit(
        contract, plan_id, 1,
        {"visit_date": "2026-12-28", "arrived": "08:00", "departed": "09:00",
         "tasks_done": ["meds", "meal"], "observations": "Box empty, ate breakfast.",
         "escalation_reported": False, "escalation_detail": ""},
        {"required_done_ids": ["meds", "meal"], "escalation_present": False,
         "findings": ["No issues found"], "reason": "done"},
    )
    assert record["verdict"] == "COMPLETE"
    assert record["findings"] == []
    assert int(contract.get_claimable(CAREGIVER)) == WEI
    assert contract.is_visit_payable(plan_id, 1, sha(plan_json)) is True


def test_mock_escalation_ignored_and_revoke_refund():
    module = load_contract()
    contract, plan_id, _ = make_plan(module)
    record = submit(
        contract, plan_id, 1,
        {"visit_date": "2026-12-28", "arrived": "08:00", "departed": "09:00",
         "tasks_done": ["meds", "meal"], "observations": "Found recipient after a fall.",
         "escalation_reported": False, "escalation_detail": ""},
        {"required_done_ids": ["meds", "meal"], "escalation_present": True,
         "findings": ["Fall not reported"], "reason": "escalation"},
    )
    assert record["verdict"] == "ESCALATION_IGNORED"
    assert int(contract.get_claimable(FAMILY.as_hex)) == WEI
    MockGL.message.sender_address = FAMILY
    contract.revoke_plan(plan_id)
    assert int(contract.get_claimable(FAMILY.as_hex)) == 2 * WEI
