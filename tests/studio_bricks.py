#!/usr/bin/env python3
"""Verification suite for auto-acs-studio PLAN-003 (ACS-18A · Real Brick Preview & Page Composer).

Usage:
  python3 tests/studio_bricks.py --case packages
  python3 tests/studio_bricks.py --case lifecycle
  python3 tests/studio_bricks.py --case layout
  python3 tests/studio_bricks.py --case all
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests"))

from studio_window import WaylandHarness, parse_state_map, resolve_auto_ui_tool  # noqa: E402

LOCK_PATH = REPO_ROOT / "resources" / "bricks" / "brick-locks.json"

_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


def _copy_app_with_abs_fpacks(dst: Path) -> None:
    shutil.copytree(
        REPO_ROOT,
        dst,
        ignore=shutil.ignore_patterns(".git", "gen", "dist", "node_modules", "rust-workspace", "__pycache__"),
    )
    pac_text = (dst / "pac.at").read_text(encoding="utf-8")
    pac_text = pac_text.replace(
        "../auto-get/src/front/components",
        str(REPO_ROOT.parent / "auto-get" / "src" / "front" / "components"),
    )
    pac_text = pac_text.replace(
        "../auto-lookup/src/front/components",
        str(REPO_ROOT.parent / "auto-lookup" / "src" / "front" / "components"),
    )
    (dst / "pac.at").write_text(pac_text, encoding="utf-8")


class TestBrickPackages(unittest.TestCase):
    """V-01: Dual-package real Brick mount, source provenance & negative lock/contract failures."""

    def test_v01a_same_window_dual_package_mount_and_provenance(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerAdd:DownloadProgress,"
                "5:send:0:HandleComposerAdd:DownloadList,"
                "6:send:0:HandleComposerAdd:LookupPanel,"
                "7:send:0:HandleBrickEvent:inst-1@1|submit|download,"
                "8:send:0:HandleBrickEvent:inst-4@4|lookup_submit|apple"
            ),
            hold_ms=4000,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_lock_status"], "ok")
        self.assertIn("download_brick(download-brick@0.2.0/ns:downloads)", st["st_brick_verified_packages"])
        self.assertIn("lookup_brick(lookup-brick@0.2.0/ns:lookup)", st["st_brick_verified_packages"])
        for sym in (
            "download_brick:DownloadButton",
            "download_brick:DownloadProgress",
            "download_brick:DownloadList",
            "lookup_brick:LookupPanel",
        ):
            self.assertIn(sym, st["st_brick_verified_exports"])

        # All 4 real Bricks mounted in same window with 3 download morphologies + lookup panel
        layout = json.loads(st["st_brick_layout_json"])
        self.assertEqual(layout["schema"], "acs.studio.layout/1")
        self.assertEqual(len(layout["instances"]), 4)
        mounted_deps = {i["dep_name"] for i in layout["instances"]}
        self.assertEqual(mounted_deps, {"download_brick", "lookup_brick"})
        self.assertEqual(st["st_brick_active_subs"], 4)
        self.assertEqual(st["st_brick_total_callbacks"], 2)
        self.assertIn("inst-1:1", st["st_brick_instance_events"])
        self.assertIn("inst-4:1", st["st_brick_instance_events"])

    def test_v01b_vue_codegen_parity_with_dual_fpacks(self):
        tool = resolve_auto_ui_tool()
        with tempfile.TemporaryDirectory(prefix="acs-bricks-vue-") as td:
            tmp_app = Path(td) / "studio"
            _copy_app_with_abs_fpacks(tmp_app)
            proc = subprocess.run(
                [str(tool), "gen-vue", str(tmp_app)],
                cwd=str(tmp_app),
                capture_output=True,
                text=True,
                timeout=9,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            vue_root = tmp_app / "gen" / "front" / "vue" / "src"
            # F-03: verify every SFC imported by composer.vue & BrickInstanceView.vue exists on disk
            for rel in (
                "pages/composer.vue",
                "components/BrickInstanceView.vue",
                "components/BrickPreviewBanner.vue",
                "components/DownloadButton.vue",
                "components/DownloadProgress.vue",
                "components/DownloadList.vue",
                "components/LookupPanel.vue",
            ):
                found = list(vue_root.rglob(Path(rel).name))
                self.assertTrue(found, f"missing generated Vue SFC: {rel} under {vue_root}")

    def test_v01c_negative_missing_package_version_mismatch_and_shadow(self):
        lock_doc = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        wl = get_wayland()

        with tempfile.TemporaryDirectory(prefix="acs-bad-brick-") as td:
            td_p = Path(td)

            missing_pkg = copy.deepcopy(lock_doc)
            missing_pkg["packages"][0]["relative_path"] = "../nonexistent-fpack/components"
            p_missing = td_p / "missing_pkg.json"
            p_missing.write_text(json.dumps(missing_pkg), encoding="utf-8")

            wrong_ver = copy.deepcopy(lock_doc)
            wrong_ver["packages"][1]["version"] = "9.9.9"
            p_ver = td_p / "wrong_ver.json"
            p_ver.write_text(json.dumps(wrong_ver), encoding="utf-8")

            shadow = copy.deepcopy(lock_doc)
            shadow["packages"][1]["namespace"] = "downloads"
            p_shadow = td_p / "shadow.json"
            p_shadow.write_text(json.dumps(shadow), encoding="utf-8")

            empty_file = copy.deepcopy(lock_doc)
            empty_file["packages"][0]["exports"][0]["file"] = ""
            p_empty_file = td_p / "empty_file.json"
            p_empty_file.write_text(json.dumps(empty_file), encoding="utf-8")

            for label, lp, exp_code in [
                ("missing_package", str(p_missing), "BRICK_PACKAGE_MISSING"),
                ("wrong_version", str(p_ver), "BRICK_VERSION_MISMATCH"),
            ]:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_BRICK_LOCKS_PATH": lp},
                        script="2:send:0:HandleTab:bricks,3:send:0:HandleComposerAdd:DownloadButton",
                        hold_ms=2200,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertNotEqual(st["st_brick_lock_status"], "ok")
                    self.assertIn(exp_code, st["st_brick_lock_error"])
                    self.assertEqual(st["st_brick_active_subs"], 0, "must never substitute mockup on lock failure")
                    self.assertIn("lock verification failed", st["st_brick_layout_error"])

    def test_v01e_negative_shadow_conflict_and_empty_export_file(self):
        lock_doc = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        wl = get_wayland()

        with tempfile.TemporaryDirectory(prefix="acs-bad-brick2-") as td:
            td_p = Path(td)

            shadow = copy.deepcopy(lock_doc)
            shadow["packages"][1]["namespace"] = "downloads"
            p_shadow = td_p / "shadow.json"
            p_shadow.write_text(json.dumps(shadow), encoding="utf-8")

            empty_file = copy.deepcopy(lock_doc)
            empty_file["packages"][0]["exports"][0]["file"] = ""
            p_empty_file = td_p / "empty_file.json"
            p_empty_file.write_text(json.dumps(empty_file), encoding="utf-8")

            for label, lp, exp_code in [
                ("shadow_conflict", str(p_shadow), "BRICK_SHADOW_CONFLICT"),
                ("empty_export_file", str(p_empty_file), "BRICK_EXPORT_MISSING"),
            ]:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_BRICK_LOCKS_PATH": lp},
                        script="2:send:0:HandleTab:bricks,3:send:0:HandleComposerAdd:DownloadButton",
                        hold_ms=2200,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertNotEqual(st["st_brick_lock_status"], "ok")
                    self.assertIn(exp_code, st["st_brick_lock_error"])
                    self.assertEqual(st["st_brick_active_subs"], 0, "must never substitute mockup on lock failure")
                    self.assertIn("lock verification failed", st["st_brick_layout_error"])

    def test_v01d_negative_missing_fptaskview_fails_explicitly(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-no-fptask-") as td:
            bad_app = Path(td) / "no_fptaskview"
            _copy_app_with_abs_fpacks(bad_app)
            # Also mirror sibling packages next to bad_app so relative brick-locks.json paths resolve
            for sib in ("auto-get", "auto-lookup"):
                shutil.copytree(
                    REPO_ROOT.parent / sib / "src" / "front" / "components",
                    bad_app.parent / sib / "src" / "front" / "components",
                )
            api_file = bad_app / "src" / "back" / "api.at"
            api_src = api_file.read_text(encoding="utf-8").replace("FpTaskView", "MissingTaskView")
            api_file.write_text(api_src, encoding="utf-8")
            # Deliberately removing FpTaskView MUST fail either ACE compile/load or lock contract check
            failed_compile = False
            try:
                _, _, _, ev = wl.run_window(
                    app_root=bad_app,
                    script="2:send:0:HandleTab:bricks,3:send:0:HandleComposerAdd:DownloadList",
                    hold_ms=3000,
                    min_frames=2,
                )
            except AssertionError as exc:
                failed_compile = True
                err_txt = str(exc)
                self.assertTrue(
                    ("FpTaskView" in err_txt) or ("unknown" in err_txt.lower()) or ("compile" in err_txt.lower()),
                    f"unexpected failure reason when removing FpTaskView: {err_txt}",
                )
            if not failed_compile:
                st = parse_state_map(ev)
                self.assertEqual(st["st_brick_lock_status"], "contract_missing")
                self.assertIn("BRICK_CONTRACT_MISSING", st["st_brick_lock_error"])
                self.assertEqual(st["st_brick_active_subs"], 0)


class TestBrickLifecycle(unittest.TestCase):
    """V-02: Multi-instance isolation, 6 state switches, late-event drop & clean unmount."""

    def test_v02a_duplicate_instance_isolation(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerAdd:DownloadButton,"
                "5:send:0:HandleComposerAdd:LookupPanel,"
                "6:send:0:HandleBrickEvent:inst-1@1|submit|download,"
                "7:send:0:HandleBrickEvent:inst-1@1|submit|download,"
                "8:send:0:HandleBrickEvent:inst-3@3|lookup_source|zh-reference"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertIn("inst-1:2", st["st_brick_instance_events"])
        self.assertIn("inst-2:0", st["st_brick_instance_events"])
        self.assertIn("inst-3:1", st["st_brick_instance_events"])
        self.assertEqual(st["st_brick_active_subs"], 3)
        self.assertEqual(st["st_brick_total_callbacks"], 3)
        self.assertEqual(st["st_brick_network_writes"], 0)
        self.assertEqual(st["st_brick_business_writes"], 0)
        self.assertEqual(st["st_user_open_count"], 0)

    def test_v02b_six_state_switches_on_real_download_list(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadList,"
                "4:send:0:HandleComposerState:busy,"
                "5:send:0:HandleComposerState:failed,"
                "6:send:0:HandleComposerState:readonly,"
                "7:send:0:HandleComposerState:empty,"
                "8:send:0:HandleComposerState:full,"
                "9:send:0:HandleComposerState:compact"
            ),
            hold_ms=5000,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_state_mode"], "compact")
        self.assertEqual(st["st_brick_active_subs"], 1)
        self.assertEqual(st["st_brick_network_writes"], 0)
        self.assertEqual(st["st_brick_business_writes"], 0)

    def test_v02c_replace_and_delete_late_event_drop(self):
        wl = get_wayland()
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerReplace:DownloadProgress,"
                "5:send:0:HandleBrickEvent:inst-1@1|submit|stale_after_replace,"
                "6:send:0:HandleComposerReqDelete,"
                "7:send:0:HandleComposerConfirmDelete,"
                "8:send:0:HandleBrickEvent:inst-1@2|submit|stale_after_delete"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertEqual(st1["st_brick_stale_dropped"], 2)
        self.assertEqual(st1["st_brick_total_callbacks"], 0)
        self.assertEqual(st1["st_brick_active_subs"], 0)

    def test_v02d_close_preview_returns_to_zero_baseline(self):
        wl = get_wayland()
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadList,"
                "4:send:0:HandleComposerAdd:LookupPanel,"
                "5:send:0:HandleComposerClose,"
                "6:send:0:HandleBrickEvent:inst-1@1|select|stale_after_close,"
                "7:send:0:HandleBrickEvent:inst-2@2|lookup_submit|stale_after_close"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertEqual(st2["st_brick_stale_dropped"], 2)
        self.assertEqual(st2["st_brick_total_callbacks"], 0)
        self.assertEqual(st2["st_brick_active_subs"], 0, "closing preview must return subscriptions to 0 baseline")
        self.assertEqual(st2["st_brick_network_writes"], 0)
        self.assertEqual(st2["st_brick_business_writes"], 0)


class TestBrickLayout(unittest.TestCase):
    """V-03: Keyboard-only layout, slot rejection preserving instance, reorder preserving bindings & undo."""

    def test_v03a_keyboard_reorder_binding_preservation_and_delete_warning(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerAdd:DownloadList,"
                "5:send:0:HandleComposerSetBinding:inst-2|downloads.completed->file-reveal.target,"
                "6:send:0:HandleComposerMoveUp,"
                "7:send:0:HandleComposerReqDelete"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_layout_order"], "inst-2@main,inst-1@toolbar")
        self.assertEqual(st["st_brick_bindings_summary"], "inst-2=downloads.completed->file-reveal.target")
        self.assertIn("downloads.completed->file-reveal.target", st["st_brick_delete_warning"])
        self.assertEqual(st["st_brick_active_subs"], 2)

    def test_v03b_delete_undo_rebinds_without_double_subscription(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerSetBinding:inst-1|btn.submit->downloads.submit,"
                "5:send:0:HandleComposerReqDelete,"
                "6:send:0:HandleComposerConfirmDelete,"
                "7:send:0:HandleComposerUndo,"
                "8:send:0:HandleBrickEvent:inst-1@1|submit|old_gen_must_drop,"
                "9:send:0:HandleBrickEvent:inst-1@2|submit|fresh_gen_fires_once"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_active_subs"], 1)
        self.assertEqual(st["st_brick_stale_dropped"], 1)
        self.assertEqual(st["st_brick_total_callbacks"], 1)
        self.assertEqual(st["st_brick_instance_events"], "inst-1:1")
        self.assertEqual(st["st_brick_bindings_summary"], "inst-1=btn.submit->downloads.submit")

    def test_v02e_per_instance_download_list_isolation_in_rendered_frames(self):
        """F-02: switching inst-2 to empty must NOT wipe inst-1's rendered DownloadList tasks."""
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "3:send:0:HandleTab:bricks,"
                "5:send:0:HandleComposerAdd:DownloadList,"
                "7:send:0:HandleComposerAdd:DownloadList,"
                "9:send:0:HandleComposerState:empty"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        layout = json.loads(st["st_brick_layout_json"])
        self.assertEqual([i["state_mode"] for i in layout["instances"]], ["compact", "empty"])
        frames = ev.get("frames") or []
        self.assertTrue(frames, f"expected rendered frames in evidence; keys={list(ev.keys())}")
        last_labels = frames[-1].get("labels") or []
        self.assertIn("autoos-fonts-0.6.0.tar.zst", last_labels, "inst-1 tasks must remain rendered when inst-2 switches to empty")
        self.assertEqual(
            last_labels.count("No simulated download tasks (empty state)"),
            1,
            "only inst-2 should show empty state, never inst-1",
        )

    def test_v03d_real_pointer_clicks_on_download_bricks_and_composer(self):
        """F-01: real clickmsg on rendered DownloadButton, DownloadList, and ComposerPage MoveUp dispatches to App."""
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:DownloadButton,"
                "4:send:0:HandleComposerAdd:DownloadList,"
                "12:clickmsg:0:HandleRealDlSubmit,"
                "14:clickmsg:0:HandleRealDlSelect,"
                "16:clickmsg:0:HandleComposerMoveUp"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_active_subs"], 2)
        self.assertEqual(st["st_brick_total_callbacks"], 2)
        self.assertIn("inst-1:1", st["st_brick_instance_events"])
        self.assertIn("inst-2:1", st["st_brick_instance_events"])
        self.assertEqual(st["st_brick_layout_order"], "inst-2@main,inst-1@toolbar")
        self.assertEqual(st["st_brick_network_writes"], 0)
        self.assertEqual(st["st_brick_business_writes"], 0)

    def test_v03f_legacy_fp_download_aliases_receive_live_callbacks(self):
        """ACS-15 compat: legacy FpDownloadButton/FpDownloadList draft IDs still receive live callbacks."""
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:FpDownloadButton,"
                "4:send:0:HandleComposerAdd:FpDownloadList,"
                "12:clickmsg:0:HandleRealDlSubmit,"
                "14:clickmsg:0:HandleRealDlSelect"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_active_subs"], 2)
        self.assertEqual(st["st_brick_total_callbacks"], 2)
        self.assertIn("inst-1:1", st["st_brick_instance_events"])
        self.assertIn("inst-2:1", st["st_brick_instance_events"])

    def test_v03e_real_pointer_clicks_on_lookup_brick_and_undo(self):
        """F-01: real clickmsg on rendered LookupPanel controls and ComposerPage Undo dispatches to App."""
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:LookupPanel,"
                "11:clickmsg:0:HandleRealLkSource,"
                "13:clickmsg:0:HandleRealLkCopy,"
                "15:clickmsg:0:HandleComposerUndo"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        # 2 real LookupPanel clickmsg callbacks fired before Undo restored empty canvas!
        self.assertEqual(st["st_brick_total_callbacks"], 2)
        self.assertEqual(st["st_brick_active_subs"], 0)
        self.assertEqual(st["st_brick_network_writes"], 0)
        self.assertEqual(st["st_brick_business_writes"], 0)

    def test_v03g_legacy_fp_lookup_panel_draft_receives_real_callbacks(self):
        """ACS-15 compat: legacy FpLookupPanel draft IDs still receive live pointer callbacks."""
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:FpLookupPanel,"
                "11:clickmsg:0:HandleRealLkSource,"
                "13:clickmsg:0:HandleRealLkCopy"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_active_subs"], 1)
        self.assertEqual(st["st_brick_total_callbacks"], 2)
        self.assertIn("inst-1:2", st["st_brick_instance_events"])

    def test_v03c_narrow_window_focus_cycle_and_slot_rejection_preserves_instance(self):
        wl = get_wayland()
        _, _, _, ev_err = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:ToggleLayout,"
                "4:send:0:HandleComposerAdd:DownloadList,"
                "5:send:0:HandleComposerAdd:LookupPanel,"
                "6:send:0:HandleComposerPrev,"
                "7:send:0:HandleComposerMoveSlot:toolbar"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st_e = parse_state_map(ev_err)
        self.assertIs(st_e["st_narrow_mode"], True)
        self.assertEqual(st_e["st_brick_selected_id"], "inst-1")
        self.assertIn("cannot fit in toolbar", st_e["st_brick_layout_error"])
        self.assertEqual(
            st_e["st_brick_layout_order"],
            "inst-1@main,inst-2@sidebar",
            "rejected slot move must not swallow original instance",
        )


