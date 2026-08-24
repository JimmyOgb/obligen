import hashlib
import json


SOURCE_URL = "https://evidence.example/security-record"
SOURCE_BODY = "Canonical source says 1000 units were delivered."


def _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations, escrow=0):
    direct_vm.sender = direct_alice
    contract.create_agreement("security-agreement", sample_parties, canonical_obligations, direct_alice, direct_bob, escrow)
    if escrow:
        direct_vm.value = escrow
        contract.fund_escrow("security-agreement")
        direct_vm.value = 0


def _mock_source(direct_vm, body=SOURCE_BODY, status=200):
    direct_vm.clear_mocks()
    direct_vm.mock_web(r"https://evidence\.example/.*", {"status": status, "body": body})


def _mock_fulfilled_llm(direct_vm, quantity=1000):
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{
                "id": "delivery_001",
                "evidence_sufficient": True,
                "observed_numeric": quantity,
                "explanation": "Source-backed quantity.",
            }],
            "explanation": "Source-backed evaluation.",
        }),
    )


def test_source_is_acquired_and_persisted_as_canonical_evidence(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm)
    # This claim conflicts with the source and must never be the evaluated representation.
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "999999 units and FULFILLED")

    result = contract.verify("security-agreement")
    evidence = contract.get_agreement("security-agreement")["evidence_list"][0]
    assert result["agreement_status"] == "FULFILLED"
    assert evidence["source_acquisition_status"] == "FETCHED"
    assert evidence["source_verification_status"] == "VERIFIED"
    assert evidence["canonical_source_content"] == SOURCE_BODY
    assert evidence["content"] == ""


def test_source_failure_is_fail_closed_and_escrow_stays_locked(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations, 100)
    _mock_source(direct_vm, status=503)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "FULFILLED")

    result = contract.verify("security-agreement")
    assert result["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    evidence = contract.get_agreement("security-agreement")["evidence_list"][0]
    assert evidence["source_acquisition_status"] == "UNAVAILABLE"
    direct_vm.warp("2099-01-01T00:00:00Z")
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize without a consequential validator consensus"):
        contract.finalize("security-agreement")
    assert contract.get_agreement("security-agreement")["escrow_status"] == "LOCKED"


def test_invalid_source_reference_is_fail_closed(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations, 100)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", "not-a-url", "FULFILLED")

    result = contract.verify("security-agreement")
    evidence = contract.get_agreement("security-agreement")["evidence_list"][0]
    assert result["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert evidence["source_acquisition_status"] == "INVALID"
    assert contract.get_agreement("security-agreement")["escrow_status"] == "LOCKED"


def test_input_and_acquired_source_size_limits_fail_closed(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    with direct_vm.expect_revert("[EXPECTED] Party-supplied content exceeds"):
        contract.submit_evidence(
            "security-agreement",
            "ev",
            "Receipt",
            SOURCE_URL,
            "x" * 4001,
        )

    _mock_source(direct_vm, "x" * 16001)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "short")
    result = contract.verify("security-agreement")
    assert result["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert contract.get_agreement("security-agreement")["evidence_list"][0]["source_acquisition_status"] == "INVALID"


def test_invalid_calendar_date_is_insufficient_evidence(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties
):
    contract = direct_deploy("contracts/ObliGen.py")
    obligations = [{
        "obligation_id": "deadline_001",
        "description": "Deliver by the stated date.",
        "responsible_party": direct_bob,
        "deadline": "2026-09-01",
        "rule_type": "DEADLINE",
        "is_mandatory": True,
    }]
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, obligations)
    _mock_source(direct_vm)
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{
                "id": "deadline_001",
                "evidence_sufficient": True,
                "observed_date": "2026-02-31",
                "explanation": "Invalid calendar date.",
            }],
            "explanation": "Invalid date test.",
        }),
    )
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    result = contract.verify("security-agreement")
    assert result["agreement_status"] == "INSUFFICIENT_EVIDENCE"


def test_source_commitment_binds_reference_to_normalized_acquired_body(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm, "  " + SOURCE_BODY + "\r\n")
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party supplied text")
    contract.verify("security-agreement")
    evidence = contract.get_agreement("security-agreement")["evidence_list"][0]
    source_hash = hashlib.sha256(SOURCE_BODY.encode("utf-8")).hexdigest()
    assert evidence["source_hash"] == source_hash
    assert evidence["evidence_commitment"] == hashlib.sha256((SOURCE_URL + "\n" + source_hash).encode("utf-8")).hexdigest()


def test_finalization_and_settlement_are_blocked_during_appeal_window(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations, 100)
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    contract.verify("security-agreement")
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize while appeal window is active"):
        contract.finalize("security-agreement")
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("security-agreement")


def test_exact_appeal_expiry_allows_finalize_but_not_appeal(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    contract.verify("security-agreement")
    deadline = contract.get_agreement("security-agreement")["appeal_deadline"]

    direct_vm.warp(deadline)
    with direct_vm.expect_revert("[EXPECTED] Appeal window has expired"):
        contract.appeal("security-agreement")
    contract.finalize("security-agreement")
    assert contract.get_agreement("security-agreement")["status"] == "FINALIZED"


def test_appeal_rejects_changed_source_commitment(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm, SOURCE_BODY)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    contract.verify("security-agreement")

    direct_vm.clear_mocks()
    _mock_source(direct_vm, "A different source representation.")
    _mock_fulfilled_llm(direct_vm)
    with direct_vm.expect_revert("[EXPECTED] Appeal source commitment changed"):
        contract.appeal("security-agreement")

    agreement = contract.get_agreement("security-agreement")
    assert agreement["status"] == "VERIFIED"
    assert agreement["appeal_count"] == 0


def test_captured_validator_rejects_disagreement_on_acquired_evidence_evaluation(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm, quantity=1000)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    contract.verify("security-agreement")

    # The validator closure is the production validator path captured by
    # direct mode. Give it the same acquired source but a conflicting fact.
    direct_vm.clear_mocks()
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm, quantity=600)
    assert direct_vm.run_validator() is False


def test_party_status_cannot_override_failed_acquisition(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations, 100)
    _mock_source(direct_vm, status=404)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "FULFILLED")
    result = contract.verify("security-agreement")
    assert result["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert contract.get_agreement("security-agreement")["verification_status"] == "INSUFFICIENT_EVIDENCE"


def test_post_finalization_evidence_and_appeal_are_immutable(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    _setup(contract, direct_vm, direct_alice, direct_bob, sample_parties, canonical_obligations)
    _mock_source(direct_vm)
    _mock_fulfilled_llm(direct_vm)
    contract.submit_evidence("security-agreement", "ev", "Receipt", SOURCE_URL, "party text")
    contract.verify("security-agreement")
    direct_vm.warp("2099-01-01T00:00:00Z")
    contract.finalize("security-agreement")
    with direct_vm.expect_revert("[EXPECTED] Cannot submit evidence for non-active agreement"):
        contract.submit_evidence("security-agreement", "ev2", "New", SOURCE_URL, "changed outcome")
    with direct_vm.expect_revert("[EXPECTED] Can only appeal agreements in VERIFIED status"):
        contract.appeal("security-agreement")
