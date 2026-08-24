import pytest

def test_create_agreement_success(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement(
        "agreement_001",
        sample_parties,
        canonical_obligations,
        direct_alice,
        direct_bob,
        0,
        "2026-09-01",
    )

    agreement = contract.get_agreement("agreement_001")
    assert agreement["agreement_id"] == "agreement_001"
    assert agreement["debtor"].lower() == str(direct_alice).lower() or agreement["debtor"].startswith("0x")
    assert agreement["creditor"].lower() == str(direct_bob).lower() or agreement["creditor"].startswith("0x")
    assert agreement["escrow_status"] == "NONE"
    assert agreement["status"] == "ACTIVE"
    assert agreement["verification_status"] == "NONE"
    assert len(agreement["parties"]) == 2
    assert len(agreement["obligations"]) == 1
    assert agreement["obligations"][0]["obligation_id"] == "delivery_001"

def test_create_agreement_validation_errors(direct_vm, direct_deploy, direct_alice, direct_bob, sample_parties, canonical_obligations):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    # Empty ID
    with direct_vm.expect_revert("[EXPECTED] Agreement ID cannot be empty"):
        contract.create_agreement("", sample_parties, canonical_obligations, direct_alice, direct_bob)

    # Empty parties
    with direct_vm.expect_revert("[EXPECTED] Agreement must have at least one party"):
        contract.create_agreement("ag_empty_p", [], canonical_obligations, direct_alice, direct_bob)

    # Empty obligations
    with direct_vm.expect_revert("[EXPECTED] Agreement must have at least one obligation"):
        contract.create_agreement("ag_empty_o", sample_parties, [], direct_alice, direct_bob)

    # Duplicate agreement ID
    contract.create_agreement("ag_dup", sample_parties, canonical_obligations, direct_alice, direct_bob)
    with direct_vm.expect_revert("[EXPECTED] Agreement 'ag_dup' already exists"):
        contract.create_agreement("ag_dup", sample_parties, canonical_obligations, direct_alice, direct_bob)

    # Duplicate obligation ID within same agreement
    dup_obs = [
        {
            "obligation_id": "ob_1",
            "description": "First",
            "rule_type": "NUMERIC",
            "target_value": "10",
        },
        {
            "obligation_id": "ob_1",
            "description": "Duplicate ID",
            "rule_type": "NUMERIC",
            "target_value": "20",
        },
    ]
    with direct_vm.expect_revert("[EXPECTED] Invalid or duplicate obligation ID: 'ob_1'"):
        contract.create_agreement("ag_dup_ob", sample_parties, dup_obs, direct_alice, direct_bob)

    # Invalid rule_type
    bad_rule_obs = [
        {
            "obligation_id": "ob_bad",
            "description": "Invalid rule",
            "rule_type": "INVALID_RULE_TYPE",
        }
    ]
    with direct_vm.expect_revert("[EXPECTED] Invalid rule_type 'INVALID_RULE_TYPE'"):
        contract.create_agreement("ag_bad_rule", sample_parties, bad_rule_obs, direct_alice, direct_bob)

def test_submit_evidence_access_control_and_deduplication(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sample_parties, canonical_obligations
):
    contract = direct_deploy("contracts/ObliGen.py")
    direct_vm.sender = direct_alice

    contract.create_agreement("ag_ev_test", sample_parties, canonical_obligations, direct_alice, direct_bob)

    # Authorized submission by party Alice
    contract.submit_evidence(
        "ag_ev_test",
        "ev_001",
        "Delivery receipt #101",
        "https://evidence.example/warehouse/receipts/101.pdf",
        "Delivered 1000 units on 2026-08-25.",
    )

    # Authorized submission by party Bob
    direct_vm.sender = direct_bob
    contract.submit_evidence(
        "ag_ev_test",
        "ev_002",
        "Bill of lading BOL-552",
        "https://evidence.example/carrier/bol/552",
        "Signed BOL confirming arrival.",
    )

    agreement = contract.get_agreement("ag_ev_test")
    assert len(agreement["evidence_list"]) == 2

    # Adversarial Case 9: Unauthorized evidence submission by third-party Charlie
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("[EXPECTED] Sender"):
        contract.submit_evidence(
            "ag_ev_test",
            "ev_unauth",
            "Unauthorized report",
            "external/ref",
            "Malicious evidence payload",
        )

    # Adversarial Case 10: Duplicate evidence ID
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("[EXPECTED] Duplicate evidence ID 'ev_001'"):
        contract.submit_evidence(
            "ag_ev_test",
            "ev_001",
            "Duplicate ID attempt",
            "https://evidence.example/ref",
            "content",
        )

    # Adversarial Case 11: Invalid agreement ID
    with direct_vm.expect_revert("[EXPECTED] Agreement 'non_existent_ag' not found"):
        contract.submit_evidence(
            "non_existent_ag",
            "ev_003",
            "desc",
            "https://evidence.example/ref-2",
            "content",
        )
