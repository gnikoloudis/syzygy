"""Disk YAML storage manager for Architecture Blueprints and Task Specs."""

from __future__ import annotations

from pathlib import Path
import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple
import yaml

from app import config as app_config
from app.config import BLUEPRINTS_DIR, TASKS_DIR, ensure_directories
from app.schemas.blueprint import (
    AgentArchitecture,
    compact_pattern_config_dict,
    validate_managed_category_name,
    validate_safe_slug_id,
)
from app.schemas.task import TaskSpec
from app.utils.unicode import (
    read_text_sanitized,
    sanitize_surrogates,
    sanitize_unicode_data,
    yaml_safe_load_sanitized,
)


def _resolve_safe_yaml_path(base_dir: Path, raw_id: str, kind: str) -> Path:
    """Resolve `<base_dir>/<clean_id>.yaml` safely, rejecting traversal or invalid slug IDs."""
    clean_id = validate_safe_slug_id(raw_id, kind=kind)
    base_resolved = base_dir.resolve()
    candidate = (base_dir / f"{clean_id}.yaml").resolve()
    if candidate.parent != base_resolved:
        raise ValueError(f"Unsafe {kind} path resolved outside storage directory for {raw_id!r}.")
    return candidate


def _atomic_write_text(target_path: Path, content: str) -> None:
    """Write text atomically via a temporary file in the same directory and `os.replace`."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_path.parent,
            prefix=f".{target_path.stem}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_name = tmp_file.name
            tmp_file.write(content)
            tmp_file.flush()
        os.replace(tmp_name, target_path)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def blueprint_to_yaml(blueprint: AgentArchitecture) -> str:
    data = sanitize_unicode_data(blueprint.model_dump(mode="json"))
    if isinstance(data.get("metadata"), dict) and data["metadata"].get("category") is None:
        data["metadata"].pop("category", None)

    def _compact_mcp_server_dict(srv_dict: Any) -> None:
        if not isinstance(srv_dict, dict):
            return
        if srv_dict.get("timeout") is None:
            srv_dict.pop("timeout", None)

    def _compact_mcp_server_list(raw_list: Any) -> None:
        if not isinstance(raw_list, list):
            return
        for srv in raw_list:
            _compact_mcp_server_dict(srv)

    def _compact_memory_store_list(raw_list: Any) -> None:
        if not isinstance(raw_list, list):
            return
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            if item.get("mcp_server") is None:
                item.pop("mcp_server", None)
            else:
                _compact_mcp_server_dict(item.get("mcp_server"))
            if item.get("preload_in_context") is None:
                item.pop("preload_in_context", None)

    def _compact_command_list(raw_list: Any) -> None:
        if not isinstance(raw_list, list):
            return
        from app.commands.catalog import BUILTIN_COMMAND_IDS, normalize_command_id

        for item in raw_list:
            if not isinstance(item, dict):
                continue
            cid = normalize_command_id(str(item.get("id") or ""))
            is_builtin = cid in BUILTIN_COMMAND_IDS
            if item.get("agent") is None:
                item.pop("agent", None)
            if not item.get("assigned_agents"):
                item.pop("assigned_agents", None)
            if item.get("enabled", True) is True:
                item.pop("enabled", None)
            if item.get("bypass_stop_gates") is None:
                item.pop("bypass_stop_gates", None)
            if is_builtin:
                if not str(item.get("description") or "").strip():
                    item.pop("description", None)
                if not str(item.get("prompt") or "").strip():
                    item.pop("prompt", None)
            else:
                if item.get("description") == "":
                    item.pop("description", None)
                if item.get("prompt") == "":
                    item.pop("prompt", None)

    _compact_command_list(data.get("commands"))

    if isinstance(data.get("hooks"), list):
        for hk in data["hooks"]:
            if isinstance(hk, dict) and not str(hk.get("name") or "").strip():
                hk.pop("name", None)

    if isinstance(data.get("skills"), list):
        for sk_item in data["skills"]:
            if not isinstance(sk_item, dict):
                continue
            raw_files = sk_item.get("files")
            if not raw_files:
                sk_item.pop("files", None)
            elif isinstance(raw_files, list):
                for bf in raw_files:
                    if isinstance(bf, dict):
                        if bf.get("encoding") == "utf-8":
                            bf.pop("encoding", None)
                        if bf.get("executable") is None:
                            bf.pop("executable", None)

    _compact_mcp_server_list(data.get("mcp_servers"))

    if not data.get("memory_stores"):
        data.pop("memory_stores", None)
    else:
        _compact_memory_store_list(data.get("memory_stores"))
    if not data.get("memory_flows"):
        data.pop("memory_flows", None)
    if not data.get("auto_generate_memory_skills"):
        data.pop("auto_generate_memory_skills", None)

    def _compact_agent_memory_fields(agent_dict: Any) -> None:
        if not isinstance(agent_dict, dict):
            return
        _compact_mcp_server_list(agent_dict.get("embedded_mcp_servers"))
        if not agent_dict.get("memory_access"):
            agent_dict.pop("memory_access", None)
        if not agent_dict.get("private_memory"):
            agent_dict.pop("private_memory", None)
        else:
            _compact_memory_store_list(agent_dict.get("private_memory"))
        if agent_dict.get("native_memory_scope") is None:
            agent_dict.pop("native_memory_scope", None)

    _compact_agent_memory_fields(data.get("orchestrator"))
    if isinstance(data.get("subagents"), list):
        for sa in data["subagents"]:
            _compact_agent_memory_fields(sa)

    topo = data.get("topology")
    if isinstance(topo, dict):
        compacted_cfg = compact_pattern_config_dict(
            blueprint.topology.pattern,
            blueprint.topology.pattern_config,
        )
        if compacted_cfg:
            topo["pattern_config"] = compacted_cfg
        else:
            topo.pop("pattern_config", None)
        edges = topo.get("edges")
        if isinstance(edges, list):
            for edge in edges:
                if isinstance(edge, dict):
                    if edge.get("edge_type") == "handoff":
                        edge.pop("edge_type", None)
                    if edge.get("artifact_schema") is None:
                        edge.pop("artifact_schema", None)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def yaml_to_blueprint(raw_yaml: str) -> AgentArchitecture:
    data = yaml_safe_load_sanitized(raw_yaml)
    return AgentArchitecture.model_validate(data)


def _load_organization_config_safe() -> app_config.BlueprintOrganizationConfig:
    try:
        return app_config.get_app_config().blueprint_organization
    except Exception:
        return app_config.BlueprintOrganizationConfig()


def _dedup_preserve_order(items: List[str]) -> List[str]:
    seen: set[str] = set()
    result: List[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _dedup_categories_case_insensitive(items: List[str]) -> List[str]:
    seen_lower: set[str] = set()
    result: List[str] = []
    for raw in items:
        cleaned = raw.strip() if isinstance(raw, str) else ""
        if not cleaned or cleaned.lower() == "uncategorized":
            continue
        lowered = cleaned.lower()
        if lowered in seen_lower:
            continue
        seen_lower.add(lowered)
        result.append(cleaned)
    return result


def _normalize_tags(raw_tags: List[str]) -> List[str]:
    seen_lower: set[str] = set()
    result: List[str] = []
    for raw in raw_tags:
        if raw is None:
            continue
        cleaned = str(raw).strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in seen_lower:
            continue
        seen_lower.add(lowered)
        result.append(cleaned)
    return result


def _compute_effective_categories(
    blueprints: List[AgentArchitecture],
    org: app_config.BlueprintOrganizationConfig,
) -> Tuple[List[str], List[str], Dict[str, str]]:
    managed = _dedup_categories_case_insensitive(org.categories)
    canonical_by_lower: Dict[str, str] = {c.lower(): c for c in managed}
    extras_by_lower: Dict[str, str] = {}
    for bp in blueprints:
        cat = bp.metadata.category
        if not cat:
            continue
        lowered = cat.lower()
        if lowered == "uncategorized" or lowered in canonical_by_lower or lowered in extras_by_lower:
            continue
        extras_by_lower[lowered] = cat
    discovered_extras = sorted(extras_by_lower.values(), key=lambda c: (c.lower(), c))
    categories = managed + discovered_extras
    for extra in discovered_extras:
        canonical_by_lower[extra.lower()] = extra
    return categories, managed, canonical_by_lower


def _resolve_and_register_category(
    raw_category: Any,
    cfg: app_config.AppUserConfig,
    blueprints: List[AgentArchitecture],
) -> Tuple[Optional[str], bool]:
    if raw_category is None:
        return None, False
    if isinstance(raw_category, str) and not raw_category.strip():
        return None, False
    cleaned = validate_managed_category_name(raw_category)
    _, managed, canonical_by_lower = _compute_effective_categories(blueprints, cfg.blueprint_organization)
    lowered = cleaned.lower()
    if lowered in canonical_by_lower:
        return canonical_by_lower[lowered], False
    cfg.blueprint_organization.categories = managed + [cleaned]
    return cleaned, True


def _load_blueprints_unsorted() -> List[AgentArchitecture]:
    ensure_directories()
    blueprints: List[AgentArchitecture] = []
    for path in sorted(BLUEPRINTS_DIR.glob("*.yaml")):
        try:
            raw = read_text_sanitized(path)
            blueprints.append(yaml_to_blueprint(raw))
        except Exception as exc:
            print(f"[WARN] Failed to load blueprint {path}: {exc}")
    return blueprints


def list_blueprints() -> List[AgentArchitecture]:
    blueprints = _load_blueprints_unsorted()
    org = _load_organization_config_safe()
    pinned_set = set(org.pinned)
    order_index = {bp_id: idx for idx, bp_id in enumerate(org.order)}
    blueprints.sort(
        key=lambda bp: (
            bp.metadata.id not in pinned_set,
            order_index.get(bp.metadata.id, 10**9),
            bp.metadata.name.lower(),
            bp.metadata.id.lower(),
        )
    )
    return blueprints


def prune_blueprint_from_organization(architecture_id: str) -> None:
    cfg = app_config.get_app_config()
    org = cfg.blueprint_organization
    new_order = [bid for bid in org.order if bid != architecture_id]
    new_pinned = [bid for bid in org.pinned if bid != architecture_id]
    if new_order != org.order or new_pinned != org.pinned:
        org.order = new_order
        org.pinned = new_pinned
        app_config.save_app_config(cfg)


def migrate_blueprint_id_in_organization(previous_id: str, new_id: str) -> None:
    if not previous_id or not new_id or previous_id == new_id:
        return
    cfg = app_config.get_app_config()
    org = cfg.blueprint_organization
    new_order = _dedup_preserve_order([new_id if bid == previous_id else bid for bid in org.order])
    new_pinned = _dedup_preserve_order([new_id if bid == previous_id else bid for bid in org.pinned])
    if new_order != org.order or new_pinned != org.pinned:
        org.order = new_order
        org.pinned = new_pinned
        app_config.save_app_config(cfg)


def build_blueprint_organization_snapshot(
    blueprints: Optional[List[AgentArchitecture]] = None,
) -> Dict[str, Any]:
    bps = blueprints if blueprints is not None else list_blueprints()
    org = _load_organization_config_safe()
    existing_ids = {bp.metadata.id for bp in bps}
    categories, managed_categories, canonical_by_lower = _compute_effective_categories(bps, org)
    category_counts: Dict[str, int] = {cat: 0 for cat in categories}
    uncategorized_count = 0
    for bp in bps:
        cat = bp.metadata.category
        if cat and cat.lower() in canonical_by_lower:
            category_counts[canonical_by_lower[cat.lower()]] += 1
        else:
            uncategorized_count += 1
    pruned_pinned = _dedup_preserve_order([bid for bid in org.pinned if bid in existing_ids])
    pruned_order = _dedup_preserve_order(
        [bid for bid in org.order if bid in existing_ids] + [bp.metadata.id for bp in bps]
    )
    return {
        "categories": categories,
        "managed_categories": managed_categories,
        "category_counts": category_counts,
        "uncategorized_count": uncategorized_count,
        "order": pruned_order,
        "pinned": pruned_pinned,
    }


def reorder_blueprints(ordered_ids: List[str]) -> Dict[str, Any]:
    bps = list_blueprints()
    existing_ids = {bp.metadata.id for bp in bps}
    validated: List[str] = []
    seen: set[str] = set()
    for raw_id in ordered_ids:
        clean_id = validate_safe_slug_id(raw_id, kind="blueprint")
        if clean_id in seen:
            raise ValueError(f"Duplicate blueprint id '{clean_id}' in order payload")
        if clean_id not in existing_ids:
            raise KeyError(f"Blueprint '{clean_id}' not found")
        seen.add(clean_id)
        validated.append(clean_id)
    final_order = validated + [bp.metadata.id for bp in bps if bp.metadata.id not in seen]
    cfg = app_config.get_app_config()
    cfg.blueprint_organization.order = final_order
    app_config.save_app_config(cfg)
    return build_blueprint_organization_snapshot()


def create_blueprint_category(name: str) -> Dict[str, Any]:
    clean_name = validate_managed_category_name(name)
    bps = list_blueprints()
    cfg = app_config.get_app_config()
    _, managed_categories, canonical_by_lower = _compute_effective_categories(bps, cfg.blueprint_organization)
    if clean_name.lower() in canonical_by_lower:
        raise FileExistsError(f"Category '{canonical_by_lower[clean_name.lower()]}' already exists")
    cfg.blueprint_organization.categories = managed_categories + [clean_name]
    app_config.save_app_config(cfg)
    return build_blueprint_organization_snapshot(bps)


def reorder_blueprint_categories(categories: List[str]) -> Dict[str, Any]:
    validated: List[str] = []
    seen_lower: set[str] = set()
    for raw_name in categories:
        clean_name = validate_managed_category_name(raw_name)
        lowered = clean_name.lower()
        if lowered in seen_lower:
            raise ValueError(f"Duplicate category '{clean_name}' in order payload")
        seen_lower.add(lowered)
        validated.append(clean_name)
    cfg = app_config.get_app_config()
    existing_managed = _dedup_categories_case_insensitive(cfg.blueprint_organization.categories)
    preserved = [c for c in existing_managed if c.lower() not in seen_lower]
    cfg.blueprint_organization.categories = validated + preserved
    app_config.save_app_config(cfg)
    return build_blueprint_organization_snapshot()


def rename_blueprint_category(old_name: str, new_name: str) -> Dict[str, Any]:
    old_clean = validate_managed_category_name(old_name)
    new_clean = validate_managed_category_name(new_name)
    bps = list_blueprints()
    cfg = app_config.get_app_config()
    _, managed_categories, canonical_by_lower = _compute_effective_categories(bps, cfg.blueprint_organization)
    old_lower = old_clean.lower()
    new_lower = new_clean.lower()
    if old_lower not in canonical_by_lower:
        raise KeyError(f"Category '{old_clean}' not found")
    if old_lower != new_lower and new_lower in canonical_by_lower:
        raise FileExistsError(f"Category '{canonical_by_lower[new_lower]}' already exists")
    replaced = False
    updated_managed: List[str] = []
    for cat in managed_categories:
        if cat.lower() == old_lower:
            updated_managed.append(new_clean)
            replaced = True
        else:
            updated_managed.append(cat)
    if not replaced:
        updated_managed.append(new_clean)
    cfg.blueprint_organization.categories = updated_managed
    app_config.save_app_config(cfg)
    for bp in bps:
        if bp.metadata.category and bp.metadata.category.lower() == old_lower:
            bp.metadata = bp.metadata.model_copy(update={"category": new_clean})
            save_blueprint(bp)
    return build_blueprint_organization_snapshot()


def delete_blueprint_category(name: str) -> Dict[str, Any]:
    clean_name = validate_managed_category_name(name)
    bps = list_blueprints()
    cfg = app_config.get_app_config()
    _, managed_categories, canonical_by_lower = _compute_effective_categories(bps, cfg.blueprint_organization)
    lowered = clean_name.lower()
    if lowered not in canonical_by_lower:
        raise KeyError(f"Category '{clean_name}' not found")
    cfg.blueprint_organization.categories = [c for c in managed_categories if c.lower() != lowered]
    app_config.save_app_config(cfg)
    for bp in bps:
        if bp.metadata.category and bp.metadata.category.lower() == lowered:
            bp.metadata = bp.metadata.model_copy(update={"category": None})
            save_blueprint(bp)
    return build_blueprint_organization_snapshot()


def patch_blueprint_metadata(
    architecture_id: str,
    patch: Dict[str, Any],
) -> Tuple[AgentArchitecture, str, Path, Dict[str, Any]]:
    found = get_blueprint(architecture_id)
    if not found:
        raise KeyError(f"Blueprint '{architecture_id}' not found")
    bp, raw_yaml, path = found

    yaml_fields = {"name", "version", "description", "category", "tags"}
    has_yaml_patch = any(field in patch for field in yaml_fields)
    has_pinned_patch = "pinned" in patch and patch["pinned"] is not None

    cfg = app_config.get_app_config()
    cfg_dirty = False

    # Validate and stage all YAML metadata updates before mutating config or writing files
    updates: Dict[str, Any] = {}
    if has_yaml_patch:
        if "name" in patch:
            raw_name = patch["name"]
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise ValueError("Blueprint name cannot be empty")
            updates["name"] = raw_name.strip()
        if "version" in patch:
            raw_version = patch["version"]
            updates["version"] = str(raw_version).strip() if raw_version is not None and str(raw_version).strip() else "1.0.0"
        if "description" in patch:
            raw_desc = patch["description"]
            updates["description"] = "" if raw_desc is None else str(raw_desc).strip()
        if "tags" in patch:
            raw_tags = patch["tags"]
            if raw_tags is None:
                updates["tags"] = []
            elif not isinstance(raw_tags, list):
                raise ValueError("Tags must be a list of strings")
            else:
                updates["tags"] = _normalize_tags(raw_tags)
        if "category" in patch:
            bps = list_blueprints()
            resolved_cat, registered = _resolve_and_register_category(patch["category"], cfg, bps)
            if registered:
                cfg_dirty = True
            updates["category"] = resolved_cat

        bp.metadata = bp.metadata.model_copy(update=updates)
        bp, raw_yaml, path = save_blueprint(bp)

    if has_pinned_patch:
        target_id = bp.metadata.id
        cur_pinned = _dedup_preserve_order(list(cfg.blueprint_organization.pinned))
        if bool(patch["pinned"]):
            if target_id not in cur_pinned:
                cur_pinned.append(target_id)
        else:
            cur_pinned = [bid for bid in cur_pinned if bid != target_id]
        if cur_pinned != cfg.blueprint_organization.pinned:
            cfg.blueprint_organization.pinned = cur_pinned
            cfg_dirty = True

    if cfg_dirty:
        app_config.save_app_config(cfg)

    return bp, raw_yaml, path, build_blueprint_organization_snapshot()


def _generate_clone_slug(source_id: str, existing_ids: set[str]) -> str:
    base = re.sub(r"-copy(?:-\d+)?$", "", source_id) or source_id
    candidate = f"{base[: 128 - len('-copy')]}-copy"
    if candidate not in existing_ids:
        return candidate
    idx = 2
    while True:
        suffix = f"-copy-{idx}"
        candidate = f"{base[: 128 - len(suffix)]}{suffix}"
        if candidate not in existing_ids:
            return candidate
        idx += 1


def clone_blueprint(
    source_id: str,
    new_id: Optional[str] = None,
    name: Optional[str] = None,
    version: Optional[str] = None,
    description: Optional[str] = None,
    category: Optional[str] = None,
    category_provided: bool = False,
    tags: Optional[List[str]] = None,
    pinned: Optional[bool] = None,
) -> Tuple[AgentArchitecture, str, Path, Dict[str, Any]]:
    found = get_blueprint(source_id)
    if not found:
        raise KeyError(f"Blueprint '{source_id}' not found")
    source_bp, _, _ = found

    bps = list_blueprints()
    existing_ids = {bp.metadata.id for bp in bps}
    if new_id is not None and new_id.strip():
        target_id = validate_safe_slug_id(new_id, kind="blueprint")
        if target_id in existing_ids:
            raise FileExistsError(f"Blueprint '{target_id}' already exists")
    else:
        target_id = _generate_clone_slug(source_bp.metadata.id, existing_ids)

    cfg = app_config.get_app_config()
    if name is not None:
        if not name.strip():
            raise ValueError("Blueprint name cannot be empty")
        target_name = name.strip()
    else:
        target_name = f"{source_bp.metadata.name} (Copy)"
    target_version = version.strip() if version is not None and version.strip() else source_bp.metadata.version
    target_description = description.strip() if description is not None else source_bp.metadata.description
    target_tags = _normalize_tags(tags) if tags is not None else list(source_bp.metadata.tags)
    if category_provided:
        target_category, _ = _resolve_and_register_category(category, cfg, bps)
    else:
        target_category = source_bp.metadata.category

    cloned = source_bp.model_copy(deep=True)
    cloned.metadata = cloned.metadata.model_copy(
        update={
            "id": target_id,
            "name": target_name,
            "version": target_version,
            "description": target_description,
            "category": target_category,
            "tags": target_tags,
        }
    )
    saved_bp, raw_yaml, path = save_blueprint(cloned)

    base_order = _dedup_preserve_order(
        [bid for bid in cfg.blueprint_organization.order if bid in existing_ids and bid != target_id]
        + [bp.metadata.id for bp in bps if bp.metadata.id != target_id]
    )
    if source_bp.metadata.id in base_order:
        insert_at = base_order.index(source_bp.metadata.id) + 1
        base_order.insert(insert_at, target_id)
    else:
        base_order.append(target_id)
    cfg.blueprint_organization.order = base_order

    if pinned is not None:
        cur_pinned = _dedup_preserve_order([bid for bid in cfg.blueprint_organization.pinned if bid in existing_ids])
        if pinned:
            if target_id not in cur_pinned:
                cur_pinned.append(target_id)
        else:
            cur_pinned = [bid for bid in cur_pinned if bid != target_id]
        cfg.blueprint_organization.pinned = cur_pinned

    app_config.save_app_config(cfg)
    return saved_bp, raw_yaml, path, build_blueprint_organization_snapshot()


def get_blueprint(architecture_id: str) -> Optional[Tuple[AgentArchitecture, str, Path]]:
    ensure_directories()
    try:
        direct_path = _resolve_safe_yaml_path(BLUEPRINTS_DIR, architecture_id, "blueprint")
    except ValueError:
        return None
    clean_id = direct_path.stem
    if direct_path.exists():
        raw = read_text_sanitized(direct_path)
        return yaml_to_blueprint(raw), raw, direct_path
    for path in sorted(BLUEPRINTS_DIR.glob("*.yaml")):
        try:
            raw = read_text_sanitized(path)
            bp = yaml_to_blueprint(raw)
            if bp.metadata.id == clean_id:
                return bp, raw, path
        except Exception:
            continue
    return None


def save_blueprint(blueprint: AgentArchitecture, raw_yaml_override: Optional[str] = None) -> Tuple[AgentArchitecture, str, Path]:
    ensure_directories()
    if raw_yaml_override is not None:
        clean_override = sanitize_surrogates(raw_yaml_override)
        blueprint = yaml_to_blueprint(clean_override)
    blueprint.normalize_topology_edges()
    yaml_str = blueprint_to_yaml(blueprint)
    target_path = _resolve_safe_yaml_path(BLUEPRINTS_DIR, blueprint.metadata.id, "blueprint")
    _atomic_write_text(target_path, sanitize_surrogates(yaml_str))
    return blueprint, yaml_str, target_path


def delete_blueprint(architecture_id: str) -> bool:
    try:
        _resolve_safe_yaml_path(BLUEPRINTS_DIR, architecture_id, "blueprint")
    except ValueError:
        return False
    found = get_blueprint(architecture_id)
    if not found:
        return False
    bp, _, path = found
    path.unlink(missing_ok=True)
    prune_blueprint_from_organization(bp.metadata.id)
    return True


def task_to_yaml(task: TaskSpec) -> str:
    data = sanitize_unicode_data(task.model_dump(mode="json"))
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def yaml_to_task(raw_yaml: str) -> TaskSpec:
    data = yaml_safe_load_sanitized(raw_yaml)
    return TaskSpec.model_validate(data)


def list_tasks() -> List[TaskSpec]:
    ensure_directories()
    tasks: List[TaskSpec] = []
    for path in sorted(TASKS_DIR.glob("*.yaml")):
        try:
            raw = read_text_sanitized(path)
            tasks.append(yaml_to_task(raw))
        except Exception as exc:
            print(f"[WARN] Failed to load task {path}: {exc}")
    return tasks


def get_task(task_id: str) -> Optional[Tuple[TaskSpec, str, Path]]:
    ensure_directories()
    try:
        direct_path = _resolve_safe_yaml_path(TASKS_DIR, task_id, "task")
    except ValueError:
        return None
    clean_id = direct_path.stem
    if direct_path.exists():
        raw = read_text_sanitized(direct_path)
        return yaml_to_task(raw), raw, direct_path
    for path in sorted(TASKS_DIR.glob("*.yaml")):
        try:
            raw = read_text_sanitized(path)
            t = yaml_to_task(raw)
            if t.id == clean_id:
                return t, raw, path
        except Exception:
            continue
    return None


def save_task(task: TaskSpec, raw_yaml_override: Optional[str] = None) -> Tuple[TaskSpec, str, Path]:
    ensure_directories()
    if raw_yaml_override is not None:
        clean_override = sanitize_surrogates(raw_yaml_override)
        task = yaml_to_task(clean_override)
        yaml_str = clean_override
    else:
        yaml_str = task_to_yaml(task)
    target_path = _resolve_safe_yaml_path(TASKS_DIR, task.id, "task")
    _atomic_write_text(target_path, sanitize_surrogates(yaml_str))
    return task, yaml_str, target_path


def delete_task(task_id: str) -> bool:
    try:
        _resolve_safe_yaml_path(TASKS_DIR, task_id, "task")
    except ValueError:
        return False
    found = get_task(task_id)
    if not found:
        return False
    _, _, path = found
    path.unlink(missing_ok=True)
    return True
