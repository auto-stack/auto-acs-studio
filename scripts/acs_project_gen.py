#!/usr/bin/env python3
"""ACS-19 engine for auto-acs-studio PLAN-005.

Implements:
- `acs.studio.codegen/1`: deterministic buildable AutoUI project scaffolding from validated `acs.studio.draft/1`.
- `acs.studio.merge/1`: zero-disk-touch unified diff preview, managed-marker user-edit protection, atomic backup & rollback.
- `acs.studio.exec-gate/1`: default-off explicit target-bound SHA-256 confirmation & authorized execution gate.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import difflib
import fcntl
import hashlib
import heapq
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
from typing import Any, Iterator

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

APP_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,38}[a-z0-9]$")
PRINCIPAL_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
TX_ID_RE = re.compile(r"^tx-[0-9a-f]{12,32}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,64}$")
STRICT_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

FORBIDDEN_GRANT_KEYS = frozenset({
    "grant_token",
    "creator_grant",
    "inherited_grant",
    "grants",
    "creator_grants",
    "inherited_grants",
})

FORBIDDEN_SECRET_KEY_FRAGMENTS = (
    "token",
    "secret",
    "password",
    "passwd",
    "credential",
    "api_key",
    "private_key",
    "auth_header",
    "authorization",
    "script",
    "exec",
    "shell",
    "command",
)

FORBIDDEN_VALUE_FRAGMENTS = (
    "bearer ",
    "file://",
    "/home/",
    "/users/",
    "/etc/",
    "/root/",
    "c:\\",
    "d:\\",
    "ghp_",
    "sk-",
)

MANAGED_START_RE = re.compile(r"^// @acs-managed:start:([a-z0-9_-]+)$")
MANAGED_END_RE = re.compile(r"^// @acs-managed:end:([a-z0-9_-]+)$")

DISALLOWED_CHARS_RE = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029]")
LINE_SPLIT_RE = re.compile(r"[^\r\n]*(?:\r\n|\n|\r|$)")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def has_path_hazard(raw: str, *, allow_abs: bool = True) -> bool:
    if not raw or DISALLOWED_CHARS_RE.search(raw):
        return True
    p = Path(raw)
    if not allow_abs and (p.is_absolute() or raw.startswith(("/", "\\")) or not p.parts or ":" in p.parts[0]):
        return True
    return ".." in p.parts


def has_symlink_ancestor(path: Path) -> bool:
    """Check leaf AND every ancestor component for symlinks (works even on non-existent / dangling targets)."""
    p = Path(os.path.abspath(str(path)))
    cur = p
    while True:
        if cur.is_symlink():
            return True
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return False


def contains_symlink_in_tree(root: Path) -> bool:
    if has_symlink_ancestor(root):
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
    if has_symlink_ancestor(base):
        return False
    cur = base
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return False
    return True


def resolve_within_target(target_dir: Path, rel: str) -> Path | None:
    if has_path_hazard(rel, allow_abs=False):
        return None
    rel_path = Path(rel)
    if not ensure_no_symlink_ancestors_within(target_dir, rel_path):
        return None
    base_res = target_dir.resolve()
    cand = (base_res / rel_path).resolve()
    try:
        cand.relative_to(base_res)
    except ValueError:
        return None
    return cand


def write_atomic_bytes(path: Path, data: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".acs-tmp-", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        if mode is not None:
            os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def write_atomic_text(path: Path, content: str, mode: int | None = None) -> None:
    write_atomic_bytes(path, content.encode("utf-8"), mode=mode)


def split_lines_exact(text: str) -> list[tuple[str, str]]:
    """Split text ONLY on \\r\\n, \\n, \\r (NOT \\x0b/\\u2028) returning [(content, eol), ...]."""
    out: list[tuple[str, str]] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = LINE_SPLIT_RE.match(text, pos)
        if not m or m.end() == pos:
            break
        seg = m.group(0)
        pos = m.end()
        if seg.endswith("\r\n"):
            out.append((seg[:-2], "\r\n"))
        elif seg.endswith("\n"):
            out.append((seg[:-1], "\n"))
        elif seg.endswith("\r"):
            out.append((seg[:-1], "\r"))
        else:
            out.append((seg, ""))
    return out


def scan_decoded_security(obj: Any) -> tuple[str, str]:
    """Recursively scan decoded JSON keys and values (catches Unicode escapes like \\u0074oken)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                return "DRAFT_SCHEMA_INVALID", "Non-string JSON object key."
            if DISALLOWED_CHARS_RE.search(k):
                return "DRAFT_SECURITY_REJECTED", "Control or line-separator characters rejected in draft keys."
            kl = k.lower()
            if kl in FORBIDDEN_GRANT_KEYS:
                return "INHERITED_GRANT_FORBIDDEN", f"Draft rejected: forbidden grant field '{k}'."
            for frag in FORBIDDEN_SECRET_KEY_FRAGMENTS:
                if frag in kl:
                    return "DRAFT_SECURITY_REJECTED", f"Draft rejected: forbidden security key '{k}'."
            ec, em = scan_decoded_security(v)
            if ec:
                return ec, em
    elif isinstance(obj, list):
        for item in obj:
            ec, em = scan_decoded_security(item)
            if ec:
                return ec, em
    elif isinstance(obj, str):
        if DISALLOWED_CHARS_RE.search(obj):
            return "DRAFT_SECURITY_REJECTED", "Control or Unicode line-separator characters rejected in draft strings."
        low = obj.lower()
        for frag in FORBIDDEN_VALUE_FRAGMENTS:
            if frag in low:
                return "DRAFT_SECURITY_REJECTED", "Draft rejected: embedded host path, URI, or credential detected."
        for g in ("inherited_grant", "creator_grant", "grant_token"):
            if g in low:
                return "INHERITED_GRANT_FORBIDDEN", "Draft rejected: embedded grant reference detected."
    return "", ""


