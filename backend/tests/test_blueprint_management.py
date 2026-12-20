"""Tests for Blueprint Management: categories, ordering, pinning, metadata patching, cloning, and lifecycle sync."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import config as app_config
from app.db import storage
from app.main import app
from app.schemas.blueprint import (
    MAX_CATEGORY_NAME_LEN,
    AgentArchitecture,
    BlueprintMetadata,
    OrchestratorSpec,
    normalize_blueprint_category,
    validate_managed_category_name,
)


def _make_bp(
    bp_id: str,
    name: str | None = None,
    *,
    version: str = "1.0.0",
    description: str = "",
    category: str | None = None,
    tags: list[str] | None = None,
) -> AgentArchitecture:
    return AgentArchitecture(
        metadata=BlueprintMetadata(
            id=bp_id,
            name=name or bp_id.replace("-", " ").title(),
            version=version,
            description=description,
            category=category,
            tags=tags or [],
        ),
        orchestrator=OrchestratorSpec(id="root_orchestrator", name="Orchestrator"),
    )


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Dict[str, Path]:
    bp_dir = tmp_path / "blueprints"
    bp_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "nested_data" / "app_config.json"

    monkeypatch.setattr(app_config, "BLUEPRINTS_DIR", bp_dir)
    monkeypatch.setattr(storage, "BLUEPRINTS_DIR", bp_dir)
    monkeypatch.setattr(app_config, "APP_CONFIG_PATH", cfg_path)

    return {"bp_dir": bp_dir, "cfg_path": cfg_path}


@pytest.fixture()
def client(isolated_env: Dict[str, Path]) -> TestClient:
    with TestClient(app) as c:
        yield c


def _seed_blueprints(blueprints: list[AgentArchitecture]) -> Dict[str, Path]:
    paths: Dict[str, Path] = {}
    for bp in blueprints:
        _, _, path = storage.save_blueprint(bp)
        paths[bp.metadata.id] = path
    return paths


class TestCategorySchemaAndYamlCompaction:
    def test_normalize_and_validate_category_rules(self) -> None:
        assert normalize_blueprint_category(None) is None
        assert normalize_blueprint_category("") is None
        assert normalize_blueprint_category("   \t ") is None
        assert normalize_blueprint_category("  Backend API  ") == "Backend API"
        assert normalize_blueprint_category("A" * MAX_CATEGORY_NAME_LEN) == "A" * MAX_CATEGORY_NAME_LEN

        with pytest.raises(ValueError, match="string"):
            normalize_blueprint_category(123)
        with pytest.raises(ValueError):
            normalize_blueprint_category("bad\x00name")
        with pytest.raises(ValueError):
            normalize_blueprint_category("bad\nname")
        with pytest.raises(ValueError):
            normalize_blueprint_category("bad\x7fname")
        with pytest.raises(ValueError):
            normalize_blueprint_category("team/backend")
        with pytest.raises(ValueError):
            normalize_blueprint_category("team\\backend")
        with pytest.raises(ValueError):
            normalize_blueprint_category("A" * (MAX_CATEGORY_NAME_LEN + 1))

        assert validate_managed_category_name("  SDLC  ") == "SDLC"
        with pytest.raises(ValueError, match="empty"):
            validate_managed_category_name("   ")
        with pytest.raises(ValueError, match="reserved"):
            validate_managed_category_name("Uncategorized")
        with pytest.raises(ValueError, match="reserved"):
            validate_managed_category_name("  uncategorized  ")

    def test_metadata_category_validator_and_hand_edited_yaml(self) -> None:
        meta = BlueprintMetadata(id="demo", name="Demo", category="  Analytics  ")
        assert meta.category == "Analytics"

        meta_uncat = BlueprintMetadata(id="demo", name="Demo", category="uncategorized")
        assert meta_uncat.category is None

        meta_blank = BlueprintMetadata(id="demo", name="Demo", category="   ")
        assert meta_blank.category is None

        with pytest.raises(ValidationError):
            BlueprintMetadata(id="demo", name="Demo", category="bad/cat")

        # Hand-edited YAML with uncategorized should load cleanly as None
        raw_yaml = """
