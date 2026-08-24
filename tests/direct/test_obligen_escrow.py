import json
import pytest

def test_escrow_exact_funding_and_lock(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 1_000_000_000_000_000_000  # 1 native token in wei
    contract.create_agreement(
        "ag_escrow_1",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        escrow_val,
        "2026-09-01",
    )

    ag = contract.get_agreement("ag_escrow_1")
    assert ag["escrow_status"] == "UNFUNDED"
    assert ag["escrow_amount"] == escrow_val

    # Verify before funding fails
    with direct_vm.expect_revert("[EXPECTED] Cannot verify agreement with unfunded escrow"):
        contract.verify("ag_escrow_1")

    # Exact funding by debtor Alice
    direct_vm.value = escrow_val
    contract.fund_escrow("ag_escrow_1")

    ag = contract.get_agreement("ag_escrow_1")
    assert ag["escrow_status"] == "FUNDED"

    # Duplicate funding fails
    with direct_vm.expect_revert("[EXPECTED] Escrow is already funded"):
        contract.fund_escrow("ag_escrow_1")

    # Submit evidence and verify -> transitions escrow to LOCKED
    direct_vm.value = 0
    contract.submit_evidence("ag_escrow_1", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units on 2026-08-28.")

    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000, "explanation": "1000 delivered."}
        ],
        "explanation": "Verified.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_escrow_1")
    assert res["agreement_status"] == "FULFILLED"

    ag = contract.get_agreement("ag_escrow_1")
    assert ag["status"] == "VERIFIED"
    assert ag["escrow_status"] == "LOCKED"


def test_escrow_funding_validation_errors(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 500
    contract.create_agreement("ag_escrow_val", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow_val)

    # 1. Non-debtor funding fails
    direct_vm.sender = direct_bob
    direct_vm.value = escrow_val
    with direct_vm.expect_revert("[EXPECTED] Only the designated debtor"):
        contract.fund_escrow("ag_escrow_val")

    # 2. Third party funding fails
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Only the designated debtor"):
        contract.fund_escrow("ag_escrow_val")

    # 3. Underpayment fails
    direct_vm.sender = direct_alice
    direct_vm.value = 400
    with direct_vm.expect_revert("[EXPECTED] Incorrect funding amount"):
        contract.fund_escrow("ag_escrow_val")

    # 4. Overpayment fails
    direct_vm.value = 600
    with direct_vm.expect_revert("[EXPECTED] Incorrect funding amount"):
        contract.fund_escrow("ag_escrow_val")


def test_zero_escrow_cannot_be_funded(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_zero_escrow", sample_parties, canonical_obligations, direct_alice, direct_bob, 0)
    ag = contract.get_agreement("ag_zero_escrow")
    assert ag["escrow_status"] == "NONE"

    with direct_vm.expect_revert("[EXPECTED] Agreement 'ag_zero_escrow' has zero escrow"):
        contract.fund_escrow("ag_zero_escrow")