def compute_topo_order(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    node_map = {nd["node_id"]: nd for nd in nodes}
    adj: dict[str, list[str]] = {nid: [] for nid in node_map}
    indeg: dict[str, int] = {nid: 0 for nid in node_map}
    for ed in edges:
        adj[ed["from_node"]].append(ed["to_node"])
        indeg[ed["to_node"]] += 1
    heap = [nid for nid, d in indeg.items() if d == 0]
    heapq.heapify(heap)
    ordered: list[dict[str, Any]] = []
    while heap:
        cur = heapq.heappop(heap)
        ordered.append(node_map[cur])
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, nxt)
    if len(ordered) != len(node_map):
        return None
    return ordered


def validate_draft(raw_text: str) -> tuple[dict[str, Any] | None, str, str]:
    if not raw_text or not raw_text.strip():
        return None, "DRAFT_EMPTY", "Draft file is empty."
    if len(raw_text.encode("utf-8")) > MAX_DRAFT_BYTES:
        return None, "DRAFT_SIZE_EXCEEDED", "Draft exceeds 32768-byte limit."
    try:
        doc = json.loads(raw_text)
    except Exception as exc:
        return None, "DRAFT_CORRUPTED", f"Draft JSON parse error: {exc}"
    if not isinstance(doc, dict):
        return None, "DRAFT_CORRUPTED", "Draft root must be a JSON object."

    # Post-parse recursive security check (defeats JSON Unicode escapes!)
    sec_code, sec_msg = scan_decoded_security(doc)
    if sec_code:
        return None, sec_code, sec_msg

    schema = doc.get("schema")
    if schema == "acs-design-sample/1":
        return None, "DRAFT_PROTOTYPE_UNSUPPORTED", "Prototype format acs-design-sample/1 requires explicit conversion."
    if schema != DRAFT_SCHEMA:
        return None, "DRAFT_SCHEMA_UNSUPPORTED", f"Unsupported draft schema '{schema}'."

    cat_ver = doc.get("catalog_version", "0.6.0-rc1")
    if not isinstance(cat_ver, str) or not STRICT_TOKEN_RE.match(cat_ver):
        return None, "DRAFT_SCHEMA_INVALID", "catalog_version must match strict safe token format."

    req_perms = doc.get("required_permissions", [])
    if not isinstance(req_perms, list) or not all(
        isinstance(p, str) and STRICT_TOKEN_RE.match(p) for p in req_perms
    ):
        return None, "DRAFT_SCHEMA_INVALID", "required_permissions must be a list of valid permission identifiers."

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

    # Strictly validate layout.instances
    for inst in instances:
        if not isinstance(inst, dict):
            return None, "DRAFT_SCHEMA_INVALID", "Layout instance must be an object."
        for req_k in ("instance_id", "capability_key", "brick_id", "slot"):
            val = inst.get(req_k)
            if not isinstance(val, str) or not STRICT_TOKEN_RE.match(val):
                return None, "DRAFT_SCHEMA_INVALID", f"Layout instance field '{req_k}' invalid."
        for opt_k in ("dep_name", "kind", "state_mode"):
            val = inst.get(opt_k, "")
            if not isinstance(val, str) or (val and not STRICT_TOKEN_RE.match(val)):
                return None, "DRAFT_SCHEMA_INVALID", f"Layout instance field '{opt_k}' invalid."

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
            or not STRICT_TOKEN_RE.match(nid)
            or not isinstance(cap, str)
            or not STRICT_TOKEN_RE.match(cap)
            or not isinstance(op, str)
            or not STRICT_TOKEN_RE.match(op)
            or not isinstance(ver, str)
            or not STRICT_TOKEN_RE.match(ver)
            or not isinstance(perm, str)
            or (perm != "" and not STRICT_TOKEN_RE.match(perm))
        ):
            return None, "DRAFT_SCHEMA_INVALID", "Flow node missing or invalid required fields."
        if nid in node_map:
            return None, "FLOW_DUPLICATE_NODE", f"Duplicate node_id '{nid}'."
        node_map[nid] = nd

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
            or not STRICT_TOKEN_RE.match(eid)
            or eid in seen_edges
            or fn not in node_map
            or tn not in node_map
            or not isinstance(ff, str)
            or not STRICT_TOKEN_RE.match(ff)
            or not isinstance(tf, str)
            or not STRICT_TOKEN_RE.match(tf)
            or not isinstance(ft, str)
            or not STRICT_TOKEN_RE.match(ft)
            or not isinstance(exp_ver, str)
            or not STRICT_TOKEN_RE.match(exp_ver)
        ):
            return None, "FLOW_EDGE_INVALID", f"Invalid edge '{eid}'."
        if fn == tn:
            return None, "FLOW_CYCLE_DETECTED", f"Self-loop detected on node '{fn}'."
        tf_l = tf.lower()
        if (ft == "image_attachment" and ("url" in tf_l or "text" in tf_l)) or (
            ft == "file_ref" and "url" in tf_l
        ):
            return None, "FLOW_TYPE_MISMATCH", f"Incompatible field binding {ff} ({ft}) -> {tf}."
        if node_map[tn]["interface_version"] != exp_ver:
            return (
                None,
                "FLOW_VERSION_MISMATCH",
                f"Edge '{eid}' expects version {exp_ver} but target node '{tn}' uses {node_map[tn]['interface_version']}.",
            )
        seen_edges.add(eid)

    if compute_topo_order(nodes, edges) is None:
        return None, "FLOW_CYCLE_DETECTED", "Flow graph contains a cycle and cannot be compiled."

    return doc, "", ""


