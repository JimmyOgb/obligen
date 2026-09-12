import json
import os
import subprocess

import pytest
from gltest import get_contract_factory, get_default_account
from gltest.assertions import tx_execution_succeeded


def test_obligen_source_schema_is_locally_valid():
    """Validate the ABI without asking gltest to deploy or fetch a network schema."""
    result = subprocess.run(
        ["genvm-lint", "schema", "contracts/ObliGen.py", "--json"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert set(payload["schema"]["methods"]) == {
        "appeal",
        "create_agreement",
        "finalize",
        "fund_escrow",
        "get_agreement",
        "get_verification",
        "recover_insufficient_evidence",
        "settle",
        "submit_evidence",
        "terminal_refund",
        "verify",
    }


def test_obligen_consensus_e2e():
    # gltest 0.29.2 builds the deployed wrapper by calling
    # get_contract_schema_for_code(). genlayer-py 0.16.3 explicitly supports
    # that API only on localnet. Do not silently deploy to Studionet and then
    # fail in ContractFactory.build_contract().
    from gltest_cli.config.general import get_general_config

    if get_general_config().get_chain_type() != "localnet":
        pytest.skip(
            "Studionet schema retrieval is unsupported by genlayer-py 0.16.3/gltest 0.29.2"
        )
    if os.environ.get("OBLIGEN_RUN_LOCALNET_E2E") != "1":
        pytest.skip(
            "Opt-in only: requires a running local GenLayer node and performs deployment"
        )

    factory = get_contract_factory("ObliGen")
    contract = factory.deploy(args=[])
    party = str(get_default_account())

    # 1. Create Agreement
    parties = [party]
    obligations = [
        {
            "obligation_id": "delivery_001",
            "description": "Supplier must deliver 1000 units on or before 2026-09-01.",
            "responsible_party": party,
            "deadline": "2026-09-01",
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
            "is_mandatory": True,
        }
    ]

    receipt_create = contract.create_agreement(
        args=["ag_consensus_001", parties, obligations, party, party, 0, "2026-09-01"]
    ).transact()
    assert tx_execution_succeeded(receipt_create)

    # 2. Submit Evidence
    receipt_ev = contract.submit_evidence(
        args=[
            "ag_consensus_001",
            "ev_001",
            "Delivery receipt",
            "https://example.com/",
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
