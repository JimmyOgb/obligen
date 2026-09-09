import copy
import json
import importlib.util
from pathlib import Path
import sys
import types

import pytest


fake_genlayer = None
if importlib.util.find_spec("genlayer") is None:
    class _Decorator:
        def __call__(self, function):
            return function

        @property
        def payable(self):
            return self

    class _Address:
        def __init__(self, value=None):
            self.value = value

        def __str__(self):
            return str(self.value)

    fake_genlayer = types.ModuleType("genlayer")
    fake_gl = types.SimpleNamespace(
        Contract=object,
        public=types.SimpleNamespace(write=_Decorator(), view=_Decorator()),
        vm=types.SimpleNamespace(
            Result=object,
            Return=object,
            UserError=Exception,
        ),
    )
    fake_genlayer.gl = fake_gl
    fake_genlayer.Address = _Address
    fake_genlayer.u256 = int
    fake_genlayer.i256 = int
    fake_genlayer.TreeMap = dict
    fake_genlayer.DynArray = list
    fake_genlayer.allow_storage = lambda cls: cls
    sys.modules["genlayer"] = fake_genlayer

_contract_spec = importlib.util.spec_from_file_location(
    "obligen_contract", Path(__file__).parents[2] / "contracts" / "ObliGen.py"
)
_contract_module = importlib.util.module_from_spec(_contract_spec)
_contract_spec.loader.exec_module(_contract_module)
_consensus_results_equivalent = _contract_module._consensus_results_equivalent
_has_complete_unique_id_set = _contract_module._has_complete_unique_id_set
if "genlayer" in sys.modules and sys.modules["genlayer"] is fake_genlayer:
    del sys.modules["genlayer"]


def _evidence(status="VERIFIED", evidence_id="ev1"):
    return {
        "evidence_id": evidence_id,
        "source_reference": "https://evidence.example/ref",
        "source_acquisition_status": "FETCHED",
        "source_verification_status": status,
        "source_hash": "hash",
        "evidence_commitment": "commitment",
        "canonical_source_content": "canonical",
    }


def _result(obligations=None, evidence=None):
    return {
        "agreement_status": "FULFILLED",
        "obligations": (
            [
                {
                    "id": "ob1",
                    "status": "FULFILLED",
                    "evidence_sufficient": True,
                    "observed_fact": "1000",
                    "rule_type": "NUMERIC",
                    "target_value": "1000",
                    "comparison_op": ">=",
                }
            ]
            if obligations is None
            else obligations
        ),
        "evidence_sources": [_evidence()] if evidence is None else evidence,
    }


def _equivalent(leader, validator):
    return _consensus_results_equivalent(leader, validator, {"ob1"}, {"ev1"})


def test_source_verification_status_disagreement_is_rejected():
    leader = _result(evidence=[_evidence("VERIFIED")])
    validator = _result(evidence=[_evidence("UNVERIFIED")])
    assert _equivalent(leader, validator) is False


def test_matching_source_verification_status_is_accepted():
    assert _equivalent(_result(), _result()) is True


