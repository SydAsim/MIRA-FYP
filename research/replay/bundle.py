"""Frozen replay bundle generator and verifier.

Outputs:
1. manifest.json (with SHA-256 hashes, git commit, arm, fixture hash)
2. events.jsonl (normalized workflow_events)
3. faults.json (injected fault records & barrier hits)
4. simulator_truth.json (simulator append-only commit log)
5. oracle_grade.json (independent oracle verdict)
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from research.oracle.grader import OracleGrade


@lru_cache(maxsize=1)
def get_git_commit() -> str:
    """Resolve current git commit hash, falling back to 'unknown' outside git repo."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        commit = res.stdout.strip()
        return commit if commit else "unknown"
    except Exception:
        return "unknown"


class ReplayBundle:
    """Manages writing and verifying an immutable evaluation replay bundle."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir

    def write_bundle(
        self,
        manifest_data: dict[str, Any],
        events: list[dict[str, Any]],
        faults: list[dict[str, Any]],
        simulator_truth: list[dict[str, Any]],
        oracle_grade: OracleGrade,
    ) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 1. Write events.jsonl
        events_file = self.output_dir / "events.jsonl"
        with open(events_file, "w", encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(ev, default=str) + "\n")

        # 2. Write faults.json
        faults_file = self.output_dir / "faults.json"
        with open(faults_file, "w", encoding="utf-8") as f:
            json.dump(faults, f, indent=2, default=str)

        # 3. Write simulator_truth.json
        truth_file = self.output_dir / "simulator_truth.json"
        with open(truth_file, "w", encoding="utf-8") as f:
            json.dump(simulator_truth, f, indent=2, default=str)

        # 4. Write oracle_grade.json
        grade_file = self.output_dir / "oracle_grade.json"
        with open(grade_file, "w", encoding="utf-8") as f:
            json.dump(oracle_grade.to_dict(), f, indent=2, default=str)

        # 5. Compute SHA-256 hashes for manifest
        file_hashes = {
            "events_sha256": self._hash_file(events_file),
            "faults_sha256": self._hash_file(faults_file),
            "simulator_truth_sha256": self._hash_file(truth_file),
            "oracle_grade_sha256": self._hash_file(grade_file),
        }

        git_commit = manifest_data.get("git_commit")
        if not git_commit or git_commit == "head":
            manifest_data["git_commit"] = get_git_commit()

        full_manifest = {
            **manifest_data,
            "bundle_hashes": file_hashes,
        }

        manifest_file = self.output_dir / "manifest.json"
        with open(manifest_file, "w", encoding="utf-8") as f:
            json.dump(full_manifest, f, indent=2, default=str)

        return self.output_dir

    @staticmethod
    def _hash_file(file_path: Path) -> str:
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()

    def verify_bundle(self) -> bool:
        """Verify that all files exist and match the hashes in manifest.json."""
        manifest_file = self.output_dir / "manifest.json"
        if not manifest_file.exists():
            return False

        with open(manifest_file, encoding="utf-8") as f:
            manifest = json.load(f)

        hashes = manifest.get("bundle_hashes", {})

        files_to_check = {
            "events_sha256": self.output_dir / "events.jsonl",
            "faults_sha256": self.output_dir / "faults.json",
            "simulator_truth_sha256": self.output_dir / "simulator_truth.json",
            "oracle_grade_sha256": self.output_dir / "oracle_grade.json",
        }

        for hash_key, path in files_to_check.items():
            if not path.exists():
                return False
            expected_hash = hashes.get(hash_key)
            if expected_hash != self._hash_file(path):
                return False

        return True
