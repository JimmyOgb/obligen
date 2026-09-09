# ObliGen

ObliGen is a GenLayer Intelligent Contract for verifying whether business-agreement obligations have been fulfilled using externally acquired evidence and validator-backed consensus.

## Current Status

- **Network:** GenLayer StudioNet
- **Contract:** `ObliGen`
- **Deployment:** Manually deployed
- **Contract address:** `0x30F5a6e4429438Cc4A3d67A240Af5d0f271c8fD2`
- **Explorer:** https://explorer-studio.genlayer.com/address/0x30F5a6e4429438Cc4A3d67A240Af5d0f271c8fD2
- **Final local source SHA-256:** `BE985CE106B497B348AFA91F12BA1192A9BF13D73CB80BB64D5D049A3D6D7333`
- **Source size:** 52,466 bytes
- **Deployed source verification status:** **UNVERIFIED** (the currently deployed contract has not been cryptographically matched to the final local source hash)

> **Deployment note:** Deployment is strictly manual. No automated deployment was performed. The deployed contract must be verified against the exact source hash before submission. The currently deployed instance remains UNVERIFIED.

## What ObliGen Does

ObliGen provides an on-chain workflow for agreements where fulfillment must be determined from external evidence.

1. An agreement is created with parties and obligations.
2. The debtor can fund escrow.
3. A recognized party submits evidence references.
4. The contract acquires the referenced evidence source itself.
5. The source is normalized, hashed, committed, and evaluated.
6. GenLayer leader/validator consensus determines the verification result.
7. A recognized party can appeal once during the appeal period.
8. The agreement can only be finalized after the appeal window expires.
9. Escrow can only be settled after finalization.

## Security Model

### Contract-side evidence acquisition

The contract uses `gl.nondet.web.get(source_reference)` to acquire the external source itself. Party-submitted content is not treated as the authoritative acquired representation used for evaluation.

### Source integrity and commitments

The acquired source is normalized, hashed with SHA-256, bound to its source reference, and persisted as the canonical representation used for evaluation.

Leader and validator execution compare critical source facts, including hashes, commitments, and canonical acquired content.

The SHA-256 commitment establishes representation integrity. It does **not** prove that an external source is truthful or cryptographically authenticated by its publisher.

### Validator-backed consequential status

Verification and appeal use the hybrid consensus path. The leader and validators independently acquire and evaluate the source, so the consequential agreement status is not supplied directly by a single leader result.

### Appeal protection

The appeal deadline is persisted on-chain.

- Appeals are allowed only during the active appeal window.
- At the exact deadline, the appeal window is expired.
- Finalization is allowed once the deadline has expired.
- Settlement requires `FINALIZED`.

Appeal re-verification is commitment-locked. The newly acquired representation must match the original evidence commitments; otherwise the appeal reverts.

## State Machine

### Agreement states

| State | Valid transitions |
|---|---|
| `ACTIVE` | `verify` → `VERIFIED`; `fund_escrow` → `FUNDED` |
| `VERIFIED` | `appeal` → `REVERIFIED`; insufficient evidence → `recover_insufficient_evidence` → `ACTIVE`; after deadline → `FINALIZED` |
| `REVERIFIED` | after deadline → `FINALIZED` |
| `FINALIZED` | `settle` → `RELEASED` or `REFUNDED` |
| `RELEASED` | terminal |
| `REFUNDED` | terminal |

### Escrow states

| State | Valid transition |
|---|---|
| `NONE` | zero-escrow terminal condition |
| `UNFUNDED` | debtor funding → `FUNDED` |
| `FUNDED` | successful verification → `LOCKED` |
| `LOCKED` | fulfilled settlement → `RELEASED` |
| `LOCKED` | not-fulfilled settlement → `REFUNDED` |
| `LOCKED` | insufficient evidence → remains locked |

When verification returns `INSUFFICIENT_EVIDENCE`, escrow remains `LOCKED` and
the result cannot be finalized or settled. A recognized party may call
`recover_insufficient_evidence`, which reopens only that agreement as `ACTIVE`.
The recovery mechanism is strictly bounded (`MAX_RECOVERY_ATTEMPTS = 1`) to prevent
unlimited retry or DoS attacks. A recognized party can submit bounded additional evidence
(up to `MAX_EVIDENCE_ITEMS = 64`) and call `verify` again. The retry preserves the original
evidence baseline and reverts if previous source commitments changed. Escrow remains `LOCKED`
throughout recovery; fresh validator-backed verification and the standard appeal and
finalization guards are required before any settlement can occur.