def test_captured_validator_source_verification_status_matrix(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Trace actual captured validator closure from gl.vm.run_nondet_unsafe().

    Verifies the 3 required cases:
    - leader = VERIFIED, validator = another status -> consensus rejected
    - leader = another status, validator = VERIFIED -> consensus rejected
    - matching status -> accepted
    """
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("cv_status_matrix", sample_parties, canonical_obligations, direct_alice, direct_bob)
    contract.submit_evidence(
        "cv_status_matrix", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units."
    )
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 200, "body": "Canonical acquired evidence source."},
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Extracted facts successfully.",
        }),
    )
    leader_result = contract.verify("cv_status_matrix")
    assert leader_result["evidence_sources"][0]["source_verification_status"] == "VERIFIED"

    # Case 1: matching status (leader = VERIFIED, validator = VERIFIED) -> accepted
    assert direct_vm.run_validator() is True
    assert direct_vm.run_validator(leader_result=leader_result) is True

    # Case 2: leader = another status (UNVERIFIED), validator = VERIFIED -> consensus rejected
    unverified_leader = copy.deepcopy(leader_result)
    unverified_leader["evidence_sources"][0]["source_verification_status"] = "UNVERIFIED"
    assert direct_vm.run_validator(leader_result=unverified_leader) is False

    pending_leader = copy.deepcopy(leader_result)
    pending_leader["evidence_sources"][0]["source_verification_status"] = "PENDING"
    assert direct_vm.run_validator(leader_result=pending_leader) is False

    # Case 3: leader = VERIFIED, validator = another status (UNVERIFIED) -> consensus rejected
    # Simulate validator acquisition failure so validator produces UNVERIFIED
    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 503, "body": "temporarily unavailable"},
    )
    assert direct_vm.run_validator(leader_result=leader_result) is False


@pytest.mark.parametrize(
    "obligation_ids,evidence_ids",
    [
        (["ob1", "ob1"], ["ev1"]),  # duplicate obligation
        (["ob1"], ["ev1", "ev1"]),  # duplicate evidence
        ([], ["ev1"]),  # missing obligation
        (["ob1"], []),  # missing evidence
        (["ob1", "unexpected"], ["ev1"]),  # unexpected obligation
        (["ob1"], ["ev1", "unexpected"]),  # unexpected evidence
    ],
)
def test_result_ids_must_be_complete_unique_and_expected(obligation_ids, evidence_ids):
    obligations = [
        {
            "id": oid,
            "status": "FULFILLED",
            "evidence_sufficient": True,
            "observed_fact": "1000",
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
        }
        for oid in obligation_ids
    ]
    evidence = [_evidence(evidence_id=eid) for eid in evidence_ids]
    assert _equivalent(_result(obligations, evidence), _result(obligations, evidence)) is False


def test_complete_unique_obligation_and_evidence_sets_are_accepted():
    obligations = [
        {
            "id": "ob1",
            "status": "FULFILLED",
            "evidence_sufficient": True,
            "observed_fact": "1000",
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
        }
    ]
    evidence = [_evidence()]
    assert _has_complete_unique_id_set(obligations, "id", {"ob1"}) is True
    assert _has_complete_unique_id_set(evidence, "evidence_id", {"ev1"}) is True
    assert _equivalent(_result(obligations, evidence), _result(obligations, evidence)) is True


def test_captured_validator_complete_unique_id_sets(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties
):
    """Test complete unique ID sets directly through captured validator closure.

    Tests:
    - matching canonical complete set -> accepted
    - reordered IDs -> accepted (ordering must not matter)
    - duplicate obligation ID -> rejected
    - duplicate evidence ID -> rejected
    - missing obligation ID -> rejected
    - missing evidence ID -> rejected
    - unexpected obligation ID -> rejected
    - unexpected evidence ID -> rejected
    - replacement of expected entry with duplicate entry -> rejected
    """
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    obligations = [
        {
            "obligation_id": "delivery_001",
            "description": "Deliver 500 units.",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "NUMERIC",
            "target_value": "500",
            "comparison_op": ">=",
            "is_mandatory": True,
        },
        {
            "obligation_id": "delivery_002",
            "description": "Deliver 500 units.",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "NUMERIC",
            "target_value": "500",
            "comparison_op": ">=",
            "is_mandatory": True,
        },
    ]
    contract.create_agreement("cv_id_sets", sample_parties, obligations, direct_alice, direct_bob)
    contract.submit_evidence("cv_id_sets", "ev1", "Part 1", "https://evidence.example/ref1", "500 units")
    contract.submit_evidence("cv_id_sets", "ev2", "Part 2", "https://evidence.example/ref2", "500 units")

    direct_vm.mock_web(r"https://evidence\.example/.*", {"status": 200, "body": "Batch delivered 500 units."})
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [
                {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 500},
                {"id": "delivery_002", "evidence_sufficient": True, "observed_numeric": 500},
            ],
            "explanation": "Both obligations extracted.",
        }),
    )
    leader_result = contract.verify("cv_id_sets")

    # 1. Matching complete unique sets -> accepted
    assert direct_vm.run_validator() is True
    assert direct_vm.run_validator(leader_result=leader_result) is True

    # 2. Reordered IDs: ordering must NOT matter
    reordered = copy.deepcopy(leader_result)
    reordered["obligations"] = [reordered["obligations"][1], reordered["obligations"][0]]
    reordered["evidence_sources"] = [reordered["evidence_sources"][1], reordered["evidence_sources"][0]]
    assert direct_vm.run_validator(leader_result=reordered) is True

    # 3. Duplicate obligation ID (replacing delivery_002 with duplicate of delivery_001)
    dup_ob = copy.deepcopy(leader_result)
    dup_ob["obligations"] = [dup_ob["obligations"][0], copy.deepcopy(dup_ob["obligations"][0])]
    assert direct_vm.run_validator(leader_result=dup_ob) is False

    # 4. Duplicate evidence ID (replacing ev2 with duplicate of ev1)
    dup_ev = copy.deepcopy(leader_result)
    dup_ev["evidence_sources"] = [dup_ev["evidence_sources"][0], copy.deepcopy(dup_ev["evidence_sources"][0])]
    assert direct_vm.run_validator(leader_result=dup_ev) is False

    # 5. Missing obligation ID
    missing_ob = copy.deepcopy(leader_result)
    missing_ob["obligations"] = [missing_ob["obligations"][0]]
    assert direct_vm.run_validator(leader_result=missing_ob) is False

    # 6. Missing evidence ID
    missing_ev = copy.deepcopy(leader_result)
    missing_ev["evidence_sources"] = [missing_ev["evidence_sources"][0]]
    assert direct_vm.run_validator(leader_result=missing_ev) is False

    # 7. Unexpected obligation ID
    unexpected_ob = copy.deepcopy(leader_result)
    unexpected_ob_item = copy.deepcopy(unexpected_ob["obligations"][0])
    unexpected_ob_item["id"] = "unexpected_delivery"
    unexpected_ob["obligations"].append(unexpected_ob_item)
    assert direct_vm.run_validator(leader_result=unexpected_ob) is False

    # 8. Unexpected evidence ID
    unexpected_ev = copy.deepcopy(leader_result)
    unexpected_ev_item = copy.deepcopy(unexpected_ev["evidence_sources"][0])
    unexpected_ev_item["evidence_id"] = "unexpected_ev"
    unexpected_ev["evidence_sources"].append(unexpected_ev_item)
    assert direct_vm.run_validator(leader_result=unexpected_ev) is False


def test_captured_validator_rejects_settlement_critical_field_mismatches(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Enumerate every field consumed by finalize()/settle() and verify exact equivalence.

    Persisted fields audited:
    - agreement_status
    - source_acquisition_status
    - source_verification_status
    - source_hash
    - evidence_commitment
    - canonical_source_content
    - source_reference
    - obligation status
    - obligation evidence_sufficient
    - obligation observed_fact
    - obligation rule_type
    - obligation target_value
    - obligation comparison_op
    """
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("cv_fields", sample_parties, canonical_obligations, direct_alice, direct_bob)
    contract.submit_evidence(
        "cv_fields", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units."
    )
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 200, "body": "Canonical acquired evidence source."},
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Observed 1000 units.",
        }),
    )
    leader_result = contract.verify("cv_fields")
    assert direct_vm.run_validator() is True

    # 1. agreement_status mismatch
    bad_agr_status = copy.deepcopy(leader_result)
    bad_agr_status["agreement_status"] = "NOT_FULFILLED"
    assert direct_vm.run_validator(leader_result=bad_agr_status) is False

    bad_agr_status2 = copy.deepcopy(leader_result)
    bad_agr_status2["agreement_status"] = "INSUFFICIENT_EVIDENCE"
    assert direct_vm.run_validator(leader_result=bad_agr_status2) is False

    # 2. source_acquisition_status mismatch
    bad_acq = copy.deepcopy(leader_result)
    bad_acq["evidence_sources"][0]["source_acquisition_status"] = "UNAVAILABLE"
    assert direct_vm.run_validator(leader_result=bad_acq) is False

    # 3. source_verification_status mismatch
    bad_ver = copy.deepcopy(leader_result)
    bad_ver["evidence_sources"][0]["source_verification_status"] = "UNVERIFIED"
    assert direct_vm.run_validator(leader_result=bad_ver) is False

    # 4. source_hash mismatch
    bad_hash = copy.deepcopy(leader_result)
    bad_hash["evidence_sources"][0]["source_hash"] = "altered_source_hash"
    assert direct_vm.run_validator(leader_result=bad_hash) is False

    # 5. evidence_commitment mismatch
    bad_com = copy.deepcopy(leader_result)
    bad_com["evidence_sources"][0]["evidence_commitment"] = "altered_commitment"
    assert direct_vm.run_validator(leader_result=bad_com) is False

    # 6. canonical_source_content mismatch
    bad_content = copy.deepcopy(leader_result)
    bad_content["evidence_sources"][0]["canonical_source_content"] = "tampered content"
    assert direct_vm.run_validator(leader_result=bad_content) is False

    # 7. source_reference mismatch
    bad_ref = copy.deepcopy(leader_result)
    bad_ref["evidence_sources"][0]["source_reference"] = "https://different.example/ref"
    assert direct_vm.run_validator(leader_result=bad_ref) is False

    # 8. obligation status mismatch
    bad_ob_status = copy.deepcopy(leader_result)
    bad_ob_status["obligations"][0]["status"] = "NOT_FULFILLED"
    assert direct_vm.run_validator(leader_result=bad_ob_status) is False

    # 9. obligation evidence_sufficient mismatch
    bad_suff = copy.deepcopy(leader_result)
    bad_suff["obligations"][0]["evidence_sufficient"] = False
    assert direct_vm.run_validator(leader_result=bad_suff) is False

    # 10. obligation observed_fact mismatch
    bad_fact = copy.deepcopy(leader_result)
    bad_fact["obligations"][0]["observed_fact"] = "999"
    assert direct_vm.run_validator(leader_result=bad_fact) is False

    # 11. obligation rule_type mismatch
    bad_rt = copy.deepcopy(leader_result)
    bad_rt["obligations"][0]["rule_type"] = "SEMANTIC"
    assert direct_vm.run_validator(leader_result=bad_rt) is False

    # 12. obligation target_value mismatch
    bad_tv = copy.deepcopy(leader_result)
    bad_tv["obligations"][0]["target_value"] = "2000"
    assert direct_vm.run_validator(leader_result=bad_tv) is False

    # 13. obligation comparison_op mismatch
    bad_op = copy.deepcopy(leader_result)
    bad_op["obligations"][0]["comparison_op"] = "=="
    assert direct_vm.run_validator(leader_result=bad_op) is False


