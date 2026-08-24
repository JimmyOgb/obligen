import json
import pytest

def test_canonical_scenario_fulfilled(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_canonical", sample_parties, canonical_obligations, direct_alice, direct_bob, 0, "2026-09-01")

    contract.submit_evidence(
        "ag_canonical",
        "ev_receipt",
        "Delivery receipt",
        "https://evidence.example/doc/receipt.pdf",
        "Delivered 1000 units of widgets to XYZ Manufacturing on 2026-08-28. Received in good condition.",
    )
    contract.submit_evidence(
        "ag_canonical",
        "ev_tracking",
        "Tracking info",
        "https://evidence.example/freight/trk/9882",
        "Carrier: ABC Logistics. Status: Delivered. Timestamp: 2026-08-28 14:00.",
    )
    contract.submit_evidence(
        "ag_canonical",
        "ev_invoice",
        "Final invoice",
        "https://evidence.example/inv/2026-089",
        "Invoice for 1000 units delivered on 2026-08-28.",
    )

    llm_payload = {
        "extractions": [
            {
                "id": "delivery_001",
                "evidence_sufficient": True,
                "observed_numeric": 1000,
                "observed_date": "2026-08-28",
                "semantic_status": None,
                "explanation": "Receipt and tracking show 1000 units delivered on 2026-08-28.",
            }
        ],
        "explanation": "Extracted delivered quantity of 1000 units on 2026-08-28.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_canonical")
    assert res["agreement_status"] == "FULFILLED"
    assert res["obligations"][0]["status"] == "FULFILLED"
    assert res["obligations"][0]["observed_fact"] == "1000"
    assert res["obligations"][0]["evidence_sufficient"] is True

    # Check view methods
    ag = contract.get_agreement("ag_canonical")
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] == "FULFILLED"

    ver = contract.get_verification("ag_canonical")
    assert ver["verification_status"] == "FULFILLED"
    assert len(ver["obligations"]) == 1

    # Verify lifecycle transition prevents duplicate verification
    with direct_vm.expect_revert("[EXPECTED] Agreement 'ag_canonical' is not in ACTIVE state"):
        contract.verify("ag_canonical")


