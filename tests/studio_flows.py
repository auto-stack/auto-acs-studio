#!/usr/bin/env python3
"""Verification suite for auto-acs-studio PLAN-004 (ACS-18B · Event Wiring, Simulated Run & Draft Exchange).

Usage:
  python3 tests/studio_flows.py --case graph
  python3 tests/studio_flows.py --case simulate
  python3 tests/studio_flows.py --case exchange
  python3 tests/studio_flows.py --case all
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

_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


class TestFlowGraph(unittest.TestCase):
    """V-01: Connect/disconnect/reconnect, layout-reorder immunity, and strict endpoint validation."""

    def test_v01a_connect_disconnect_reconnect_and_layout_reorder_preserves_flow(self):
        wl = get_wayland()
        _, _, _, ev = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleComposerAdd:FpDownloadButton,"
                "4:send:0:HandleComposerAdd:FpDownloadProgress,"
                "5:send:0:HandleFlowTemplate:download_to_reveal,"
                "6:send:0:HandleFlowDisconnect:e1,"
                "7:send:0:HandleFlowReconnect:e1|n1|completed_file_ref|n2|target_file_ref|file_ref|false|128|downloads.completed|files.reveal|600|1.0,"
                "8:send:0:HandleComposerMoveUp"
            ),
            hold_ms=4500,
            min_frames=2,
        )
        st = parse_state_map(ev)
        self.assertEqual(st["st_brick_layout_order"], "inst-2@toolbar,inst-1@toolbar")
        self.assertIs(st["st_flow_runnable"], True)
        self.assertEqual(st["st_flow_error_code"], "")
        self.assertEqual(st["st_flow_edges_summary"], "e1:n1.completed_file_ref->n2.target_file_ref")

    def test_v01b_type_scope_source_and_nullability_rejections_block_run(self):
        wl = get_wayland()
        # 1. image_attachment -> url type mismatch
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowAddNode:n1|screenshots|capture_region|1.0|service_headless||screenshots.capture,"
                "4:send:0:HandleFlowAddNode:n2|downloads|submit_download|1.0|brick|inst-1|downloads.write,"
                "5:send:0:HandleFlowConnect:e1|n1|image_attachment|n2|download_url|image_attachment|false|1024|screenshot.sample|downloads.url|300|1.0,"
                "6:send:0:HandleFlowRunSim"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertIs(st1["st_flow_runnable"], False)
        self.assertEqual(st1["st_flow_error_code"], "EDGE_TYPE_MISMATCH")
        self.assertEqual(st1["st_flow_error_endpoint"], "n1.image_attachment->n2.download_url")
        self.assertEqual(st1["st_sim_status"], "blocked")
        self.assertEqual(st1["st_sim_run_count"], 0)

        # 2. Same type (text) but different scope -> EDGE_SCOPE_MISMATCH
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowAddNode:n1|quick-lookup|lookup_term|1.0|brick||lookup.read,"
                "4:send:0:HandleFlowAddNode:n2|notifications|post_summary|1.0|service_headless||notifications.post,"
                "5:send:0:HandleFlowConnect:e1|n1|gloss_entry|n2|summary_text|text|false|128|lookup.en_zh|clipboard.private|300|1.0"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertIs(st2["st_flow_runnable"], False)
        self.assertEqual(st2["st_flow_error_code"], "EDGE_SCOPE_MISMATCH")
        self.assertEqual(st2["st_flow_error_endpoint"], "n1.gloss_entry->n2.summary_text")

    def test_v01c_source_and_nullability_rejections(self):
        wl = get_wayland()
        cases = [
            (
                "source_mismatch",
                "e1|n1|gloss_entry|n2|gloss_body|text|false|256|untrusted.ext|notes.body|300|1.0",
                "EDGE_SOURCE_MISMATCH",
            ),
            (
                "nullable_to_nonnull",
                "e1|n1|gloss_entry|n2|gloss_body|text|true|256|lookup.en_zh|notes.body|300|1.0",
                "EDGE_NULLABILITY_MISMATCH",
            ),
        ]
        for label, edge_spec, exp_code in cases:
            with self.subTest(case=label):
                _, _, _, ev = wl.run_window(
                    app_root=REPO_ROOT,
                    script=(
                        "2:send:0:HandleTab:bricks,"
                        "3:send:0:HandleFlowAddNode:n1|quick-lookup|lookup_term|1.0|brick||lookup.read,"
                        "4:send:0:HandleFlowAddNode:n2|notes|create_from_gloss|1.0|service_headless||notes.write,"
                        f"5:send:0:HandleFlowConnect:{edge_spec}"
                    ),
                    hold_ms=2500,
                    min_frames=2,
                )
                st = parse_state_map(ev)
                self.assertIs(st["st_flow_runnable"], False)
                self.assertEqual(st["st_flow_error_code"], exp_code)

    def test_v01e_size_and_version_rejections(self):
        wl = get_wayland()
        cases = [
            (
                "size_exceeded",
                "e1|n1|gloss_entry|n2|gloss_body|text|false|8192|lookup.en_zh|notes.body|300|1.0",
                "EDGE_SIZE_EXCEEDED",
            ),
            (
                "version_mismatch",
                "e1|n1|gloss_entry|n2|gloss_body|text|false|256|lookup.en_zh|notes.body|300|2.0",
                "EDGE_VERSION_MISMATCH",
            ),
        ]
        for label, edge_spec, exp_code in cases:
            with self.subTest(case=label):
                _, _, _, ev = wl.run_window(
                    app_root=REPO_ROOT,
                    script=(
                        "2:send:0:HandleTab:bricks,"
                        "3:send:0:HandleFlowAddNode:n1|quick-lookup|lookup_term|1.0|brick||lookup.read,"
                        "4:send:0:HandleFlowAddNode:n2|notes|create_from_gloss|1.0|service_headless||notes.write,"
                        f"5:send:0:HandleFlowConnect:{edge_spec}"
                    ),
                    hold_ms=2500,
                    min_frames=2,
                )
                st = parse_state_map(ev)
                self.assertIs(st["st_flow_runnable"], False)
                self.assertEqual(st["st_flow_error_code"], exp_code)

    def test_v01d_expired_file_ref_missing_field_and_cycle_detection(self):
        wl = get_wayland()
        # 1. Expired file_ref (ttl=0)
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowAddNode:n1|downloads|submit_download|1.0|brick||downloads.write,"
                "4:send:0:HandleFlowAddNode:n2|file-reveal|reveal_file|1.0|service_headless||files.reveal,"
                "5:send:0:HandleFlowConnect:e1|n1|completed_file_ref|n2|target_file_ref|file_ref|false|128|downloads.completed|files.reveal|0|1.0"
            ),
            hold_ms=2500,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertIs(st1["st_flow_runnable"], False)
        self.assertEqual(st1["st_flow_error_code"], "EDGE_TTL_EXPIRED")

        # 2. Cycle detection (n1 -> n2 -> n1)
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowAddNode:n1|quick-lookup|lookup_term|1.0|brick||lookup.read,"
                "4:send:0:HandleFlowAddNode:n2|notes|create_from_gloss|1.0|service_headless||notes.write,"
                "5:send:0:HandleFlowConnect:e1|n1|gloss_entry|n2|gloss_body|text|false|256|lookup.en_zh|notes.body|300|1.0,"
                "6:send:0:HandleFlowConnect:e2|n2|note_ref|n1|query_text|text|false|128||lookup.query|300|1.0"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertIs(st2["st_flow_runnable"], False)
        self.assertEqual(st2["st_flow_error_code"], "GRAPH_CYCLE_DETECTED")
        self.assertEqual(st2["st_flow_error_endpoint"], "n2.note_ref->n1.query_text")


class TestFlowSimulate(unittest.TestCase):
    """V-02: All 3 built-in templates, fault/cancel/revoke/stale/double-click/uncertain-write, zero real side effects."""

    def test_v02a_screenshot_to_notify_success_and_payload_contract(self):
        wl = get_wayland()
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:screenshot_to_notify,"
                "7:clickmsg:0:HandleFlowRunSim"
            ),
            hold_ms=4000,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertEqual(st1["st_sim_status"], "completed")
        self.assertEqual(st1["st_sim_steps_executed"], 4)
        self.assertEqual(st1["st_sim_notes_created"], 1)
        self.assertEqual(st1["st_sim_notifications_sent"], 1)
        self.assertEqual(st1["st_sim_note_attachment"], "sample://screenshots/cap-001.png")
        self.assertEqual(st1["st_sim_notif_payload"], "status=saved;target_ref=sample://notes/note-cap-001")
        self.assertNotIn("cap-001.png", st1["st_sim_notif_payload"])
        self.assertIn("simulated_only", st1["st_sim_provider_notice"])
        self.assertEqual(st1["st_sel_local_installed"], "unknown", "simulation must never alter real local availability")
        self.assertEqual(st1["st_real_side_effects"], 0)

    def test_v02d_lookup_to_notes_success(self):
        wl = get_wayland()
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:lookup_to_notes,"
                "4:send:0:HandleFlowSimConfig:|apple|en-zh@0.6.0-rc1|vocab-notebook,"
                "5:send:0:HandleFlowRunSim"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertEqual(st2["st_sim_status"], "completed")
        self.assertEqual(st2["st_sim_steps_executed"], 2)
        self.assertEqual(st2["st_sim_notes_created"], 1)
        self.assertEqual(st2["st_sim_note_source_attr"], "en-zh@0.6.0-rc1")
        self.assertEqual(st2["st_sim_note_target_nb"], "vocab-notebook")
        self.assertEqual(st2["st_real_side_effects"], 0)

    def test_v02f_download_to_reveal_success(self):
        wl = get_wayland()
        _, _, _, ev3 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:download_to_reveal,"
                "4:send:0:HandleFlowRunSim"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st3 = parse_state_map(ev3)
        self.assertEqual(st3["st_sim_status"], "completed")
        self.assertEqual(st3["st_sim_steps_executed"], 2)
        self.assertEqual(st3["st_sim_reveal_triggered"], 1)
        self.assertEqual(st3["st_real_side_effects"], 0)

    def test_v02b_cancel_stops_downstream_and_drops_late_callback(self):
        wl = get_wayland()
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:screenshot_to_notify,"
                "4:send:0:HandleFlowSimConfig:cancel@n1|||,"
                "5:send:0:HandleFlowRunSim,"
                "6:send:0:HandleFlowLateCallback:run-1|n2|late_after_cancel"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertEqual(st1["st_sim_status"], "cancelled")
        self.assertEqual(st1["st_sim_steps_executed"], 1)
        self.assertEqual(st1["st_sim_notes_created"], 0)
        self.assertEqual(st1["st_sim_notifications_sent"], 0)
        self.assertEqual(st1["st_sim_stale_dropped"], 1)
        self.assertEqual(st1["st_real_side_effects"], 0)

    def test_v02e_not_found_and_revoke_create_zero_notes(self):
        wl = get_wayland()
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:lookup_to_notes,"
                "4:send:0:HandleFlowSimConfig:not_found|zzz||,"
                "5:send:0:HandleFlowRunSim,"
                "6:send:0:HandleFlowSimConfig:revoke@notes.write|apple||,"
                "7:send:0:HandleFlowRunSim"
            ),
            hold_ms=4000,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertEqual(st2["st_sim_status"], "revoked")
        self.assertEqual(st2["st_sim_notes_created"], 0)
        self.assertEqual(st2["st_real_side_effects"], 0)

    def test_v02c_download_fail_expired_ref_uncertain_write_and_double_click_dedup(self):
        wl = get_wayland()
        # 1. Download failed / expired_ref stops file-reveal (reveal_triggered == 0)
        _, _, _, ev1 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:download_to_reveal,"
                "4:send:0:HandleFlowSimConfig:expired_ref|||,"
                "5:send:0:HandleFlowRunSim"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st1 = parse_state_map(ev1)
        self.assertEqual(st1["st_sim_status"], "failed")
        self.assertEqual(st1["st_sim_reveal_triggered"], 0)
        self.assertIn("FILE_REF_EXPIRED", st1["st_sim_stopped_reason"])

        # 2. Uncertain write does NOT auto-retry (auto_retries==0) & duplicate click ignored
        _, _, _, ev2 = wl.run_window(
            app_root=REPO_ROOT,
            script=(
                "2:send:0:HandleTab:bricks,"
                "3:send:0:HandleFlowTemplate:screenshot_to_notify,"
                "4:send:0:HandleFlowSimConfig:uncertain_write|||,"
                "5:send:0:HandleFlowRunSimKey:click-1,"
                "6:send:0:HandleFlowRunSimKey:click-1"
            ),
            hold_ms=3500,
            min_frames=2,
        )
        st2 = parse_state_map(ev2)
        self.assertEqual(st2["st_sim_status"], "uncertain_write")
        self.assertEqual(st2["st_sim_auto_retries"], 0)
        self.assertEqual(st2["st_sim_write_submits"], 1)
        self.assertEqual(st2["st_sim_duplicate_ignored"], 1)
        self.assertEqual(st2["st_sim_notifications_sent"], 0)
        self.assertEqual(st2["st_real_side_effects"], 0)


class TestDraftExchange(unittest.TestCase):
    """V-03: Pure-layout, pure-flow & mixed round-trip; prototype, missing contract, limits, corruption & grants."""

    def test_v03a_roundtrip_mixed_draft_across_restart(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-mix-") as td:
            p_mixed = Path(td) / "mixed.json"
            _, _, _, ev_exp = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "4:send:0:HandleTab:bricks,"
                    "6:send:0:HandleFlowTemplate:lookup_to_notes,"
                    "8:send:0:HandleComposerAdd:FpDownloadProgress,"
                    f"12:send:0:HandleDraftExport:{p_mixed}"
                ),
                hold_ms=4000,
                min_frames=2,
            )
            st_exp = parse_state_map(ev_exp)
            self.assertEqual(st_exp["st_draft_status"], "exported")
            self.assertEqual(json.loads(p_mixed.read_text())["draft_kind"], "mixed")

            # Session 2 (fresh restart): import mixed draft -> verify equivalence & ZERO auto-execution!
            _, _, _, ev_imp = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "4:send:0:HandleTab:bricks,"
                    f"8:send:0:HandleDraftImport:{p_mixed}"
                ),
                hold_ms=4000,
                min_frames=2,
            )
            st_imp = parse_state_map(ev_imp)
            self.assertEqual(st_imp["st_draft_status"], "imported")
            self.assertEqual(st_imp["st_brick_layout_order"], "inst-1@toolbar")
            self.assertEqual(st_imp["st_flow_nodes_summary"], "n1:quick-lookup.lookup_term,n2:notes.create_from_gloss")
            self.assertEqual(st_imp["st_flow_edges_summary"], "e1:n1.gloss_entry->n2.gloss_body")
            self.assertIs(st_imp["st_flow_runnable"], True)
            self.assertEqual(st_imp["st_sim_run_count"], 0, "importing a draft must NEVER auto-execute simulation")

    def test_v03g_roundtrip_pure_layout_across_restart(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-lay-") as td:
            p_layout = Path(td) / "pure_layout.json"
            _, _, _, ev1 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleComposerAdd:FpDownloadButton,"
                    f"6:send:0:HandleDraftExport:{p_layout}"
                ),
                hold_ms=4000,
                min_frames=8,
            )
            self.assertEqual(parse_state_map(ev1)["st_draft_status"], "exported")
            self.assertEqual(json.loads(p_layout.read_text())["draft_kind"], "pure_layout")

            _, _, _, ev2 = wl.run_window(
                app_root=REPO_ROOT,
                script=f"2:send:0:HandleTab:bricks,3:send:0:HandleDraftImport:{p_layout}",
                hold_ms=3000,
                min_frames=2,
            )
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_draft_status"], "imported")
            self.assertEqual(st2["st_brick_layout_order"], "inst-1@toolbar")
            self.assertEqual(st2["st_flow_nodes_summary"], "")
            self.assertEqual(st2["st_sim_run_count"], 0)

    def test_v03i_roundtrip_pure_flow_across_restart(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-flw-") as td:
            p_flow = Path(td) / "pure_flow.json"
            _, _, _, ev1 = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"4:send:0:HandleDraftExport:{p_flow}"
                ),
                hold_ms=3000,
                min_frames=2,
            )
            self.assertEqual(parse_state_map(ev1)["st_draft_status"], "exported")
            self.assertEqual(json.loads(p_flow.read_text())["draft_kind"], "pure_flow")

            _, _, _, ev2 = wl.run_window(
                app_root=REPO_ROOT,
                script=f"2:send:0:HandleTab:bricks,3:send:0:HandleDraftImport:{p_flow}",
                hold_ms=3000,
                min_frames=2,
            )
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_draft_status"], "imported")
            self.assertEqual(st2["st_brick_layout_order"], "")
            self.assertEqual(st2["st_flow_nodes_summary"], "n1:downloads.submit_download,n2:file-reveal.reveal_file")
            self.assertEqual(st2["st_flow_edges_summary"], "e1:n1.completed_file_ref->n2.target_file_ref")
            self.assertEqual(st2["st_sim_run_count"], 0)

    def test_v03b_missing_sample_contract_allows_repair_and_blocks_run(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-rep-") as td:
            p = Path(td) / "missing_contract.json"
            doc = {
                "schema": "acs.studio.draft/1",
                "draft_kind": "pure_flow",
                "catalog_version": "0.6.0-rc2",
                "target": {"platform": "linux/arm64", "host": "ace-desktop"},
                "sample_contract_id": "acs.samples/999@unknown",
                "required_permissions": ["downloads.write", "files.reveal"],
                "layout": {"schema": "acs.studio.layout/1", "instances": []},
                "flow": {
                    "nodes": [
                        {"node_id": "n1", "capability_key": "downloads", "operation": "submit_download", "interface_version": "1.0", "ui_mode": "brick", "instance_id": "", "required_permission": "downloads.write"},
                        {"node_id": "n2", "capability_key": "file-reveal", "operation": "reveal_file", "interface_version": "1.0", "ui_mode": "service_headless", "instance_id": "", "required_permission": "files.reveal"},
                    ],
                    "edges": [
                        {"edge_id": "e1", "from_node": "n1", "from_field": "completed_file_ref", "to_node": "n2", "to_field": "target_file_ref", "field_type": "file_ref", "nullable": False, "max_bytes": 128, "source_attr": "downloads.completed", "scope": "files.reveal", "ttl_sec": 600, "expected_version": "1.0"}
                    ],
                },
            }
            p.write_text(json.dumps(doc), encoding="utf-8")

            # Import enters repair mode & blocks simulation; explicit Repair re-enables!
            _, _, _, ev = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "4:send:0:HandleTab:bricks,"
                    f"6:send:0:HandleDraftImport:{p},"
                    "12:send:0:HandleFlowRunSim,"
                    "16:send:0:HandleDraftRepair"
                ),
                hold_ms=4500,
                min_frames=2,
            )
            st = parse_state_map(ev)
            self.assertEqual(st["st_draft_status"], "repaired")
            self.assertIs(st["st_draft_repair_needed"], False)
            self.assertIs(st["st_flow_runnable"], True)
            self.assertEqual(st["st_sim_run_count"], 0, "blocked run before repair must not have executed")

    def test_v03c_exact_32768_and_over_32769_boundaries(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-lim-") as td:
            td_p = Path(td)
            base = {
                "schema": "acs.studio.draft/1",
                "draft_kind": "pure_layout",
                "catalog_version": "0.6.0-rc2",
                "target": {"platform": "linux/arm64", "host": "ace-desktop"},
                "sample_contract_id": "acs.samples/1@0.6.0-rc1",
                "required_permissions": [],
                "layout": {"schema": "acs.studio.layout/1", "instances": []},
                "flow": {"nodes": [], "edges": []},
            }

            raw_base = json.dumps(base, separators=(",", ":"))
            pad_exact = 32768 - len(raw_base)
            p_exact = td_p / "exact_32768.json"
            p_exact.write_text(raw_base + (" " * pad_exact), encoding="utf-8")
            self.assertEqual(len(p_exact.read_bytes()), 32768)

            p_over = td_p / "over_32769.json"
            over_bytes = (raw_base + (" " * (pad_exact + 1))).encode("utf-8")
            p_over.write_bytes(over_bytes)
            self.assertEqual(len(over_bytes), 32769)

            _, _, _, ev_ok = wl.run_window(
                app_root=REPO_ROOT,
                script=f"2:send:0:HandleTab:bricks,3:send:0:HandleDraftImport:{p_exact}",
                hold_ms=2500,
                min_frames=2,
            )
            st_ok = parse_state_map(ev_ok)
            self.assertEqual(st_ok["st_draft_status"], "imported")
            self.assertEqual(st_ok["st_sim_run_count"], 0)

            _, _, _, ev_neg = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"4:send:0:HandleDraftImport:{p_over}"
                ),
                hold_ms=2500,
                min_frames=2,
            )
            st_n = parse_state_map(ev_neg)
            self.assertIn("DRAFT_SIZE_EXCEEDED", st_n["st_draft_error"])
            self.assertEqual(st_n["st_flow_nodes_summary"], "n1:downloads.submit_download,n2:file-reveal.reveal_file")
            self.assertEqual(st_n["st_sim_run_count"], 0)
            self.assertEqual(p_over.read_bytes(), over_bytes)

    def test_v03h_depth_9_limit_preserves_original(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-dep-") as td:
            p_depth = Path(td) / "depth9.json"
            deep_obj = {
                "schema": "acs.studio.draft/1",
                "draft_kind": "pure_layout",
                "catalog_version": "0.6.0-rc2",
                "target": {"platform": "linux/arm64", "host": "ace-desktop"},
                "sample_contract_id": "acs.samples/1@0.6.0-rc1",
                "required_permissions": [],
                "layout": {"schema": "acs.studio.layout/1", "instances": []},
                "flow": {"nodes": [], "edges": []},
                "meta": {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": 1}}}}}}}},
            }
            orig_bytes = json.dumps(deep_obj).encode("utf-8")
            p_depth.write_bytes(orig_bytes)
            _, _, _, ev_neg = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"4:send:0:HandleDraftImport:{p_depth}"
                ),
                hold_ms=2500,
                min_frames=2,
            )
            st_n = parse_state_map(ev_neg)
            self.assertIn("DRAFT_DEPTH_EXCEEDED", st_n["st_draft_error"])
            self.assertEqual(st_n["st_flow_nodes_summary"], "n1:downloads.submit_download,n2:file-reveal.reveal_file")
            self.assertEqual(st_n["st_sim_run_count"], 0)
            self.assertEqual(p_depth.read_bytes(), orig_bytes)

    def test_v03e_prototype_and_grants_preserve_original(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-neg-") as td:
            td_p = Path(td)
            base = {
                "schema": "acs.studio.draft/1",
                "draft_kind": "pure_layout",
                "catalog_version": "0.6.0-rc2",
                "target": {"platform": "linux/arm64", "host": "ace-desktop"},
                "sample_contract_id": "acs.samples/1@0.6.0-rc1",
                "required_permissions": [],
                "layout": {"schema": "acs.studio.layout/1", "instances": []},
                "flow": {"nodes": [], "edges": []},
            }

            p_proto = td_p / "proto.json"
            proto_bytes = json.dumps({"schema": "acs-design-sample/1", "steps": ["screenshot", "notes"]}).encode("utf-8")
            p_proto.write_bytes(proto_bytes)

            p_grants = td_p / "grants.json"
            bad_grants = copy.deepcopy(base)
            bad_grants["grants"] = [{"token": "secret-grant"}]
            grants_bytes = json.dumps(bad_grants).encode("utf-8")
            p_grants.write_bytes(grants_bytes)

            for label, fpath, orig_bytes, exp_code in [
                ("prototype", p_proto, proto_bytes, "DRAFT_PROTOTYPE_UNSUPPORTED"),
                ("grants", p_grants, grants_bytes, "DRAFT_SECURITY_REJECTED"),
            ]:
                with self.subTest(case=label):
                    _, _, _, ev_neg = wl.run_window(
                        app_root=REPO_ROOT,
                        script=(
                            "2:send:0:HandleTab:bricks,"
                            "3:send:0:HandleFlowTemplate:download_to_reveal,"
                            f"4:send:0:HandleDraftImport:{fpath}"
                        ),
                        hold_ms=2500,
                        min_frames=2,
                    )
                    st_n = parse_state_map(ev_neg)
                    self.assertIn(exp_code, st_n["st_draft_error"])
                    self.assertEqual(st_n["st_flow_nodes_summary"], "n1:downloads.submit_download,n2:file-reveal.reveal_file")
                    self.assertEqual(st_n["st_sim_run_count"], 0)
                    self.assertEqual(fpath.read_bytes(), orig_bytes)

    def test_v03f_corrupted_json_preserves_original(self):
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-cor-") as td:
            p_corrupt = Path(td) / "corrupt.json"
            corrupt_bytes = b"{not valid json"
            p_corrupt.write_bytes(corrupt_bytes)
            _, _, _, ev_neg = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"4:send:0:HandleDraftImport:{p_corrupt}"
                ),
                hold_ms=2500,
                min_frames=2,
            )
            st_n = parse_state_map(ev_neg)
            self.assertIn("DRAFT_CORRUPTED", st_n["st_draft_error"])
            self.assertEqual(st_n["st_flow_nodes_summary"], "n1:downloads.submit_download,n2:file-reveal.reveal_file")
            self.assertEqual(st_n["st_sim_run_count"], 0)
            self.assertEqual(p_corrupt.read_bytes(), corrupt_bytes)

    def test_v03j_malformed_edge_types_and_export_security_rejection(self):
        """F-02 & F-03: missing/mis-typed edge bool/int rejected trap-free; export blocks credentials without writing file."""
        wl = get_wayland()
        with tempfile.TemporaryDirectory(prefix="acs-draft-f23-") as td:
            td_p = Path(td)
            bad_edge_doc = {
                "schema": "acs.studio.draft/1",
                "draft_kind": "pure_flow",
                "catalog_version": "0.6.0-rc2",
                "target": {"platform": "linux/arm64", "host": "ace-desktop"},
                "sample_contract_id": "acs.samples/1@0.6.0-rc1",
                "required_permissions": [],
                "layout": {"schema": "acs.studio.layout/1", "instances": []},
                "flow": {
                    "nodes": [
                        {"node_id": "n1", "capability_key": "downloads", "operation": "submit_download", "interface_version": "1.0", "ui_mode": "brick", "instance_id": "", "required_permission": "downloads.write"},
                        {"node_id": "n2", "capability_key": "file-reveal", "operation": "reveal_file", "interface_version": "1.0", "ui_mode": "service_headless", "instance_id": "", "required_permission": "files.reveal"},
                    ],
                    "edges": [
                        {"edge_id": "e1", "from_node": "n1", "from_field": "completed_file_ref", "to_node": "n2", "to_field": "target_file_ref", "field_type": "file_ref", "nullable": "not_a_bool", "max_bytes": "bad_int", "source_attr": "downloads.completed", "scope": "files.reveal", "ttl_sec": "bad_ttl", "expected_version": "1.0"}
                    ],
                },
            }
            p_bad = td_p / "bad_edge_types.json"
            p_bad.write_text(json.dumps(bad_edge_doc), encoding="utf-8")
            _, _, _, ev_bad = wl.run_window(
                app_root=REPO_ROOT,
                script=f"2:send:0:HandleTab:bricks,3:send:0:HandleDraftImport:{p_bad}",
                hold_ms=2500,
                min_frames=2,
            )
            st_bad = parse_state_map(ev_bad)
            self.assertEqual(st_bad["st_draft_status"], "corrupted")
            self.assertIn("DRAFT_SCHEMA_INVALID", st_bad["st_draft_error"])

            p_leak = td_p / "leak_export.json"
            _, _, _, ev_exp = wl.run_window(
                app_root=REPO_ROOT,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleComposerAdd:FpDownloadButton,"
                    "4:send:0:HandleComposerSetBinding:inst-1|API_KEY=secret_value,"
                    f"6:send:0:HandleDraftExport:{p_leak}"
                ),
                hold_ms=4000,
                min_frames=8,
            )
            st_exp = parse_state_map(ev_exp)
            self.assertEqual(st_exp["st_draft_status"], "rejected")
            self.assertIn("DRAFT_SECURITY_REJECTED", st_exp["st_draft_error"])
            self.assertFalse(p_leak.exists(), "rejected export must NOT write file to disk")

    def test_v03d_vue_codegen_includes_flow_panel(self):
        tool = resolve_auto_ui_tool()
        with tempfile.TemporaryDirectory(prefix="acs-flows-vue-") as td:
            tmp_app = Path(td) / "studio"
            shutil.copytree(
                REPO_ROOT,
                tmp_app,
                ignore=shutil.ignore_patterns(".git", "gen", "dist", "node_modules", "rust-workspace", "__pycache__"),
            )
            pac_text = (tmp_app / "pac.at").read_text(encoding="utf-8")
            pac_text = pac_text.replace("../auto-get/src/front/components", str(REPO_ROOT.parent / "auto-get/src/front/components"))
            pac_text = pac_text.replace("../auto-lookup/src/front/components", str(REPO_ROOT.parent / "auto-lookup/src/front/components"))
            (tmp_app / "pac.at").write_text(pac_text, encoding="utf-8")
            proc = subprocess.run(
                [str(tool), "gen-vue", str(tmp_app)],
                cwd=str(tmp_app),
                capture_output=True,
                text=True,
                timeout=9,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            vue_root = tmp_app / "gen" / "front" / "vue" / "src"
            self.assertTrue(list(vue_root.rglob("FlowPanel.vue")), "FlowPanel.vue must be generated by gen-vue")


CASE_MAP = {
    "graph": [TestFlowGraph],
    "simulate": [TestFlowSimulate],
    "exchange": [TestDraftExchange],
    "all": [TestFlowGraph, TestFlowSimulate, TestDraftExchange],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run auto-acs-studio PLAN-004 verification suite.")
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
