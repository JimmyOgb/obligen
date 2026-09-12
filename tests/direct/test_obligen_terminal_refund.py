import json
import pytest


def test_terminal_refund_full_lifecycle_and_captured_validator(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations
):
    """Test full lifecycle:

    funded agreement -> INSUFFICIENT_EVIDENCE -> first recovery ->
    recovery attempt exhausted -> second verification still INSUFFICIENT_EVIDENCE ->
    timing guards -> unauthorized rejected -> terminal refund succeeds ->
    escrow no longer LOCKED -> terminal status persisted -> subsequent actions fail.
    """
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 1_000_000_000_000_000_000  # 1 native token in wei
    contract.create_agreement(
        "ag_term_1",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        escrow_val,
        "2026-09-01",
    )

    # Cannot trigger terminal refund before funding or verification
    with direct_vm.expect_revert("[EXPECTED] Can only refund agreements in VERIFIED or REVERIFIED status"):
        contract.terminal_refund("ag_term_1")

    # Fund escrow by debtor Alice
    direct_vm.value = escrow_val
    contract.fund_escrow("ag_term_1")
    direct_vm.value = 0

    ag = contract.get_agreement("ag_term_1")
    assert ag["escrow_status"] == "FUNDED"

    # First verification with no evidence -> INSUFFICIENT_EVIDENCE
    res1 = contract.verify("ag_term_1")
    assert res1["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    # Verify captured validator callback
    assert direct_vm.run_validator() is True
    assert direct_vm.run_validator(leader_result=res1) is True

    ag = contract.get_agreement("ag_term_1")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 0

    # Terminal refund cannot be called before recovery is exhausted (recovery_count == 0)
    with direct_vm.expect_revert("[EXPECTED] Cannot trigger terminal refund before recovery attempts are exhausted (current: 0, required: 1)"):
        contract.terminal_refund("ag_term_1")

    # Even after warping past appeal deadline, recovery_count == 0 still blocks terminal refund
    direct_vm.warp(ag["appeal_deadline"])
    with direct_vm.expect_revert("[EXPECTED] Cannot trigger terminal refund before recovery attempts are exhausted (current: 0, required: 1)"):
        contract.terminal_refund("ag_term_1")

    # Normal finalization is impossible
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize without a consequential validator consensus"):
        contract.finalize("ag_term_1")
    # Normal settlement is impossible
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("ag_term_1")

    # Unauthorized party cannot recover
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.recover_insufficient_evidence("ag_term_1")

    # Recognized party (Alice) initiates single allowed recovery
    direct_vm.sender = direct_alice
    contract.recover_insufficient_evidence("ag_term_1")
    ag = contract.get_agreement("ag_term_1")
    assert ag["status"] == "ACTIVE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 1

    # Cannot call terminal refund while ACTIVE
    with direct_vm.expect_revert("[EXPECTED] Can only refund agreements in VERIFIED or REVERIFIED status (current: ACTIVE)"):
        contract.terminal_refund("ag_term_1")

    # Second verification still without sufficient evidence
    res2 = contract.verify("ag_term_1")
    assert res2["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    # Verify captured validator callback on second verification
    assert direct_vm.run_validator() is True
    assert direct_vm.run_validator(leader_result=res2) is True

    ag = contract.get_agreement("ag_term_1")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 1

    # Further recovery attempts are exhausted and rejected
    with direct_vm.expect_revert("[EXPECTED] Agreement 'ag_term_1' has already reached the recovery limit (limit: 1)"):
        contract.recover_insufficient_evidence("ag_term_1")

    # While appeal window is active, terminal refund cannot be called
    with direct_vm.expect_revert("[EXPECTED] Cannot trigger terminal refund while appeal window is active"):
        contract.terminal_refund("ag_term_1")

    # Finalization and settlement remain blocked
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize while appeal window is active"):
        contract.finalize("ag_term_1")
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("ag_term_1")

    # Warp past appeal deadline
    direct_vm.warp(ag["appeal_deadline"])

    # Finalize and settle still blocked because verification_status is INSUFFICIENT_EVIDENCE
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize without a consequential validator consensus"):
        contract.finalize("ag_term_1")
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("ag_term_1")

    # Unauthorized party (Charlie) cannot trigger terminal refund
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.terminal_refund("ag_term_1")

    # Authorized debtor (Alice) executes terminal refund
    direct_vm.sender = direct_alice
    contract.terminal_refund("ag_term_1")

    # State checks: escrow is no longer LOCKED, status is persisted
    ag_post = contract.get_agreement("ag_term_1")
    assert ag_post["status"] == "INSUFFICIENT_EVIDENCE_REFUNDED"
    assert ag_post["escrow_status"] == "REFUNDED"
    assert ag_post["escrow_amount"] == escrow_val
    assert ag_post["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag_post["recovery_count"] == 1

    ver_post = contract.get_verification("ag_term_1")
    assert ver_post["status"] == "INSUFFICIENT_EVIDENCE_REFUNDED"
    assert ver_post["escrow_status"] == "REFUNDED"
    assert ver_post["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ver_post["recovery_count"] == 1

    # Second terminal refund attempt fails (prevents double refund)
    with direct_vm.expect_revert("[EXPECTED] Can only refund agreements in VERIFIED or REVERIFIED status (current: INSUFFICIENT_EVIDENCE_REFUNDED)"):
        contract.terminal_refund("ag_term_1")

    # Settle after terminal refund fails
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state (current: INSUFFICIENT_EVIDENCE_REFUNDED)"):
        contract.settle("ag_term_1")

    # Finalize after terminal refund fails
    with direct_vm.expect_revert("[EXPECTED] Can only finalize agreements in VERIFIED or REVERIFIED status (current: INSUFFICIENT_EVIDENCE_REFUNDED)"):
        contract.finalize("ag_term_1")

    # Recover after terminal refund fails
    with direct_vm.expect_revert("[EXPECTED] Can only recover VERIFIED insufficient-evidence agreements"):
        contract.recover_insufficient_evidence("ag_term_1")


def test_terminal_refund_after_appeal_reverification(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Test terminal refund after appeal path:

    funded -> INSUFFICIENT_EVIDENCE -> recovery -> INSUFFICIENT_EVIDENCE -> appeal ->
    still INSUFFICIENT_EVIDENCE -> appeal window expires -> terminal refund succeeds.
    """
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 5000
    contract.create_agreement(
        "ag_term_appeal",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        escrow_val,
        "2026-09-01",
    )

    direct_vm.value = escrow_val
    contract.fund_escrow("ag_term_appeal")
    direct_vm.value = 0

    # Initial verify
    contract.verify("ag_term_appeal")
    # Recovery
    contract.recover_insufficient_evidence("ag_term_appeal")
    # Second verify
    contract.verify("ag_term_appeal")

    # Creditor Bob appeals within appeal window
    direct_vm.sender = direct_bob
    appeal_res = contract.appeal("ag_term_appeal")
    assert appeal_res["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert direct_vm.run_validator() is True

    ag = contract.get_agreement("ag_term_appeal")
    assert ag["status"] == "REVERIFIED"
    assert ag["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag["appeal_count"] == 1
    assert ag["recovery_count"] == 1

    # While appeal window on REVERIFIED agreement is active, terminal refund cannot be called
    with direct_vm.expect_revert("[EXPECTED] Cannot trigger terminal refund while appeal window is active"):
        contract.terminal_refund("ag_term_appeal")

    # Warp past appeal deadline
    direct_vm.warp(ag["appeal_deadline"])

    # Bob (creditor) triggers terminal refund; recipient is debtor Alice
    contract.terminal_refund("ag_term_appeal")

    ag_post = contract.get_agreement("ag_term_appeal")
    assert ag_post["status"] == "INSUFFICIENT_EVIDENCE_REFUNDED"
    assert ag_post["escrow_status"] == "REFUNDED"


def test_terminal_refund_rejected_for_fulfilled_agreements(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Prove that terminal refund cannot bypass normal FULFILLED agreement settlement."""
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 1000
    contract.create_agreement(
        "ag_fulfilled",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        escrow_val,
        "2026-09-01",
    )
    direct_vm.value = escrow_val
    contract.fund_escrow("ag_fulfilled")
    direct_vm.value = 0

    contract.submit_evidence(
        "ag_fulfilled", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units."
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Delivery confirmed.",
        }),
    )

    contract.verify("ag_fulfilled")
    ag = contract.get_agreement("ag_fulfilled")
    assert ag["verification_status"] == "FULFILLED"

    # Terminal refund rejected because verification_status is FULFILLED
    with direct_vm.expect_revert("[EXPECTED] Terminal refund is only available for INSUFFICIENT_EVIDENCE agreements (current: FULFILLED)"):
        contract.terminal_refund("ag_fulfilled")

    # Warp and finalize, then settle normally to creditor
    direct_vm.warp(ag["appeal_deadline"])
    contract.finalize("ag_fulfilled")
    contract.settle("ag_fulfilled")

    ag_final = contract.get_agreement("ag_fulfilled")
    assert ag_final["escrow_status"] == "RELEASED"

    # Terminal refund rejected on finalized/settled agreement
    with direct_vm.expect_revert("[EXPECTED] Can only refund agreements in VERIFIED or REVERIFIED status (current: FINALIZED)"):
        contract.terminal_refund("ag_fulfilled")


def test_terminal_refund_rejected_for_not_fulfilled_agreements(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Prove that terminal refund cannot be called for NOT_FULFILLED agreements (must settle normally)."""
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    escrow_val = 1000
    contract.create_agreement(
        "ag_not_fulfilled",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        escrow_val,
        "2026-09-01",
    )
    direct_vm.value = escrow_val
    contract.fund_escrow("ag_not_fulfilled")
    direct_vm.value = 0

    contract.submit_evidence(
        "ag_not_fulfilled", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 500 units only."
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 500}],
            "explanation": "Only 500 units delivered.",
        }),
    )

    contract.verify("ag_not_fulfilled")
    ag = contract.get_agreement("ag_not_fulfilled")
    assert ag["verification_status"] == "NOT_FULFILLED"

    # Terminal refund rejected because verification_status is NOT_FULFILLED
    with direct_vm.expect_revert("[EXPECTED] Terminal refund is only available for INSUFFICIENT_EVIDENCE agreements (current: NOT_FULFILLED)"):
        contract.terminal_refund("ag_not_fulfilled")

    # Normal path: warp, finalize, settle
    direct_vm.warp(ag["appeal_deadline"])
    contract.finalize("ag_not_fulfilled")
    contract.settle("ag_not_fulfilled")

    ag_final = contract.get_agreement("ag_not_fulfilled")
    assert ag_final["escrow_status"] == "REFUNDED"


def test_terminal_refund_zero_escrow_rejection(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Zero-escrow agreements have no locked escrow to refund."""
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement(
        "ag_zero_term",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        0,
        "2026-09-01",
    )

    contract.verify("ag_zero_term")
    contract.recover_insufficient_evidence("ag_zero_term")
    contract.verify("ag_zero_term")

    ag = contract.get_agreement("ag_zero_term")
    direct_vm.warp(ag["appeal_deadline"])

    with direct_vm.expect_revert("[EXPECTED] Agreement 'ag_zero_term' has zero escrow to refund"):
        contract.terminal_refund("ag_zero_term")
