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
        "catalog_version": "0.6.0-rc2",
        "target": {"platform": "linux/arm64", "host": "ace-desktop"},
        "sample_contract_id": "acs-studio-samples-v0.6",
        "required_permissions": ["downloads.write", "files.reveal"],
        "layout": {
            "instances": [
                {
                    "instance_id": "inst-1",
                    "capability_key": "downloads",
                    "brick_id": "DownloadButton",
                    "dep_name": "download_brick",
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

            wl_gen = WaylandHarness()
            try:
                rc, _, _, ev = wl_gen.run_window(
                    app_root=proj_dir,
                    script="2:send:0:HandleBump",
                    hold_ms=3500,
                    min_frames=2,
                )
            finally:
                wl_gen.close()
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
                    "4:send:0:HandleFlowTemplate:download_to_reveal,"
                    "6:send:0:HandleProjPreviewScaffold:demo-app,"
                    "8:send:0:HandleProjRequestApply:bad-tok,"
                    "10:send:0:HandleProjSetExecGate:enable|imported|tok-1,"
                    f"12:send:0:HandleProjPreviewMerge:{proj_dir}"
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
            self.assertEqual(st["st_proj_origin"], "imported")

            # Removing lock file triggers conflict protection inside Studio window
            (proj_dir / ".acs-studio-lock.json").unlink()
            rc2, _, _, ev2 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    f"4:send:0:HandleProjPreviewMerge:{proj_dir},"
                    "10:send:0:HandleProjSetExecGate:enable|local|tok-99,"
                    "12:send:0:HandleProjRequestApply:tok-99"
                ),
                hold_ms=5000,
                min_frames=2,
            )
            self.assertEqual(rc2, 0)
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_proj_preview_status"], "conflict")
            self.assertEqual(st2["st_proj_conflict_count"], 1)
            self.assertEqual(st2["st_proj_last_error"], "MERGE_CONFLICT_PROTECTED")

            # Adversarial Studio window checks: empty lock file, bogus gate cmd, bad app name
            (proj_dir / ".acs-studio-lock.json").write_text("", encoding="utf-8")
            rc3, _, _, ev3 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "4:send:0:HandleProjPreviewScaffold:BAD_NAME|INJECT,"
                    "6:send:0:HandleProjSetExecGate:BOGUS_CMD|local|tok-2,"
                    f"8:send:0:HandleProjPreviewMerge:{proj_dir}"
                ),
                hold_ms=5000,
                min_frames=2,
            )
            self.assertEqual(rc3, 0)
            st3 = parse_state_map(ev3)
            self.assertEqual(st3["st_proj_preview_status"], "conflict")
            self.assertIs(st3["st_proj_exec_gate_enabled"], False)
            self.assertEqual(st3["st_proj_last_error"], "MERGE_CONFLICT_PROTECTED")

            # Imported draft permanently locks origin=imported (cannot re-escalate to local)
            rc4, _, _, ev4 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    f"4:send:0:HandleDraftImport:{draft_path},"
                    "10:send:0:HandleProjSetExecGate:enable|local|tok-imp,"
                    "12:send:0:HandleProjRequestApply:tok-imp"
                ),
                hold_ms=5000,
                min_frames=2,
            )
            self.assertEqual(rc4, 0)
            st4 = parse_state_map(ev4)
            self.assertEqual(st4["st_proj_origin"], "imported")
            self.assertIs(st4["st_proj_exec_gate_enabled"], False)
            self.assertEqual(st4["st_proj_last_error"], "IMPORTED_DRAFT_NO_AUTO_EXEC")

    def test_v07_adversarial_hardening_probes(self):
        from concurrent.futures import ThreadPoolExecutor

        with tempfile.TemporaryDirectory(prefix="acs19-v07-") as td:
            tdp = Path(td)
            ledger = tdp / "ledger.json"

            # 1. Unicode-escaped secret & inherited_grant & \x0b line-separator injection blocked
            p_uni = tdp / "uni.json"
            raw_v1 = json.dumps(sample_draft_v1())
            p_uni.write_text(raw_v1[:-1] + r',"\\u0074oken":"x"}'.replace("\\\\", "\\"), encoding="utf-8")
            r_uni = run_engine("scaffold-preview", "--draft", str(p_uni), "--app-name", "uni-app", "--target-dir", str(tdp / "u1"))
            self.assertFalse(r_uni["ok"])
            self.assertEqual(r_uni["error_code"], "DRAFT_SECURITY_REJECTED")

            p_grant = tdp / "grant.json"
            p_grant.write_text(raw_v1[:-1] + r',"\u0069nherited_grant":"admin"}', encoding="utf-8")
            r_g = run_engine("scaffold-preview", "--draft", str(p_grant), "--app-name", "g-app", "--target-dir", str(tdp / "u2"))
            self.assertFalse(r_g["ok"])
            self.assertEqual(r_g["error_code"], "INHERITED_GRANT_FORBIDDEN")

            # 2. Parent symlink escape on target_dir & ledger rejected
            outside = tdp / "outside"
            outside.mkdir()
            link_parent = tdp / "link_parent"
            os.symlink(outside, link_parent)
            d1 = tdp / "d1.json"
            d1.write_text(raw_v1, encoding="utf-8")
            r_sym = run_engine("scaffold-preview", "--draft", str(d1), "--app-name", "esc-app", "--target-dir", str(link_parent / "app"))
            self.assertFalse(r_sym["ok"])
            self.assertEqual(r_sym["error_code"], "SYMLINK_REJECTED")

            # 3. 8-way concurrent double-spend on one-time confirmation -> strictly 1 succeeds!
            # Also test topological DAG order (n2 listed before n1, edge n1 -> n2 -> executes n1 then n2!)
            d_rev = sample_draft_v1()
            d_rev["flow"]["nodes"] = list(reversed(d_rev["flow"]["nodes"]))
            p_rev = tdp / "d_rev.json"
            p_rev.write_text(json.dumps(d_rev), encoding="utf-8")
            probe = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "race-u", "--draft", str(p_rev), "--enable-real-exec", "--confirm-digest", "0" * 64)
            pdig = probe["expected_plan_digest"]
            c_race = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "real_exec", "--caller", "race-u", "--target", "session-sandbox", "--plan-digest", pdig, "--scopes", "downloads.write,files.reveal")

            with ThreadPoolExecutor(max_workers=8) as ex:
                futs = [
                    ex.submit(run_engine, "exec-gate", "--ledger", str(ledger), "--caller", "race-u", "--draft", str(p_rev), "--enable-real-exec", "--confirm-digest", c_race["confirm_digest"])
                    for _ in range(8)
                ]
                results = [f.result() for f in futs]
            ok_results = [r for r in results if r["ok"]]
            self.assertEqual(len(ok_results), 1, f"expected strictly 1 winner, got {len(ok_results)}")
            self.assertEqual([t["node_id"] for t in ok_results[0]["trace"]], ["n1", "n2"])

            # 4. --cancel-at-step 0 executes 0 steps
            c_z = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "real_exec", "--caller", "race-u", "--target", "session-sandbox", "--plan-digest", pdig, "--scopes", "downloads.write,files.reveal")
            r_z = run_engine("exec-gate", "--ledger", str(ledger), "--caller", "race-u", "--draft", str(p_rev), "--enable-real-exec", "--confirm-digest", c_z["confirm_digest"], "--cancel-at-step", "0")
            self.assertFalse(r_z["ok"])
            self.assertEqual(r_z["steps_executed"], 0)

            # 5. CRLF byte-for-byte preservation + cross-caller rollback refusal + absolute path unlink refusal + post-scaffold clean rollback
            proj = tdp / "crlf-app"
            ps = run_engine("scaffold-preview", "--draft", str(d1), "--app-name", "crlf-app", "--target-dir", str(proj))
            cs = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "alice", "--target", str(proj), "--plan-digest", ps["plan_digest"])
            ap_s = run_engine("apply", "--ledger", str(ledger), "--mode", "scaffold", "--caller", "alice", "--draft", str(d1), "--target-dir", str(proj), "--app-name", "crlf-app", "--confirm-digest", cs["confirm_digest"])
            self.assertTrue(ap_s["ok"])

            # Cross-caller rollback refused
            rb_mallory = run_engine("rollback", "--caller", "mallory", "--target-dir", str(proj), "--tx-id", ap_s["tx_id"])
            self.assertFalse(rb_mallory["ok"])
            self.assertEqual(rb_mallory["error_code"], "ROLLBACK_CALLER_MISMATCH")

            # Add CRLF user header outside markers, merge v2, verify CRLF preserved byte-for-byte
            d2 = tdp / "d2.json"
            d2.write_text(json.dumps(sample_draft_v2_with_lookup()), encoding="utf-8")
            store_p = proj / "src/front/store.at"
            crlf_orig = b"// USER CRLF LINE 1\r\n// USER CRLF LINE 2\r\n" + store_p.read_bytes()
            store_p.write_bytes(crlf_orig)
            pm = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj))
            cm = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "merge", "--caller", "alice", "--target", str(proj), "--plan-digest", pm["plan_digest"])
            am = run_engine("apply", "--ledger", str(ledger), "--mode", "merge", "--caller", "alice", "--draft", str(d2), "--target-dir", str(proj), "--confirm-digest", cm["confirm_digest"])
            self.assertTrue(am["ok"])
            self.assertTrue(store_p.read_bytes().startswith(b"// USER CRLF LINE 1\r\n// USER CRLF LINE 2\r\n"))

            # Rollback merge restores exact CRLF bytes
            rb_m = run_engine("rollback", "--caller", "alice", "--target-dir", str(proj), "--tx-id", am["tx_id"])
            self.assertTrue(rb_m["ok"])
            self.assertEqual(store_p.read_bytes(), crlf_orig)

            # Tamper scaffold manifest with absolute outside path -> refused & outside file survives
            victim = tdp / "OUTSIDE_VICTIM.txt"
            victim.write_text("do not delete", encoding="utf-8")
            man_p = proj / ".acs-backup" / ap_s["tx_id"] / "manifest.json"
            man_doc = json.loads(man_p.read_text(encoding="utf-8"))
            man_doc["created"].append(str(victim))
            man_p.write_text(json.dumps(man_doc), encoding="utf-8")
            rb_abs = run_engine("rollback", "--caller", "alice", "--target-dir", str(proj), "--tx-id", ap_s["tx_id"])
            self.assertFalse(rb_abs["ok"])
            self.assertEqual(rb_abs["error_code"], "BACKUP_PATH_HAZARD")
            self.assertTrue(victim.exists())

            # R2-1: "." path in manifest cleanly rejected (no IndexError)
            man_doc["created"] = ["."]
            man_p.write_text(json.dumps(man_doc), encoding="utf-8")
            rb_dot = run_engine("rollback", "--caller", "alice", "--target-dir", str(proj), "--tx-id", ap_s["tx_id"])
            self.assertFalse(rb_dot["ok"])
            self.assertEqual(rb_dot["error_code"], "BACKUP_PATH_HAZARD")

            # R2-2: Read-only subdir mid-apply cleanly returns APPLY_WRITE_FAILED + rolled_back=True without wedging lockfile
            front_dir = proj / "src/front"
            pm2 = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj))
            cm2 = run_engine("issue-confirm", "--ledger", str(ledger), "--mode", "merge", "--caller", "alice", "--target", str(proj), "--plan-digest", pm2["plan_digest"])
            os.chmod(front_dir, 0o555)
            try:
                ap_ro = run_engine("apply", "--ledger", str(ledger), "--mode", "merge", "--caller", "alice", "--draft", str(d2), "--target-dir", str(proj), "--confirm-digest", cm2["confirm_digest"])
            finally:
                os.chmod(front_dir, 0o755)
            self.assertFalse(ap_ro["ok"])
            self.assertEqual(ap_ro["error_code"], "APPLY_WRITE_FAILED")
            self.assertIs(ap_ro["rolled_back"], True)
            # Subsequent merge-preview must still have zero conflicts!
            pm_after = run_engine("merge-preview", "--draft", str(d2), "--target-dir", str(proj))
            self.assertTrue(pm_after["ok"] and not pm_after["has_conflicts"], pm_after)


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
