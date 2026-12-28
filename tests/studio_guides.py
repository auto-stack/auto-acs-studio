#!/usr/bin/env python3
"""Verification suite for auto-acs-studio PLAN-002 (ACS-17B · 5-Way Integration Guides & Verified Examples).

Usage:
  python3 tests/studio_guides.py --case matrix
  python3 tests/studio_guides.py --case examples
  python3 tests/studio_guides.py --case offline
  python3 tests/studio_guides.py --case all
"""

from __future__ import annotations

import argparse
import copy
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
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tests"))

import verify_guides  # noqa: E402
from studio_window import WaylandHarness, parse_state_map, resolve_auto_ui_tool  # noqa: E402

CATALOG_06 = REPO_ROOT / "resources" / "catalog" / "v0.6.0-rc2" / "acs-catalog.public.json"
GUIDES_PATH = REPO_ROOT / "resources" / "guides" / "guides-catalog.json"
REJECT_CASES_PATH = REPO_ROOT / "tests" / "examples" / "reject_cases.json"
SERVICE_EXAMPLE = REPO_ROOT / "tests" / "examples" / "downloads_service_readonly.py"
BRICK_EXAMPLE_DIR = REPO_ROOT / "tests" / "examples" / "downloads_brick_sample"

_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


class TestGuidesMatrix(unittest.TestCase):
    """V-01: 5-way matrix completeness, 4 initial domains + real APE extension, target-switch disabling."""

    def test_v01_five_modes_all_capabilities_and_target_filtering(self):
        cat = json.loads(CATALOG_06.read_text(encoding="utf-8"))
        cat_keys = [c["capability_key"] for c in cat["capabilities"]]
        gdoc = json.loads(GUIDES_PATH.read_text(encoding="utf-8"))

        errs = verify_guides.validate_guides_document(gdoc, catalog_keys=cat_keys)
        self.assertEqual(errs, [], f"guide catalog validation errors: {errs}")

        by_key = {g["capability_key"]: g for g in gdoc["guides"]}
        # Verify 4 initial domains + real APE extension have explicit sources
        for key in ("downloads", "quick-lookup", "settings", "install", "syslog"):
            self.assertIn(key, by_key)
            for mode in verify_guides.REQUIRED_MODES:
                entry = by_key[key]["modes"][mode]
                self.assertTrue(entry["source_ref"])
                self.assertTrue(entry["reason"])

        # Downloads service is runnable on linux/arm64@ace-desktop, disabled on autoedit
        dl_svc = by_key["downloads"]["modes"]["service"]
        ok_res = verify_guides.evaluate_entry_eligibility(
            dl_svc,
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"downloads.read"},
        )
        self.assertTrue(ok_res["runnable"])

        wrong_host = verify_guides.evaluate_entry_eligibility(
            dl_svc,
            target_platform="linux/arm64",
            target_host="autoedit",
            catalog_version="0.6.0-rc2",
            granted_permissions={"downloads.read"},
        )
        self.assertFalse(wrong_host["runnable"])

        # Quick-lookup service verified on windows/amd64@ace-desktop, NOT runnable on linux/arm64
        ql_svc = by_key["quick-lookup"]["modes"]["service"]
        ql_win = verify_guides.evaluate_entry_eligibility(
            ql_svc,
            target_platform="windows/amd64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"lookup"},
        )
        self.assertTrue(ql_win["runnable"])
        ql_lin = verify_guides.evaluate_entry_eligibility(
            ql_svc,
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"lookup"},
        )
        self.assertFalse(ql_lin["runnable"])

        # Real delivered APE extension (editor.syntax/v1) verified on autoedit with permission
        ape_entry = by_key["syslog"]["modes"]["ape"]
        self.assertEqual(ape_entry["contract_version"], "editor.syntax/v1")
        ape_ok = verify_guides.evaluate_entry_eligibility(
            ape_entry,
            target_platform="linux/arm64",
            target_host="autoedit",
            catalog_version="0.6.0-rc2",
            granted_permissions={"editor.read"},
            host_extension_points={"editor.syntax/v1"},
        )
        self.assertTrue(ape_ok["runnable"])
        ape_wrong_host = verify_guides.evaluate_entry_eligibility(
            ape_entry,
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"editor.read"},
            host_extension_points={"editor.syntax/v1"},
        )
        self.assertFalse(ape_wrong_host["runnable"])

        # v0.6.0-rc2 host capabilities & preview studio-codegen gate
        self.assertEqual(len(cat_keys), 21)
        rc2_ape = by_key["ape-readonly-sample"]["modes"]["ape"]
        rc2_ape_ok = verify_guides.evaluate_entry_eligibility(
            rc2_ape,
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"ui.render", "downloads.read"},
            host_extension_points={"ui.status/v1"},
        )
        self.assertTrue(rc2_ape_ok["runnable"])
        preview_codegen = verify_guides.evaluate_entry_eligibility(
            by_key["studio-codegen"]["modes"]["service"],
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
            granted_permissions={"studio.codegen"},
        )
        self.assertFalse(preview_codegen["runnable"])


