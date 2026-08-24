# ObliGen

ObliGen is a GenLayer Intelligent Contract for verifying whether business-agreement obligations have been fulfilled using externally acquired evidence and validator-backed consensus.

## Current Status

- **Network:** GenLayer StudioNet
- **Contract:** `ObliGen`
- **Deployment:** Manually deployed
- **Contract address:** `0x342f2F82Db062589d2Fc434Ff5EBED051E5bfa83`
- **Explorer:** https://explorer-studio.genlayer.com/address/0x342f2F82Db062589d2Fc434Ff5EBED051E5bfa83
- **Final source SHA-256:** `0415a3664babaef45282802ac3b4e62154ec6eb909c3c881992b0b0fedaa45a5`

> **Deployment note:** Codex did not perform the deployment. The address above is the manually deployed contract address supplied for this project.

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
| `VERIFIED` | `appeal` → `REVERIFIED`; after deadline → `FINALIZED` |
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

No public method can settle escrow without:

1. acquired and verified evidence;
2. validator-backed consequential status;
3. an expired appeal window;
4. finalization.

## Public Contract Methods

- `create_agreement()` — permissionless agreement creation.
- `fund_escrow()` — debtor-only escrow funding.
- `submit_evidence()` — recognized party submits evidence for an active agreement.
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

Latest direct security tests:

```text
pytest tests/direct/ -q
36 passed in 5.49s
```

Contract validation:

```text
genvm-lint check contracts/ObliGen.py --json
ok: true
9 methods, 2 view methods, 7 write methods
```

Schema validation:

```text
genvm-lint schema contracts/ObliGen.py --json
ok: true
```

## Source Integrity

Final `contracts/ObliGen.py` SHA-256:

```text
0415a3664babaef45282802ac3b4e62154ec6eb909c3c881992b0b0fedaa45a5
```

Use this hash to verify that the reviewed source corresponds to the final hardened contract.

## Deployment

Deployment is intentionally a manual operational step.

**Codex should not deploy the contract.**

Current deployed instance:

`0x342f2F82Db062589d2Fc434Ff5EBED051E5bfa83`

Explorer:

https://explorer-studio.genlayer.com/address/0x342f2F82Db062589d2Fc434Ff5EBED051E5bfa83

## Repository Structure

```text
contracts/
  ObliGen.py

tests/
  direct/
  integration/

README.md
```

## Operational Note

Static schema validation, linting, and direct security tests do not by themselves prove every property of a live multi-validator network execution. Live network testing should be performed separately when required.

The deployed address above records the manually deployed instance and does not claim that Codex performed the deployment.