def test_numeric_comparison_operators(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    obs = [
        {
            "obligation_id": "ob_gte",
            "description": "Deliver >= 100",
            "responsible_party": direct_bob,
            "rule_type": "NUMERIC",
            "target_value": "100",
            "comparison_op": ">=",
            "is_mandatory": True,
        },
        {
            "obligation_id": "ob_lte",
            "description": "Defects <= 5",
            "responsible_party": direct_bob,
            "rule_type": "NUMERIC",
            "target_value": "5",
            "comparison_op": "<=",
            "is_mandatory": True,
        },
        {
            "obligation_id": "ob_eq",
            "description": "Servers == 3",
            "responsible_party": direct_bob,
            "rule_type": "NUMERIC",
            "target_value": "3",
            "comparison_op": "==",
            "is_mandatory": True,
        },
    ]

    contract.create_agreement("ag_num_ops", sample_parties, obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_num_ops", "ev_metrics", "Metrics", "https://evidence.example/ref", "Delivered 120 units, 2 defects, 3 servers deployed.")

    llm_payload = {
        "extractions": [
            {"id": "ob_gte", "evidence_sufficient": True, "observed_numeric": 120, "explanation": "Delivered 120 units."},
            {"id": "ob_lte", "evidence_sufficient": True, "observed_numeric": 2, "explanation": "2 defects observed."},
            {"id": "ob_eq", "evidence_sufficient": True, "observed_numeric": 3, "explanation": "3 servers provisioned."},
        ],
        "explanation": "All numeric metrics extracted.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_num_ops")
    assert res["agreement_status"] == "FULFILLED"
    assert res["obligations"][0]["status"] == "FULFILLED"  # 120 >= 100
    assert res["obligations"][1]["status"] == "FULFILLED"  # 2 <= 5
    assert res["obligations"][2]["status"] == "FULFILLED"  # 3 == 3


def test_numeric_below_target_not_fulfilled(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_low_qty", sample_parties, canonical_obligations, direct_alice, direct_bob)
    contract.submit_evidence("ag_low_qty", "ev_short", "Shortage receipt", "https://evidence.example/ref", "Delivered 600 units.")

    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": True, "observed_numeric": 600, "explanation": "600 delivered."}
        ],
        "explanation": "Short delivery extracted.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_low_qty")
    assert res["agreement_status"] == "NOT_FULFILLED"
    assert res["obligations"][0]["status"] == "NOT_FULFILLED"
    assert res["obligations"][0]["observed_fact"] == "600"


def test_numeric_malformed_evidence_insufficient(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_mal_num", sample_parties, canonical_obligations, direct_alice, direct_bob)
    contract.submit_evidence("ag_mal_num", "ev_vague", "Vague note", "https://evidence.example/ref", "Some items were delivered.")

    llm_payload = {
        "extractions": [
            {"id": "delivery_001", "evidence_sufficient": False, "observed_numeric": None, "explanation": "No quantity stated."}
        ],
        "explanation": "Quantity missing.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_mal_num")
    assert res["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["evidence_sufficient"] is False


def test_deadline_evaluations(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    dl_obs = [
        {
            "obligation_id": "dl_early",
            "description": "Deliver by 2026-09-01",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "DEADLINE",
            "is_mandatory": True,
        },
        {
            "obligation_id": "dl_exact",
            "description": "Deliver by 2026-09-01",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "DEADLINE",
            "is_mandatory": True,
        },
    ]

    contract.create_agreement("ag_dl_test", sample_parties, dl_obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_dl_test", "ev_dates", "Dates", "https://evidence.example/ref", "First delivered 2026-08-20. Second delivered 2026-09-01.")

    llm_payload = {
        "extractions": [
            {"id": "dl_early", "evidence_sufficient": True, "observed_date": "2026-08-20", "explanation": "Delivered early."},
            {"id": "dl_exact", "evidence_sufficient": True, "observed_date": "2026-09-01", "explanation": "Delivered on exact deadline."},
        ],
        "explanation": "Dates extracted.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_dl_test")
    assert res["agreement_status"] == "FULFILLED"
    assert res["obligations"][0]["status"] == "FULFILLED"
    assert res["obligations"][1]["status"] == "FULFILLED"


def test_deadline_after_deadline_not_fulfilled(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    obs = [
        {
            "obligation_id": "dl_late",
            "description": "Deliver by 2026-09-01",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "DEADLINE",
            "is_mandatory": True,
        }
    ]

    contract.create_agreement("ag_late_dl", sample_parties, obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_late_dl", "ev_late_log", "Late log", "https://evidence.example/ref", "Delivered 2026-09-05.")

    llm_payload = {
        "extractions": [
            {"id": "dl_late", "evidence_sufficient": True, "observed_date": "2026-09-05", "explanation": "Delivered Sept 5."}
        ],
        "explanation": "Late delivery extracted.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_late_dl")
    assert res["agreement_status"] == "NOT_FULFILLED"
    assert res["obligations"][0]["status"] == "NOT_FULFILLED"
    assert res["obligations"][0]["observed_fact"] == "2026-09-05"


def test_deadline_malformed_date_insufficient(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    obs = [
        {
            "obligation_id": "dl_bad_date",
            "description": "Deliver by 2026-09-01",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "DEADLINE",
            "is_mandatory": True,
        }
    ]

    contract.create_agreement("ag_bad_date", sample_parties, obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_bad_date", "ev_vague_date", "Note", "https://evidence.example/ref", "Delivered sometime late August.")

    llm_payload = {
        "extractions": [
            {"id": "dl_bad_date", "evidence_sufficient": True, "observed_date": "late August", "explanation": "Unparseable date."}
        ],
        "explanation": "Invalid date format.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_bad_date")
    assert res["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["evidence_sufficient"] is False


def test_semantic_evaluations(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    obs = [
        {
            "obligation_id": "sem_pass",
            "description": "Pass metallurgical Grade-A standard",
            "responsible_party": direct_bob,
            "rule_type": "SEMANTIC",
            "is_mandatory": True,
        },
        {
            "obligation_id": "sem_fail",
            "description": "Pass ultrasonic weld test",
            "responsible_party": direct_bob,
            "rule_type": "SEMANTIC",
            "is_mandatory": True,
        },
    ]

    contract.create_agreement("ag_sem_test", sample_parties, obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_sem_test", "ev_lab", "Lab reports", "https://evidence.example/ref", "Grade-A certified. Weld test detected internal cracking.")

    llm_payload = {
        "extractions": [
            {"id": "sem_pass", "evidence_sufficient": True, "semantic_status": "FULFILLED", "explanation": "Grade-A confirmed."},
            {"id": "sem_fail", "evidence_sufficient": True, "semantic_status": "NOT_FULFILLED", "explanation": "Weld cracking detected."},
        ],
        "explanation": "Semantic evaluation of lab reports.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_sem_test")
    assert res["agreement_status"] == "NOT_FULFILLED"
    assert res["obligations"][0]["status"] == "FULFILLED"
    assert res["obligations"][1]["status"] == "NOT_FULFILLED"


def test_missing_evidence_fast_path(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_no_ev_fast", sample_parties, canonical_obligations, direct_alice, direct_bob)
    res = contract.verify("ag_no_ev_fast")
    assert res["agreement_status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["status"] == "INSUFFICIENT_EVIDENCE"
    assert res["obligations"][0]["evidence_sufficient"] is False


def test_multiple_obligations_hybrid_aggregation(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    multi_obs = [
        {
            "obligation_id": "ob_num",
            "description": "Deliver 1000 units",
            "responsible_party": direct_bob,
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
            "is_mandatory": True,
        },
        {
            "obligation_id": "ob_date",
            "description": "Delivery by 2026-09-01",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "DEADLINE",
            "is_mandatory": True,
        },
        {
            "obligation_id": "ob_sem",
            "description": "Pass QA certification",
            "responsible_party": direct_bob,
            "rule_type": "SEMANTIC",
            "is_mandatory": True,
        },
    ]

    contract.create_agreement("ag_hybrid_all", sample_parties, multi_obs, direct_alice, direct_bob)
    contract.submit_evidence("ag_hybrid_all", "ev_bundle", "All evidence", "https://evidence.example/ref", "Delivered 1000 units on 2026-08-25. QA passed.")

    llm_payload = {
        "extractions": [
            {"id": "ob_num", "evidence_sufficient": True, "observed_numeric": 1000, "explanation": "1000 units."},
            {"id": "ob_date", "evidence_sufficient": True, "observed_date": "2026-08-25", "explanation": "Aug 25 delivery."},
            {"id": "ob_sem", "evidence_sufficient": True, "semantic_status": "FULFILLED", "explanation": "QA passed."},
        ],
        "explanation": "All three obligations verified.",
    }
    direct_vm.mock_llm(r".*ObliGen Intelligent Contract fact extraction engine.*", json.dumps(llm_payload))

    res = contract.verify("ag_hybrid_all")
    assert res["agreement_status"] == "FULFILLED"
    assert len(res["obligations"]) == 3
    assert all(o["status"] == "FULFILLED" for o in res["obligations"])


def test_equivalence_allows_different_explanations_with_same_facts():
    leader_data = {
        "agreement_status": "FULFILLED",
        "obligations": [
            {
                "id": "ob_1",
                "status": "FULFILLED",
                "evidence_sufficient": True,
                "observed_fact": "1000",
                "explanation": "Leader explains that 1000 units were confirmed from warehouse receipt.",
            }
        ],
        "explanation": "Leader summary wording.",
    }

    validator_data = {
        "agreement_status": "FULFILLED",
        "obligations": [
            {
                "id": "ob_1",
                "status": "FULFILLED",
                "evidence_sufficient": True,
                "observed_fact": "1000",
                "explanation": "Validator phrasing notes the bill of lading verified the 1000 unit count.",
            }
        ],
        "explanation": "Validator summary with different style.",
    }

    def check_equivalence(l_res, v_res):
        if l_res.get("agreement_status") != v_res.get("agreement_status"):
            return False
        l_obs = l_res.get("obligations", [])
        v_obs = v_res.get("obligations", [])
        if len(l_obs) != len(v_obs):
            return False
        v_map = {vo["id"]: vo for vo in v_obs}
        for lo in l_obs:
            lid = lo["id"]
            if lid not in v_map:
                return False
            vo = v_map[lid]
            if lo.get("status") != vo.get("status"):
                return False
            if lo.get("evidence_sufficient") != vo.get("evidence_sufficient"):
                return False
            if lo.get("observed_fact") != vo.get("observed_fact"):
                return False
        return True

    assert check_equivalence(leader_data, validator_data) is True


def test_disagreement_on_critical_facts_fails_consensus():
    def check_equivalence(l_res, v_res):
        if l_res.get("agreement_status") != v_res.get("agreement_status"):
            return False
        l_obs = l_res.get("obligations", [])
        v_obs = v_res.get("obligations", [])
        if len(l_obs) != len(v_obs):
            return False
        v_map = {vo["id"]: vo for vo in v_obs}
        for lo in l_obs:
            lid = lo["id"]
            if lid not in v_map:
                return False
            vo = v_map[lid]
            if lo.get("status") != vo.get("status"):
                return False
            if lo.get("evidence_sufficient") != vo.get("evidence_sufficient"):
                return False
            if lo.get("observed_fact") != vo.get("observed_fact"):
                return False
        return True

    # 1. Disagreement on extracted numeric fact
    l1 = {"agreement_status": "FULFILLED", "obligations": [{"id": "o1", "status": "FULFILLED", "evidence_sufficient": True, "observed_fact": "1000"}]}
    v1 = {"agreement_status": "NOT_FULFILLED", "obligations": [{"id": "o1", "status": "NOT_FULFILLED", "evidence_sufficient": True, "observed_fact": "600"}]}
    assert check_equivalence(l1, v1) is False

    # 2. Disagreement on extracted date
    l2 = {"agreement_status": "FULFILLED", "obligations": [{"id": "o2", "status": "FULFILLED", "evidence_sufficient": True, "observed_fact": "2026-08-28"}]}
    v2 = {"agreement_status": "NOT_FULFILLED", "obligations": [{"id": "o2", "status": "NOT_FULFILLED", "evidence_sufficient": True, "observed_fact": "2026-09-05"}]}
    assert check_equivalence(l2, v2) is False

    # 3. Disagreement on semantic status
    l3 = {"agreement_status": "FULFILLED", "obligations": [{"id": "o3", "status": "FULFILLED", "evidence_sufficient": True, "observed_fact": "FULFILLED"}]}
    v3 = {"agreement_status": "NOT_FULFILLED", "obligations": [{"id": "o3", "status": "NOT_FULFILLED", "evidence_sufficient": True, "observed_fact": "NOT_FULFILLED"}]}
    assert check_equivalence(l3, v3) is False
