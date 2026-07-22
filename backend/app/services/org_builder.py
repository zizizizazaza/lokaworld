"""
Org Builder (Phase 1.5) — build an organizational hierarchy tree for the
organization angles (company / government / institution).

Three-stage hybrid (plan-lokaworld.md §4):
  1. template seed   — a curated per-angle YAML library
  2. LLM extension   — topic-specific sub-structure (injectable `extend_fn`)
  3. user edits      — add / remove / rename

Depth (ORG_MAX_DEPTH) and node count (ORG_MAX_NODES) are capped so LLM
extension can't blow up. Every node keeps `source` (template/llm/user) for
audit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import yaml

try:
    from .population_models import (Angle, OrgNode, OrgTree,
                                    ORG_MAX_DEPTH, ORG_MAX_NODES)
except ImportError:  # standalone (tests)
    from population_models import (Angle, OrgNode, OrgTree,
                                   ORG_MAX_DEPTH, ORG_MAX_NODES)

# (angle, topic, existing_nodes) -> list of new node dicts
ExtendFn = Callable[[Angle, Optional[str], List[OrgNode]], List[Dict[str, Any]]]


def _template_base(base: Optional[Path] = None) -> Path:
    # services/org_builder.py → app/data/org_templates
    return Path(base) if base else Path(__file__).resolve().parent.parent / "data" / "org_templates"


def load_template(angle: Angle, *, base: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = _template_base(base) / f"{angle.value}.yaml"
    if not path.is_file():
        # minimal fallback root so an unknown angle still yields a tree
        return [{"node_id": "root", "level": 0, "kind": "angle_root", "name": angle.value}]
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list(data.get("nodes") or [])


def _to_node(raw: Dict[str, Any], source: str) -> Optional[OrgNode]:
    try:
        return OrgNode(
            node_id=str(raw["node_id"]),
            level=int(raw.get("level", 1)),
            kind=raw.get("kind", "department"),
            name=str(raw["name"]),
            name_en=raw.get("name_en"),
            parent_id=raw.get("parent_id"),
            source=source,
            mandate=raw.get("mandate"),
            mandate_en=raw.get("mandate_en"),
            stance_hint=raw.get("stance_hint"),
            agent_count=raw.get("agent_count"),
        )
    except (KeyError, ValueError, TypeError):
        return None


def build_org_tree(
    angle: Angle,
    *,
    topic: Optional[str] = None,
    extend_fn: Optional[ExtendFn] = None,
    user_edits: Optional[Dict[str, Any]] = None,
    tree_id: str = "org",
    template_base: Optional[Path] = None,
) -> OrgTree:
    """
    Assemble an OrgTree: template seed → optional LLM extension → user edits,
    with depth/node caps enforced throughout.

    user_edits = {"add": [node dicts], "remove": [node_ids], "rename": {id: name}}
    """
    nodes: Dict[str, OrgNode] = {}
    order: List[str] = []

    def _add(raw: Dict[str, Any], source: str) -> None:
        if len(order) >= ORG_MAX_NODES:
            return
        n = _to_node(raw, source)
        if n is None or n.level > ORG_MAX_DEPTH:
            return
        if n.node_id in nodes:            # don't duplicate ids
            return
        nodes[n.node_id] = n
        order.append(n.node_id)

    # 1. template
    for raw in load_template(angle, base=template_base):
        _add(raw, "template")

    # 2. LLM extension (topic-specific)
    if extend_fn is not None:
        try:
            extra = extend_fn(angle, topic, list(nodes.values())) or []
        except Exception:
            extra = []
        for raw in extra:
            _add(raw, "llm")

    # 3. user edits
    if user_edits:
        for nid in user_edits.get("remove", []):
            if nid in nodes and nid != "root":     # never remove the root
                nodes.pop(nid, None)
                order.remove(nid) if nid in order else None
        for nid, new_name in (user_edits.get("rename") or {}).items():
            if nid in nodes:
                nodes[nid] = nodes[nid].model_copy(update={"name": str(new_name)})
        for raw in user_edits.get("add", []):
            _add(raw, "user")

    # drop nodes whose parent no longer exists (orphans), keep root
    valid = set(nodes) | {None}
    final = [nodes[nid] for nid in order
             if nid in nodes and (nodes[nid].parent_id in valid or nodes[nid].kind == "angle_root")]
    return OrgTree(tree_id=tree_id, angle=angle, nodes=final)


# ── optional LLM-backed extension (wired to llm_adapter) ──────

_SELECT_SYS = (
    "You are an analysis dispatcher. Given a scenario and a set of departments "
    "(with their mandates), select only the departments DIRECTLY relevant to "
    "the scenario and exclude the irrelevant ones (this bounds the agents so "
    "unrelated departments don't analyse things they shouldn't). Output ONLY a "
    "JSON array of department ids."
)


def select_relevant_subtree(scenario: str, org_tree: OrgTree, *,
                            select_fn=None, complete_fn=None) -> OrgTree:
    """
    Prune the org tree to only the top-level departments relevant to the
    scenario (+ their descendants + root). This is the third boundary: only
    relevant departments participate. `select_fn(scenario, candidates)->ids`
    is injectable; default asks the LLM. Falls back to the full tree if the
    selection is empty/unavailable.
    """
    import json as _json
    import re as _re
    root = next((n for n in org_tree.nodes if n.kind == "angle_root"), None)
    candidates = (org_tree.children_of(root.node_id) if root
                  else [n for n in org_tree.nodes if not n.parent_id])
    if not candidates:
        return org_tree

    if select_fn is not None:
        chosen = set(select_fn(scenario, candidates))
    else:
        if complete_fn is None:
            try:
                from .llm_adapter import complete as complete_fn  # type: ignore
            except ImportError:
                from llm_adapter import complete as complete_fn  # type: ignore
        listing = [{"id": c.node_id, "name": c.name, "mandate": c.mandate or ""} for c in candidates]
        user = (f"Scenario: {scenario}\nDepartments: {_json.dumps(listing, ensure_ascii=False)}\n"
                "Output a JSON array of the relevant department ids.")
        chosen = set()
        try:
            m = _re.search(r"\[.*\]", complete_fn(_SELECT_SYS, user) or "", _re.DOTALL)
            if m:
                chosen = set(_json.loads(m.group(0)))
        except Exception:
            chosen = set()

    if not chosen:
        return org_tree   # fallback: don't prune to empty

    keep = {root.node_id} if root else set()

    def _add(nid):
        keep.add(nid)
        for c in org_tree.children_of(nid):
            _add(c.node_id)

    for c in candidates:
        if c.node_id in chosen or c.name in chosen:
            _add(c.node_id)
    return OrgTree(tree_id=org_tree.tree_id, angle=org_tree.angle,
                   nodes=[n for n in org_tree.nodes if n.node_id in keep])


_LOCALIZE_SYS = (
    "You adapt a generic organizational structure to a specific country or "
    "industry. Given a list of generic top-level departments and a "
    "country/industry, add the top-level departments that are SPECIFIC to that "
    "country/industry and NOT already in the generic list (add only the "
    "specific ones, do not duplicate existing ones). Output ONLY a JSON array "
    "whose items are {\"node_id\",\"name\",\"mandate\"}. LANGUAGE: write "
    "name/mandate in ENGLISH only; translate any local-language names, and "
    "never use Chinese or any other language."
)


def localize_org_tree(org_tree: OrgTree, locale: str, *,
                      adapt_fn=None, complete_fn=None) -> OrgTree:
    """
    Overlay country/industry-specific top-level departments onto the generic
    template (e.g. Qatar -> a prominent tourism ministry; a tech company -> an
    AI research institute). `adapt_fn(locale,
    existing_nodes)->[node dicts]` is injectable; default asks the LLM. New
    nodes are added under the root, deduped by id/name, capped at ORG_MAX_NODES.
    """
    import json as _json
    import re as _re
    if not locale:
        return org_tree
    root = next((n for n in org_tree.nodes if n.kind == "angle_root"), None)
    if root is None:
        return org_tree
    existing_names = {n.name for n in org_tree.nodes}
    existing_ids = {n.node_id for n in org_tree.nodes}

    if adapt_fn is not None:
        extras = adapt_fn(locale, list(org_tree.nodes)) or []
    else:
        if complete_fn is None:
            try:
                from .llm_adapter import complete as complete_fn  # type: ignore
            except ImportError:
                from llm_adapter import complete as complete_fn  # type: ignore
        top = [{"name": n.name, "mandate": n.mandate or ""}
               for n in org_tree.children_of(root.node_id)]
        user = (f"Country/industry: {locale}\nGeneric top-level departments: {_json.dumps(top, ensure_ascii=False)}\n"
                "Output a JSON array of the top-level departments specific to this country/industry.")
        extras = []
        try:
            m = _re.search(r"\[.*\]", complete_fn(_LOCALIZE_SYS, user) or "", _re.DOTALL)
            if m:
                extras = _json.loads(m.group(0))
        except Exception:
            extras = []

    nodes = list(org_tree.nodes)
    for raw in (extras if isinstance(extras, list) else []):
        if len(nodes) >= ORG_MAX_NODES:
            break
        raw = raw if isinstance(raw, dict) else {}
        nid, name = str(raw.get("node_id") or ""), str(raw.get("name") or "")
        if not name or name in existing_names or nid in existing_ids:
            continue
        node = _to_node({"node_id": nid or f"loc_{len(nodes)}", "level": 1,
                         "kind": "ministry", "name": name, "parent_id": root.node_id,
                         "mandate": raw.get("mandate")}, "llm")
        if node:
            nodes.append(node)
            existing_names.add(name)
            existing_ids.add(node.node_id)
    return OrgTree(tree_id=org_tree.tree_id, angle=org_tree.angle, nodes=nodes)


_EXTEND_SYS = (
    "You are an org-structure expert. Given an angle, a topic, and the existing "
    "organization nodes, add the subordinate departments/organizations most "
    "relevant to the topic (add only relevant ones, do not pile them up). "
    "Output ONLY a JSON array. LANGUAGE: write all names/values in ENGLISH "
    "only; translate any local-language names, and never use Chinese or any "
    "other language."
)


def llm_extend_fn(angle: Angle, topic: Optional[str], existing: List[OrgNode],
                  *, complete_fn=None) -> List[Dict[str, Any]]:
    """Default LLM extension: ask the model for topic-relevant sub-nodes."""
    import json
    import re
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            from llm_adapter import complete as complete_fn  # type: ignore
    names = ", ".join(n.name for n in existing)
    user = (f"Angle: {angle.value}\nTopic: {topic or '(unspecified)'}\nExisting nodes: {names}\n"
            'Output a JSON array whose items are: {"node_id","level","kind","name","parent_id","stance_hint"}.'
            f" Depth must not exceed {ORG_MAX_DEPTH}.")
    raw = complete_fn(_EXTEND_SYS, user)
    m = re.search(r"\[.*\]", raw or "", re.DOTALL)
    if not m:
        return []
    try:
        arr = json.loads(m.group(0))
        return arr if isinstance(arr, list) else []
    except (ValueError, TypeError):
        return []
