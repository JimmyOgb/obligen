# ObliGen

## Hybrid Verification and Escrow-Based Agreement Settlement on GenLayer

ObliGen is a GenLayer smart-contract system for creating agreements, collecting evidence, evaluating obligations through a hybrid verification architecture, resolving disputes through a controlled appeal process, and settling escrow according to the final verified outcome.

The core design separates **non-deterministic evidence interpretation** from **deterministic contract logic**. Large-language-model reasoning is used to extract decision-critical facts from submitted evidence, while mathematical comparisons, date ordering, obligation aggregation, lifecycle transitions, and escrow state transitions are handled deterministically by the contract.

This architecture is designed to make qualitative evidence useful without allowing an LLM to become the source of truth for arithmetic or temporal logic.

---

## Table of Contents

- [Overview](#overview)
- [Core Problem](#core-problem)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Hybrid Verification Model](#hybrid-verification-model)
- [Obligation Types](#obligation-types)
- [Agreement Lifecycle](#agreement-lifecycle)
- [Escrow Lifecycle](#escrow-lifecycle)
- [Appeal and Re-Verification](#appeal-and-re-verification)
- [Settlement Rules](#settlement-rules)
- [Consensus and Validator Equivalence](#consensus-and-validator-equivalence)
- [Data Model](#data-model)
- [Public Contract Methods](#public-contract-methods)
- [Security and Invariants](#security-and-invariants)
- [Evidence Handling](#evidence-handling)
- [Project Structure](#project-structure)
- [Testing](#testing)
- [Static Analysis](#static-analysis)
- [Local Development](#local-development)
- [GenLayer Studio Deployment](#genlayer-studio-deployment)
- [Example Workflow](#example-workflow)
- [Failure and Edge Cases](#failure-and-edge-cases)
- [Design Decisions](#design-decisions)
- [Known Operational Considerations](#known-operational-considerations)
- [Future Extensions](#future-extensions)
- [License](#license)

---

## Overview

Traditional smart contracts are excellent at deterministic rules such as:

- `quantity >= target`
- `date <= deadline`
- exact payment amounts
- authorization checks
- state-machine transitions

They are not naturally suited to interpreting evidence such as:

- delivery reports
- certificates
- written confirmations
- qualitative compliance statements
- natural-language descriptions of whether an obligation was completed

ObliGen addresses this by splitting verification into two phases:

```text
Submitted Evidence
       |
       v
+--------------------------------------+
| Phase 1: Non-Deterministic Extraction|
|                                      |
| Leader + Validators independently   |
| interpret evidence and extract facts |
+--------------------------------------+
       |
       v
+--------------------------------------+
| Phase 2: Deterministic Evaluation   |
|                                      |
| Contract applies the actual rules:  |
| numeric comparisons                  |
| date comparisons                     |
| semantic status normalization        |
| mandatory-obligation aggregation    |
+--------------------------------------+
       |
       v
+--------------------------------------+
| Consensus Equivalence Verification  |
|                                      |
| Decision-critical fields must match |
+--------------------------------------+
       |
       v
Verification Result
       |
       +----> Appeal / Re-verification
       |
       v
Finalization
       |
       v
Escrow Settlement
```

The result is a contract architecture in which the LLM helps answer:

> "What fact does the evidence establish?"

while deterministic contract code answers:

> "Does that fact satisfy the agreement?"

---

## Core Problem

An agreement can contain obligations that are straightforward to evaluate once a fact has been extracted, but difficult to interpret directly from arbitrary evidence.

For example:

```text
Obligation:
Deliver at least 1,000 units.

Evidence:
"Shipment documentation confirms that 1,250 units
were delivered on August 20, 2026."
```

The LLM should extract:

```json
{
  "observed_numeric": 1250,
  "evidence_sufficient": true
}
```

The contract then deterministically evaluates:

```text
1250 >= 1000
```

and produces:

```text
FULFILLED
```

The LLM does not decide whether `1250 >= 1000`.

The same principle applies to deadlines:

```text
Observed date: 2026-08-20
Deadline:      2026-08-28

2026-08-20 <= 2026-08-28
```

The date comparison is deterministic.

---

## Key Features

### Agreement management

- Create agreements with multiple parties.
- Define one or more obligations.
- Mark obligations as mandatory or non-mandatory.
- Associate each obligation with a responsible party.
- Store evidence directly against an agreement.
- Prevent duplicate agreement IDs.
- Prevent duplicate evidence IDs.

### Hybrid verification

- Numeric obligation evaluation.
- Deadline evaluation.
- Semantic compliance evaluation.
- Strict extraction formats.
- Deterministic rule execution.
- Deterministic overall-status aggregation.
- Independent validator execution.
- Decision-critical equivalence checks.

### Escrow

- Optional native-token escrow.
- Exact funding amount enforcement.
- Debtor-only funding.
- Escrow locking after successful verification.
- Release to creditor for fulfilled agreements.
- Refund to debtor for non-fulfilled agreements.
- Locked funds when evidence remains insufficient.
- No double settlement.

### Appeals

- One appeal per agreement in the current lifecycle.
- Appeals available only after verification.
- Party-level authorization.
- Fresh consensus evaluation.
- Re-verification result stored on-chain.
- Escrow remains locked during appeal.

### Finalization

- Explicit finalization step.
- No settlement before finalization.
- No appeals after finalization.
- Finalized agreements cannot be re-verified through the normal lifecycle.

---

# Architecture

## Three-Phase Verification

### Phase 1 — Fact Extraction

The leader and validators independently inspect the submitted evidence.

The extraction process produces structured facts such as:

```json
{
  "id": "delivery_quantity",
  "evidence_sufficient": true,
  "observed_numeric": 1250,
  "observed_date": null,
  "semantic_status": null,
  "explanation": "Evidence identifies 1,250 delivered units."
}
```

For a deadline:

```json
{
  "id": "delivery_deadline",
  "evidence_sufficient": true,
  "observed_numeric": null,
  "observed_date": "2026-08-20",
  "semantic_status": null,
  "explanation": "Delivery documentation identifies August 20, 2026."
}
```

For a semantic obligation:

```json
{
  "id": "quality_compliance",
  "evidence_sufficient": true,
  "observed_numeric": null,
  "observed_date": null,
  "semantic_status": "FULFILLED",
  "explanation": "The submitted certificate establishes compliance."
}
```

### Phase 2 — Deterministic Evaluation

The extracted facts are passed into deterministic contract functions.

Numeric:

```text
observed_int >= target_int
observed_int <= target_int
observed_int == target_int
observed_int < target_int
observed_int > target_int
```

Deadline:

```text
observed_date <= target_deadline
```

Semantic:

```text
FULFILLED
NOT_FULFILLED
INSUFFICIENT_EVIDENCE
```

The contract then calculates the overall agreement status.

### Phase 3 — Independent Equivalence Verification

Validators independently execute the extraction and deterministic evaluation.

Consensus requires agreement on decision-critical information.

The following fields are compared:

1. `agreement_status`
2. Number of obligation results
3. Obligation IDs
4. Obligation `status`
5. `evidence_sufficient`
6. `observed_fact`

Explanation text is intentionally excluded from equivalence because natural-language explanations can legitimately differ while the underlying decision-critical facts remain identical.

---

# Hybrid Verification Model

## What the LLM Does

The LLM is responsible for interpreting submitted evidence and extracting facts.

It can:

- identify a quantity in a document;
- identify a delivery date;
- determine whether evidence is sufficient;
- classify qualitative compliance;
- provide an explanation of the evidence.

## What the LLM Does Not Do

The LLM does not perform the authoritative:

- integer arithmetic;
- inequality evaluation;
- ISO date ordering;
- mandatory-obligation aggregation;
- escrow transitions;
- settlement routing;
- lifecycle authorization.

This distinction is fundamental to the architecture.

---

# Obligation Types

ObliGen currently supports three rule types.

## 1. NUMERIC

Numeric obligations compare an observed integer with a target integer.

Supported operators:

```text
>=
<=
==
<
>
```

Example:

```json
{
  "obligation_id": "quantity",
  "rule_type": "NUMERIC",
  "target_value": "1000",
  "comparison_op": ">=",
  "is_mandatory": true
}
```

If evidence establishes `1250`, the contract evaluates:

```text
1250 >= 1000
```

Result:

```text
FULFILLED
```

### Float-free parsing

Numeric values are parsed using integer-only logic.

Values containing decimal notation are rejected rather than silently rounded.

Examples:

```text
"1000"       -> valid
"1,000"      -> valid
1000         -> valid
"1000.5"     -> insufficient evidence
```

This avoids ambiguity caused by floating-point representations.

---

## 2. DEADLINE

Deadline obligations require an exact ISO date:

```text
YYYY-MM-DD
```

Example:

```json
{
  "obligation_id": "delivery_deadline",
  "rule_type": "DEADLINE",
  "deadline": "2026-08-28",
  "comparison_op": "<=",
  "is_mandatory": true
}
```

If the extracted date is:

```text
2026-08-20
```

the contract evaluates:

```text
2026-08-20 <= 2026-08-28
```

Result:

```text
FULFILLED
```

Dates that cannot be represented in the required canonical form are treated as insufficient evidence.

---

## 3. SEMANTIC

Semantic obligations are intended for qualitative requirements.

The extraction engine produces one of:

```text
FULFILLED
NOT_FULFILLED
INSUFFICIENT_EVIDENCE
```

The contract normalizes the result and does not accept arbitrary labels as authoritative outcomes.

Example:

```json
{
  "obligation_id": "quality_requirement",
  "rule_type": "SEMANTIC",
  "target_value": "Product must meet specified quality requirements.",
  "comparison_op": "EVAL",
  "is_mandatory": true
}
```

---

# Agreement Lifecycle

The agreement lifecycle is explicit.

```text
                    +----------+
                    |  ACTIVE  |
                    +----------+
                         |
                       verify
                         |
                         v
                    +----------+
                    | VERIFIED |
                    +----------+
                     /        \
                  appeal     finalize
                    |           |
                    v           v
               +-----------+  +-----------+
               | REVERIFIED|  | FINALIZED |
               +-----------+  +-----------+
                     |           |
                     +-----+-----+
                           |
                         settle
                           |
                           v
                     Settlement
```

An agreement begins as:

```text
ACTIVE
```

After successful consensus verification:

```text
VERIFIED
```

An authorized party can invoke the single appeal:

```text
REVERIFIED
```

Either verified state can then be finalized:

```text
FINALIZED
```

Settlement is available only after finalization.

---

# Escrow Lifecycle

For agreements with escrow:

```text
UNFUNDED
    |
    | fund_escrow()
    v
 FUNDED
    |
    | verify()
    v
 LOCKED
   / \
  /   \
 /     \
v       v
RELEASED REFUNDED
```

## UNFUNDED

The agreement requires escrow but the required amount has not yet been deposited.

## FUNDED

The debtor has deposited the exact required amount.

## LOCKED

Verification has succeeded and the funds are reserved for final settlement.

## RELEASED

The final outcome is `FULFILLED` and funds are released to the creditor.

## REFUNDED

The final outcome is `NOT_FULFILLED` and funds are returned to the debtor.

## Insufficient Evidence

If the final verification result is:

```text
INSUFFICIENT_EVIDENCE
```

the escrow remains:

```text
LOCKED
```

Settlement is rejected rather than guessing at the outcome.

---

# Appeal and Re-Verification

Appeals provide a controlled second evaluation of the evidence.

## Appeal requirements

An appeal requires:

- the agreement exists;
- the caller is an authorized party;
- the agreement is `VERIFIED`;
- no previous appeal has been used.

The current design permits one appeal.

## Fresh consensus

The appeal does not merely change a status field.

It executes a fresh hybrid verification cycle:

```text
Evidence
   |
   v
Fresh fact extraction
   |
   v
Deterministic evaluation
   |
   v
Independent validator verification
   |
   v
REVERIFIED
```

The resulting status replaces the previous verification result.

## Escrow during appeal

Escrow remains:

```text
LOCKED
```

No release or refund occurs merely because an appeal was filed.

---

# Settlement Rules

Settlement is deliberately separated from verification.

The required sequence is:

```text
VERIFY
   |
   v
OPTIONAL APPEAL
   |
   v
FINALIZE
   |
   v
SETTLE
```

## Fulfilled

If:

```text
verification_status == FULFILLED
```

the escrow is transferred to the creditor.

Final state:

```text
RELEASED
```

## Not Fulfilled

If:

```text
verification_status == NOT_FULFILLED
```

the escrow is returned to the debtor.

Final state:

```text
REFUNDED
```

## Insufficient Evidence

If:

```text
verification_status == INSUFFICIENT_EVIDENCE
```

settlement is rejected.

Funds remain:

```text
LOCKED
```

This prevents an ambiguous verification result from automatically becoming either a payment or refund.

---

# Consensus and Validator Equivalence

ObliGen uses substantive equivalence rather than merely checking that validators produced valid JSON.

A validator must independently reproduce the decision-critical result.

Consensus checks include:

```text
agreement_status
obligation count
obligation IDs
obligation status
evidence_sufficient
observed_fact
```

For example, these results are equivalent:

```json
{
  "status": "FULFILLED",
  "evidence_sufficient": true,
  "observed_fact": "1250",
  "explanation": "The shipment report confirms the quantity."
}
```

and:

```json
{
  "status": "FULFILLED",
  "evidence_sufficient": true,
  "observed_fact": "1250",
  "explanation": "The submitted evidence identifies 1,250 units."
}
```

The explanations differ, but the decision-critical facts match.

A disagreement such as:

```text
Leader observed_fact:    1250
Validator observed_fact: 1100
```

fails equivalence.

---

# Data Model

## Obligation

An obligation contains:

```text
obligation_id
description
responsible_party
deadline
rule_type
target_value
comparison_op
is_mandatory
```

## Evidence

Evidence contains:

```text
evidence_id
submitted_by
description
source_reference
content
```

## ObligationResult

Verification results contain:

```text
obligation_id
status
evidence_sufficient
rule_type
observed_fact
target_value
comparison_op
explanation
```

## Agreement

The agreement stores:

```text
agreement_id
creator
debtor
creditor
escrow_amount
escrow_status
deadline
status
verification_status
verification_explanation
appeal_count
parties_json
obligations_json
evidence_json
results_json
```

Nested collections are serialized as JSON strings to maintain GenVM-compatible storage structures.

---

# Public Contract Methods

## `create_agreement(...)`

Creates an agreement.

The agreement defines:

- parties;
- obligations;
- debtor;
- creditor;
- optional escrow amount;
- optional deadline.

Initial lifecycle state:

```text
status = ACTIVE
verification_status = NONE
appeal_count = 0
```

For an escrow agreement:

```text
escrow_status = UNFUNDED
```

For a zero-escrow agreement:

```text
escrow_status = NONE
```

---

## `fund_escrow(agreement_id)`

Funds an agreement's escrow.

The transaction must:

- originate from the designated debtor;
- target an agreement requiring escrow;
- use the exact escrow amount.

Incorrect amounts are rejected.

---

## `submit_evidence(...)`

Adds evidence to an active agreement.

Only recognized parties can submit evidence.

Evidence IDs must be unique within the agreement.

---

## `verify(agreement_id)`

Runs the hybrid consensus verification process.

For escrow-backed agreements, funding must occur before verification.

Successful verification transitions:

```text
ACTIVE -> VERIFIED
```

and:

```text
FUNDED -> LOCKED
```

---

## `appeal(agreement_id)`

Runs a fresh verification cycle.

The current version permits one appeal.

Transition:

```text
VERIFIED -> REVERIFIED
```

Escrow remains locked.

---

## `finalize(agreement_id)`

Ends the verification/appeal phase.

Transitions:

```text
VERIFIED -> FINALIZED
```

or:

```text
REVERIFIED -> FINALIZED
```

---

## `settle(agreement_id)`

Executes the final escrow outcome.

```text
FULFILLED       -> creditor
NOT_FULFILLED   -> debtor
INSUFFICIENT    -> settlement rejected
```

Settlement is only possible after:

```text
status == FINALIZED
```

---

## `get_agreement(agreement_id)`

Returns the agreement state, parties, obligations, evidence, and verification results.

---

## `get_verification(agreement_id)`

Returns the verification status, explanation, and obligation-level results.

---

# Security and Invariants

## No Double Funding

Funding requires:

```text
escrow_status == UNFUNDED
```

Once funded:

```text
escrow_status = FUNDED
```

A second funding attempt is rejected.

## Exact Funding Amount

The transaction value must exactly equal:

```text
escrow_amount
```

Both underpayment and overpayment are rejected.

## No Premature Verification

An escrow-backed agreement cannot be verified until escrow has been funded.

## No Premature Settlement

Settlement requires:

```text
status == FINALIZED
escrow_status == LOCKED
```

## No Double Settlement

Settlement can only occur from:

```text
LOCKED
```

After settlement the escrow becomes permanently:

```text
RELEASED
```

or:

```text
REFUNDED
```

## Single Appeal

Appeal requires:

```text
appeal_count == 0
```

The appeal increments the counter to:

```text
1
```

A second appeal is rejected.

## No Post-Finalization Appeal

Appeal is only valid from:

```text
VERIFIED
```

A finalized agreement cannot be appealed.

## Authorized Actions

Party-controlled operations validate the transaction sender against the agreement's authorized parties.

## Deterministic Financial Precision

Escrow amounts use `u256`.

No floating-point arithmetic is used for financial values.

## No Time-Based State Mutation

The lifecycle does not depend on wall-clock timestamps to automatically transition agreement state.

State changes occur through explicit transactions:

```text
verify
appeal
finalize
settle
```

---

# Evidence Handling

Evidence is stored with:

```text
evidence_id
submitted_by
description
source_reference
content
```

The contract does not assume that the presence of evidence automatically proves an obligation.

Evidence must survive the extraction and evaluation process.

Missing, contradictory, unreadable, vague, or malformed facts can produce:

```text
INSUFFICIENT_EVIDENCE
```

Examples include:

```text
"late August"
```

when an exact ISO date is required, or:

```text
"about one thousand units"
```

when the numeric obligation requires a reliably extractable integer.

---

# Project Structure

A typical project structure is:

```text
obligen/
├── contracts/
│   └── ObliGen.py
│
├── tests/
│   ├── direct/
│   │   ├── test_obligen.py
│   │   ├── test_obligen_llm.py
│   │   ├── test_obligen_escrow.py
│   │   ├── test_obligen_appeal.py
│   │   └── test_obligen_settlement.py
│   │
│   └── integration/
│       └── test_obligen_e2e.py
│
├── gltest.config.yaml
├── README.md
└── artifacts/
```

The active contract source should remain under:

```text
contracts/ObliGen.py
```

Avoid keeping duplicate contract definitions in the contracts directory.

---

# Testing

The project has a direct test suite covering the verification and economic lifecycle.

The latest reported direct test result is:

```text
24 passed
```

Coverage includes:

### Agreement tests

- successful agreement creation;
- validation errors;
- evidence access control;
- evidence deduplication;
- agreement modification behavior.

### Hybrid verification tests

- canonical fulfilled scenario;
- numeric `>=`;
- numeric `<=`;
- numeric `==`;
- numeric `<`;
- numeric `>`;
- numeric below-target behavior;
- malformed numeric evidence;
- deadline evaluation;
- deadline boundary cases;
- deadline after-deadline behavior;
- malformed dates;
- semantic evaluation;
- missing evidence;
- multi-obligation aggregation;
- explanation tolerance;
- decision-critical disagreement.

### Escrow tests

- exact funding;
- incorrect funding amounts;
- duplicate funding;
- unauthorized funding;
- verification blocked while unfunded;
- escrow locking after verification.

### Appeal tests

- authorized appeal;
- unauthorized appeal;
- appeal before verification;
- second appeal rejection;
- appeal after finalization;
- changed appeal decision.

### Settlement tests

- fulfilled settlement to creditor;
- non-fulfilled refund to debtor;
- insufficient-evidence settlement rejection;
- settlement before finalization;
- double-settlement rejection.

---

# Static Analysis

The contract has been validated with GenLayer's VM linter.

Example:

```powershell
genvm-lint check contracts/ObliGen.py --json
```

Expected validation shape:

```json
{
  "ok": true,
  "lint": {
    "ok": true,
    "passed": 3
  },
  "validate": {
    "ok": true,
    "contract": "ObliGen"
  }
}
```

The reported environment also identified a newer GenVM runner as available. Updating the runner should be treated as a compatibility decision and followed by another complete test run.

---

# Local Development

Install the required GenLayer tooling and dependencies for the project.

From the project directory:

```powershell
cd "C:\Users\NO GO NO\obligen"
```

Run direct tests:

```powershell
pytest tests/direct/ -v
```

Run static analysis:

```powershell
genvm-lint check contracts/ObliGen.py --json
```

If a local GenLayer validator is running, run the integration suite:

```powershell
gltest tests/integration/ -v -s --network localnet
```

The local configuration may use:

```text
RPC URL:
http://127.0.0.1:4000/api
```

Integration testing requires an active local validator environment.

---

# GenLayer Studio Deployment

The recommended deployment workflow is:

1. Confirm the current `contracts/ObliGen.py` is the intended version.
2. Confirm there is no duplicate `ObliGen` contract definition.
3. Run the complete direct test suite.
4. Run the GenVM linter.
5. Open GenLayer Studio.
6. Load the current contract source.
7. Deploy the contract.
8. Confirm deployment succeeds.
9. Create a test agreement.
10. Fund escrow.
11. Submit evidence.
12. Verify the agreement.
13. Confirm escrow becomes locked.
14. Test the optional appeal.
15. Finalize.
16. Settle.
17. Confirm the expected recipient and terminal escrow state.

The first live smoke test should use a small test escrow amount.

---

# Example Workflow

Consider an agreement requiring:

```text
Deliver at least 1,000 units by 2026-08-28.
```

Escrow:

```text
10,000,000,000,000,000 wei
```

The lifecycle is:

### 1. Create

```text
status = ACTIVE
escrow_status = UNFUNDED
```

### 2. Fund

The debtor deposits exactly:

```text
10,000,000,000,000,000
```

State:

```text
escrow_status = FUNDED
```

### 3. Submit evidence

Evidence states that:

```text
1,250 units were delivered on 2026-08-20.
```

### 4. Verify

The extraction engine obtains:

```text
observed_numeric = 1250
observed_date = 2026-08-20
```

The deterministic evaluator computes:

```text
1250 >= 1000
2026-08-20 <= 2026-08-28
```

Both are fulfilled.

State:

```text
status = VERIFIED
verification_status = FULFILLED
escrow_status = LOCKED
```

### 5. Appeal

An authorized party may request a fresh evaluation.

If the fresh evaluation remains fulfilled:

```text
status = REVERIFIED
verification_status = FULFILLED
escrow_status = LOCKED
```

### 6. Finalize

```text
status = FINALIZED
```

### 7. Settle

Because the final result is:

```text
FULFILLED
```

the escrow is released to the creditor.

Final state:

```text
escrow_status = RELEASED
```

---

# Failure and Edge Cases

## Missing Evidence

No evidence results in:

```text
INSUFFICIENT_EVIDENCE
```

without invoking unnecessary LLM extraction.

## Malformed Numeric Extraction

A malformed numeric value cannot be deterministically evaluated.

Result:

```text
INSUFFICIENT_EVIDENCE
```

## Malformed Date

A non-canonical or invalid date results in:

```text
INSUFFICIENT_EVIDENCE
```

## Validator Disagreement

If validators disagree on decision-critical fields, consensus equivalence fails.

## LLM JSON Failure

Invalid LLM output is treated as an LLM error rather than silently accepting malformed data.

## Insufficient Evidence at Settlement

The contract does not automatically pay either party.

Escrow remains locked.

This forces the agreement lifecycle to preserve an unresolved state rather than converting uncertainty into an irreversible financial action.

---

# Design Decisions

## Why separate extraction from evaluation?

LLMs are useful for interpreting unstructured information but should not be trusted as the authoritative implementation of simple mathematical or temporal rules.

Separating the two allows:

```text
LLM:
Evidence -> Fact

Contract:
Fact + Rule -> Result
```

This makes the decision process easier to reason about and test.

## Why exact observed facts participate in consensus?

A validator that extracts a different fact can produce a different result.

For example:

```text
Leader:    1250
Validator: 950
```

Both outputs might be syntactically valid, but they are substantively different.

Therefore `observed_fact` participates in equivalence.

## Why explanations do not participate?

Natural-language explanations can vary without changing the underlying decision.

Requiring exact explanation equality would unnecessarily reject equivalent evaluations.

## Why require explicit finalization?

Verification and payment are different operations.

Explicit finalization creates a clear boundary between:

```text
decision formation
```

and:

```text
economic settlement
```

It also creates a deterministic point after which appeals are no longer permitted.

## Why keep insufficient evidence locked?

An uncertain decision should not cause an irreversible payment or refund.

The locked state preserves the funds while keeping the agreement unresolved.

---

# Known Operational Considerations

## Local integration environment

End-to-end tests require an active local GenLayer validator environment.

If the local RPC is unavailable, integration tests can fail before exercising the contract logic.

## Encoding

Contract source should be kept UTF-8 compatible with the execution environment.

Non-ASCII punctuation in source comments or strings can cause problems in environments that attempt to decode source using a legacy Windows code page.

The source should therefore avoid unnecessary Unicode punctuation where execution tooling has known encoding constraints.

## Runner versions

The GenVM linter can report a newer runner version.

Any runner upgrade should be followed by:

```powershell
pytest tests/direct/ -v
genvm-lint check contracts/ObliGen.py --json
```

and, where available:

```powershell
gltest tests/integration/ -v -s --network localnet
```

## Duplicate contract definitions

Only the intended active contract definition should be present in the contracts source directory.

Backup copies should not be stored where the contract discovery mechanism can interpret them as deployable contract definitions.

---

# Future Extensions

Potential extensions include:

- configurable appeal limits;
- appeal deposits or challenger bonds;
- multi-stage dispute resolution;
- additional obligation rule types;
- richer evidence provenance;
- document hashing and external artifact references;
- role-specific authorization;
- partial milestone payments;
- multiple escrow tranches;
- time-window obligations;
- compound obligation dependencies;
- frontend agreement creation and monitoring;
- event/indexing infrastructure;
- more extensive integration testing across GenLayer environments.

These extensions should preserve the central architectural rule:

> Non-deterministic interpretation may extract facts, but deterministic contract logic controls rules, state transitions, and financial settlement.

---

# License

Add the project's chosen license here before public distribution.

---

## Summary

ObliGen combines three components:

```text
1. Evidence Intelligence
   Natural-language evidence -> structured facts

2. Deterministic Verification
   Structured facts + contractual rules -> verified outcome

3. Economic Settlement
   Verified outcome -> finalized escrow release or refund
```

The complete lifecycle is:

```text
CREATE
  |
  v
FUND
  |
  v
SUBMIT EVIDENCE
  |
  v
VERIFY
  |
  +------> APPEAL ------> REVERIFY
  |                         |
  +-------------------------+
  |
  v
FINALIZE
  |
  v
SETTLE
  |
  +---- FULFILLED ------> CREDITOR
  |
  +---- NOT_FULFILLED --> DEBTOR
  |
  +---- INSUFFICIENT ---> LOCKED
```

ObliGen's central principle is simple:

**Use intelligent models to understand evidence, deterministic code to enforce rules, consensus to verify the decision, and explicit lifecycle transitions to control payment.**
