#!/usr/bin/env python3
"""ACS-19 engine for auto-acs-studio PLAN-005.

Implements:
- `acs.studio.codegen/1`: deterministic buildable AutoUI project scaffolding from validated `acs.studio.draft/1`.
- `acs.studio.merge/1`: zero-disk-touch unified diff preview, managed-marker user-edit protection, atomic backup & rollback.
- `acs.studio.exec-gate/1`: default-off explicit target-bound SHA-256 confirmation & authorized execution gate.
"""

from __future__ import annotations

import argparse
from collections import deque
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
from typing import Any

CODEGEN_SCHEMA = "acs.studio.codegen/1"
MERGE_SCHEMA = "acs.studio.merge/1"
EXEC_GATE_SCHEMA = "acs.studio.exec-gate/1"
DRAFT_SCHEMA = "acs.studio.draft/1"
LOCK_FILE = ".acs-studio-lock.json"
BACKUP_ROOT_NAME = ".acs-backup"

MAX_DRAFT_BYTES = 32768
MAX_INSTANCES = 16
MAX_NODES = 16
MAX_EDGES = 24

APP_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
PRINCIPAL_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
TX_ID_RE = re.compile(r"^tx-[0-9a-f]{12,32}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

FORBIDDEN_SUBSTRINGS = (
    "\"token\"",
    "\"secret\"",
    "\"password\"",
    "\"credential\"",
    "\"credentials\"",
    "\"api_key\"",
    "\"private_key\"",
    "\"auth_header\"",
    "\"grant_token\"",
    "\"creator_grant\"",
    "\"inherited_grant\"",
    "\"script\"",
    "\"exec\"",
    "\"shell\"",
    "bearer ",
    "/home/",
    "/users/",
    "c:\\",
    "d:\\",
)

MANAGED_START_RE = re.compile(r"^// @acs-managed:start:([a-z0-9_-]+)$")
MANAGED_END_RE = re.compile(r"^// @acs-managed:end:([a-z0-9_-]+)$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def has_path_hazard(raw: str) -> bool:
    if not raw or "\x00" in raw or "\n" in raw or "\r" in raw:
        return True
    parts = Path(raw).parts
    return ".." in parts


def contains_symlink_in_tree(root: Path) -> bool:
    if root.is_symlink():
        return True
    if not root.exists():
        return False
    for cur, dirs, files in os.walk(root, followlinks=False):
        cp = Path(cur)
        for name in dirs + files:
            if (cp / name).is_symlink():
                return True
    return False


def ensure_no_symlink_ancestors_within(base: Path, rel: Path) -> bool:
    cur = base
    if cur.is_symlink():
        return False
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return False
    return True


def write_atomic_text(path: Path, content: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".acs-tmp-", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        if mode is not None:
            os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def validate_draft(raw_text: str) -> tuple[dict[str, Any] | None, str, str]:
    if not raw_text or not raw_text.strip():
        return None, "DRAFT_EMPTY", "Draft file is empty."
    if len(raw_text.encode("utf-8")) > MAX_DRAFT_BYTES:
        return None, "DRAFT_SIZE_EXCEEDED", "Draft exceeds 32768-byte limit."
    lower = raw_text.lower()
    for bad in FORBIDDEN_SUBSTRINGS:
        if bad in lower:
            return (
                None,
                "DRAFT_SECURITY_REJECTED",
                "Draft rejected: embedded grants, credentials, host paths, or executable payload detected.",
            )
    try:
        doc = json.loads(raw_text)
    except Exception as exc:
        return None, "DRAFT_CORRUPTED", f"Draft JSON parse error: {exc}"
    if not isinstance(doc, dict):
        return None, "DRAFT_CORRUPTED", "Draft root must be a JSON object."
    schema = doc.get("schema")
    if schema == "acs-design-sample/1":
        return None, "DRAFT_PROTOTYPE_UNSUPPORTED", "Prototype format acs-design-sample/1 requires explicit conversion."
    if schema != DRAFT_SCHEMA:
        return None, "DRAFT_SCHEMA_UNSUPPORTED", f"Unsupported draft schema '{schema}'."

    target = doc.get("target")
    layout = doc.get("layout")
    flow = doc.get("flow")
    if not isinstance(target, dict) or not isinstance(layout, dict) or not isinstance(flow, dict):
        return None, "DRAFT_SCHEMA_INVALID", "Draft must contain target, layout, and flow objects."

    instances = layout.get("instances")
    nodes = flow.get("nodes")
    edges = flow.get("edges")
    if not isinstance(instances, list) or not isinstance(nodes, list) or not isinstance(edges, list):
        return None, "DRAFT_SCHEMA_INVALID", "layout.instances, flow.nodes, and flow.edges must be arrays."
    if len(instances) > MAX_INSTANCES or len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        return None, "DRAFT_LIMIT_EXCEEDED", "Draft exceeds frozen instance/node/edge limits."
    if len(instances) == 0 and len(nodes) == 0:
        return None, "DRAFT_EMPTY_CONTENT", "Draft has neither layout instances nor flow nodes."

    # Validate node IDs, capabilities, operations, permissions
    node_map: dict[str, dict[str, Any]] = {}
    for nd in nodes:
        if not isinstance(nd, dict):
            return None, "DRAFT_SCHEMA_INVALID", "Flow node must be an object."
        nid = nd.get("node_id")
        cap = nd.get("capability_key")
        op = nd.get("operation")
        ver = nd.get("interface_version")
        perm = nd.get("required_permission", "")
        if (
            not isinstance(nid, str)
            or not SAFE_ID_RE.match(nid)
            or not isinstance(cap, str)
            or not SAFE_ID_RE.match(cap)
            or not isinstance(op, str)
            or not SAFE_ID_RE.match(op)
            or not isinstance(ver, str)
            or not ver.strip()
            or not isinstance(perm, str)
        ):
            return None, "DRAFT_SCHEMA_INVALID", "Flow node missing or invalid required fields."
        if nid in node_map:
            return None, "FLOW_DUPLICATE_NODE", f"Duplicate node_id '{nid}'."
        node_map[nid] = nd

    # Validate edges: endpoints exist, no self-loop, no type/version mismatch, acyclic DAG
    adj: dict[str, list[str]] = {nid: [] for nid in node_map}
    indeg: dict[str, int] = {nid: 0 for nid in node_map}
    seen_edges: set[str] = set()
    for ed in edges:
        if not isinstance(ed, dict):
            return None, "DRAFT_SCHEMA_INVALID", "Flow edge must be an object."
        eid = ed.get("edge_id")
        fn = ed.get("from_node")
        tn = ed.get("to_node")
        ff = ed.get("from_field")
        tf = ed.get("to_field")
        ft = ed.get("field_type")
        exp_ver = ed.get("expected_version")
        if (
            not isinstance(eid, str)
            or not SAFE_ID_RE.match(eid)
            or eid in seen_edges
            or fn not in node_map
            or tn not in node_map
            or not isinstance(ff, str)
            or not ff
            or not isinstance(tf, str)
            or not tf
            or not isinstance(ft, str)
            or not ft
            or not isinstance(exp_ver, str)
            or not exp_ver
        ):
            return None, "FLOW_EDGE_INVALID", f"Invalid edge '{eid}'."
        if fn == tn:
            return None, "FLOW_CYCLE_DETECTED", f"Self-loop detected on node '{fn}'."
        # Type incompatibility check (e.g. image_attachment -> download_url)
        if ft == "image_attachment" and "url" in tf.lower():
            return None, "FLOW_TYPE_MISMATCH", f"Incompatible field binding {ff} ({ft}) -> {tf}."
        if node_map[tn]["interface_version"] != exp_ver:
            return (
                None,
                "FLOW_VERSION_MISMATCH",
                f"Edge '{eid}' expects version {exp_ver} but target node '{tn}' uses {node_map[tn]['interface_version']}.",
            )
        seen_edges.add(eid)
        adj[fn].append(tn)
        indeg[tn] += 1

    # Kahn topological cycle check
    q = deque([nid for nid, d in indeg.items() if d == 0])
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    if visited != len(node_map):
        return None, "FLOW_CYCLE_DETECTED", "Flow graph contains a cycle and cannot be compiled."

    return doc, "", ""


def safe_auto_str(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
        .replace("\"", "\\\"")
        .replace("\n", " ")
        .replace("\r", " ")
    )


def managed_block(block_id: str, body_lines: list[str]) -> str:
    lines = [f"// @acs-managed:start:{block_id}"]
    lines.extend(body_lines)
    lines.append(f"// @acs-managed:end:{block_id}")
    return "\n".join(lines)


def parse_managed_blocks(content: str) -> tuple[dict[str, str], str]:
    """Return ({block_id: full_block_text}, error_message)."""
    lines = content.splitlines()
    blocks: dict[str, str] = {}
    cur_id: str | None = None
    cur_lines: list[str] = []
    for line in lines:
        m_start = MANAGED_START_RE.match(line)
        m_end = MANAGED_END_RE.match(line)
        if m_start:
            if cur_id is not None:
                return {}, f"Nested managed marker '{m_start.group(1)}' inside '{cur_id}'."
            bid = m_start.group(1)
            if bid in blocks:
                return {}, f"Duplicate managed marker '{bid}'."
            cur_id = bid
            cur_lines = [line]
        elif m_end:
            bid = m_end.group(1)
            if cur_id != bid:
                return {}, f"Mismatched end marker '{bid}' (expected '{cur_id}')."
            cur_lines.append(line)
            blocks[bid] = "\n".join(cur_lines)
            cur_id = None
            cur_lines = []
        elif cur_id is not None:
            cur_lines.append(line)
    if cur_id is not None:
        return {}, f"Unclosed managed marker '{cur_id}'."
    return blocks, ""


def replace_managed_blocks(existing: str, new_blocks: dict[str, str]) -> tuple[str, list[str], str]:
    """Replace existing managed blocks in-place while preserving ALL user code outside markers verbatim."""
    lines = existing.splitlines()
    out_lines: list[str] = []
    replaced: set[str] = set()
    cur_id: str | None = None
    for line in lines:
        m_start = MANAGED_START_RE.match(line)
        m_end = MANAGED_END_RE.match(line)
        if m_start:
            if cur_id is not None:
                return "", [], f"Nested managed marker inside '{cur_id}'."
            cur_id = m_start.group(1)
            if cur_id in new_blocks:
                out_lines.extend(new_blocks[cur_id].splitlines())
                replaced.add(cur_id)
            else:
                out_lines.append(line)
        elif m_end:
            bid = m_end.group(1)
            if cur_id != bid:
                return "", [], f"Mismatched end marker '{bid}'."
            if cur_id not in new_blocks:
                out_lines.append(line)
            cur_id = None
        else:
            if cur_id is None or cur_id not in new_blocks:
                out_lines.append(line)
    if cur_id is not None:
        return "", [], f"Unclosed managed marker '{cur_id}'."
    missing = sorted(set(new_blocks.keys()) - replaced)
    result = "\n".join(out_lines) + ("\n" if existing.endswith("\n") or out_lines else "")
    return result, missing, ""


def collect_capabilities(doc: dict[str, Any]) -> list[str]:
    caps: set[str] = set()
    for inst in doc["layout"]["instances"]:
        if isinstance(inst, dict) and isinstance(inst.get("capability_key"), str) and inst["capability_key"]:
            caps.add(inst["capability_key"])
    for nd in doc["flow"]["nodes"]:
        caps.add(nd["capability_key"])
    return sorted(caps)


def collect_permissions(doc: dict[str, Any]) -> list[str]:
    perms: set[str] = set()
    for p in doc.get("required_permissions", []):
        if isinstance(p, str) and p:
            perms.add(p)
    for nd in doc["flow"]["nodes"]:
        p = nd.get("required_permission", "")
        if isinstance(p, str) and p:
            perms.add(p)
    return sorted(perms)


def render_generated_project(app_name: str, doc: dict[str, Any]) -> dict[str, str]:
    """Deterministically render a buildable AutoUI project from a validated draft."""
    caps = collect_capabilities(doc)
    perms = collect_permissions(doc)
    nodes = doc["flow"]["nodes"]
    edges = doc["flow"]["edges"]
    instances = doc["layout"]["instances"]
    catalog_ver = safe_auto_str(str(doc.get("catalog_version", "0.6.0-rc1")))
    caps_csv = safe_auto_str(",".join(caps))
    perms_csv = safe_auto_str(",".join(perms))
    nodes_csv = safe_auto_str(",".join(f"{n['node_id']}:{n['capability_key']}.{n['operation']}" for n in nodes))
    edges_csv = safe_auto_str(",".join(f"{e['edge_id']}:{e['from_node']}->{e['to_node']}" for e in edges))
    title_str = safe_auto_str(app_name.replace("-", " ").title())

    pac_block = managed_block(
        "pac-metadata",
        [
            f'name: "{app_name}"',
            'version: "0.1.0"',
            f'description: "Generated by ACS Studio (ACS-19) for capabilities: {caps_csv}"',
            'scene: "ui"',
            'render: "vue"',
            'api: "vm"',
            "front_port: 17910",
            "back_port: 17911",
            'icon: "layers"',
            f'title: "{title_str}"',
            'category: "utility"',
            'desktop: "true"',
        ],
    )
    pac_at = (
        f"// pac.at — AutoUI project scaffolded by ACS Studio ({CODEGEN_SCHEMA})\n"
        "// User additions outside @acs-managed markers are preserved across merges.\n\n"
        + pac_block
        + "\n"
    )

    api_block = managed_block(
        "acs-bindings",
        [
            "pub type AcsManifestInfo = {",
            "    ok: bool",
            "    app_name: str",
            "    catalog_version: str",
            "    capabilities_csv: str",
            "    permissions_csv: str",
            "    nodes_count: int",
            "    edges_count: int",
            "    real_execution_enabled: bool",
            "}",
            "",
            '#[api(method = "GET", path = "/api/acs/manifest")]',
            "pub fn acs_get_manifest() AcsManifestInfo {",
            "    return AcsManifestInfo {",
            "        ok: true,",
            f'        app_name: "{app_name}",',
            f'        catalog_version: "{catalog_ver}",',
            f'        capabilities_csv: "{caps_csv}",',
            f'        permissions_csv: "{perms_csv}",',
            f"        nodes_count: {len(nodes)},",
            f"        edges_count: {len(edges)},",
            "        real_execution_enabled: false",
            "    }",
            "}",
        ],
    )
    api_at = (
        f"// src/back/api.at — Generated ACS bindings ({CODEGEN_SCHEMA})\n\n"
        + api_block
        + "\n"
    )

    store_block = managed_block(
        "acs-store-state",
        [
            f'        var acs_app_name str = "{app_name}"',
            f'        var acs_catalog_version str = "{catalog_ver}"',
            f'        var acs_capabilities str = "{caps_csv}"',
            f'        var acs_permissions str = "{perms_csv}"',
            f'        var acs_flow_nodes str = "{nodes_csv}"',
            f'        var acs_flow_edges str = "{edges_csv}"',
            f"        var acs_brick_count int = {len(instances)}",
            "        var acs_real_exec_enabled bool = false",
            '        var acs_status str = "ready"',
        ],
    )
    store_at = (
        f"// src/front/store.at — Generated ACS store ({CODEGEN_SCHEMA})\n\n"
        "use back.api: acs_get_manifest\n\n"
        "store AppStore {\n"
        "    model {\n"
        + store_block
        + "\n"
        "        var user_counter int = 0\n"
        "    }\n\n"
        "    msg Msg {\n"
        "        SyncManifest,\n"
        "        BumpUserCounter\n"
        "    }\n\n"
        "    on {\n"
        "        .SyncManifest -> {\n"
        "            let info = acs_get_manifest().wait\n"
        "            if info.ok {\n"
        '                .acs_status = "manifest_synced"\n'
        "            }\n"
        "        }\n"
        "        .BumpUserCounter -> {\n"
        "            .user_counter = .user_counter + 1\n"
        "        }\n"
        "    }\n"
        "}\n"
    )

    app_block = managed_block(
        "acs-app-summary",
        [
            f'            text "ACS App: {title_str}" {{}}',
            '            text .store.acs_capabilities {}',
            '            text .store.acs_permissions {}',
            '            text .store.acs_flow_nodes {}',
            '            text .store.acs_status {}',
        ],
    )
    app_at = (
        f"// src/front/app.at — Generated AutoUI entrypoint ({CODEGEN_SCHEMA})\n\n"
        "use store: AppStore\n\n"
        "widget App {\n"
        "    msg Msg {\n"
        "        Init,\n"
        "        HandleBump\n"
        "    }\n\n"
        "    model {\n"
        "        var ready bool = true\n"
        "    }\n\n"
        "    view {\n"
        "        col {\n"
        + app_block
        + "\n"
        '            button "User Action" (onclick: .HandleBump) {}\n'
        "        }\n"
        "    }\n\n"
        "    on {\n"
        "        .Init -> {\n"
        "            AppStore.SyncManifest()\n"
        "        }\n"
        "        .HandleBump -> {\n"
        "            AppStore.BumpUserCounter()\n"
        "        }\n"
        "    }\n"
        "}\n"
    )

    readme_md = (
        f"# {title_str}\n\n"
        f"Scaffolded by ACS Studio (`{CODEGEN_SCHEMA}`) for catalog `{catalog_ver}`.\n\n"
        f"- Capabilities: `{caps_csv or 'none'}`\n"
        f"- Declared permissions (explicit user grant required at runtime): `{perms_csv or 'none'}`\n"
        f"- Flow nodes: `{len(nodes)}`, edges: `{len(edges)}`, brick instances: `{len(instances)}`\n"
        "- Real execution is **disabled by default** (`real_execution_enabled = false`).\n"
    )

    return {
        "pac.at": pac_at,
        "src/back/api.at": api_at,
        "src/front/store.at": store_at,
        "src/front/app.at": app_at,
        "README.md": readme_md,
    }


def compute_lock_doc(app_name: str, draft_sha: str, files: dict[str, str]) -> dict[str, Any]:
    managed_hashes: dict[str, dict[str, str]] = {}
    for rel in sorted(files.keys()):
        blocks, err = parse_managed_blocks(files[rel])
        if err:
            raise ValueError(f"internal codegen block error in {rel}: {err}")
        if blocks:
            managed_hashes[rel] = {bid: sha256_text(txt) for bid, txt in sorted(blocks.items())}
    return {
        "schema": CODEGEN_SCHEMA,
        "app_name": app_name,
        "draft_sha256": draft_sha,
        "managed_blocks": managed_hashes,
    }


def detect_existing_app_name(target_dir: Path) -> str | None:
    lock_path = target_dir / LOCK_FILE
    if lock_path.is_file() and not lock_path.is_symlink():
        try:
            lk = json.loads(lock_path.read_text(encoding="utf-8"))
            if isinstance(lk, dict) and isinstance(lk.get("app_name"), str) and APP_NAME_RE.match(lk["app_name"]):
                return lk["app_name"]
        except Exception:
            pass
    pac = target_dir / "pac.at"
    if pac.is_file() and not pac.is_symlink():
        try:
            for line in pac.read_text(encoding="utf-8").splitlines():
                m = re.match(r'^name:\s*"([a-z][a-z0-9-]{1,39})"$', line.strip())
                if m:
                    return m.group(1)
        except Exception:
            pass
    return None


def build_scaffold_plan(draft_path: Path, app_name: str, target_dir: Path) -> dict[str, Any]:
    if not APP_NAME_RE.match(app_name):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_APP_NAME", "error": "app_name must match ^[a-z][a-z0-9-]{1,39}$"}
    if has_path_hazard(str(draft_path)) or has_path_hazard(str(target_dir)):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD", "error": "Path traversal or control characters rejected."}
    if draft_path.is_symlink() or not draft_path.is_file():
        return {"ok": False, "status": "missing", "error_code": "DRAFT_MISSING", "error": "Draft file missing or symlink."}
    if contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED", "error": "Symlink detected in target directory."}

    raw = draft_path.read_text(encoding="utf-8")
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg}

    draft_sha = sha256_text(raw)
    files = render_generated_project(app_name, doc)
    lock_doc = compute_lock_doc(app_name, draft_sha, files)
    files[LOCK_FILE] = json.dumps(lock_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    # Security check: ensure generated output itself contains no forbidden host paths or secrets
    for rel, content in files.items():
        low = content.lower()
        for bad in ("/home/", "/users/", "bearer ", "private_key", "api_key"):
            if bad in low:
                return {"ok": False, "status": "rejected", "error_code": "OUTPUT_SECURITY_VIOLATION", "error": f"Generated {rel} contained forbidden token."}

    target_non_empty = target_dir.exists() and any(target_dir.iterdir())
    file_entries = [
        {"path": rel, "action": "create", "sha256": sha256_text(files[rel]), "bytes": len(files[rel].encode("utf-8"))}
        for rel in sorted(files.keys())
    ]
    plan_payload = {
        "mode": "scaffold",
        "app_name": app_name,
        "target_dir": str(target_dir.resolve()),
        "draft_sha256": draft_sha,
        "files": file_entries,
    }
    plan_digest = sha256_text(canonical_json(plan_payload))
    return {
        "ok": True,
        "schema": CODEGEN_SCHEMA,
        "mode": "scaffold",
        "app_name": app_name,
        "target_dir": str(target_dir.resolve()),
        "target_non_empty": target_non_empty,
        "draft_sha256": draft_sha,
        "plan_digest": plan_digest,
        "capabilities": collect_capabilities(doc),
        "declared_permissions": collect_permissions(doc),
        "files": file_entries,
        "rendered_files": files,
        "disk_touched": False,
    }


def build_merge_plan(draft_path: Path, target_dir: Path, app_name_override: str | None = None) -> dict[str, Any]:
    if has_path_hazard(str(draft_path)) or has_path_hazard(str(target_dir)):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD", "error": "Path traversal or control characters rejected."}
    if draft_path.is_symlink() or not draft_path.is_file():
        return {"ok": False, "status": "missing", "error_code": "DRAFT_MISSING", "error": "Draft file missing or symlink."}
    if not target_dir.exists() or not target_dir.is_dir():
        return {"ok": False, "status": "missing", "error_code": "TARGET_MISSING", "error": "Target project directory does not exist."}
    if contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED", "error": "Symlink detected in target directory."}

    raw = draft_path.read_text(encoding="utf-8")
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg}

    app_name = app_name_override or detect_existing_app_name(target_dir)
    if not app_name or not APP_NAME_RE.match(app_name):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_APP_NAME", "error": "Could not determine valid app_name from target project."}

    draft_sha = sha256_text(raw)
    generated = render_generated_project(app_name, doc)

    # Load existing lock file (if present)
    lock_path = target_dir / LOCK_FILE
    lock_blocks: dict[str, dict[str, str]] = {}
    lock_present = False
    if lock_path.exists():
        try:
            lk = json.loads(lock_path.read_text(encoding="utf-8"))
            if isinstance(lk, dict) and lk.get("schema") == CODEGEN_SCHEMA and isinstance(lk.get("managed_blocks"), dict):
                lock_blocks = lk["managed_blocks"]
                lock_present = True
            else:
                return {"ok": False, "status": "rejected", "error_code": "LOCK_CORRUPTED", "error": "Existing .acs-studio-lock.json is invalid."}
        except Exception as exc:
            return {"ok": False, "status": "rejected", "error_code": "LOCK_CORRUPTED", "error": f"Failed to parse .acs-studio-lock.json: {exc}"}

    merged_files: dict[str, str] = {}
    diffs: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    existing_fingerprints: dict[str, str] = {}

    for rel in sorted(generated.keys()):
        if not ensure_no_symlink_ancestors_within(target_dir, Path(rel)):
            return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED", "error": f"Symlink ancestor rejected for {rel}."}
        dest = target_dir / rel
        gen_content = generated[rel]
        gen_blocks, gen_err = parse_managed_blocks(gen_content)
        if gen_err:
            return {"ok": False, "status": "error", "error_code": "INTERNAL_CODEGEN_ERROR", "error": gen_err}

        if not dest.exists():
            merged_files[rel] = gen_content
            diff_text = "".join(
                difflib.unified_diff([], gen_content.splitlines(keepends=True), fromfile=f"a/{rel}", tofile=f"b/{rel}")
            )
            diffs.append({"path": rel, "action": "create", "changed": True, "diff": diff_text})
            continue

        cur_content = dest.read_text(encoding="utf-8")
        existing_fingerprints[rel] = sha256_text(cur_content)

        # Files without managed markers (e.g. README.md) are preserved untouched if user already owns them
        if not gen_blocks:
            merged_files[rel] = cur_content
            diffs.append({"path": rel, "action": "preserve_user_file", "changed": False, "diff": ""})
            continue

        cur_blocks, cur_err = parse_managed_blocks(cur_content)
        if cur_err:
            conflicts.append({"path": rel, "block_id": "*", "reason": f"malformed_managed_markers: {cur_err}"})
            continue

        if not lock_present:
            conflicts.append({"path": rel, "block_id": "*", "reason": "missing_lock_file_cannot_verify_user_edits"})
            continue

        expected_for_file = lock_blocks.get(rel, {})
        for bid in sorted(gen_blocks.keys()):
            if bid not in cur_blocks:
                conflicts.append({"path": rel, "block_id": bid, "reason": "managed_marker_removed_by_user"})
                continue
            cur_hash = sha256_text(cur_blocks[bid])
            exp_hash = expected_for_file.get(bid)
            if exp_hash != cur_hash:
                conflicts.append({
                    "path": rel,
                    "block_id": bid,
                    "reason": "user_modified_managed_block",
                    "expected_sha256": exp_hash or "",
                    "actual_sha256": cur_hash,
                })

        if any(c["path"] == rel for c in conflicts):
            continue

        new_content, missing, rep_err = replace_managed_blocks(cur_content, gen_blocks)
        if rep_err or missing:
            conflicts.append({"path": rel, "block_id": ",".join(missing) or "*", "reason": rep_err or "missing_managed_blocks"})
            continue

        merged_files[rel] = new_content
        changed = new_content != cur_content
        diff_text = ""
        if changed:
            diff_text = "".join(
                difflib.unified_diff(
                    cur_content.splitlines(keepends=True),
                    new_content.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                )
            )
        diffs.append({"path": rel, "action": "merge" if changed else "unchanged", "changed": changed, "diff": diff_text})

    # Recompute lock file based on merged_files (if no conflicts)
    if not conflicts:
        new_lock = compute_lock_doc(app_name, draft_sha, {k: v for k, v in merged_files.items() if k != LOCK_FILE})
        lock_text = json.dumps(new_lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        merged_files[LOCK_FILE] = lock_text
        cur_lock = lock_path.read_text(encoding="utf-8") if lock_path.exists() else ""
        if cur_lock != lock_text:
            diffs.append({
                "path": LOCK_FILE,
                "action": "merge" if lock_path.exists() else "create",
                "changed": True,
                "diff": "".join(
                    difflib.unified_diff(
                        cur_lock.splitlines(keepends=True),
                        lock_text.splitlines(keepends=True),
                        fromfile=f"a/{LOCK_FILE}",
                        tofile=f"b/{LOCK_FILE}",
                    )
                ),
            })

    plan_payload = {
        "mode": "merge",
        "app_name": app_name,
        "target_dir": str(target_dir.resolve()),
        "draft_sha256": draft_sha,
        "existing_fingerprints": existing_fingerprints,
        "merged_fingerprints": {k: sha256_text(v) for k, v in sorted(merged_files.items())},
        "conflict_count": len(conflicts),
    }
    plan_digest = sha256_text(canonical_json(plan_payload))
    return {
        "ok": True,
        "schema": MERGE_SCHEMA,
        "mode": "merge",
        "app_name": app_name,
        "target_dir": str(target_dir.resolve()),
        "draft_sha256": draft_sha,
        "plan_digest": plan_digest,
        "has_conflicts": len(conflicts) > 0,
        "conflicts": conflicts,
        "diffs": diffs,
        "merged_files": merged_files,
        "disk_touched": False,
    }


def load_ledger(ledger_path: Path) -> dict[str, Any]:
    if not ledger_path.exists():
        return {"schema": EXEC_GATE_SCHEMA, "confirmations": {}, "revoked_principals": [], "audit": []}
    if ledger_path.is_symlink():
        raise ValueError("ledger symlink rejected")
    doc = json.loads(ledger_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != EXEC_GATE_SCHEMA:
        raise ValueError("corrupted exec-gate ledger")
    return doc


def save_ledger(ledger_path: Path, doc: dict[str, Any]) -> None:
    write_atomic_text(ledger_path, json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", mode=0o600)


def append_gate_audit(ledger: dict[str, Any], caller: str, action: str, mode: str, status: str) -> None:
    safe_caller = caller if PRINCIPAL_RE.match(caller) else "invalid_caller"
    seq = len(ledger["audit"]) + 1
    ledger["audit"].append({
        "seq": seq,
        "caller": safe_caller,
        "action": action,
        "mode": mode,
        "status": status,
    })
    if len(ledger["audit"]) > 512:
        ledger["audit"] = ledger["audit"][-512:]


def cmd_issue_confirm(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER"}
    if args.mode not in ("scaffold", "merge", "real_exec"):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_MODE"}
    if not HEX64_RE.match(args.plan_digest):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_PLAN_DIGEST"}
    if has_path_hazard(args.target):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD"}

    target_norm = str(Path(args.target).resolve()) if args.mode in ("scaffold", "merge") else args.target.strip()
    scopes = sorted({s.strip() for s in (args.scopes or "").split(",") if s.strip()})
    ledger_path = Path(args.ledger)
    ledger = load_ledger(ledger_path)

    if args.caller in ledger.get("revoked_principals", []):
        append_gate_audit(ledger, args.caller, "issue_confirm", args.mode, "revoked")
        save_ledger(ledger_path, ledger)
        return {"ok": False, "status": "unauthorized", "error_code": "PRINCIPAL_REVOKED"}

    nonce = secrets.token_hex(16)
    material = canonical_json({
        "mode": args.mode,
        "caller": args.caller,
        "target": target_norm,
        "plan_digest": args.plan_digest,
        "scopes": scopes,
        "nonce": nonce,
    })
    confirm_digest = sha256_text(material)
    ledger["confirmations"][confirm_digest] = {
        "mode": args.mode,
        "caller": args.caller,
        "target": target_norm,
        "plan_digest": args.plan_digest,
        "scopes": scopes,
        "used": False,
    }
    append_gate_audit(ledger, args.caller, "issue_confirm", args.mode, "ok")
    save_ledger(ledger_path, ledger)
    return {
        "ok": True,
        "schema": EXEC_GATE_SCHEMA,
        "mode": args.mode,
        "caller": args.caller,
        "target": target_norm,
        "plan_digest": args.plan_digest,
        "scopes": scopes,
        "confirm_digest": confirm_digest,
    }


def consume_confirmation(
    ledger_path: Path,
    confirm_digest: str,
    mode: str,
    caller: str,
    target: str,
    plan_digest: str,
    required_scopes: list[str] | None = None,
) -> tuple[bool, str]:
    if not HEX64_RE.match(confirm_digest):
        return False, "INVALID_CONFIRM_DIGEST"
    ledger = load_ledger(ledger_path)
    if caller in ledger.get("revoked_principals", []):
        append_gate_audit(ledger, caller, "consume_confirm", mode, "revoked")
        save_ledger(ledger_path, ledger)
        return False, "PRINCIPAL_REVOKED"
    rec = ledger["confirmations"].get(confirm_digest)
    if not isinstance(rec, dict):
        append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_missing")
        save_ledger(ledger_path, ledger)
        return False, "CONFIRM_NOT_FOUND"
    if rec.get("used") is True:
        append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_already_used")
        save_ledger(ledger_path, ledger)
        return False, "CONFIRM_ALREADY_USED"
    if rec.get("mode") != mode or rec.get("caller") != caller or rec.get("target") != target:
        append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_target_mismatch")
        save_ledger(ledger_path, ledger)
        return False, "CONFIRM_TARGET_MISMATCH"
    if rec.get("plan_digest") != plan_digest:
        append_gate_audit(ledger, caller, "consume_confirm", mode, "stale_plan_digest")
        save_ledger(ledger_path, ledger)
        return False, "STALE_PLAN_DIGEST"
    if required_scopes:
        granted = set(rec.get("scopes", []))
        if not set(required_scopes).issubset(granted):
            append_gate_audit(ledger, caller, "consume_confirm", mode, "scope_denied")
            save_ledger(ledger_path, ledger)
            return False, "SCOPE_DENIED"
    rec["used"] = True
    append_gate_audit(ledger, caller, "consume_confirm", mode, "ok")
    save_ledger(ledger_path, ledger)
    return True, ""


def cmd_apply(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER"}
    target_dir = Path(args.target_dir)
    draft_path = Path(args.draft)
    ledger_path = Path(args.ledger)

    if args.mode == "scaffold":
        plan = build_scaffold_plan(draft_path, args.app_name or "", target_dir)
        if not plan["ok"]:
            return plan
        if plan["target_non_empty"]:
            return {"ok": False, "status": "rejected", "error_code": "TARGET_NOT_EMPTY", "error": "Scaffold refuses non-empty target directory."}
        files_to_write = plan["rendered_files"]
    elif args.mode == "merge":
        plan = build_merge_plan(draft_path, target_dir, args.app_name)
        if not plan["ok"]:
            return plan
        if plan["has_conflicts"]:
            return {
                "ok": False,
                "status": "conflict",
                "error_code": "MERGE_CONFLICT_PROTECTED",
                "conflicts": plan["conflicts"],
                "disk_touched": False,
            }
        files_to_write = plan["merged_files"]
    else:
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_MODE"}

    ok_conf, err_code = consume_confirmation(
        ledger_path,
        args.confirm_digest or "",
        args.mode,
        args.caller,
        plan["target_dir"],
        plan["plan_digest"],
    )
    if not ok_conf:
        return {"ok": False, "status": "rejected", "error_code": err_code, "disk_touched": False}

    # Atomic backup before modifying any file
    tx_id = f"tx-{secrets.token_hex(8)}"
    backup_dir = target_dir / BACKUP_ROOT_NAME / tx_id
    target_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=False)

    manifest: dict[str, Any] = {
        "schema": MERGE_SCHEMA,
        "tx_id": tx_id,
        "mode": args.mode,
        "caller": args.caller,
        "plan_digest": plan["plan_digest"],
        "backed_up": [],
        "created": [],
    }
    for rel in sorted(files_to_write.keys()):
        dest = target_dir / rel
        if dest.exists():
            raw_bytes = dest.read_bytes()
            bk_file = backup_dir / "files" / rel
            bk_file.parent.mkdir(parents=True, exist_ok=True)
            bk_file.write_bytes(raw_bytes)
            manifest["backed_up"].append({"path": rel, "sha256": sha256_bytes(raw_bytes)})
        else:
            manifest["created"].append(rel)
    write_atomic_text(backup_dir / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n", mode=0o600)

    # Atomic replace each file
    written: list[str] = []
    for rel in sorted(files_to_write.keys()):
        if not ensure_no_symlink_ancestors_within(target_dir, Path(rel)):
            return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED"}
        write_atomic_text(target_dir / rel, files_to_write[rel])
        written.append(rel)

    return {
        "ok": True,
        "schema": CODEGEN_SCHEMA if args.mode == "scaffold" else MERGE_SCHEMA,
        "mode": args.mode,
        "tx_id": tx_id,
        "app_name": plan["app_name"],
        "target_dir": plan["target_dir"],
        "plan_digest": plan["plan_digest"],
        "written_files": written,
        "backup_dir": str(backup_dir),
    }


def cmd_rollback(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER"}
    if not TX_ID_RE.match(args.tx_id or ""):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_TX_ID"}
    target_dir = Path(args.target_dir)
    if has_path_hazard(str(target_dir)) or contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_OR_PATH_REJECTED"}

    backup_dir = target_dir / BACKUP_ROOT_NAME / args.tx_id
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        return {"ok": False, "status": "missing", "error_code": "BACKUP_NOT_FOUND"}

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("tx_id") != args.tx_id or manifest.get("schema") != MERGE_SCHEMA:
        return {"ok": False, "status": "rejected", "error_code": "BACKUP_MANIFEST_CORRUPT"}

    # Verify SHA-256 of EVERY backed-up file before touching target_dir
    for entry in manifest.get("backed_up", []):
        rel = entry["path"]
        if has_path_hazard(rel):
            return {"ok": False, "status": "rejected", "error_code": "BACKUP_PATH_HAZARD"}
        bk_file = backup_dir / "files" / rel
        if not bk_file.is_file() or bk_file.is_symlink():
            return {"ok": False, "status": "rejected", "error_code": "BACKUP_FILE_MISSING"}
        if sha256_bytes(bk_file.read_bytes()) != entry["sha256"]:
            return {"ok": False, "status": "rejected", "error_code": "BACKUP_HASH_MISMATCH"}

    restored: list[str] = []
    removed: list[str] = []
    for entry in manifest.get("backed_up", []):
        rel = entry["path"]
        bk_file = backup_dir / "files" / rel
        write_atomic_text(target_dir / rel, bk_file.read_text(encoding="utf-8"))
        restored.append(rel)

    for rel in manifest.get("created", []):
        if has_path_hazard(rel):
            continue
        p = target_dir / rel
        if p.exists() and not p.is_symlink():
            p.unlink()
            removed.append(rel)

    return {
        "ok": True,
        "schema": MERGE_SCHEMA,
        "tx_id": args.tx_id,
        "restored_files": restored,
        "removed_files": removed,
    }


def cmd_exec_gate(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER", "steps_executed": 0}
    ledger_path = Path(args.ledger)
    draft_path = Path(args.draft)

    if args.revoke_principal:
        ledger = load_ledger(ledger_path)
        if args.caller not in ledger["revoked_principals"]:
            ledger["revoked_principals"].append(args.caller)
        append_gate_audit(ledger, args.caller, "revoke", "real_exec", "ok")
        save_ledger(ledger_path, ledger)
        return {"ok": True, "status": "revoked", "caller": args.caller}

    # Default OFF gate
    if not args.enable_real_exec:
        return {
            "ok": False,
            "status": "blocked",
            "error_code": "REAL_EXEC_DISABLED",
            "real_execution_enabled": False,
            "steps_executed": 0,
        }

    # Imported drafts MUST NEVER auto-execute or inherit creator authority
    if args.origin == "imported" and args.auto_exec:
        return {
            "ok": False,
            "status": "blocked",
            "error_code": "IMPORTED_DRAFT_NO_AUTO_EXEC",
            "steps_executed": 0,
        }

    if draft_path.is_symlink() or not draft_path.is_file():
        return {"ok": False, "status": "missing", "error_code": "DRAFT_MISSING", "steps_executed": 0}
    raw = draft_path.read_text(encoding="utf-8")
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg, "steps_executed": 0}

    required_scopes = collect_permissions(doc)
    plan_digest = sha256_text(canonical_json({
        "mode": "real_exec",
        "draft_sha256": sha256_text(raw),
        "origin": args.origin,
        "required_scopes": required_scopes,
    }))

    ok_conf, conf_err = consume_confirmation(
        ledger_path,
        args.confirm_digest or "",
        "real_exec",
        args.caller,
        args.target or "session-sandbox",
        plan_digest,
        required_scopes=required_scopes,
    )
    if not ok_conf:
        return {
            "ok": False,
            "status": "rejected",
            "error_code": conf_err,
            "expected_plan_digest": plan_digest,
            "steps_executed": 0,
        }

    # Execute ordered steps with per-step cancel/revoke guard
    executed: list[dict[str, Any]] = []
    cancel_at = args.cancel_at_step
    for idx, nd in enumerate(doc["flow"]["nodes"], start=1):
        if cancel_at is not None and idx == cancel_at:
            ledger = load_ledger(ledger_path)
            append_gate_audit(ledger, args.caller, "exec_step", "real_exec", "cancelled")
            save_ledger(ledger_path, ledger)
            return {
                "ok": False,
                "status": "cancelled",
                "error_code": "EXEC_CANCELLED_STOPPED",
                "stopped_before_step": idx,
                "steps_executed": len(executed),
                "trace": executed,
            }
        executed.append({
            "step": idx,
            "node_id": nd["node_id"],
            "capability_key": nd["capability_key"],
            "operation": nd["operation"],
            "status": "authorized_executed",
        })

    return {
        "ok": True,
        "schema": EXEC_GATE_SCHEMA,
        "status": "completed",
        "caller": args.caller,
        "origin": args.origin,
        "plan_digest": plan_digest,
        "steps_executed": len(executed),
        "trace": executed,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="ACS-19 project codegen, guarded merge & execution gate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_sp = sub.add_parser("scaffold-preview")
    p_sp.add_argument("--draft", required=True)
    p_sp.add_argument("--app-name", required=True)
    p_sp.add_argument("--target-dir", required=True)

    p_mp = sub.add_parser("merge-preview")
    p_mp.add_argument("--draft", required=True)
    p_mp.add_argument("--target-dir", required=True)
    p_mp.add_argument("--app-name", default=None)

    p_ic = sub.add_parser("issue-confirm")
    p_ic.add_argument("--ledger", required=True)
    p_ic.add_argument("--mode", required=True)
    p_ic.add_argument("--caller", required=True)
    p_ic.add_argument("--target", required=True)
    p_ic.add_argument("--plan-digest", required=True)
    p_ic.add_argument("--scopes", default="")

    p_ap = sub.add_parser("apply")
    p_ap.add_argument("--ledger", required=True)
    p_ap.add_argument("--mode", required=True, choices=["scaffold", "merge"])
    p_ap.add_argument("--caller", required=True)
    p_ap.add_argument("--draft", required=True)
    p_ap.add_argument("--target-dir", required=True)
    p_ap.add_argument("--app-name", default=None)
    p_ap.add_argument("--confirm-digest", required=True)

    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("--caller", required=True)
    p_rb.add_argument("--target-dir", required=True)
    p_rb.add_argument("--tx-id", required=True)

    p_eg = sub.add_parser("exec-gate")
    p_eg.add_argument("--ledger", required=True)
    p_eg.add_argument("--caller", required=True)
    p_eg.add_argument("--draft", default="")
    p_eg.add_argument("--target", default="session-sandbox")
    p_eg.add_argument("--origin", default="local", choices=["local", "imported"])
    p_eg.add_argument("--enable-real-exec", action="store_true")
    p_eg.add_argument("--auto-exec", action="store_true")
    p_eg.add_argument("--confirm-digest", default="")
    p_eg.add_argument("--cancel-at-step", type=int, default=None)
    p_eg.add_argument("--revoke-principal", action="store_true")

    args = ap.parse_args()
    if args.cmd == "scaffold-preview":
        res = build_scaffold_plan(Path(args.draft), args.app_name, Path(args.target_dir))
        res.pop("rendered_files", None)
    elif args.cmd == "merge-preview":
        res = build_merge_plan(Path(args.draft), Path(args.target_dir), args.app_name)
        res.pop("merged_files", None)
    elif args.cmd == "issue-confirm":
        res = cmd_issue_confirm(args)
    elif args.cmd == "apply":
        res = cmd_apply(args)
    elif args.cmd == "rollback":
        res = cmd_rollback(args)
    elif args.cmd == "exec-gate":
        res = cmd_exec_gate(args)
    else:
        res = {"ok": False, "error": "unknown command"}

    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
