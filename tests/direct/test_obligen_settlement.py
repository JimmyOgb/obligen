import json
import pytest

def test_settle_fulfilled_releases_to_creditor(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 5000
    contract.create_agreement("ag_settle_rel", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow_val)

    direct_vm.value = escrow_val
    contract.fund_escrow("ag_settle_rel")
    direct_vm.value = 0

    contract.submit_evidence("ag_settle_rel", "ev1", "Proof", "https://evidence.example/ref", "Delivered 1000 units.")
    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000, "explanation": "Complete."}
        ],
        "explanation": "Fulfilled.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    contract.verify("ag_settle_rel")

    # Settlement before finalization must fail
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("ag_settle_rel")

    # Finalize agreement
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize while appeal window is active"):
        contract.finalize("ag_settle_rel")
    direct_vm.warp("2099-01-01T00:00:00Z")
    contract.finalize("ag_settle_rel")
    ag = contract.get_agreement("ag_settle_rel")
    assert ag["status"] == "FINALIZED"

    # Cannot finalize again
    with direct_vm.expect_revert("[EXPECTED] Can only finalize agreements in VERIFIED or REVERIFIED status"):
        contract.finalize("ag_settle_rel")

    # Settle -> Releases funds to creditor Bob
    contract.settle("ag_settle_rel")

    ag = contract.get_agreement("ag_settle_rel")
    assert ag["escrow_status"] == "RELEASED"

    # Settle twice fails
    with direct_vm.expect_revert("[EXPECTED] Cannot settle escrow with status 'RELEASED'"):
        contract.settle("ag_settle_rel")


def test_settle_not_fulfilled_refunds_to_debtor(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 8000
    contract.create_agreement("ag_settle_ref", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow_val)

    direct_vm.value = escrow_val
    contract.fund_escrow("ag_settle_ref")
    direct_vm.value = 0

    contract.submit_evidence("ag_settle_ref", "ev1", "Proof", "https://evidence.example/ref", "Delivered only 400 units.")
    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 400, "explanation": "Incomplete delivery."}
        ],
        "explanation": "Not fulfilled.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    contract.verify("ag_settle_ref")
    direct_vm.warp("2099-01-01T00:00:00Z")
    contract.finalize("ag_settle_ref")

    # Settle -> Refunds funds to debtor Alice
    contract.settle("ag_settle_ref")

    ag = contract.get_agreement("ag_settle_ref")
    assert ag["escrow_status"] == "REFUNDED"

    # Settle twice fails
    with direct_vm.expect_revert("[EXPECTED] Cannot settle escrow with status 'REFUNDED'"):
        contract.settle("ag_settle_ref")


def test_settle_insufficient_evidence_remains_locked(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 3000
    contract.create_agreement("ag_settle_insuff", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow_val)

    direct_vm.value = escrow_val
    contract.fund_escrow("ag_settle_insuff")
    direct_vm.value = 0

    # No evidence submitted -> resolves to INSUFFICIENT_EVIDENCE
    contract.verify("ag_settle_insuff")
    direct_vm.warp("2099-01-01T00:00:00Z")
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize without a consequential validator consensus"):
        contract.finalize("ag_settle_insuff")

    # Settlement must revert and preserve LOCKED status
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("ag_settle_insuff")

    ag = contract.get_agreement("ag_settle_insuff")
    assert ag["escrow_status"] == "LOCKED"


def test_finalization_guards_on_active_agreement(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_active_fin", sample_parties, canonical_obligations, direct_alice, direct_bob)

    # Cannot finalize in ACTIVE state
    with direct_vm.expect_revert("[EXPECTED] Can only finalize agreements in VERIFIED or REVERIFIED status"):
        contract.finalize("ag_active_fin")
