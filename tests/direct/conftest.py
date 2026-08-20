import pytest

@pytest.fixture
def sample_parties(direct_alice, direct_bob):
    return [direct_alice, direct_bob]

@pytest.fixture
def canonical_obligations(direct_bob):
    return [
        {
            "obligation_id": "delivery_001",
            "description": "Supplier must deliver 1000 units on or before 2026-09-01.",
            "responsible_party": direct_bob,
            "deadline": "2026-09-01",
            "rule_type": "NUMERIC",
            "target_value": "1000",
            "comparison_op": ">=",
            "is_mandatory": True,
        }
    ]