No public method can settle escrow without:

1. acquired and verified evidence;
2. validator-backed consequential status;
3. an expired appeal window;
4. finalization.

## Public Contract Methods

- `create_agreement()` — permissionless agreement creation.
- `fund_escrow()` — debtor-only escrow funding.
- `submit_evidence()` — recognized party submits evidence for an active agreement.
- `recover_insufficient_evidence()` — recognized party reopens only an insufficient-evidence result for additional evidence; escrow stays locked.
- `verify()` — permissionless verification action.
- `appeal()` — recognized party can trigger the single allowed appeal.
- `finalize()` — permissionless finalization after all guards pass.
- `settle()` — permissionless settlement after finalization and escrow guards.

## Security Hardening

The latest hardening pass fixed the previously identified conditions:

### Bounded inputs

Explicit limits were added for IDs, descriptions, source URLs/references, party content, acquired source content, party counts, obligation counts, and evidence item counts.

### Strict calendar validation

ISO dates now use strict Gregorian validation, including leap years. Invalid dates such as `2026-02-31` are rejected.

### Immutable appeal commitments

Appeal re-verification must match the original evidence representation. The contract checks source counts, evidence IDs/references, source hashes, commitments, and canonical acquired content.

## Known Limitations

### External source authenticity

The contract can establish that validators evaluated the same acquired representation, but SHA-256 does not establish that the source is truthful, authentic, or controlled by the claimed publisher.

### LLM prompt injection

External source text can contain adversarial instructions. Party-controlled evidence descriptions and metadata may also appear in the evaluation context.

GenLayer consensus protects against evaluator disagreement, but unanimous evaluators can still be influenced by malicious text. This is an inherent limitation of LLM-based evaluation.

## Verification

Latest direct security and regression tests:

```text
pytest tests/direct/ -q
52 passed in 9.26s
```

Contract validation:

```text
genvm-lint check contracts/ObliGen.py --json
ok: true
10 methods, 2 view methods, 8 write methods
```

Schema validation:

```text
genvm-lint schema contracts/ObliGen.py --json
ok: true
```

## Source Integrity and Verification Procedure

Deterministic source-verification is automated via `scripts/verify_source.py`:

```bash
python scripts/verify_source.py
```

This procedure computes and records in `source_verification.json`:
- **Contract Name:** `ObliGen`
- **Source File:** `contracts/ObliGen.py`
- **Source Size:** 52,466 bytes
- **Final SHA-256 (uppercase):** `BE985CE106B497B348AFA91F12BA1192A9BF13D73CB80BB64D5D049A3D6D7333`
- **Final SHA-256 (lowercase):** `be985ce106b497b348afa91f12ba1192a9bf13d73cb80bb64d5d049a3d6d7333`
- **Linter Status:** Passed (`ok: true`)
- **Schema Status:** Passed (`ok: true`)
- **Deployed Match:** `UNVERIFIED`

## Deployment

Deployment is intentionally a manual operational step.

**Codex must not deploy the contract.**

- Current recorded instance: `0x30F5a6e4429438Cc4A3d67A240Af5d0f271c8fD2`
- Explorer: https://explorer-studio.genlayer.com/address/0x30F5a6e4429438Cc4A3d67A240Af5d0f271c8fD2
- **Deployed-Source Verification:** The deployed contract at the address above has not been cryptographically matched to the final local source hash (`BE985CE106B497B348AFA91F12BA1192A9BF13D73CB80BB64D5D049A3D6D7333`) and therefore explicitly remains **UNVERIFIED**.
- The deployed contract must be manually deployed and cryptographically verified against the exact source hash before submission.

## Repository Structure

```text
contracts/
  ObliGen.py
scripts/
  verify_source.py
tests/
  direct/
  integration/
source_verification.json
README.md
```

## Operational Note

Static schema validation, linting, and direct security tests do not by themselves prove every property of a live multi-validator network execution. Live network testing should be performed separately when required.

The deployed address above records the manually deployed instance and does not claim that Codex performed the deployment.