class TestGuidesExamples(unittest.TestCase):
    """V-02: Reproducible read-only Service + real UI Brick example + rejection fixtures."""

    def test_v02a_reproducible_readonly_service_and_reject_fixtures(self):
        # 1. Execute isolated read-only downloads.fpack/1 Service example
        proc = subprocess.run(
            [sys.executable, str(SERVICE_EXAMPLE)],
            capture_output=True,
            text=True,
            timeout=8,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("DOWNLOADS_SERVICE_READONLY_EXAMPLE_OK", proc.stdout)

        # 2. Evaluate all rejection fixtures (ABI, permission, missing extension point, stale version, wrong arch)
        gdoc = json.loads(GUIDES_PATH.read_text(encoding="utf-8"))
        by_key = {g["capability_key"]: g for g in gdoc["guides"]}
        fixtures = json.loads(REJECT_CASES_PATH.read_text(encoding="utf-8"))["cases"]
        for case in fixtures:
            with self.subTest(case=case["id"]):
                entry = by_key[case["capability_key"]]["modes"][case["mode"]]
                res = verify_guides.evaluate_entry_eligibility(
                    entry,
                    target_platform=case["target_platform"],
                    target_host=case["target_host"],
                    catalog_version=case["catalog_version"],
                    granted_permissions=set(case["granted_permissions"]) if "granted_permissions" in case else None,
                    host_abi=case.get("host_abi"),
                    host_extension_points=set(case["host_extension_points"]) if "host_extension_points" in case else None,
                )
                self.assertIs(res["runnable"], case["expected_runnable"])
                self.assertTrue(
                    any(r.startswith(case["expected_reason_prefix"]) for r in res["reasons"]),
                    f"{case['id']}: expected reason prefix {case['expected_reason_prefix']!r}, got {res['reasons']}",
                )

    def test_v02b_real_downloadsfp_brick_example_ace_and_vue(self):
        # Run real isolated FpDownloadButton + FpDownloadProgress sample in its own headless Weston ACE
        wl = WaylandHarness()
        try:
            _, _, _, ev = wl.run_window(
                app_root=BRICK_EXAMPLE_DIR,
                script="2:send:0:SampleSubmit,4:send:0:ToggleState",
                hold_ms=2500,
                min_frames=2,
            )
        finally:
            wl.close()
        raw_states = (ev.get("sessions") or [{}])[0].get("states") or [[]]
        st = {k: v for k, v in raw_states[0]}
        self.assertEqual(str(st["submit_count"]), "1")
        self.assertEqual(st["sample_state"], "completed")
        self.assertEqual(str(st["sample_pct"]), "100")

        # Verify Vue codegen parity on a temp copy
        tool = resolve_auto_ui_tool()
        with tempfile.TemporaryDirectory(prefix="acs-brick-ex-") as td:
            tmp_app = Path(td) / "sample"
            shutil.copytree(BRICK_EXAMPLE_DIR, tmp_app)
            pac_text = (tmp_app / "pac.at").read_text(encoding="utf-8")
            pac_text = pac_text.replace("../../../vendor/themes", str(REPO_ROOT / "vendor" / "themes"))
            pac_text = pac_text.replace("../../../../auto-get/src/front/components", str(REPO_ROOT.parent / "auto-get" / "src" / "front" / "components"))
            (tmp_app / "pac.at").write_text(pac_text, encoding="utf-8")
            gen_proc = subprocess.run(
                [str(tool), "gen-vue", str(tmp_app)],
                cwd=str(tmp_app),
                capture_output=True,
                text=True,
                timeout=8,
            )
            self.assertEqual(gen_proc.returncode, 0, gen_proc.stdout + gen_proc.stderr)


class TestGuidesOfflineAndPrivacy(unittest.TestCase):
    """V-03: Offline Studio Guides UI, verbatim isolated copy, tamper & privacy rejection."""

    def test_v03a_offline_studio_guides_and_isolated_copy(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "4:send:0:HandlePick:downloads,"
                "6:send:0:HandleTab:guides,"
                "16:send:0:HandleGuideMode:ui_brick,"
                "26:send:0:HandleCopyGuide"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_guide_status"], "ok")
        self.assertEqual(st["st_active_guide_mode"], "ui_brick")
        self.assertIs(st["st_guide_runnable"], True)
        self.assertEqual(st["st_guide_verdict"], "verified")
        self.assertEqual(st["st_guide_contract"], "downloads.fpack/1")
        self.assertEqual(st["st_copy_count"], 1)
        self.assertEqual(st["st_isolated_clipboard"], st["st_guide_snippet"])
        self.assertIn("FpDownloadButton", st["st_isolated_clipboard"])
        self.assertEqual(st["st_user_open_count"], 0, "copying guide snippet must trigger zero business actions")

    def test_v03c_offline_studio_host_mismatch_withdraws_runnable(self):
        wl = get_wayland()
        _, _, _, ev_host = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "4:send:0:HandlePick:downloads,"
                "6:send:0:HandleTab:guides,"
                "16:send:0:HandleGuideMode:ui_brick,"
                "26:send:0:HandleHost:autoedit"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st_h = parse_state_map(ev_host)
        self.assertIs(st_h["st_guide_runnable"], False)
        self.assertIn("mismatch", st_h["st_guide_verdict"])
        self.assertEqual(st_h["st_copy_count"], 0)
        self.assertEqual(st_h["st_isolated_clipboard"], "")

    def test_v03b_tampered_digest_local_path_and_credential_rejected(self):
        gdoc = json.loads(GUIDES_PATH.read_text(encoding="utf-8"))

        # 1. Tampered snippet without updating digest -> validator fails & runnable withdrawn
        tampered = copy.deepcopy(gdoc)
        tampered["guides"][0]["modes"]["service"]["snippets"]["backend_call"] += " # tampered"
        errs_tamper = verify_guides.validate_guides_document(tampered)
        self.assertTrue(any("snippet_sha256 mismatch" in e for e in errs_tamper), errs_tamper)
        elig_t = verify_guides.evaluate_entry_eligibility(
            tampered["guides"][0]["modes"]["service"],
            target_platform="linux/arm64",
            target_host="ace-desktop",
            catalog_version="0.6.0-rc2",
        )
        self.assertFalse(elig_t["runnable"])

        # 2. Local host path & credential injection rejected both by validator and Studio backend
        with tempfile.TemporaryDirectory(prefix="acs-bad-guide-") as td:
            td_p = Path(td)
            bad_path_doc = copy.deepcopy(gdoc)
            bad_path_doc["guides"][0]["modes"]["service"]["snippets"]["deps"] = "/home/alice/secret/repo"
            self.assertTrue(verify_guides.scan_privacy_and_paths(bad_path_doc))
            p1 = td_p / "bad_path.json"
            p1.write_text(json.dumps(bad_path_doc), encoding="utf-8")

            bad_cred_doc = copy.deepcopy(gdoc)
            bad_cred_doc["guides"][0]["modes"]["service"]["snippets"]["backend_call"] = "password=supersecret"
            self.assertTrue(verify_guides.scan_privacy_and_paths(bad_cred_doc))
            p2 = td_p / "bad_cred.json"
            p2.write_text(json.dumps(bad_cred_doc), encoding="utf-8")

            p3 = td_p / "tampered.json"
            p3.write_text(json.dumps(tampered), encoding="utf-8")

            missing_ev = copy.deepcopy(gdoc)
            del missing_ev["guides"][0]["modes"]["service"]["evidence"]
            p4 = td_p / "missing_ev.json"
            p4.write_text(json.dumps(missing_ev), encoding="utf-8")

            wl = get_wayland()
            for label, bad_p, exp_code in [
                ("local_path", str(p1), "GUIDES_PRIVACY_REJECTED"),
                ("password_cred", str(p2), "GUIDES_PRIVACY_REJECTED"),
                ("tampered_digest", str(p3), "GUIDES_DIGEST_MISMATCH"),
            ]:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_GUIDES_PATH": bad_p},
                        hold_ms=2000,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertNotEqual(st["st_guide_status"], "ok")
                    self.assertIn(exp_code, st["st_guide_error"])
                    self.assertIs(st["st_guide_runnable"], False)

    def test_v03e_missing_evidence_and_traversal_rejected(self):
        gdoc = json.loads(GUIDES_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="acs-bad-guide2-") as td:
            td_p = Path(td)
            missing_ev = copy.deepcopy(gdoc)
            del missing_ev["guides"][0]["modes"]["service"]["evidence"]
            p4 = td_p / "missing_ev.json"
            p4.write_text(json.dumps(missing_ev), encoding="utf-8")

            wl = get_wayland()
            for label, bad_p, exp_code in [
                ("missing_evidence", str(p4), "GUIDES_SCHEMA_INVALID"),
                ("traversal", str(REPO_ROOT / "resources/guides/../guides/guides-catalog.json"), "GUIDES_PATH_INVALID"),
            ]:
                with self.subTest(case=label):
                    _, _, _, ev = wl.run_window(
                        app_root=REPO_ROOT,
                        env_extra={"ACS_STUDIO_GUIDES_PATH": bad_p},
                        hold_ms=2000,
                        min_frames=2,
                    )
                    st = parse_state_map(ev)
                    self.assertNotEqual(st["st_guide_status"], "ok")
                    self.assertIn(exp_code, st["st_guide_error"])
                    self.assertIs(st["st_guide_runnable"], False)

    def test_v03d_keyboard_enter_refreshes_guide_content(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "4:send:0:HandlePick:downloads,"
                "6:send:0:HandleTab:guides,"
                "16:send:0:KeyBack,"
                "18:send:0:KeyNext,"
                "20:send:0:KeyEnter"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_selected_key"], "file-reveal")
        self.assertEqual(st["st_guide_contract"], "autoos.file-reveal/1")
        self.assertIs(st["st_guide_runnable"], False)


CASE_MAP = {
    "matrix": [TestGuidesMatrix],
    "examples": [TestGuidesExamples],
    "offline": [TestGuidesOfflineAndPrivacy],
    "all": [TestGuidesMatrix, TestGuidesExamples, TestGuidesOfflineAndPrivacy],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run auto-acs-studio PLAN-002 verification suite.")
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