def test_insufficient_evidence_recovery_keeps_escrow_protected_and_reverifies(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("recovery", sample_parties, canonical_obligations, direct_alice, direct_bob, 100)
    direct_vm.value = 100
    contract.fund_escrow("recovery")
    direct_vm.value = 0

    first = contract.verify("recovery")
    assert first["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert contract.get_agreement("recovery")["escrow_status"] == "LOCKED"
    assert contract.get_agreement("recovery")["evidence_list"] == []
    assert contract.get_agreement("recovery")["recovery_count"] == 0
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("recovery")

    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.recover_insufficient_evidence("recovery")

    direct_vm.sender = direct_alice
    contract.recover_insufficient_evidence("recovery")
    assert contract.get_agreement("recovery")["status"] == "ACTIVE"
    assert contract.get_agreement("recovery")["escrow_status"] == "LOCKED"
    assert contract.get_agreement("recovery")["recovery_count"] == 1

    contract.submit_evidence("recovery", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units.")
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Verified after additional evidence.",
        }),
    )
    second = contract.verify("recovery")
    assert second["agreement_status"] == "FULFILLED"
    assert direct_vm.run_validator() is True
    assert contract.get_agreement("recovery")["escrow_status"] == "LOCKED"

    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("recovery")
    direct_vm.warp(contract.get_agreement("recovery")["appeal_deadline"])
    contract.finalize("recovery")
    contract.settle("recovery")
    assert contract.get_agreement("recovery")["escrow_status"] == "RELEASED"