metadata:
  id: hand-edited
  name: Hand Edited
  category: Uncategorized
orchestrator:
  id: root_orchestrator
  name: Lead
"""
        parsed = storage.yaml_to_blueprint(raw_yaml)
        assert parsed.metadata.category is None

    def test_yaml_compaction_omits_none_and_persists_category(self) -> None:
        bp_none = _make_bp("no-cat", category=None)
        yaml_none = storage.blueprint_to_yaml(bp_none)
        assert "category:" not in yaml_none

        bp_cat = _make_bp("with-cat", category="Research")
        yaml_cat = storage.blueprint_to_yaml(bp_cat)
        assert "category: Research" in yaml_cat
        assert storage.yaml_to_blueprint(yaml_cat).metadata.category == "Research"


class TestConfigMonkeypatchAndAtomicWrite:
    def test_get_and_save_app_config_use_dynamic_path_without_real_data_dir(
        self, isolated_env: Dict[str, Path]
    ) -> None:
        cfg_path = isolated_env["cfg_path"]
        assert not cfg_path.exists()
        assert not cfg_path.parent.exists()

        cfg = app_config.get_app_config()
        assert cfg_path.exists()
        assert cfg.blueprint_organization.categories == []
        assert cfg.blueprint_organization.order == []
        assert cfg.blueprint_organization.pinned == []

        org = app_config.BlueprintOrganizationConfig(
            categories=["Core"],
            order=["alpha"],
            pinned=["alpha"],
        )
        saved_org = app_config.save_blueprint_organization_config(org)
        assert saved_org == org
        assert app_config.get_blueprint_organization_config() == org

        # Ensure no leftover temp files remain next to app_config.json
        assert [p.name for p in cfg_path.parent.iterdir()] == ["app_config.json"]
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        assert raw["blueprint_organization"] == {
            "categories": ["Core"],
            "order": ["alpha"],
            "pinned": ["alpha"],
        }


class TestHybridPersistenceAndSorting:
    def test_order_and_pin_never_modify_yaml_files(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        paths = _seed_blueprints(
            [
                _make_bp("alpha", "Alpha"),
                _make_bp("beta", "Beta"),
                _make_bp("gamma", "Gamma"),
            ]
        )
        before_bytes = {bid: p.read_bytes() for bid, p in paths.items()}
        before_mtimes = {bid: p.stat().st_mtime_ns for bid, p in paths.items()}

        time.sleep(0.02)

        resp_order = client.put(
            "/api/blueprints/order",
            json={"ordered_ids": ["gamma", "alpha", "beta"]},
        )
        assert resp_order.status_code == 200
        assert resp_order.json()["order"] == ["gamma", "alpha", "beta"]

        resp_pin = client.patch(
            "/api/blueprints/beta/metadata",
            json={"pinned": True},
        )
        assert resp_pin.status_code == 200
        assert resp_pin.json()["organization"]["pinned"] == ["beta"]

        # Exact byte content AND mtime must be untouched on every YAML file
        for bid, p in paths.items():
            assert p.read_bytes() == before_bytes[bid], f"YAML bytes changed for {bid}"
            assert p.stat().st_mtime_ns == before_mtimes[bid], f"YAML mtime changed for {bid}"

        # Verify temp app_config.json holds organization state
        cfg_data = json.loads(isolated_env["cfg_path"].read_text(encoding="utf-8"))
        assert cfg_data["blueprint_organization"]["order"] == ["gamma", "alpha", "beta"]
        assert cfg_data["blueprint_organization"]["pinned"] == ["beta"]

        # Deterministic sort: pinned -> custom order -> alphabetical fallback
        listed = [bp["metadata"]["id"] for bp in client.get("/api/blueprints").json()]
        assert listed == ["beta", "gamma", "alpha"]

    def test_list_blueprints_deterministic_sorting_with_fallback(
        self, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints(
            [
                _make_bp("z-bp", "Zeta"),
                _make_bp("a-bp", "Alpha"),
                _make_bp("m-bp", "Middle"),
                _make_bp("b-bp", "Bravo"),
                _make_bp("p2-bp", "Pin Two"),
                _make_bp("p1-bp", "Pin One"),
            ]
        )
        app_config.save_blueprint_organization_config(
            app_config.BlueprintOrganizationConfig(
                order=["m-bp", "p2-bp", "z-bp"],
                pinned=["p1-bp", "p2-bp"],
            )
        )
        # Pinned first (p2-bp has order index 1, p1-bp fallback -> Pin One vs Pin Two?
        # order_index for p2-bp is 1, p1-bp is 10**9 -> p2-bp before p1-bp),
        # then ordered unpinned (m-bp, z-bp),
        # then alphabetical fallback (a-bp, b-bp).
        ids = [bp.metadata.id for bp in storage.list_blueprints()]
        assert ids == ["p2-bp", "p1-bp", "m-bp", "z-bp", "a-bp", "b-bp"]

    def test_reorder_blueprints_validation(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints([_make_bp("alpha", "Alpha"), _make_bp("beta", "Beta"), _make_bp("gamma", "Gamma")])

        # Duplicate ID -> 400
        resp_dup = client.put("/api/blueprints/order", json={"ordered_ids": ["alpha", "alpha"]})
        assert resp_dup.status_code == 400

        # Invalid slug -> 400
        resp_bad = client.put("/api/blueprints/order", json={"ordered_ids": ["../escape"]})
        assert resp_bad.status_code == 400

        # Unknown ID -> 404
        resp_missing = client.put("/api/blueprints/order", json={"ordered_ids": ["does-not-exist"]})
        assert resp_missing.status_code == 404

        # Partial list preserves omitted existing blueprints at the end in current relative order
        resp_partial = client.put("/api/blueprints/order", json={"ordered_ids": ["gamma"]})
        assert resp_partial.status_code == 200
        assert resp_partial.json()["order"] == ["gamma", "alpha", "beta"]


class TestManagedCategoriesCRUD:
    def test_categories_crud_discovery_rename_and_non_destructive_delete(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints(
            [
                _make_bp("bp-1", "BP 1", category="LegacyDiscovered"),
                _make_bp("bp-2", "BP 2", category="legacydiscovered"),
                _make_bp("bp-3", "BP 3", category=None),
            ]
        )

        # GET organization discovers YAML categories and counts case-insensitively
        snap = client.get("/api/blueprints/organization").json()
        assert snap["categories"] == ["LegacyDiscovered"]
        assert snap["managed_categories"] == []
        assert snap["category_counts"] == {"LegacyDiscovered": 2}
        assert snap["uncategorized_count"] == 1

        # Create managed category
        r_create = client.post("/api/blueprints/categories", json={"name": "SDLC"})
        assert r_create.status_code == 200
        assert r_create.json()["managed_categories"] == ["SDLC"]
        assert r_create.json()["categories"] == ["SDLC", "LegacyDiscovered"]

        r_create2 = client.post("/api/blueprints/categories", json={"name": "Analytics"})
        assert r_create2.status_code == 200

        # Duplicate (case-insensitive) with managed or YAML-discovered -> 409
        assert client.post("/api/blueprints/categories", json={"name": "sdlc"}).status_code == 409
        assert client.post("/api/blueprints/categories", json={"name": "legacydiscovered"}).status_code == 409

        # Invalid names -> 400
        assert client.post("/api/blueprints/categories", json={"name": "Uncategorized"}).status_code == 400
        assert client.post("/api/blueprints/categories", json={"name": "bad/slash"}).status_code == 400
        assert client.post("/api/blueprints/categories", json={"name": "   "}).status_code == 400

        # Reorder categories preserves omitted managed categories at the end
        r_reorder_dup = client.put("/api/blueprints/categories/order", json={"categories": ["SDLC", "sdlc"]})
        assert r_reorder_dup.status_code == 400

        r_reorder = client.put("/api/blueprints/categories/order", json={"categories": ["Analytics"]})
        assert r_reorder.status_code == 200
        assert r_reorder.json()["managed_categories"] == ["Analytics", "SDLC"]

        # Rename YAML-discovered category propagates to matching YAML files and registers in managed_categories
        r_rename_conflict = client.patch(
            "/api/blueprints/categories/LegacyDiscovered",
            json={"new_name": "analytics"},
        )
        assert r_rename_conflict.status_code == 409

        r_rename_missing = client.patch(
            "/api/blueprints/categories/NoSuchCat",
            json={"new_name": "Renamed"},
        )
        assert r_rename_missing.status_code == 404

        r_rename_bad = client.patch(
            "/api/blueprints/categories/LegacyDiscovered",
            json={"new_name": "Uncategorized"},
        )
        assert r_rename_bad.status_code == 400

        r_rename = client.patch(
            "/api/blueprints/categories/LegacyDiscovered",
            json={"new_name": "Modern Engineering"},
        )
        assert r_rename.status_code == 200
        rename_snap = r_rename.json()
        assert "Modern Engineering" in rename_snap["managed_categories"]
        assert "LegacyDiscovered" not in rename_snap["categories"]
        assert rename_snap["category_counts"]["Modern Engineering"] == 2
        assert storage.get_blueprint("bp-1")[0].metadata.category == "Modern Engineering"
        assert storage.get_blueprint("bp-2")[0].metadata.category == "Modern Engineering"

        # Case-only rename works without 409 conflict
        r_case = client.patch(
            "/api/blueprints/categories/sdlc",
            json={"new_name": "SDLC Workflows"},
        )
        assert r_case.status_code == 200
        assert "SDLC Workflows" in r_case.json()["managed_categories"]

        # Delete missing -> 404; invalid -> 400
        assert client.delete("/api/blueprints/categories/NoSuchCat").status_code == 404
        assert client.delete("/api/blueprints/categories/Uncategorized").status_code == 400

        # Delete clears category to None on blueprints without deleting them
        r_del = client.delete("/api/blueprints/categories/Modern Engineering")
        assert r_del.status_code == 200
        del_snap = r_del.json()
        assert "Modern Engineering" not in del_snap["categories"]
        assert del_snap["uncategorized_count"] == 3
        bp1 = storage.get_blueprint("bp-1")
        assert bp1 is not None
        assert bp1[0].metadata.category is None
        assert "category:" not in bp1[1]


class TestMetadataPatchCloneAndLifecycle:
    def test_patch_metadata_partial_updates_null_clear_and_auto_register(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints(
            [
                _make_bp(
                    "svc",
                    "Service",
                    version="1.0.0",
                    description="Initial",
                    category="Core",
                    tags=["backend"],
                )
            ]
        )

        # Missing blueprint -> 404
        assert client.patch("/api/blueprints/missing/metadata", json={"name": "X"}).status_code == 404

        # Omitted category leaves it intact; tags deduplicated case-insensitively
        r1 = client.patch(
            "/api/blueprints/svc/metadata",
            json={"description": "Updated", "tags": [" Backend ", "API", "api", ""]},
        )
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["blueprint"]["metadata"]["category"] == "Core"
        assert body1["blueprint"]["metadata"]["description"] == "Updated"
        assert body1["blueprint"]["metadata"]["tags"] == ["Backend", "API"]

        # New category auto-registers in managed_categories
        r2 = client.patch(
            "/api/blueprints/svc/metadata",
            json={"category": "Platform"},
        )
        assert r2.status_code == 200
        assert r2.json()["blueprint"]["metadata"]["category"] == "Platform"
        assert "Platform" in r2.json()["organization"]["managed_categories"]

        # Canonical casing reused for case-insensitive match
        r3 = client.patch(
            "/api/blueprints/svc/metadata",
            json={"category": "platform"},
        )
        assert r3.status_code == 200
        assert r3.json()["blueprint"]["metadata"]["category"] == "Platform"

        # Explicit null clears category
        r4 = client.patch(
            "/api/blueprints/svc/metadata",
            json={"category": None},
        )
        assert r4.status_code == 200
        assert r4.json()["blueprint"]["metadata"]["category"] is None
        assert "category:" not in r4.json()["raw_yaml"]

    def test_clone_blueprint_slugs_order_insertion_overrides_and_conflict(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints(
            [
                _make_bp("alpha", "Alpha", category="Core", tags=["t1"]),
                _make_bp("beta", "Beta"),
            ]
        )
        client.put("/api/blueprints/order", json={"ordered_ids": ["alpha", "beta"]})

        # Missing source -> 404
        assert client.post("/api/blueprints/unknown/clone", json={}).status_code == 404

        # First auto clone inserts immediately after alpha
        r1 = client.post("/api/blueprints/alpha/clone", json={})
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["blueprint"]["metadata"]["id"] == "alpha-copy"
        assert b1["blueprint"]["metadata"]["name"] == "Alpha (Copy)"
        assert b1["blueprint"]["metadata"]["category"] == "Core"
        assert b1["organization"]["order"] == ["alpha", "alpha-copy", "beta"]

        # Second auto clone from alpha (or from alpha-copy!) avoids collision cleanly
        r2 = client.post("/api/blueprints/alpha-copy/clone", json={"pinned": True})
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["blueprint"]["metadata"]["id"] == "alpha-copy-2"
        assert "alpha-copy-2" in b2["organization"]["pinned"]
        assert b2["organization"]["order"] == ["alpha", "alpha-copy", "alpha-copy-2", "beta"]

        # Explicit overrides + clear category + auto-register override
        r3 = client.post(
            "/api/blueprints/alpha/clone",
            json={
                "id": "custom-clone",
                "name": "Custom Clone",
                "version": "2.0.0",
                "description": "Cloned desc",
                "category": None,
                "tags": ["custom", "CUSTOM", "x"],
            },
        )
        assert r3.status_code == 200
        b3 = r3.json()
        assert b3["blueprint"]["metadata"]["id"] == "custom-clone"
        assert b3["blueprint"]["metadata"]["name"] == "Custom Clone"
        assert b3["blueprint"]["metadata"]["version"] == "2.0.0"
        assert b3["blueprint"]["metadata"]["description"] == "Cloned desc"
        assert b3["blueprint"]["metadata"]["category"] is None
        assert b3["blueprint"]["metadata"]["tags"] == ["custom", "x"]
        assert b3["organization"]["order"][:2] == ["alpha", "custom-clone"]

        # Explicit existing ID -> 409
        r_conflict = client.post("/api/blueprints/alpha/clone", json={"id": "beta"})
        assert r_conflict.status_code == 409

    def test_lifecycle_delete_prunes_and_rename_save_migrates(
        self, client: TestClient, isolated_env: Dict[str, Path]
    ) -> None:
        _seed_blueprints([_make_bp("orig", "Orig"), _make_bp("other", "Other")])
        client.put("/api/blueprints/order", json={"ordered_ids": ["orig", "other"]})
        client.patch("/api/blueprints/orig/metadata", json={"pinned": True})

        # Save with previous_id renames ID and migrates order & pinned in place
        renamed_bp = _make_bp("renamed", "Renamed")
        r_save = client.post(
            "/api/blueprints",
            json={"blueprint": renamed_bp.model_dump(mode="json"), "previous_id": "orig"},
        )
        assert r_save.status_code == 200
        org_after_rename = client.get("/api/blueprints/organization").json()
        assert org_after_rename["order"] == ["renamed", "other"]
        assert org_after_rename["pinned"] == ["renamed"]

        # DELETE prunes order and pinned from persisted app_config.json (not just read-time snapshot)
        r_del = client.delete("/api/blueprints/renamed")
        assert r_del.status_code == 200
        raw_cfg = json.loads(isolated_env["cfg_path"].read_text(encoding="utf-8"))
        assert "renamed" not in raw_cfg["blueprint_organization"]["order"]
        assert "renamed" not in raw_cfg["blueprint_organization"]["pinned"]
        assert raw_cfg["blueprint_organization"]["order"] == ["other"]