def safe_auto_str(s: str) -> str:
    cleaned = DISALLOWED_CHARS_RE.sub(" ", s)
    return cleaned.replace("\\", "\\\\").replace("\"", "\\\"").replace("`", "")


def managed_block(block_id: str, body_lines: list[str]) -> str:
    lines = [f"// @acs-managed:start:{block_id}"]
    lines.extend(body_lines)
    lines.append(f"// @acs-managed:end:{block_id}")
    return "\n".join(lines)


def parse_managed_blocks(content: str) -> tuple[dict[str, str], str]:
    """Return ({block_id: normalized_block_text}, error_message) using exact LF/CRLF splitting."""
    blocks: dict[str, str] = {}
    cur_id: str | None = None
    cur_lines: list[str] = []
    for line, _eol in split_lines_exact(content):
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
    """Replace existing managed blocks in-place while preserving EVERY byte & EOL outside markers."""
    pairs = split_lines_exact(existing)
    out_chunks: list[str] = []
    replaced: set[str] = set()
    cur_id: str | None = None
    cur_start_eol = "\n"

    for line, eol in pairs:
        m_start = MANAGED_START_RE.match(line)
        m_end = MANAGED_END_RE.match(line)
        if m_start:
            if cur_id is not None:
                return "", [], f"Nested managed marker inside '{cur_id}'."
            cur_id = m_start.group(1)
            cur_start_eol = eol or "\n"
            if cur_id not in new_blocks:
                out_chunks.append(line + eol)
        elif m_end:
            bid = m_end.group(1)
            if cur_id != bid:
                return "", [], f"Mismatched end marker '{bid}'."
            if cur_id in new_blocks:
                nb_lines = new_blocks[cur_id].split("\n")
                for idx, nbl in enumerate(nb_lines):
                    seg_eol = eol if idx == len(nb_lines) - 1 else cur_start_eol
                    out_chunks.append(nbl + seg_eol)
                replaced.add(cur_id)
            else:
                out_chunks.append(line + eol)
            cur_id = None
        else:
            if cur_id is None or cur_id not in new_blocks:
                out_chunks.append(line + eol)
    if cur_id is not None:
        return "", [], f"Unclosed managed marker '{cur_id}'."
    missing = sorted(set(new_blocks.keys()) - replaced)
    return "".join(out_chunks), missing, ""


def collect_capabilities(doc: dict[str, Any]) -> list[str]:
    caps: set[str] = set()
    for inst in doc["layout"]["instances"]:
        caps.add(inst["capability_key"])
    for nd in doc["flow"]["nodes"]:
        caps.add(nd["capability_key"])
    return sorted(caps)


def collect_permissions(doc: dict[str, Any]) -> list[str]:
    perms: set[str] = set()
    for p in doc.get("required_permissions", []):
        if p:
            perms.add(p)
    for nd in doc["flow"]["nodes"]:
        p = nd.get("required_permission", "")
        if p:
            perms.add(p)
    return sorted(perms)


def check_rendered_output_security(files: dict[str, str]) -> tuple[bool, str]:
    for rel, content in files.items():
        low = content.lower()
        for bad in FORBIDDEN_VALUE_FRAGMENTS:
            if bad in low:
                return False, f"Generated {rel} contained forbidden token."
    return True, ""


def render_generated_project(app_name: str, doc: dict[str, Any]) -> dict[str, str]:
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
    api_at = f"// src/back/api.at — Generated ACS bindings ({CODEGEN_SCHEMA})\n\n" + api_block + "\n"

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
            "            text .store.acs_capabilities {}",
            "            text .store.acs_permissions {}",
            "            text .store.acs_flow_nodes {}",
            "            text .store.acs_status {}",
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
            for line, _ in split_lines_exact(pac.read_text(encoding="utf-8")):
                m = re.match(r'^name:\s*"([a-z][a-z0-9-]{0,38}[a-z0-9])"$', line.strip())
                if m:
                    return m.group(1)
        except Exception:
            pass
    return None


def read_utf8_safe(path: Path) -> tuple[str | None, str]:
    try:
        return path.read_bytes().decode("utf-8"), ""
    except UnicodeDecodeError:
        return None, "NON_UTF8_FILE"
    except OSError:
        return None, "IO_READ_ERROR"


