---
plan_id: PLAN-006
roadmap_id: ACS-16
lead_repo: auto-acs-studio
plan_revision: 1
status: archived
total_steps: 3
current_step: 3
depends_on:
  - auto-os/PLAN-149
  - auto-acs-studio/PLAN-005
---

# PLAN-006: ACS Studio `v0.6.0-rc2` 21-Capability Catalog & Guides Sync

- **Status**: archived (3/3)
- **Report**: [docs/reports/plan-006.md](../../reports/plan-006.md)
- **Upstream Snapshot**: `auto-os` `release/acs/v0.6.0-rc2/acs-catalog.public.json` (SHA-256 `ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26`, `data_class: "release"`)

## 1. Goal

Bundle the official AutoOS `v0.6.0-rc2` 21-capability / 47-record release catalog snapshot in `auto-acs-studio`, expand offline 5-way integration guides to cover all 21 capabilities (preserving `v0.5.0` and `v0.6.0-rc1` historical snapshots byte-for-byte untouched), optimize `src/back/api.at` to single-pass O(N) catalog loading within VM execution step budgets, and pass all four Studio native ACE + Vue verification suites.

## 2. Tasks

- [x] **T-01**: Bundle `resources/catalog/v0.6.0-rc2/{acs-catalog.public.json,acs-catalog.public.sha256}` verbatim from `auto-os` `origin/main` while preserving `v0.5.0` and `v0.6.0-rc1` untouched; expand `resources/guides/guides-catalog.json` to `0.6.0-rc2` covering all 21 capabilities with validated SHA-256 and runtime snippet hashes (`studio-codegen` honestly marked non-runnable `preview`/`unverified`).
- [x] **T-02**: Update `src/back/api.at` (single-pass O(N) `json.parse` + slim record projection to stay well inside VM step budgets), `src/front/store.at`, `src/front/app.at` (default `0.6.0-rc2` + avoid redundant `SetGuideMode` re-parses when `detail_tab != "guides"`), `src/front/pages/gallery.at` (add category filter chips for `Media`, `Extension`, `Intelligence`, `Document`, `Accessibility`, `Developer`), and `scripts/acs_project_gen.py`.
- [x] **T-03**: Update and pass all four Studio verification suites (`tests/studio_window.py` 11/11, `tests/studio_guides.py` 8/8, `tests/studio_flows.py --case exchange` 10/10, `tests/studio_project_gen.py` 5/5) covering `0.6.0-rc2` (21 capabilities) plus historical switching to `0.6.0-rc1` (11 capabilities) and `0.5.0` (8 capabilities).
