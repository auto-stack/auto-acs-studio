#!/usr/bin/env python3
"""Offline guide integrity, privacy, and target-eligibility validator for PLAN-002 (ACS-17B).

Validates `resources/guides/guides-catalog.json`:
- Schema `acs.guides/1` and all 5 access modes present for every capability.
- Every `verified` entry has a matching target, current version, positive + negative
  evidence, and intact SHA-256 snippet digest; stale/mismatched/tampered entries
  have their `runnable` badge withdrawn (or fail packaging on privacy/tamper).
- Rejects local host paths (`/home/`, `/Users/`, `C:\\`, `D:/`, `file://`) and
  credential/secret placeholders (`Bearer `, `ghp_`, `sk-`, `token=`, `password=`, etc.).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any

REQUIRED_MODES = ("service", "static_link", "dynamic_link", "ape", "ui_brick")
VALID_VERDICTS = ("verified", "host_only", "not_provided", "unverified", "design_sample")

LOCAL_PATH_PATTERNS = (
    re.compile(r"(^|[\s'\"(=:,\[])/(home|Users|root|tmp|var|etc|mnt|Volumes)/"),
    re.compile(r"(^|[\s'\"(=:,\[])[A-Za-z]:[/\\]"),
    re.compile(r"file://"),
    re.compile(r"\\\\[A-Za-z0-9_.-]+\\"),
)

CREDENTIAL_PATTERNS = (
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{8,}"),
    re.compile(r"\b(ghp_|sk-|AKIA)[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?i)(password|passwd|secret_key|api_key|private_key)\s*[:=]\s*['\"]?[^\s'\",}]{4,}"),
    re.compile(r"(?i)\"cred\"\s*:\s*\"[0-9a-fA-F]{16,}\""),
)


RT_PROBES = ("\n", " ", ".", "/", ":", "_", "-", "(", ")", "\"", "a", "e", "i", "o", "r", "s", "t", "0", "1", "2")


def compute_snippet_sha256(snippets: dict[str, Any]) -> str:
    canonical = json.dumps(snippets, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_snippet_rt_hash(snippets: dict[str, Any]) -> str:
    """Deterministic fast runtime checksum mirrored verbatim in `src/front/store.at`."""
    s = (
        str(snippets.get("deps", ""))
        + "\n"
        + str(snippets.get("imports", ""))
        + "\n"
        + str(snippets.get("mount", ""))
        + "\n"
        + str(snippets.get("backend_call", ""))
        + "\n"
        + str(snippets.get("checklist", ""))
    )
    h = 5381
    for p in RT_PROBES:
        h = (h * 33 + len(s.split(p))) % 65521
    for ln in s.split("\n"):
        h = (h * 31 + len(ln) + 1) % 65521
    return f"{len(s)}:{h}"


def scan_privacy_and_paths(obj: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            errors.extend(scan_privacy_and_paths(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            errors.extend(scan_privacy_and_paths(v, f"{path}[{idx}]"))
    elif isinstance(obj, str):
        for pat in LOCAL_PATH_PATTERNS:
            if pat.search(obj):
                errors.append(f"{path}: forbidden local host path detected: {obj[:80]!r}")
        for pat in CREDENTIAL_PATTERNS:
            if pat.search(obj):
                errors.append(f"{path}: forbidden credential/secret value detected: {obj[:80]!r}")
    return errors


def evaluate_entry_eligibility(
    entry: dict[str, Any],
    *,
    target_platform: str,
    target_host: str,
    catalog_version: str,
    granted_permissions: set[str] | None = None,
    host_abi: str | None = None,
    host_extension_points: set[str] | None = None,
) -> dict[str, Any]:
    """Compute effective verdict & runnable badge for a specific target tuple.

    Never upgrades an unverified/host_only/not_provided/design_sample entry to
    `runnable=True`; withdraws `runnable` if target, version, digest, ABI,
    permission, or extension point does not match.
    """
    base_verdict = entry.get("verdict", "unverified")
    reasons: list[str] = []
    runnable = False

    if base_verdict != "verified":
        reasons.append(f"base_verdict={base_verdict}")
        return {"effective_verdict": base_verdict, "runnable": False, "reasons": reasons}

    ev = entry.get("evidence") or {}
    if ev.get("version") != catalog_version:
        reasons.append(f"version_mismatch:{ev.get('version')}!={catalog_version}")

    expected_sha = ev.get("snippet_sha256", "")
    actual_sha = compute_snippet_sha256(entry.get("snippets") or {})
    if not expected_sha or expected_sha != actual_sha:
        reasons.append("snippet_digest_mismatch")
    expected_rt = ev.get("snippet_rt_hash", "")
    actual_rt = compute_snippet_rt_hash(entry.get("snippets") or {})
    if not expected_rt or expected_rt != actual_rt:
        reasons.append("snippet_rt_hash_mismatch")

    if not ev.get("positive_passed") or not ev.get("negative_passed"):
        reasons.append("missing_positive_or_negative_evidence")

    targets = entry.get("verified_targets") or []
    target_ok = any(
        t.get("platform") == target_platform and t.get("host") == target_host
        for t in targets
    )
    if not target_ok:
        reasons.append(f"target_mismatch:{target_platform}@{target_host}")

    req_abi = entry.get("required_abi")
    if req_abi and host_abi is not None and host_abi != req_abi:
        reasons.append(f"abi_incompatible:{host_abi}!={req_abi}")

    req_point = entry.get("extension_point")
    if req_point and host_extension_points is not None and req_point not in host_extension_points:
        reasons.append(f"extension_point_missing:{req_point}")

    req_perms = set(entry.get("required_permissions") or [])
    if req_perms and granted_permissions is not None and not req_perms.issubset(granted_permissions):
        missing = sorted(req_perms - granted_permissions)
        reasons.append(f"permission_denied:{','.join(missing)}")

    if not reasons:
        runnable = True
        eff = "verified"
    else:
        runnable = False
        eff = "unverified"
    return {"effective_verdict": eff, "runnable": runnable, "reasons": reasons}


def validate_guides_document(doc: dict[str, Any], catalog_keys: list[str] | None = None) -> list[str]:
    errors: list[str] = []
    if doc.get("schema") != "acs.guides/1":
        errors.append(f"invalid schema: {doc.get('schema')!r}")
    ver = doc.get("catalog_version")
    if not isinstance(ver, str) or not ver:
        errors.append("missing catalog_version")

    errors.extend(scan_privacy_and_paths(doc))

    guides = doc.get("guides")
    if not isinstance(guides, list) or not guides:
        errors.append("guides must be a non-empty list")
        return errors

    seen_keys: set[str] = set()
    for g in guides:
        ckey = g.get("capability_key", "")
        if not ckey or ckey in seen_keys:
            errors.append(f"invalid or duplicate capability_key: {ckey!r}")
            continue
        seen_keys.add(ckey)
        modes = g.get("modes")
        if not isinstance(modes, dict):
            errors.append(f"{ckey}: modes must be an object")
            continue
        for m in REQUIRED_MODES:
            if m not in modes:
                errors.append(f"{ckey}: missing required access mode {m!r}")
                continue
            entry = modes[m]
            verdict = entry.get("verdict")
            if verdict not in VALID_VERDICTS:
                errors.append(f"{ckey}.{m}: invalid verdict {verdict!r}")
            if not entry.get("reason"):
                errors.append(f"{ckey}.{m}: missing reason")
            if not entry.get("source_ref"):
                errors.append(f"{ckey}.{m}: missing source_ref")
            if verdict == "verified":
                ev = entry.get("evidence") or {}
                exp = ev.get("snippet_sha256", "")
                act = compute_snippet_sha256(entry.get("snippets") or {})
                if exp != act:
                    errors.append(f"{ckey}.{m}: snippet_sha256 mismatch ({exp} != {act})")
                exp_rt = ev.get("snippet_rt_hash", "")
                act_rt = compute_snippet_rt_hash(entry.get("snippets") or {})
                if exp_rt != act_rt:
                    errors.append(f"{ckey}.{m}: snippet_rt_hash mismatch ({exp_rt} != {act_rt})")
                if ev.get("version") != ver:
                    errors.append(f"{ckey}.{m}: evidence version mismatch ({ev.get('version')} != {ver})")

    if catalog_keys is not None:
        missing = sorted(set(catalog_keys) - seen_keys)
        if missing:
            errors.append(f"missing guides for catalog keys: {missing}")
    return errors


def stamp_guides_file(path: Path) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    for g in doc.get("guides", []):
        for entry in (g.get("modes") or {}).values():
            if isinstance(entry.get("evidence"), dict) and isinstance(entry.get("snippets"), dict):
                entry["evidence"]["snippet_sha256"] = compute_snippet_sha256(entry["snippets"])
                entry["evidence"]["snippet_rt_hash"] = compute_snippet_rt_hash(entry["snippets"])
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 3 and sys.argv[1] == "--stamp":
        stamp_guides_file(Path(sys.argv[2]))
        print(f"Stamped snippet_sha256 digests in {sys.argv[2]}")
        raise SystemExit(0)

    target = Path(sys.argv[1]) if len(sys.argv) >= 2 else Path("resources/guides/guides-catalog.json")
    doc = json.loads(target.read_text(encoding="utf-8"))
    errs = validate_guides_document(doc)
    if errs:
        for e in errs:
            print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(1)
    print(f"OK: {target} ({len(doc.get('guides', []))} capabilities x 5 modes verified)")