def test_recovery_bound_cannot_be_bypassed(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations
):
    """Prove that recovery is strictly bounded to MAX_RECOVERY_ATTEMPTS (1) and cannot be abused."""
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("rec_bound", sample_parties, canonical_obligations, direct_alice, direct_bob, 100)
    direct_vm.value = 100
    contract.fund_escrow("rec_bound")
    direct_vm.value = 0

    # 1. Initial verification with no evidence -> INSUFFICIENT_EVIDENCE
    contract.verify("rec_bound")
    ag = contract.get_agreement("rec_bound")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 0

    # Settlement/Finalization blocked
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("rec_bound")
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize while appeal window is active"):
        contract.finalize("rec_bound")
    direct_vm.warp(ag["appeal_deadline"])
    with direct_vm.expect_revert("[EXPECTED] Cannot finalize without a consequential validator consensus"):
        contract.finalize("rec_bound")

    # Unauthorized party cannot recover
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.recover_insufficient_evidence("rec_bound")

    # 2. First recovery attempt succeeds
    direct_vm.sender = direct_alice
    contract.recover_insufficient_evidence("rec_bound")
    ag = contract.get_agreement("rec_bound")
    assert ag["status"] == "ACTIVE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 1

    # Cannot re-recover while already ACTIVE
    with direct_vm.expect_revert("[EXPECTED] Can only recover VERIFIED insufficient-evidence agreements"):
        contract.recover_insufficient_evidence("rec_bound")

    # Escrow cannot settle while ACTIVE
    with direct_vm.expect_revert("[EXPECTED] Cannot settle agreement before FINALIZED state"):
        contract.settle("rec_bound")

    # 3. Second verification still without sufficient evidence -> INSUFFICIENT_EVIDENCE again
    contract.verify("rec_bound")
    ag = contract.get_agreement("rec_bound")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert ag["escrow_status"] == "LOCKED"
    assert ag["recovery_count"] == 1

    # 4. Second recovery attempt MUST be rejected by the recovery bound (limit: 1)
    with direct_vm.expect_revert("[EXPECTED] Agreement 'rec_bound' has already reached the recovery limit (limit: 1)"):
        contract.recover_insufficient_evidence("rec_bound")

    # Escrow remains safely LOCKED
    assert contract.get_agreement("rec_bound")["escrow_status"] == "LOCKED"