CASE_MAP = {
    "packages": [TestBrickPackages],
    "lifecycle": [TestBrickLifecycle],
    "layout": [TestBrickLayout],
    "all": [TestBrickPackages, TestBrickLifecycle, TestBrickLayout],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run auto-acs-studio PLAN-003 verification suite.")
    parser.add_argument("--case", choices=tuple(CASE_MAP.keys()), default="all")
    args = parser.parse_args(argv)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in CASE_MAP[args.case]:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    timings: list[tuple[str, float, str]] = []
    t0 = time.perf_counter()

    class TimedResult(unittest.TextTestResult):
        def startTest(self, test):
            self._t0 = time.perf_counter()
            super().startTest(test)

        def addSuccess(self, test):
            timings.append((test.id(), time.perf_counter() - self._t0, "PASS"))
            super().addSuccess(test)

        def addFailure(self, test, err):
            timings.append((test.id(), time.perf_counter() - self._t0, "FAIL"))
            super().addFailure(test, err)

        def addError(self, test, err):
            timings.append((test.id(), time.perf_counter() - self._t0, "ERROR"))
            super().addError(test, err)

    runner = unittest.TextTestRunner(verbosity=2, resultclass=TimedResult)
    try:
        result = runner.run(suite)
    finally:
        if _WL is not None:
            _WL.close()

    total = time.perf_counter() - t0
    print("\n--- Per-case timing summary (<=10.000s gate) ---")
    overruns = 0
    for tid, dur, status in timings:
        flag = "OVERRUN" if dur > 10.0 else "OK"
        if dur > 10.0:
            overruns += 1
        print(f"  {status:5s} {dur:7.4f}s [{flag}] {tid}")
    print(f"Total ({args.case}): {total:.4f}s, executed={len(timings)}, overruns={overruns}")
    return 0 if (result.wasSuccessful() and overruns == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
