#!/usr/bin/env python3
"""Verification suite for auto-acs-studio PLAN-001 (ACS-17A · Independent AutoUI App & Offline Gallery).

Runs real AutoUI native ACE windows inside an isolated headless Weston Wayland session
(`auto-ui-tool --internal-vm-exec-ace`) and verifies Vue generation parity (`auto-ui-tool gen-vue`).

Usage:
  python3 tests/studio_window.py --case boot
  python3 tests/studio_window.py --case gallery
  python3 tests/studio_window.py --case navigation
  python3 tests/studio_window.py --case all
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent


def resolve_auto_ui_tool() -> Path:
    env_bin = os.environ.get("AUTO_UI_TOOL_BIN") or os.environ.get("AUTO_UI_ACE_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        REPO_ROOT.parent / "auto-ui" / "target" / "debug" / "auto-ui-tool",
        Path("/home/zpm/autostack/auto-ui/target/debug/auto-ui-tool"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError("auto-ui-tool not found; set AUTO_UI_TOOL_BIN")


def parse_state_map(ev: dict) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("evidence missing sessions")
    pkg_states = sessions[0].get("package_states") or []
    if not pkg_states:
        raise AssertionError("evidence missing package_states[0]")
    raw = pkg_states[0]
    if isinstance(raw, dict):
        return dict(raw)
    return {k: v for k, v in raw}


class WaylandHarness:
    """Shared isolated headless Weston Wayland compositor for fast native ACE window tests."""

    def __init__(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="acs-studio-wl-"))
        os.chmod(self.tmp_dir, 0o700)
        self.socket = f"wayland-acs-{os.getpid()}"
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(self.tmp_dir)
        self.proc = subprocess.Popen(
            ["weston", "--backend=headless", f"--socket={self.socket}", "--no-config"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        sock_path = self.tmp_dir / self.socket
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if sock_path.exists():
                break
            if self.proc.poll() is not None:
                out = self.proc.stdout.read().decode("utf-8", errors="replace") if self.proc.stdout else ""
                raise RuntimeError(f"weston exited early ({self.proc.returncode}): {out}")
            time.sleep(0.02)
        if not sock_path.exists():
            self.close()
            raise RuntimeError("weston headless socket did not appear")

    def run_window(
        self,
        *,
        app_root: Path,
        script: str = "",
        env_extra: dict[str, str] | None = None,
        hold_ms: int = 3000,
        min_frames: int = 2,
    ) -> tuple[int, str, str, dict]:
        tool = resolve_auto_ui_tool()
        ev_dir = Path(tempfile.mkdtemp(prefix="acs-ev-", dir=str(self.tmp_dir)))
        ev_path = ev_dir / "evidence.json"
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(self.tmp_dir)
        env["WAYLAND_DISPLAY"] = self.socket
        env["AUTO_UI_ENGINE"] = "ace"
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = "20"
        env["ICED_BACKEND"] = "tiny-skia"
        # Offline isolation: clear proxy/service daemon env keys so zero business daemons are contacted
        for k in ("AUTO_GET_DAEMON", "NOTES_DAEMON", "WORK_ITEMS_DAEMON", "http_proxy", "https_proxy"):
            env.pop(k, None)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)
        if env_extra:
            env.update(env_extra)

        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(app_root / "src" / "front" / "app.at")],
            cwd=str(app_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0 or not ev_path.is_file():
            raise AssertionError(
                f"ACE window failed (rc={proc.returncode})\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        ev = json.loads(ev_path.read_text(encoding="utf-8"))
        return proc.returncode, proc.stdout, proc.stderr, ev

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)


_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


def _copy_clean_install_bundle(dst: Path) -> Path:
    """Create a clean install directory with NO docs/, NO prototypes/, NO tests/."""
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "pac.at", dst / "pac.at")
    shutil.copytree(REPO_ROOT / "src", dst / "src")
    shutil.copytree(REPO_ROOT / "vendor", dst / "vendor")
    shutil.copytree(REPO_ROOT / "resources", dst / "resources")
    # Mirror sibling locked FeaturePack component packages next to clean_root
    for sib in ("auto-get", "auto-lookup"):
        src_comp = REPO_ROOT.parent / sib / "src" / "front" / "components"
        dst_comp = dst.parent / sib / "src" / "front" / "components"
        if src_comp.is_dir() and not dst_comp.exists():
            shutil.copytree(src_comp, dst_comp)
    return dst


class TestStudioBoot(unittest.TestCase):
    """V-01: Clean install bundle, offline boot, pac metadata, theme toggle, restart, zero daemons, Vue parity."""

    def test_v01a_clean_offline_boot_theme_and_restart(self):
        # 1. Verify pac.at identity & zero business daemon
        pac = (REPO_ROOT / "pac.at").read_text(encoding="utf-8")
        self.assertIn('name: "acs-studio"', pac)
        self.assertIn('title: "ACS Studio"', pac)
        self.assertIn('title_zh: "ACS Studio"', pac)
        self.assertIn('category: "system"', pac)
        self.assertIn('desktop: "true"', pac)
        self.assertIn("front_port: 17860", pac)
        self.assertIn("back_port: 17861", pac)
        self.assertNotIn("daemon:", pac, "ACS Studio must NOT declare business daemons")

        # 2. Clean install environment without docs/ or design prototypes
        with tempfile.TemporaryDirectory(prefix="acs-clean-bundle-") as td:
            clean_root = _copy_clean_install_bundle(Path(td) / "acs-studio")
            self.assertFalse((clean_root / "docs").exists())

            # Boot #1: offline boot + theme toggle
            wl = get_wayland()
            _, _, _, ev1 = wl.run_window(
                app_root=clean_root,
                script="3:send:0:ToggleDark",
                hold_ms=2500,
                min_frames=2,
            )
            st1 = parse_state_map(ev1)
            self.assertEqual(st1["st_catalog_status"], "ok")
            self.assertEqual(st1["st_catalog_version"], "0.6.0-rc2")
            self.assertEqual(st1["st_catalog_source"], "bundled")
            self.assertEqual(st1["theme_name"], "Auto")
            self.assertIs(st1["dark_mode"], False, "ToggleDark should switch dark_mode to False")
            self.assertEqual(st1["st_total_count"], 21)
            self.assertEqual(st1["st_user_open_count"], 0)

            # Boot #2: clean restart restores default dark theme & bundled catalog
            _, _, _, ev2 = wl.run_window(app_root=clean_root, hold_ms=2500, min_frames=2)
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_catalog_status"], "ok")
            self.assertIs(st2["dark_mode"], True)
            self.assertEqual(st2["st_total_count"], 21)
            self.assertEqual(st2["st_user_open_count"], 0)

    def test_v01b_clean_bundle_vue_codegen_parity(self):
        with tempfile.TemporaryDirectory(prefix="acs-clean-vue-") as td:
            clean_root = _copy_clean_install_bundle(Path(td) / "acs-studio")
            tool = resolve_auto_ui_tool()
            gen_proc = subprocess.run(
                [str(tool), "gen-vue", str(clean_root)],
                cwd=str(clean_root),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(gen_proc.returncode, 0, gen_proc.stdout + gen_proc.stderr)
            self.assertTrue((clean_root / "gen" / "front" / "vue" / "src" / "stores" / "useStudioStore.ts").is_file())


class TestStudioGallery(unittest.TestCase):
    """V-02: Two catalog lengths, exact key parity, search (action/legacy/interface), platform switch, narrow & keyboard."""

    def test_v02a_dual_length_key_parity(self):
        snap_rc2 = json.loads(
            (REPO_ROOT / "resources/catalog/v0.6.0-rc2/acs-catalog.public.json").read_text(encoding="utf-8")
        )
        snap_rc1 = json.loads(
            (REPO_ROOT / "resources/catalog/v0.6.0-rc1/acs-catalog.public.json").read_text(encoding="utf-8")
        )
        snap05 = json.loads(
            (REPO_ROOT / "resources/catalog/v0.5.0/acs-catalog.public.json").read_text(encoding="utf-8")
        )
        exp_keys_rc2 = sorted(c["capability_key"] for c in snap_rc2["capabilities"])
        exp_keys_rc1 = sorted(c["capability_key"] for c in snap_rc1["capabilities"])
        exp_keys_05 = sorted(c["capability_key"] for c in snap05["capabilities"])
        wl = get_wayland()

        _, _, _, ev_rc2 = wl.run_window(app_root=REPO_ROOT, hold_ms=3000, min_frames=2)
        st_rc2 = parse_state_map(ev_rc2)
        self.assertEqual(st_rc2["st_catalog_version"], "0.6.0-rc2")
        self.assertEqual(st_rc2["st_visible_keys"].split(","), exp_keys_rc2)

        _, _, _, ev_rc1 = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleLoadVersion:0.6.0-rc1",
            hold_ms=3000,
            min_frames=2,
        )
        st_rc1 = parse_state_map(ev_rc1)
        self.assertEqual(st_rc1["st_catalog_version"], "0.6.0-rc1")
        self.assertEqual(st_rc1["st_visible_keys"].split(","), exp_keys_rc1)

        _, _, _, ev_05 = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleLoadVersion:0.5.0",
            hold_ms=3000,
            min_frames=2,
        )
        st_05 = parse_state_map(ev_05)
        self.assertEqual(st_05["st_catalog_version"], "0.5.0")
        self.assertEqual(st_05["st_visible_keys"].split(","), exp_keys_05)

    def test_v02b_search_action_legacy_and_interface(self):
        wl = get_wayland()

        _, _, _, ev_clip = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleSearch:复制粘贴,7:send:0:KeyEnter",
            hold_ms=3500,
            min_frames=2,
        )
        st_clip = parse_state_map(ev_clip)
        self.assertEqual(st_clip["st_visible_keys"], "clipboard")
        self.assertEqual(st_clip["st_selected_key"], "clipboard")
        self.assertEqual(st_clip["st_sel_app_id"], "")

        _, _, _, ev_todo = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleSearch:todo,7:send:0:KeyEnter",
            hold_ms=3500,
            min_frames=2,
        )
        st_todo = parse_state_map(ev_todo)
        self.assertEqual(st_todo["st_visible_keys"], "work-items")
        self.assertEqual(st_todo["st_selected_key"], "work-items")

        _, _, _, ev_iface = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleSearch:autoos.clipboard/1,7:send:0:KeyEnter",
            hold_ms=3500,
            min_frames=2,
        )
        st_iface = parse_state_map(ev_iface)
        self.assertEqual(st_iface["st_visible_keys"], "clipboard")
        self.assertEqual(st_iface["st_selected_key"], "clipboard")

    def test_v02d_all_categories_and_managed_platform_round_trip(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleCategory:files,"
                "3:send:0:HandleCategory:language,"
                "4:send:0:HandleCategory:all,"
                "5:send:0:HandleOverlayPacket:downloads|installed|permitted|healthy|fresh,"
                "6:send:0:HandleNavPacket:1|downloads|detail|settings,"
                "7:send:0:HandlePlatform:windows/amd64,"
                "8:send:0:HandlePlatform:linux/arm64"
            ),
            hold_ms=4000,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_selected_platform"], "linux/arm64")
        self.assertEqual(st["st_selected_key"], "downloads")
        self.assertEqual(st["st_sel_local_installed"], "installed")
        self.assertEqual(st["st_sel_local_permitted"], "permitted")
        self.assertEqual(st["st_sel_local_health"], "healthy")

    def test_v02c_platform_switch_narrow_and_keyboard_restore(self):
        snap06 = json.loads(
            (REPO_ROOT / "resources/catalog/v0.6.0-rc2/acs-catalog.public.json").read_text(encoding="utf-8")
        )
        exp_keys_06 = sorted(c["capability_key"] for c in snap06["capabilities"])
        wl = get_wayland()

        _, _, _, ev_plat = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "4:send:0:HandlePlatform:windows/amd64,"
                "6:send:0:ToggleLayout,"
                "7:send:0:KeyNext,"
                "8:send:0:KeyNext,"
                "9:send:0:KeyEnter,"
                "10:send:0:KeyBack"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st_plat = parse_state_map(ev_plat)
        self.assertEqual(st_plat["st_selected_platform"], "windows/amd64")
        self.assertIs(st_plat["st_narrow_mode"], True)
        self.assertEqual(st_plat["st_active_view"], "gallery")
        self.assertEqual(st_plat["st_focus_index"], 2)
        self.assertEqual(st_plat["st_saved_scroll"], 128)
        self.assertEqual(st_plat["st_selected_key"], exp_keys_06[2])
        self.assertEqual(st_plat["st_sel_local_installed"], "unknown")
        self.assertEqual(st_plat["st_user_open_count"], 0)


class TestStudioNavigation(unittest.TestCase):
    """V-03: Standalone vs managed activation, duplicate req_seq, unknown key, draft preservation, error catalogs."""

    def test_v03a_managed_activation_dedup_and_draft_preservation(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "3:send:0:HandleDraft:unsaved-composer-draft-42,"
                "5:send:0:HandleOverlayPacket:downloads|installed|permitted|healthy|fresh,"
                "7:send:0:HandleNavPacket:100|downloads|guides|settings,"
                "9:send:0:HandleNavPacket:100|notes|detail|settings"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_host_mode"], "managed")
        self.assertEqual(st["st_selected_key"], "downloads")
        self.assertEqual(st["st_detail_tab"], "guides")
        self.assertEqual(st["st_last_req_seq"], 100)
        self.assertIn("Duplicate request ignored", st["st_nav_notice"])
        self.assertEqual(st["st_sel_local_installed"], "installed")
        self.assertEqual(st["st_sel_local_permitted"], "permitted")
        self.assertEqual(st["st_sel_local_health"], "healthy")
        self.assertIs(st["st_draft_dirty"], True)
        self.assertEqual(st["st_draft_summary"], "unsaved-composer-draft-42")
        self.assertEqual(st["st_user_open_count"], 0)

    def test_v03d_legacy_launch_and_invalid_keys(self):
        wl = get_wayland()
        _, _, _, ev_leg = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleNavPacket:0|||legacy-launcher",
            hold_ms=2500,
            min_frames=2,
        )
        st_leg = parse_state_map(ev_leg)
        self.assertEqual(st_leg["st_active_view"], "gallery")
        self.assertEqual(st_leg["st_unknown_key_banner"], "")
        self.assertIn("legacy launch", st_leg["st_nav_notice"])

        _, _, _, ev_bad = wl.run_window(
            app_root=REPO_ROOT,
            script="4:send:0:HandleNavPacket:11|../bad|detail|settings",
            hold_ms=2500,
            min_frames=2,
        )
        st_bad = parse_state_map(ev_bad)
        self.assertEqual(st_bad["st_active_view"], "gallery")
        self.assertIn("Invalid capability key rejected", st_bad["st_unknown_key_banner"])

    def test_v03b_stale_overlay_and_unknown_key_preserve_draft(self):
        wl = get_wayland()
        _, _, _, ev_unk = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "3:send:0:HandleDraft:keep-my-draft,"
                "5:send:0:HandleOverlayPacket:notes|installed|permitted|healthy|stale,"
                "7:send:0:HandleNavPacket:1|notes|detail|managed-desktop,"
                "9:send:0:HandleNavPacket:2|missing-cap-v99|detail|managed-desktop"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st_unk = parse_state_map(ev_unk)
        self.assertEqual(st_unk["st_sel_local_installed"], "待检查")
        self.assertEqual(st_unk["st_active_view"], "gallery")
        self.assertIn("missing-cap-v99", st_unk["st_unknown_key_banner"])
        self.assertIs(st_unk["st_draft_dirty"], True)
        self.assertEqual(st_unk["st_draft_summary"], "keep-my-draft")
        self.assertEqual(st_unk["st_user_open_count"], 0)

    def test_v03c_corrupted_empty_missing_and_version_mismatch_catalogs_never_fallback(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-bad-cat-") as td:
            td_path = Path(td)
            cases = [
                ("missing", td_path / "does-not-exist.json", "missing", "CATALOG_MISSING"),
                ("empty", td_path / "empty.json", "empty", "CATALOG_EMPTY"),
                ("corrupted", td_path / "corrupted.json", "corrupted", "CATALOG_CORRUPTED"),
                (
                    "version_mismatch",
                    REPO_ROOT / "resources/catalog/v0.5.0/acs-catalog.public.json",
                    "version_mismatch",
                    "CATALOG_VERSION_MISMATCH",
                ),
            ]
            (td_path / "empty.json").write_text("", encoding="utf-8")
            (td_path / "corrupted.json").write_text("{not-valid-json", encoding="utf-8")

            for label, cat_path, exp_status, exp_code in cases:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_CATALOG_PATH": str(cat_path)},
                        hold_ms=2500,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertEqual(st["st_catalog_status"], exp_status)
                    self.assertEqual(st["st_catalog_error_code"], exp_code)
                    self.assertEqual(st["st_total_count"], 0, "must never fall back to prototype samples")
                    self.assertEqual(st["st_visible_count"], 0)

    def test_v03e_structural_malformed_and_traversal_rejected_without_crash(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-struct-bad-") as td:
            td_path = Path(td)
            (td_path / "missing_caps.json").write_text(
                json.dumps({"schema": "acs.catalog.public/1", "release": {"version": "0.6.0-rc2"}, "records": []}),
                encoding="utf-8",
            )
            (td_path / "non_array_caps.json").write_text(
                json.dumps({"schema": "acs.catalog.public/1", "release": {"version": "0.6.0-rc2"}, "capabilities": "bad", "records": []}),
                encoding="utf-8",
            )
            (td_path / "missing_release.json").write_text(
                json.dumps({"schema": "acs.catalog.public/1", "capabilities": [], "records": []}),
                encoding="utf-8",
            )
            cases = [
                ("missing_caps", str(td_path / "missing_caps.json"), "corrupted", "CATALOG_SCHEMA_INVALID"),
                ("non_array_caps", str(td_path / "non_array_caps.json"), "corrupted", "CATALOG_SCHEMA_INVALID"),
                ("missing_release", str(td_path / "missing_release.json"), "corrupted", "CATALOG_SCHEMA_INVALID"),
                (
                    "traversal_path",
                    str(REPO_ROOT / "resources/catalog/v0.6.0-rc2/../v0.6.0-rc2/acs-catalog.public.json"),
                    "invalid_path",
                    "CATALOG_PATH_INVALID",
                ),
            ]
            for label, cat_path, exp_status, exp_code in cases:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_CATALOG_PATH": cat_path},
                        hold_ms=2500,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertEqual(st["st_catalog_status"], exp_status)
                    self.assertEqual(st["st_catalog_error_code"], exp_code)
                    self.assertEqual(st["st_total_count"], 0)

    def test_v03f_malformed_entry_types_rejected_without_crash(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-type-bad-") as td:
            td_p = Path(td)
            valid_cap = {
                "capability_key": "foo",
                "display_name": {"en": "Foo", "zh": "富"},
                "summary": {"en": "Summary", "zh": "摘要"},
                "category": "system",
                "delivery_model": "builtin",
                "provider": "auto-os-desktop",
                "app_id": None,
                "legacy_names": [],
                "studio_search_terms": [],
                "use_cases": [],
            }
            payloads = {
                "non_string_cap_key": {
                    "schema": "acs.catalog.public/1",
                    "release": {"version": "0.6.0-rc2"},
                    "capabilities": [{**valid_cap, "capability_key": 123}],
                    "records": [],
                },
                "null_cap_key": {
                    "schema": "acs.catalog.public/1",
                    "release": {"version": "0.6.0-rc2"},
                    "capabilities": [{**valid_cap, "capability_key": None}],
                    "records": [],
                },
                "non_object_cap_entry": {
                    "schema": "acs.catalog.public/1",
                    "release": {"version": "0.6.0-rc2"},
                    "capabilities": [42],
                    "records": [],
                },
            }
            for label, obj in payloads.items():
                p = td_p / f"{label}.json"
                p.write_text(json.dumps(obj), encoding="utf-8")
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_CATALOG_PATH": str(p)},
                        hold_ms=2000,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertEqual(st["st_catalog_status"], "corrupted")
                    self.assertEqual(st["st_catalog_error_code"], "CATALOG_SCHEMA_INVALID")
                    self.assertEqual(st["st_total_count"], 0)

    def test_v03g_malformed_nested_and_record_types_rejected_without_crash(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-type-bad2-") as td:
            td_p = Path(td)
            valid_cap = {
                "capability_key": "foo",
                "display_name": {"en": "Foo", "zh": "富"},
                "summary": {"en": "Summary", "zh": "摘要"},
                "category": "system",
                "delivery_model": "builtin",
                "provider": "auto-os-desktop",
                "app_id": None,
                "legacy_names": [],
                "studio_search_terms": [],
                "use_cases": [],
            }
            payloads = {
                "non_object_display_name": {
                    "schema": "acs.catalog.public/1",
                    "release": {"version": "0.6.0-rc2"},
                    "capabilities": [{**valid_cap, "display_name": "not-an-object"}],
                    "records": [],
                },
                "non_string_rec_fields": {
                    "schema": "acs.catalog.public/1",
                    "release": {"version": "0.6.0-rc2"},
                    "capabilities": [valid_cap],
                    "records": [{"capability_key": 123, "target_os": True, "target_arch": 456, "support_status": 789}],
                },
            }
            for label, obj in payloads.items():
                p = td_p / f"{label}.json"
                p.write_text(json.dumps(obj), encoding="utf-8")
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_CATALOG_PATH": str(p)},
                        hold_ms=2000,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertEqual(st["st_catalog_status"], "corrupted")
                    self.assertEqual(st["st_catalog_error_code"], "CATALOG_SCHEMA_INVALID")
                    self.assertEqual(st["st_total_count"], 0)


CASE_MAP = {
    "boot": [TestStudioBoot],
    "gallery": [TestStudioGallery],
    "navigation": [TestStudioNavigation],
    "all": [TestStudioBoot, TestStudioGallery, TestStudioNavigation],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run auto-acs-studio PLAN-001 verification suite.")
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

    try:
        runner = unittest.TextTestRunner(verbosity=2, resultclass=TimedResult)
        result = runner.run(suite)
    finally:
        if _WL is not None:
            _WL.close()

    total_dt = time.perf_counter() - t0
    print("\n--- Per-case timing summary (<=10.000s gate) ---")
    overruns = 0
    for cid, dt, status in timings:
        gate = "OK" if dt <= 10.0 else "OVERRUN"
        if dt > 10.0:
            overruns += 1
        print(f"  {status:5s} {dt:7.4f}s [{gate}] {cid}")
    print(f"Total ({args.case}): {total_dt:.4f}s, executed={len(timings)}, overruns={overruns}")

    return 0 if (result.wasSuccessful() and overruns == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
