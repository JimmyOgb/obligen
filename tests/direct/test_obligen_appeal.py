import json
import pytest

def test_appeal_lifecycle_and_decision_change(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 1000
    contract.create_agreement("ag_appeal_flow", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow_val)

    # Fund escrow
    direct_vm.value = escrow_val
    contract.fund_escrow("ag_appeal_flow")
    direct_vm.value = 0

    # Cannot appeal in ACTIVE state
    with direct_vm.expect_revert("[EXPECTED] Can only appeal agreements in VERIFIED status"):
        contract.appeal("ag_appeal_flow")

    # Initial verification yields NOT_FULFILLED due to ambiguous receipt
    contract.submit_evidence("ag_appeal_flow", "ev1", "Initial receipt", "https://evidence.example/ref1", "Partial shipment 600 units.")
    initial_llm = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 600, "explanation": "600 delivered."}
        ],
        "explanation": "Short delivery.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(initial_llm))

    res1 = contract.verify("ag_appeal_flow")
    assert res1["agreement_status"] == "NOT_FULFILLED"

    ag = contract.get_agreement("ag_appeal_flow")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "NOT_FULFILLED"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["appeal_count"] == 0

    # Creditor Bob submits supplemental evidence during appeal investigation
    direct_vm.sender = direct_bob
    # Note: evidence submission is rejected on non-active agreements (preserving audit trail of verified evidence)

    # Bob appeals the verification
    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 200, "body": "Canonical acquired evidence source."},
    )
    appeal_llm = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000, "explanation": "Full 1000 confirmed upon reverification."}
        ],
        "explanation": "Corrected on appeal.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(appeal_llm))

    res2 = contract.appeal("ag_appeal_flow")
    assert res2["agreement_status"] == "FULFILLED"

    ag = contract.get_agreement("ag_appeal_flow")
    assert ag["status"] == "REVERIFIED"
    assert ag["verification_status"] == "FULFILLED"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["appeal_count"] == 1

    # Second appeal must fail
    with direct_vm.expect_revert("[EXPECTED] Can only appeal agreements in VERIFIED status"):
        contract.appeal("ag_appeal_flow")


def test_appeal_access_control_and_finalized_guards(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_appeal_guard", sample_parties, canonical_obligations, direct_alice, direct_bob)
    contract.submit_evidence("ag_appeal_guard", "ev1", "Doc", "https://evidence.example/ref", "Delivered 1000 units on 2026-08-28.")

    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000, "explanation": "1000 units."}
        ],
        "explanation": "OK",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))
    contract.verify("ag_appeal_guard")

    # Non-party Charlie cannot appeal
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.appeal("ag_appeal_guard")

    # Finalize agreement
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize while appeal window is active"):
        contract.finalize("ag_appeal_guard")
    direct_vm.warp("2099-01-01T00:00:00Z")
    contract.finalize("ag_appeal_guard")

    ag = contract.get_agreement("ag_appeal_guard")
    assert ag["status"] == "FINALIZED"

    # Cannot appeal after FINALIZED
    with direct_vm.expect_revert("[EXPECTED] Can only appeal agreements in VERIFIED status"):
        contract.appeal("ag_appeal_guard")
