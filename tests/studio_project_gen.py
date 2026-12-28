#!/usr/bin/env python3
"""Verification suite for auto-acs-studio PLAN-005 (ACS-19 · Project Codegen, Guarded Merge & Exec Gate).

Usage:
  python3 tests/studio_project_gen.py --case all
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE = REPO_ROOT / "scripts" / "acs_project_gen.py"
sys.path.insert(0, str(REPO_ROOT / "tests"))

from studio_window import WaylandHarness, parse_state_map, resolve_auto_ui_tool  # noqa: E402

_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


def run_engine(*args: str) -> dict:
    proc = subprocess.run(
        [sys.executable, str(ENGINE), *args],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def sample_draft_v1() -> dict:
    return {
        "schema": "acs.studio.draft/1",
        "draft_kind": "mixed",
        "catalog_version": "0.6.0-rc1",
        "target": {"platform": "linux/arm64", "host": "ace-desktop"},
        "sample_contract_id": "acs-studio-samples-v0.6",
        "required_permissions": ["downloads.write", "files.reveal"],
        "layout": {
            "instances": [
                {
                    "instance_id": "inst-1",
                    "capability_key": "downloads",
                    "brick_id": "FpDownloadButton",
                    "dep_name": "downloadsfp",
                    "kind": "button",
                    "state_mode": "compact",
                    "slot": "toolbar",
                    "bindings": "",
                }
            ]
        },
        "flow": {
            "nodes": [
                {
                    "node_id": "n1",
                    "capability_key": "downloads",
                    "operation": "submit_download",
                    "interface_version": "1.0",
                    "ui_mode": "brick",
                    "instance_id": "inst-1",
                    "required_permission": "downloads.write",
                },
                {
                    "node_id": "n2",
                    "capability_key": "file-reveal",
                    "operation": "reveal_file",
                    "interface_version": "1.0",
                    "ui_mode": "service_headless",
                    "instance_id": "",
                    "required_permission": "files.reveal",
                },
            ],
            "edges": [
                {
                    "edge_id": "e1",
                    "from_node": "n1",
                    "from_field": "completed_file_ref",
                    "to_node": "n2",
                    "to_field": "target_file_ref",
                    "field_type": "file_ref",
                    "nullable": False,
                    "max_bytes": 128,
                    "source_attr": "downloads.completed",
                    "scope": "files.reveal",
                    "ttl_sec": 600,
                    "expected_version": "1.0",
                }
            ],
        },
    }


def sample_draft_v2_with_lookup() -> dict:
    d = sample_draft_v1()
    d["required_permissions"] = ["downloads.write", "files.reveal", "lookup.read"]
    d["flow"]["nodes"].append(
        {
            "node_id": "n3",
            "capability_key": "quick-lookup",
            "operation": "lookup_word",
            "interface_version": "1.0",
            "ui_mode": "service_headless",
            "instance_id": "",
            "required_permission": "lookup.read",
        }
    )
    return d


class TestAcs19ProjectGen(unittest.TestCase):
    """V-01..V-06 verification for ACS-19."""

    def test_v01_scaffold_preview_buildable_autoui_and_reject_invalid(self):
        with tempfile.TemporaryDirectory(prefix="acs19-v01-") as td:
            tdp = Path(td)
            draft_path = tdp / "draft.json"
            draft_path.write_text(json.dumps(sample_draft_v1()), encoding="utf-8")
            proj_dir = tdp / "my-acs-app"
            ledger = tdp / "ledger.json"

            # Preview must NOT touch disk
            prev = run_engine(
                "scaffold-preview",
                "--draft", str(draft_path),
                "--app-name", "my-acs-app",
                "--target-dir", str(proj_dir),
            )
            self.assertTrue(prev["ok"], prev)
            self.assertFalse(proj_dir.exists(), "scaffold-preview must not create target_dir")

            # Confirm + Apply
            conf = run_engine(
                "issue-confirm",
                "--ledger", str(ledger),
                "--mode", "scaffold",
                "--caller", "studio-user",
                "--target", str(proj_dir),
                "--plan-digest", prev["plan_digest"],
            )
            self.assertTrue(conf["ok"], conf)

            ap = run_engine(
                "apply",
                "--ledger", str(ledger),
                "--mode", "scaffold",
                "--caller", "studio-user",
                "--draft", str(draft_path),
                "--target-dir", str(proj_dir),
                "--app-name", "my-acs-app",
                "--confirm-digest", conf["confirm_digest"],
            )
            self.assertTrue(ap["ok"], ap)
            self.assertTrue((proj_dir / "pac.at").is_file())
            self.assertTrue((proj_dir / ".acs-studio-lock.json").is_file())

            # Real AutoUI buildability check: gen-vue (on clean copy) + real headless Wayland ACE window boot!
            tool = resolve_auto_ui_tool()
            vue_copy = tdp / "vue-copy"
            import shutil
            shutil.copytree(proj_dir, vue_copy)
            gv = subprocess.run(
                [str(tool), "gen-vue", str(vue_copy)],
                cwd=str(vue_copy),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(gv.returncode, 0, f"gen-vue failed:\n{gv.stdout}\n{gv.stderr}")
            self.assertTrue((vue_copy / "gen" / "front" / "vue" / "src" / "stores" / "useAppStore.ts").is_file())

            wl = get_wayland()
            rc, _, _, ev = wl.run_window(
                app_root=proj_dir,
                script="2:send:0:HandleBump",
                hold_ms=3500,
                min_frames=2,
            )
            self.assertEqual(rc, 0)
            st = parse_state_map(ev)
            self.assertEqual(st["st_acs_app_name"], "my-acs-app")
            self.assertEqual(st["st_acs_status"], "manifest_synced")
            self.assertEqual(st["st_user_counter"], 1)
            self.assertIs(st["st_acs_real_exec_enabled"], False)

            # Reject invalid/cyclic/secret-bearing drafts with zero disk touch
            bad_secret = tdp / "bad_secret.json"
            d_sec = sample_draft_v1()
            d_sec["token"] = "ghp_secret123"
            bad_secret.write_text(json.dumps(d_sec), encoding="utf-8")
            bad_dir = tdp / "should-not-exist"
            r_sec = run_engine("scaffold-preview", "--draft", str(bad_secret), "--app-name", "bad-app", "--target-dir", str(bad_dir))
            self.assertFalse(r_sec["ok"])
            self.assertEqual(r_sec["error_code"], "DRAFT_SECURITY_REJECTED")
            self.assertFalse(bad_dir.exists())

            bad_cyc = tdp / "bad_cyc.json"
            d_cyc = sample_draft_v1()
            d_cyc["flow"]["edges"].append(
                {
                    "edge_id": "e2",
                    "from_node": "n2",
                    "from_field": "out",
                    "to_node": "n1",
                    "to_field": "in",
                    "field_type": "text",
                    "nullable": False,
                    "max_bytes": 64,
                    "source_attr": "x",
                    "scope": "y",
                    "ttl_sec": 60,
                    "expected_version": "1.0",
                }
            )
            bad_cyc.write_text(json.dumps(d_cyc), encoding="utf-8")
            r_cyc = run_engine("scaffold-preview", "--draft", str(bad_cyc), "--app-name", "cyc-app", "--target-dir", str(bad_dir))
            self.assertFalse(r_cyc["ok"])
            self.assertEqual(r_cyc["error_code"], "FLOW_CYCLE_DETECTED")

            # Non-empty target refused for scaffold
            prev2 = run_engine("scaffold-preview", "--draft", str(draft_path), "--app-name", "my-acs-app", "--target-dir", str(proj_dir))
            self.assertTrue(prev2["target_non_empty"])
            conf2 = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "studio-user", "--target", str(proj_dir), "--plan-digest", prev2["plan_digest"])
            ap2 = run_engine("apply", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "studio-user", "--draft", str(draft_path), "--target-dir", str(proj_dir), "--app-name", "my-acs-app", "--confirm-digest", conf2["confirm_digest"])
            self.assertFalse(ap2["ok"])
            self.assertEqual(ap2["error_code"], "TARGET_NOT_EMPTY")

    def test_v02_v03_v04_merge_diff_user_protection_conflict_and_rollback(self):
        with tempfile.TemporaryDirectory(prefix="acs19-v02-") as td:
            tdp = Path(td)
            d1 = tdp / "d1.json"
            d2 = tdp / "d2.json"
            d1.write_text(json.dumps(sample_draft_v1()), encoding="utf-8")
            d2.write_text(json.dumps(sample_draft_v2_with_lookup()), encoding="utf-8")
            proj_dir = tdp / "merge-app"
            ledger = tdp / "ledger.json"

            # Initial scaffold
            p1 = run_engine("scaffold-preview", "--draft", str(d1), "--app-name", "merge-app", "--target-dir", str(proj_dir))
            c1 = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "dev1", "--target", str(proj_dir), "--plan-digest", p1["plan_digest"])
            self.assertTrue(run_engine("apply", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "dev1", "--draft", str(d1), "--target-dir", str(proj_dir), "--app-name", "merge-app", "--confirm-digest", c1["confirm_digest"])["ok"])

            # Add custom user code OUTSIDE managed markers in store.at and README.md
            user_comment = "// USER_CUSTOM_BUSINESS_LOGIC_KEEP_ME_VERBATIM\n"
            store_path = proj_dir / "src/front/store.at"
            store_orig_with_user = user_comment + store_path.read_text(encoding="utf-8")
            store_path.write_text(store_orig_with_user, encoding="utf-8")
            readme_custom = "# User owned README — never overwrite!\n"
            (proj_dir / "README.md").write_text(readme_custom, encoding="utf-8")

            # V-02: merge-preview shows diff with zero disk touch
            mp = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj_dir))
            self.assertTrue(mp["ok"] and not mp["has_conflicts"], mp)
            self.assertEqual(store_path.read_text(encoding="utf-8"), store_orig_with_user)
            changed_paths = {d["path"] for d in mp["diffs"] if d["changed"]}
            self.assertIn("src/front/store.at", changed_paths)
            self.assertIn("src/back/api.at", changed_paths)

            # Apply merge -> preserves user code verbatim & compiles cleanly
            cm = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "merge", "--caller", "dev1", "--target", str(proj_dir), "--plan-digest", mp["plan_digest"])
            am = run_engine("apply", "--ledger", str(ledger), "--mode", "merge", "--caller", "dev1", "--draft", str(d2), "--target-dir", str(proj_dir), "--confirm-digest", cm["confirm_digest"])
            self.assertTrue(am["ok"], am)
            tx_id = am["tx_id"]
            merged_store = store_path.read_text(encoding="utf-8")
            self.assertIn(user_comment, merged_store)
            self.assertIn("quick-lookup", merged_store)
            self.assertEqual((proj_dir / "README.md").read_text(encoding="utf-8"), readme_custom)

            # V-04: Replay of consumed confirmation rejected
            replay = run_engine("apply", "--ledger", str(ledger), "--mode", "merge", "--caller", "dev1", "--draft", str(d2), "--target-dir", str(proj_dir), "--confirm-digest", cm["confirm_digest"])
            self.assertFalse(replay["ok"])
            self.assertEqual(replay["error_code"], "CONFIRM_ALREADY_USED")

            # Merged project still compiles with auto-ui-tool gen-vue (on clean copy)
            tool = resolve_auto_ui_tool()
            import shutil
            vue_merged = tdp / "vue-merged"
            shutil.copytree(proj_dir, vue_merged)
            gv = subprocess.run(
                [str(tool), "gen-vue", str(vue_merged)],
                cwd=str(vue_merged),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(gv.returncode, 0, f"merged gen-vue failed:\n{gv.stdout}\n{gv.stderr}")
            self.assertTrue((vue_merged / "gen" / "front" / "vue" / "src" / "stores" / "useAppStore.ts").is_file())

            # V-04: Rollback restores byte-for-byte pre-merge store.at
            rb = run_engine("rollback", "--caller", "dev1", "--target-dir", str(proj_dir), "--tx-id", tx_id)
            self.assertTrue(rb["ok"], rb)
            self.assertEqual(store_path.read_text(encoding="utf-8"), store_orig_with_user)

            # V-03: User modifies code INSIDE managed block -> conflict blocks merge!
            tampered_store = store_path.read_text(encoding="utf-8").replace(
                'var acs_status str = "ready"',
                'var acs_status str = "user_custom_override"',
            )
            store_path.write_text(tampered_store, encoding="utf-8")
            mp_conf = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj_dir))
            self.assertTrue(mp_conf["ok"] and mp_conf["has_conflicts"], mp_conf)
            self.assertEqual(mp_conf["conflicts"][0]["reason"], "user_modified_managed_block")
            c_conf = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "merge", "--caller", "dev1", "--target", str(proj_dir), "--plan-digest", mp_conf["plan_digest"])
            ap_conf = run_engine("apply", "--ledger", str(ledger), "--mode", "merge", "--caller", "dev1", "--draft", str(d2), "--target-dir", str(proj_dir), "--confirm-digest", c_conf["confirm_digest"])
            self.assertFalse(ap_conf["ok"])
            self.assertEqual(ap_conf["error_code"], "MERGE_CONFLICT_PROTECTED")
            self.assertEqual(store_path.read_text(encoding="utf-8"), tampered_store)

            # V-03: Symlink inside target dir rejected
            os.symlink("/etc/hosts", proj_dir / "evil-link")
            mp_sym = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj_dir))
            self.assertFalse(mp_sym["ok"])
            self.assertEqual(mp_sym["error_code"], "SYMLINK_REJECTED")

    def test_v05_exec_gate_default_off_imported_blocked_and_cancel_stops(self):
        with tempfile.TemporaryDirectory(prefix="acs19-v05-") as td:
            tdp = Path(td)
            draft_path = tdp / "d.json"
            draft_path.write_text(json.dumps(sample_draft_v1()), encoding="utf-8")
            ledger = tdp / "ledger.json"

            # Default OFF
            r_off = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--draft", str(draft_path))
            self.assertFalse(r_off["ok"])
            self.assertEqual(r_off["error_code"], "REAL_EXEC_DISABLED")
            self.assertEqual(r_off["steps_executed"], 0)

            # Imported draft auto-exec blocked
            r_imp = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--draft", str(draft_path), "--origin", "imported", "--enable-real-exec", "--auto-exec")
            self.assertFalse(r_imp["ok"])
            self.assertEqual(r_imp["error_code"], "IMPORTED_DRAFT_NO_AUTO_EXEC")

            # Probe expected plan_digest via missing confirm
            probe = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--draft", str(draft_path), "--enable-real-exec", "--confirm-digest", "0" * 64)
            self.assertFalse(probe["ok"])
            pdig = probe["expected_plan_digest"]

            # Insufficient scope rejected
            c_low = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "real_exec", "--caller", "studio-user", "--target", "session-sandbox", "--plan-digest", pdig, "--scopes", "downloads.write")
            r_low = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--draft", str(draft_path), "--enable-real-exec", "--confirm-digest", c_low["confirm_digest"])
            self.assertFalse(r_low["ok"])
            self.assertEqual(r_low["error_code"], "SCOPE_DENIED")

            # Full scope + cancel at step 2 stops cleanly after step 1
            c_ok = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "real_exec", "--caller", "studio-user", "--target", "session-sandbox", "--plan-digest", pdig, "--scopes", "downloads.write,files.reveal")
            r_can = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--draft", str(draft_path), "--enable-real-exec", "--confirm-digest", c_ok["confirm_digest"], "--cancel-at-step", "2")
            self.assertFalse(r_can["ok"])
            self.assertEqual(r_can["error_code"], "EXEC_CANCELLED_STOPPED")
            self.assertEqual(r_can["steps_executed"], 1)

            # Revoke principal blocks further confirmations
            self.assertTrue(run_engine("exec-gate", "--ledger", str(ledger), "--caller", "studio-user", "--revoke-principal")["ok"])
            c_rev = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "real_exec", "--caller", "studio-user", "--target", "session-sandbox", "--plan-digest", pdig, "--scopes", "downloads.write,files.reveal")
            self.assertFalse(c_rev["ok"])
            self.assertEqual(c_rev["error_code"], "PRINCIPAL_REVOKED")

    def test_v06_studio_native_window_acs19_handlers(self):
        with tempfile.TemporaryDirectory(prefix="acs19-v06-") as td:
            tdp = Path(td)
            draft_path = tdp / "d.json"
            draft_path.write_text(json.dumps(sample_draft_v1()), encoding="utf-8")
            proj_dir = tdp / "win-app"
            ledger = tdp / "ledger.json"

            # Create a scaffolded project for merge preview inside the live Studio window
            p = run_engine("scaffold-preview", "--draft", str(draft_path), "--app-name", "win-app", "--target-dir", str(proj_dir))
            c = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "u", "--target", str(proj_dir), "--plan-digest", p["plan_digest"])
            self.assertTrue(run_engine("apply", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "u", "--draft", str(draft_path), "--target-dir", str(proj_dir), "--app-name", "win-app", "--confirm-digest", c["confirm_digest"])["ok"])

            wl = get_wayland()
            rc, _, _, ev = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleFlowTemplate:download_to_reveal,"
                    "3:send:0:HandleProjPreviewScaffold:demo-app,"
                    f"4:send:0:HandleProjPreviewMerge:{proj_dir},"
                    "5:send:0:HandleProjRequestApply:bad-tok,"
                    "6:send:0:HandleProjSetExecGate:enable|imported|tok-1"
                ),
                hold_ms=5000,
                min_frames=2,
            )
            self.assertEqual(rc, 0)
            st = parse_state_map(ev)
            self.assertIn("pac.at", st["st_proj_preview_files"])
            self.assertEqual(st["st_proj_preview_status"], "preview_ready")
            self.assertEqual(st["st_proj_conflict_count"], 0)
            self.assertIs(st["st_proj_exec_gate_enabled"], False)
            self.assertEqual(st["st_proj_last_error"], "IMPORTED_DRAFT_NO_AUTO_EXEC")

            # Removing lock file triggers conflict protection inside Studio window
            (proj_dir / ".acs-studio-lock.json").unlink()
            rc2, _, _, ev2 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    f"2:send:0:HandleProjPreviewMerge:{proj_dir},"
                    "3:send:0:HandleProjSetExecGate:enable|local|tok-99,"
                    "4:send:0:HandleProjRequestApply:tok-99"
                ),
                hold_ms=5000,
                min_frames=2,
            )
            self.assertEqual(rc2, 0)
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_proj_preview_status"], "conflict")
            self.assertEqual(st2["st_proj_conflict_count"], 1)
            self.assertEqual(st2["st_proj_last_error"], "MERGE_CONFLICT_PROTECTED")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="all")
    args, rest = ap.parse_known_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestAcs19ProjectGen)
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    if _WL is not None:
        _WL.close()
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
