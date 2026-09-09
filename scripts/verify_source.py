#!/usr/bin/env python3
"""Deterministic source verification procedure for ObliGen.

Records:
- exact contracts/ObliGen.py SHA-256 (uppercase and lowercase)
- exact source size in bytes
- contract name
- genvm-lint check result
- genvm-lint schema result
- deployed source verification status (manual deployment check)
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


def compute_source_metrics(contract_path: Path) -> dict:
    source_bytes = contract_path.read_bytes()
    sha256_hash = hashlib.sha256(source_bytes).hexdigest()
    return {
        "contract_file": str(contract_path.as_posix()),
        "contract_name": "ObliGen",
        "source_size_bytes": len(source_bytes),
        "sha256": sha256_hash.upper(),
        "sha256_lower": sha256_hash.lower(),
    }


def run_linter(contract_path: Path) -> dict:
    cmd = ["genvm-lint", "check", str(contract_path), "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = proc.stdout.strip() or proc.stderr.strip()
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return {"raw_output": output, "exit_code": proc.returncode}
    except Exception as e:
        return {"error": str(e)}


def run_schema(contract_path: Path) -> dict:
    cmd = ["genvm-lint", "schema", str(contract_path), "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = proc.stdout.strip() or proc.stderr.strip()
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return {"raw_output": output, "exit_code": proc.returncode}
    except Exception as e:
        return {"error": str(e)}


def generate_verification_report(repo_root: Path) -> dict:
    contract_path = repo_root / "contracts" / "ObliGen.py"
    metrics = compute_source_metrics(contract_path)
    linter_res = run_linter(contract_path)
    schema_res = run_schema(contract_path)

    # Deployed contract details
    deployed_address = "0x30F5a6e4429438Cc4A3d67A240Af5d0f271c8fD2"
    network = "GenLayer StudioNet"

    report = {
        "contract_name": metrics["contract_name"],
        "contract_file": "contracts/ObliGen.py",
        "sha256": metrics["sha256"],
        "sha256_lower": metrics["sha256_lower"],
        "source_size_bytes": metrics["source_size_bytes"],
        "linter_check": linter_res,
        "schema_validation": schema_res,
        "deployment": {
            "network": network,
            "contract_address": deployed_address,
            "deployment_mode": "manual",
            "cryptographically_matched_to_deployed": False,
            "deployed_source_verification_status": "UNVERIFIED",
            "notes": (
                "Deployment is intentionally manual. The deployed instance at "
                f"{deployed_address} has not been matched to the latest local "
                f"source hash ({metrics['sha256']}) and therefore remains UNVERIFIED."
            ),
        },
    }
    return report


def main():
    repo_root = Path(__file__).resolve().parent.parent
    report = generate_verification_report(repo_root)

    out_file = repo_root / "source_verification.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("OBLIGEN SOURCE VERIFICATION REPORT")
    print("=" * 60)
    print(f"Contract:      {report['contract_name']}")
    print(f"Source file:   {report['contract_file']}")
    print(f"Size:          {report['source_size_bytes']} bytes")
    print(f"SHA-256:       {report['sha256']}")
    print(f"Linter result: {'PASS' if report['linter_check'].get('ok') else 'FAIL'}")
    print(f"Schema result: {'PASS' if report['schema_validation'].get('ok') else 'FAIL'}")
    print(f"Deployed addr: {report['deployment']['contract_address']}")
    print(f"Deployed match:{report['deployment']['deployed_source_verification_status']}")
    print("=" * 60)
    print(f"Report written to: {out_file}")


if __name__ == "__main__":
    main()
