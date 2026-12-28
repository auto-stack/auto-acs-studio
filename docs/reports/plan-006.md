# PLAN-006 Execution & Verification Report: ACS Studio `v0.6.0-rc2` Sync

- **Plan**: [docs/plans/archive/006-acs-studio-v06-rc2-sync.md](../plans/archive/006-acs-studio-v06-rc2-sync.md)
- **Date**: 2026-12-28
- **Environment**: Spark Linux ARM64 (headless Weston native ACE + `auto-ui-tool gen-vue`)

## 1. Synced Snapshot & Guides

- `resources/catalog/v0.6.0-rc2/acs-catalog.public.json`: SHA-256 `ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26` (21 capabilities, 47 records, `data_class: "release"`), byte-identical to `auto-os` `release/acs/v0.6.0-rc2/acs-catalog.public.json`.
- Historical snapshots `resources/catalog/v0.6.0-rc1/` (11 capabilities) and `resources/catalog/v0.5.0/` (8 capabilities) remain byte-for-byte untouched and verified via `HandleLoadVersion`.
- `resources/guides/guides-catalog.json`: expanded to all 21 capabilities (`catalog_version: "0.6.0-rc2"`, validated with `scripts/verify_guides.py` -> 0 errors, 0 privacy/path violations; `studio-codegen` honestly marked `unverified` preview).

## 2. Backend & Runtime Engineering Fixes

- **`src/back/api.at` (`impl_load_catalog`)**: Replaced the O(N²) `json.get_at` validation loop (which exceeded the 1M VM instruction-step budget at 47 records / 114 KB) with a single-pass `json.parse` + slim 26 KB record projection while keeping the on-disk canonical snapshot file byte-for-byte intact.
- **`src/front/app.at`**: Guarded `StudioStore.SetGuideMode` on gallery/detail navigation when `detail_tab != "guides"` to avoid unnecessary guide JSON re-parses.
- **`src/front/pages/gallery.at`**: Added category filter chips for `Media`, `Extension`, `Intelligence`, `Document`, `Accessibility`, and `Developer`.

## 3. Verification Results (Spark Linux ARM64)

| Suite | Result | Timing & Overruns |
|---|---|---|
| `python3 tests/studio_window.py --case all` | **11/11 PASS** (clean boot 21 caps, Vue codegen, 3-version parity `0.6.0-rc2`/`0.6.0-rc1`/`0.5.0`, search, platform/category, nav/error guards) | 62.8s, 0 overruns |
| `python3 tests/studio_guides.py --case all` | **8/8 PASS** (21-cap 5-way matrix, `ape-readonly-sample` + `studio-codegen` preview guard, real `downloadsfp` Brick ACE+Vue, offline copy, tamper/privacy/traversal rejection) | 29.9s, 0 overruns |
| `python3 tests/studio_flows.py --case exchange` | **10/10 PASS** (mixed/layout/flow draft round-trip, 32768/32769 & depth-9 limits, Vue flow panel, prototype/grants/corruption/malformed-edge rejection) | 61.6s, 0 overruns |
| `python3 tests/studio_project_gen.py --case all` | **5/5 PASS** (real `gen-vue` + real Wayland ACE boot of generated project, merge diff/CRLF/rollback, exec gate, live Studio ACE handlers, concurrency) | ~17.5s |
