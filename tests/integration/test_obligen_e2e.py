import pytest
from gltest import get_contract_factory
from gltest.assertions import tx_execution_succeeded

def test_obligen_consensus_e2e():
    factory = get_contract_factory("ObliGen")
    contract = factory.deploy(args=[])

    # 1. Create Agreement
    parties = [contract.address]
    obligations = [
        {
            "obligation_id": "delivery_001",
            "description": "Supplier must deliver 1000 units on or before 2026-09-01.",
            "responsible_party": str(contract.address),
            "deadline": "2026-09-01",
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
            "is_mandatory": True,
        }
    ]

    receipt_create = contract.create_agreement(
        args=["ag_consensus_001", parties, obligations, "2026-09-01"]
    ).transact()
    assert tx_execution_succeeded(receipt_create)

    # 2. Submit Evidence
    receipt_ev = contract.submit_evidence(
        args=[
            "ag_consensus_001",
            "ev_001",
            "Delivery receipt",
            "warehouse/receipt_001.pdf",
            "Delivered 1000 units of widgets on 2026-08-25.",
        ]
    ).transact()
    assert tx_execution_succeeded(receipt_ev)

    # 3. Request Verification (multi-validator consensus execution)
    receipt_ver = contract.verify(args=["ag_consensus_001"]).transact()
    assert tx_execution_succeeded(receipt_ver)

    # 4. View Verification Result
    ag = contract.get_agreement(args=["ag_consensus_001"]).call()
    assert ag["status"] == "VERIFIED"
    assert ag["verification_status"] in ("FULFILLED", "NOT_FULFILLED", "INSUFFICIENT_EVIDENCE")

    ver = contract.get_verification(args=["ag_consensus_001"]).call()
    assert ver["status"] == "VERIFIED"
    assert len(ver["obligations"]) == 1