def build_scaffold_plan(draft_path: Path, app_name: str, target_dir: Path) -> dict[str, Any]:
    if not APP_NAME_RE.match(app_name):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_APP_NAME", "error": "app_name must match ^[a-z][a-z0-9-]{0,38}[a-z0-9]$"}
    if has_path_hazard(str(draft_path)) or has_path_hazard(str(target_dir)):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD", "error": "Path traversal or control characters rejected."}
    if has_symlink_ancestor(draft_path) or not draft_path.is_file():
        return {"ok": False, "status": "rejected", "error_code": "DRAFT_MISSING_OR_SYMLINK", "error": "Draft file missing or symlink."}
    if has_symlink_ancestor(target_dir) or contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED", "error": "Symlink detected in target directory or ancestor."}
    if target_dir.exists() and not target_dir.is_dir():
        return {"ok": False, "status": "rejected", "error_code": "TARGET_NOT_DIRECTORY", "error": "Target path exists and is not a directory."}

    raw, rerr = read_utf8_safe(draft_path)
    if raw is None:
        return {"ok": False, "status": "rejected", "error_code": rerr, "error": "Failed to read UTF-8 draft."}
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg}

    draft_sha = sha256_text(raw)
    files = render_generated_project(app_name, doc)
    lock_doc = compute_lock_doc(app_name, draft_sha, files)
    files[LOCK_FILE] = json.dumps(lock_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    sec_ok, sec_msg = check_rendered_output_security(files)
    if not sec_ok:
        return {"ok": False, "status": "rejected", "error_code": "OUTPUT_SECURITY_VIOLATION", "error": sec_msg}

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
    if has_symlink_ancestor(draft_path) or not draft_path.is_file():
        return {"ok": False, "status": "rejected", "error_code": "DRAFT_MISSING_OR_SYMLINK", "error": "Draft file missing or symlink."}
    if has_symlink_ancestor(target_dir) or contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED", "error": "Symlink detected in target directory or ancestor."}
    if not target_dir.exists() or not target_dir.is_dir():
        return {"ok": False, "status": "missing", "error_code": "TARGET_MISSING", "error": "Target project directory does not exist."}

    raw, rerr = read_utf8_safe(draft_path)
    if raw is None:
        return {"ok": False, "status": "rejected", "error_code": rerr, "error": "Failed to read UTF-8 draft."}
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg}

    app_name = app_name_override or detect_existing_app_name(target_dir)
    if not app_name or not APP_NAME_RE.match(app_name):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_APP_NAME", "error": "Could not determine valid app_name from target project."}

    draft_sha = sha256_text(raw)
    generated = render_generated_project(app_name, doc)
    sec_ok, sec_msg = check_rendered_output_security(generated)
    if not sec_ok:
        return {"ok": False, "status": "rejected", "error_code": "OUTPUT_SECURITY_VIOLATION", "error": sec_msg}

    lock_path = target_dir / LOCK_FILE
    lock_blocks: dict[str, dict[str, str]] = {}
    lock_present = False
    existing_fingerprints: dict[str, str] = {}
    if lock_path.exists():
        lock_raw, lerr = read_utf8_safe(lock_path)
        if lock_raw is None:
            return {"ok": False, "status": "rejected", "error_code": "LOCK_CORRUPTED", "error": f"Failed to read {LOCK_FILE}: {lerr}"}
        existing_fingerprints[LOCK_FILE] = sha256_text(lock_raw)
        try:
            lk = json.loads(lock_raw)
            if (
                isinstance(lk, dict)
                and lk.get("schema") == CODEGEN_SCHEMA
                and isinstance(lk.get("managed_blocks"), dict)
                and all(
                    isinstance(k, str)
                    and isinstance(v, dict)
                    and all(isinstance(bk, str) and isinstance(bv, str) for bk, bv in v.items())
                    for k, v in lk["managed_blocks"].items()
                )
            ):
                lock_blocks = lk["managed_blocks"]
                lock_present = True
            else:
                return {"ok": False, "status": "rejected", "error_code": "LOCK_CORRUPTED", "error": "Existing .acs-studio-lock.json is invalid."}
        except Exception as exc:
            return {"ok": False, "status": "rejected", "error_code": "LOCK_CORRUPTED", "error": f"Failed to parse .acs-studio-lock.json: {exc}"}

    merged_files: dict[str, str] = {}
    diffs: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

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

        cur_content, cerr = read_utf8_safe(dest)
        if cur_content is None:
            return {"ok": False, "status": "rejected", "error_code": cerr, "error": f"Existing file {rel} is not valid UTF-8."}
        existing_fingerprints[rel] = sha256_text(cur_content)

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

    if not conflicts:
        new_lock = compute_lock_doc(app_name, draft_sha, {k: v for k, v in merged_files.items() if k != LOCK_FILE})
        lock_text = json.dumps(new_lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        merged_files[LOCK_FILE] = lock_text
        cur_lock = existing_fingerprints.get(LOCK_FILE)
        cur_lock_text = lock_path.read_text(encoding="utf-8") if cur_lock is not None else ""
        if cur_lock_text != lock_text:
            diffs.append({
                "path": LOCK_FILE,
                "action": "merge" if lock_path.exists() else "create",
                "changed": True,
                "diff": "".join(
                    difflib.unified_diff(
                        cur_lock_text.splitlines(keepends=True),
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


def validate_ledger_path(raw_ledger: str) -> tuple[Path | None, str]:
    if has_path_hazard(raw_ledger):
        return None, "LEDGER_PATH_HAZARD"
    lp = Path(raw_ledger)
    if has_symlink_ancestor(lp):
        return None, "LEDGER_SYMLINK_REJECTED"
    lock_p = Path(f"{lp}.lock")
    if has_symlink_ancestor(lock_p):
        return None, "LEDGER_SYMLINK_REJECTED"
    return lp, ""


@contextmanager
def locked_ledger(ledger_path: Path) -> Iterator[dict[str, Any]]:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = Path(f"{ledger_path}.lock")
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        if has_symlink_ancestor(ledger_path):
            raise ValueError("LEDGER_SYMLINK_REJECTED")
        if ledger_path.exists():
            raw, rerr = read_utf8_safe(ledger_path)
            if raw is None:
                raise ValueError("LEDGER_CORRUPTED")
            try:
                doc = json.loads(raw)
            except Exception as exc:
                raise ValueError("LEDGER_CORRUPTED") from exc
            if (
                not isinstance(doc, dict)
                or doc.get("schema") != EXEC_GATE_SCHEMA
                or not isinstance(doc.get("confirmations"), dict)
                or not isinstance(doc.get("revoked_principals"), list)
                or not isinstance(doc.get("audit"), list)
            ):
                raise ValueError("LEDGER_CORRUPTED")
            if not isinstance(doc.get("audit_seq"), int):
                doc["audit_seq"] = len(doc["audit"])
        else:
            doc = {
                "schema": EXEC_GATE_SCHEMA,
                "audit_seq": 0,
                "confirmations": {},
                "revoked_principals": [],
                "audit": [],
            }
        yield doc
        write_atomic_text(
            ledger_path,
            json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            mode=0o600,
        )
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def append_gate_audit(ledger: dict[str, Any], caller: str, action: str, mode: str, status: str) -> None:
    safe_caller = caller if PRINCIPAL_RE.match(caller) else "invalid_caller"
    ledger["audit_seq"] = int(ledger.get("audit_seq", 0)) + 1
    ledger["audit"].append({
        "seq": ledger["audit_seq"],
        "caller": safe_caller,
        "action": action,
        "mode": mode,
        "status": status,
    })
    if len(ledger["audit"]) > 512:
        ledger["audit"] = ledger["audit"][-512:]


def confirm_material_digest(
    mode: str, caller: str, target: str, plan_digest: str, scopes: list[str], nonce: str
) -> str:
    return sha256_text(
        canonical_json({
            "mode": mode,
            "caller": caller,
            "target": target,
            "plan_digest": plan_digest,
            "scopes": scopes,
            "nonce": nonce,
        })
    )


def cmd_issue_confirm(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER"}
    if args.mode not in ("scaffold", "merge", "real_exec"):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_MODE"}
    if not HEX64_RE.match(args.plan_digest):
        return {"ok": False, "status": "invalid_input", "error_code": "INVALID_PLAN_DIGEST"}
    if has_path_hazard(args.target):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD"}
    lp, lerr = validate_ledger_path(args.ledger)
    if lp is None:
        return {"ok": False, "status": "rejected", "error_code": lerr}

    if args.mode in ("scaffold", "merge"):
        if has_symlink_ancestor(Path(args.target)):
            return {"ok": False, "status": "rejected", "error_code": "SYMLINK_REJECTED"}
        target_norm = str(Path(args.target).resolve())
    else:
        target_norm = args.target.strip()

    scopes = sorted({s.strip() for s in (args.scopes or "").split(",") if s.strip()})
    try:
        with locked_ledger(lp) as ledger:
            if args.caller in ledger.get("revoked_principals", []):
                append_gate_audit(ledger, args.caller, "issue_confirm", args.mode, "revoked")
                return {"ok": False, "status": "unauthorized", "error_code": "PRINCIPAL_REVOKED"}
            nonce = secrets.token_hex(16)
            confirm_digest = confirm_material_digest(
                args.mode, args.caller, target_norm, args.plan_digest, scopes, nonce
            )
            ledger["confirmations"][confirm_digest] = {
                "mode": args.mode,
                "caller": args.caller,
                "target": target_norm,
                "plan_digest": args.plan_digest,
                "scopes": scopes,
                "nonce": nonce,
                "used": False,
            }
            append_gate_audit(ledger, args.caller, "issue_confirm", args.mode, "ok")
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
    except ValueError as exc:
        return {"ok": False, "status": "rejected", "error_code": str(exc)}


def consume_confirmation(
    ledger_path: Path,
    confirm_digest: str,
    mode: str,
    caller: str,
    target: str,
    plan_digest: str,
    required_scopes: list[str] | None = None,
) -> tuple[bool, str]:
    try:
        with locked_ledger(ledger_path) as ledger:
            if caller in ledger.get("revoked_principals", []):
                append_gate_audit(ledger, caller, "consume_confirm", mode, "revoked")
                return False, "PRINCIPAL_REVOKED"
            if not HEX64_RE.match(confirm_digest):
                append_gate_audit(ledger, caller, "consume_confirm", mode, "invalid_confirm_digest")
                return False, "INVALID_CONFIRM_DIGEST"
            rec = ledger["confirmations"].get(confirm_digest)
            if not isinstance(rec, dict):
                append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_missing")
                return False, "CONFIRM_NOT_FOUND"
            nonce = rec.get("nonce")
            rec_scopes = rec.get("scopes")
            if (
                not isinstance(nonce, str)
                or not isinstance(rec_scopes, list)
                or confirm_material_digest(
                    str(rec.get("mode", "")),
                    str(rec.get("caller", "")),
                    str(rec.get("target", "")),
                    str(rec.get("plan_digest", "")),
                    rec_scopes,
                    nonce,
                )
                != confirm_digest
            ):
                append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_tampered")
                return False, "CONFIRM_TAMPERED"
            if rec.get("used") is True:
                append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_already_used")
                return False, "CONFIRM_ALREADY_USED"
            if rec.get("mode") != mode or rec.get("caller") != caller or rec.get("target") != target:
                append_gate_audit(ledger, caller, "consume_confirm", mode, "confirm_target_mismatch")
                return False, "CONFIRM_TARGET_MISMATCH"
            if rec.get("plan_digest") != plan_digest:
                append_gate_audit(ledger, caller, "consume_confirm", mode, "stale_plan_digest")
                return False, "STALE_PLAN_DIGEST"
            if required_scopes:
                granted = set(rec_scopes)
                if not set(required_scopes).issubset(granted):
                    append_gate_audit(ledger, caller, "consume_confirm", mode, "scope_denied")
                    return False, "SCOPE_DENIED"
            rec["used"] = True
            append_gate_audit(ledger, caller, "consume_confirm", mode, "ok")
            return True, ""
    except ValueError as exc:
        return False, str(exc)


def execute_rollback_internal(
    target_dir: Path,
    backup_dir: Path,
    manifest: dict[str, Any],
    *,
    only_paths: set[str] | None = None,
) -> tuple[list[str], list[str], str]:
    restored: list[str] = []
    removed: list[str] = []
    backed_up = manifest.get("backed_up")
    created = manifest.get("created")
    if not isinstance(backed_up, list) or not isinstance(created, list):
        return [], [], "BACKUP_MANIFEST_CORRUPT"

    # Pre-verify ALL entries before mutating disk
    verified_backups: list[tuple[str, Path, bytes]] = []
    for entry in backed_up:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not isinstance(entry.get("sha256"), str):
            return [], [], "BACKUP_MANIFEST_CORRUPT"
        rel = entry["path"]
        dest = resolve_within_target(target_dir, rel)
        if dest is None:
            return [], [], "BACKUP_PATH_HAZARD"
        bk_file = resolve_within_target(backup_dir / "files", rel)
        if bk_file is None or not bk_file.is_file() or bk_file.is_symlink():
            return [], [], "BACKUP_FILE_MISSING"
        raw_bytes = bk_file.read_bytes()
        if sha256_bytes(raw_bytes) != entry["sha256"]:
            return [], [], "BACKUP_HASH_MISMATCH"
        if only_paths is None or rel in only_paths:
            verified_backups.append((rel, dest, raw_bytes))

    verified_created: list[tuple[str, Path]] = []
    for rel in created:
        if not isinstance(rel, str):
            return [], [], "BACKUP_MANIFEST_CORRUPT"
        dest = resolve_within_target(target_dir, rel)
        if dest is None:
            return [], [], "BACKUP_PATH_HAZARD"
        if only_paths is None or rel in only_paths:
            verified_created.append((rel, dest))

    # Perform byte-for-byte atomic restore
    for rel, dest, raw_bytes in verified_backups:
        write_atomic_bytes(dest, raw_bytes)
        restored.append(rel)

    for rel, dest in verified_created:
        if dest.exists() and not dest.is_symlink() and dest.is_file():
            dest.unlink()
            removed.append(rel)

    # Clean up empty created subdirectories & scaffold backup metadata if mode == scaffold
    if manifest.get("mode") == "scaffold":
        for rel, dest in verified_created:
            cur = dest.parent
            base = target_dir.resolve()
            while cur != base:
                try:
                    cur.rmdir()
                except OSError:
                    break
                cur = cur.parent
        # Remove tx backup directory so target_dir returns cleanly empty for re-scaffold
        for root, dirs, files in os.walk(backup_dir, topdown=False, followlinks=False):
            rp = Path(root)
            for fn in files:
                (rp / fn).unlink(missing_ok=True)
            for dn in dirs:
                try:
                    (rp / dn).rmdir()
                except OSError:
                    pass
        try:
            backup_dir.rmdir()
            (target_dir / BACKUP_ROOT_NAME).rmdir()
        except OSError:
            pass

    return restored, removed, ""


def cmd_apply(args: argparse.Namespace) -> dict[str, Any]:
    if not PRINCIPAL_RE.match(args.caller):
        return {"ok": False, "status": "unauthorized", "error_code": "INVALID_CALLER"}
    lp, lerr = validate_ledger_path(args.ledger)
    if lp is None:
        return {"ok": False, "status": "rejected", "error_code": lerr, "disk_touched": False}

    target_dir = Path(args.target_dir)
    draft_path = Path(args.draft)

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
        lp,
        args.confirm_digest or "",
        args.mode,
        args.caller,
        plan["target_dir"],
        plan["plan_digest"],
    )
    if not ok_conf:
        return {"ok": False, "status": "rejected", "error_code": err_code, "disk_touched": False}

    tx_id = f"tx-{secrets.token_hex(8)}"
    backup_root = target_dir / BACKUP_ROOT_NAME
    backup_dir = backup_root / tx_id
    target_dir.mkdir(parents=True, exist_ok=True)
    backup_root.mkdir(parents=True, exist_ok=True)
    os.chmod(backup_root, 0o700)
    backup_dir.mkdir(parents=True, exist_ok=False)
    os.chmod(backup_dir, 0o700)

    manifest: dict[str, Any] = {
        "schema": MERGE_SCHEMA,
        "tx_id": tx_id,
        "mode": args.mode,
        "caller": args.caller,
        "plan_digest": plan["plan_digest"],
        "backed_up": [],
        "created": [],
    }
    # Write non-lock files first, LOCK_FILE strictly LAST (P0-6!)
    ordered_rels = [r for r in sorted(files_to_write.keys()) if r != LOCK_FILE]
    if LOCK_FILE in files_to_write:
        ordered_rels.append(LOCK_FILE)

    for rel in ordered_rels:
        dest = target_dir / rel
        if dest.exists():
            raw_bytes = dest.read_bytes()
            bk_file = backup_dir / "files" / rel
            bk_file.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(bk_file.parent, 0o700)
            write_atomic_bytes(bk_file, raw_bytes, mode=0o600)
            manifest["backed_up"].append({"path": rel, "sha256": sha256_bytes(raw_bytes)})
        else:
            manifest["created"].append(rel)
    write_atomic_text(backup_dir / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n", mode=0o600)

    written: list[str] = []
    try:
        for rel in ordered_rels:
            dest = resolve_within_target(target_dir, rel)
            if dest is None:
                raise OSError("SYMLINK_REJECTED")
            write_atomic_text(dest, files_to_write[rel])
            written.append(rel)
    except Exception as exc:
        # Automatic rollback of ONLY actually written paths (so read-only untouched subdirs don't break rollback!)
        try:
            _rest, _rem, rb_err = execute_rollback_internal(
                target_dir, backup_dir, manifest, only_paths=set(written)
            )
            rolled_back = rb_err == ""
        except Exception:
            rolled_back = False
        return {
            "ok": False,
            "status": "write_failed_rolled_back" if rolled_back else "write_failed",
            "error_code": "APPLY_WRITE_FAILED",
            "error": str(exc),
            "tx_id": tx_id,
            "rolled_back": rolled_back,
        }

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
    if has_path_hazard(str(target_dir)) or has_symlink_ancestor(target_dir) or contains_symlink_in_tree(target_dir):
        return {"ok": False, "status": "rejected", "error_code": "SYMLINK_OR_PATH_REJECTED"}

    if args.ledger:
        lp, lerr = validate_ledger_path(args.ledger)
        if lp is None:
            return {"ok": False, "status": "rejected", "error_code": lerr}
        try:
            with locked_ledger(lp) as ledger:
                if args.caller in ledger.get("revoked_principals", []):
                    append_gate_audit(ledger, args.caller, "rollback", "merge", "revoked")
                    return {"ok": False, "status": "unauthorized", "error_code": "PRINCIPAL_REVOKED"}
        except ValueError as exc:
            return {"ok": False, "status": "rejected", "error_code": str(exc)}

    backup_dir = target_dir / BACKUP_ROOT_NAME / args.tx_id
    manifest_path = backup_dir / "manifest.json"
    if has_symlink_ancestor(manifest_path) or not manifest_path.is_file():
        return {"ok": False, "status": "missing", "error_code": "BACKUP_NOT_FOUND"}

    raw, rerr = read_utf8_safe(manifest_path)
    if raw is None:
        return {"ok": False, "status": "rejected", "error_code": "BACKUP_MANIFEST_CORRUPT"}
    try:
        manifest = json.loads(raw)
    except Exception:
        return {"ok": False, "status": "rejected", "error_code": "BACKUP_MANIFEST_CORRUPT"}

    if (
        not isinstance(manifest, dict)
        or manifest.get("tx_id") != args.tx_id
        or manifest.get("schema") != MERGE_SCHEMA
    ):
        return {"ok": False, "status": "rejected", "error_code": "BACKUP_MANIFEST_CORRUPT"}

    # P0-1 fix: enforce caller ownership on rollback!
    if manifest.get("caller") != args.caller:
        if args.ledger:
            lp, _ = validate_ledger_path(args.ledger)
            if lp is not None:
                try:
                    with locked_ledger(lp) as ledger:
                        append_gate_audit(ledger, args.caller, "rollback", "merge", "caller_mismatch")
                except ValueError:
                    pass
        return {"ok": False, "status": "unauthorized", "error_code": "ROLLBACK_CALLER_MISMATCH"}

    restored, removed, rb_err = execute_rollback_internal(target_dir, backup_dir, manifest)
    if rb_err:
        return {"ok": False, "status": "rejected", "error_code": rb_err}

    if args.ledger:
        lp, _ = validate_ledger_path(args.ledger)
        if lp is not None:
            try:
                with locked_ledger(lp) as ledger:
                    append_gate_audit(ledger, args.caller, "rollback", "merge", "ok")
            except ValueError:
                pass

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
    lp, lerr = validate_ledger_path(args.ledger)
    if lp is None:
        return {"ok": False, "status": "rejected", "error_code": lerr, "steps_executed": 0}

    if args.revoke_principal:
        try:
            with locked_ledger(lp) as ledger:
                if args.caller not in ledger["revoked_principals"]:
                    ledger["revoked_principals"].append(args.caller)
                append_gate_audit(ledger, args.caller, "revoke", "real_exec", "ok")
            return {"ok": True, "status": "revoked", "caller": args.caller}
        except ValueError as exc:
            return {"ok": False, "status": "rejected", "error_code": str(exc), "steps_executed": 0}

    # Default OFF gate (with audit)
    if not args.enable_real_exec:
        try:
            with locked_ledger(lp) as ledger:
                append_gate_audit(ledger, args.caller, "exec_gate", "real_exec", "real_exec_disabled")
        except ValueError:
            pass
        return {
            "ok": False,
            "status": "blocked",
            "error_code": "REAL_EXEC_DISABLED",
            "real_execution_enabled": False,
            "steps_executed": 0,
        }

    # Imported drafts MUST NEVER auto-execute
    if args.origin == "imported" and args.auto_exec:
        try:
            with locked_ledger(lp) as ledger:
                append_gate_audit(ledger, args.caller, "exec_gate", "real_exec", "imported_draft_no_auto_exec")
        except ValueError:
            pass
        return {
            "ok": False,
            "status": "blocked",
            "error_code": "IMPORTED_DRAFT_NO_AUTO_EXEC",
            "steps_executed": 0,
        }

    if has_path_hazard(args.draft):
        return {"ok": False, "status": "invalid_path", "error_code": "PATH_HAZARD", "steps_executed": 0}
    draft_path = Path(args.draft)
    if has_symlink_ancestor(draft_path) or not draft_path.is_file():
        return {"ok": False, "status": "rejected", "error_code": "DRAFT_MISSING_OR_SYMLINK", "steps_executed": 0}

    raw, rerr = read_utf8_safe(draft_path)
    if raw is None:
        return {"ok": False, "status": "rejected", "error_code": rerr, "steps_executed": 0}
    doc, err_code, err_msg = validate_draft(raw)
    if doc is None:
        return {"ok": False, "status": "rejected", "error_code": err_code, "error": err_msg, "steps_executed": 0}

    ordered_nodes = compute_topo_order(doc["flow"]["nodes"], doc["flow"]["edges"])
    if ordered_nodes is None:
        return {"ok": False, "status": "rejected", "error_code": "FLOW_CYCLE_DETECTED", "steps_executed": 0}

    required_scopes = collect_permissions(doc)
    plan_digest = sha256_text(
        canonical_json({
            "mode": "real_exec",
            "draft_sha256": sha256_text(raw),
            "origin": args.origin,
            "required_scopes": required_scopes,
        })
    )

    ok_conf, conf_err = consume_confirmation(
        lp,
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

    # Execute in strict topological DAG order with per-step cancel & live revocation checks!
    executed: list[dict[str, Any]] = []
    cancel_at = args.cancel_at_step
    for idx, nd in enumerate(ordered_nodes, start=1):
        if cancel_at is not None and idx >= max(1, cancel_at):
            try:
                with locked_ledger(lp) as ledger:
                    append_gate_audit(ledger, args.caller, "exec_step", "real_exec", "cancelled")
            except ValueError:
                pass
            return {
                "ok": False,
                "status": "cancelled",
                "error_code": "EXEC_CANCELLED_STOPPED",
                "stopped_before_step": idx,
                "steps_executed": len(executed),
                "trace": executed,
            }
        # Live per-step revocation re-check against locked ledger
        try:
            with locked_ledger(lp) as ledger:
                if args.caller in ledger.get("revoked_principals", []):
                    append_gate_audit(ledger, args.caller, "exec_step", "real_exec", "revoked_mid_flight")
                    return {
                        "ok": False,
                        "status": "revoked",
                        "error_code": "PRINCIPAL_REVOKED",
                        "stopped_before_step": idx,
                        "steps_executed": len(executed),
                        "trace": executed,
                    }
        except ValueError as exc:
            return {"ok": False, "status": "rejected", "error_code": str(exc), "steps_executed": len(executed)}

        executed.append({
            "step": idx,
            "node_id": nd["node_id"],
            "capability_key": nd["capability_key"],
            "operation": nd["operation"],
            "status": "authorized_executed",
        })

    try:
        with locked_ledger(lp) as ledger:
            append_gate_audit(ledger, args.caller, "exec_gate", "real_exec", "completed")
    except ValueError:
        pass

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
    p_rb.add_argument("--ledger", default="")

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