def test_recovery_rejected_for_fulfilled_or_unfunded_agreements(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    """Recovery only operates after an insufficient-evidence result on verified agreements."""
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("rec_fulfilled", sample_parties, canonical_obligations, direct_alice, direct_bob, 100)
    direct_vm.value = 100
    contract.fund_escrow("rec_fulfilled")
    direct_vm.value = 0

    # Cannot recover while ACTIVE
    with direct_vm.expect_revert("[EXPECTED] Can only recover VERIFIED insufficient-evidence agreements"):
        contract.recover_insufficient_evidence("rec_fulfilled")

    contract.submit_evidence(
        "rec_fulfilled", "ev1", "Receipt", "https://evidence.example/ref", "Delivered 1000 units."
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Fulfilled.",
        }),
    )
    contract.verify("rec_fulfilled")
    ag = contract.get_agreement("rec_fulfilled")
    assert ag["verification_status"] == "FULFILLED"

    # Cannot recover a FULFILLED agreement
    with direct_vm.expect_revert("[EXPECTED] Can only recover VERIFIED insufficient-evidence agreements"):
        contract.recover_insufficient_evidence("rec_fulfilled")


def test_recovery_rejects_changed_original_source_commitment(
    direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice
    contract.create_agreement("recovery_commitment", sample_parties, canonical_obligations, direct_alice, direct_bob, 100)
    direct_vm.value = 100
    contract.fund_escrow("recovery_commitment")
    direct_vm.value = 0
    contract.submit_evidence(
        "recovery_commitment", "ev1", "Receipt", "https://evidence.example/ref", "Party claim"
    )

    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 200, "body": "Original immutable source."},
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": False}],
            "explanation": "Original source lacks sufficient proof.",
        }),
    )
    contract.verify("recovery_commitment")
    original = contract.get_agreement("recovery_commitment")
    original_evidence = original["evidence_list"][0]
    assert original["verification_status"] == "INSUFFICIENT_EVIDENCE"

    contract.recover_insufficient_evidence("recovery_commitment")

    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r"https://evidence\.example/.*",
        {"status": 200, "body": "Changed source representation."},
    )
    direct_vm.mock_llm(
        r".*ObliGen Intelligent Contract fact extraction engine.*",
        json.dumps({
            "extractions": [{"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 1000}],
            "explanation": "Changed source claims fulfillment.",
        }),
    )
    with direct_vm.expect_revert("[EXPECTED] Recovery evidence commitment changed"):
        contract.verify("recovery_commitment")

    after = contract.get_agreement("recovery_commitment")
    assert after["status"] == "ACTIVE"
    assert after["escrow_status"] == "LOCKED"
    assert after["evidence_list"][0]["evidence_commitment"] == original_evidence["evidence_commitment"]
    assert after["evidence_list"][0]["canonical_source_content"] == original_evidence["canonical_source_content"]
