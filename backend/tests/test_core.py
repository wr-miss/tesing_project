import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = "sqlite:///" + (ROOT / "data" / "test.db").as_posix()

from app.db import Base, engine
from app import models  # noqa: F401
from app.services.schema import drop_obsolete_asset_tables

drop_obsolete_asset_tables(engine)
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _ensure_auth():
    reg = client.post(
        "/auth/register",
        json={"login": "pytest", "password": "pytest12", "displayName": "测试员"},
    )
    if reg.status_code == 201:
        token = reg.json()["accessToken"]
    else:
        token = client.post("/auth/login", json={"login": "pytest", "password": "pytest12"}).json()["accessToken"]
    client.headers["Authorization"] = f"Bearer {token}"


_ensure_auth()

_seq = 0


def test_project_membership_is_per_project():
    from fastapi.testclient import TestClient

    admin = TestClient(app)
    reg = admin.post(
        "/auth/register",
        json={"login": "admin_scope", "password": "pytest12", "displayName": "Admin"},
    )
    if reg.status_code != 201:
        admin.post("/auth/login", json={"login": "admin_scope", "password": "pytest12"})
    token_a = admin.post("/auth/login", json={"login": "admin_scope", "password": "pytest12"}).json()[
        "accessToken"
    ]
    admin.headers["Authorization"] = f"Bearer {token_a}"
    p1 = admin.post("/projects", json={"name": "ScopeP1"}).json()
    p2 = admin.post("/projects", json={"name": "ScopeP2"}).json()

    guest = TestClient(app)
    guest.post(
        "/auth/register",
        json={"login": "guest_scope", "password": "pytest12", "displayName": "Guest"},
    )
    token_g = guest.post("/auth/login", json={"login": "guest_scope", "password": "pytest12"}).json()[
        "accessToken"
    ]
    guest.headers["Authorization"] = f"Bearer {token_g}"
    assert guest.get("/projects").json() == []

    admin.put(f"/projects/{p1['id']}/members", json={"login": "guest_scope", "role": "view"})
    visible = guest.get("/projects").json()
    assert len(visible) == 1
    assert visible[0]["id"] == p1["id"]
    assert visible[0]["role"] == "view"
    assert guest.get(f"/projects/{p2['id']}/nav").status_code == 403


def test_auth_register_and_case_creator():
    client.get("/column-settings")
    p = client.post("/projects", json={"name": "AuthProj"}).json()
    r = client.post(f"/projects/{p['id']}/requirements", json={"name": "R1"}).json()
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "用例1"}).json()
    fields = {f["key"]: f for f in client.get("/column-settings").json()["fields"]}
    creator_id = fields["creator"]["id"]
    vals = client.get(f"/nodes/case/{case['id']}/values").json()
    creator_val = next((x["value"] for x in vals if x["fieldId"] == creator_id), None)
    assert creator_val == "测试员"


def test_global_columns_seeded():
    from app.db import SessionLocal
    from app.services.columns import FIXED_FIELD_SPECS, ensure_global_columns

    db = SessionLocal()
    try:
        fields = ensure_global_columns(db)
        keys = [f.key for f in fields]
        assert keys == [s["key"] for s in FIXED_FIELD_SPECS]
        assert len(keys) == 14
        assert "test_code" not in keys and "测试编号" not in [f.name for f in fields]
    finally:
        db.close()


def _setup():
    global _seq
    _seq += 1
    p = client.post("/projects", json={"name": f"P{_seq}"}).json()
    r = client.post(f"/projects/{p['id']}/requirements", json={"name": "R"}).json()
    fields = {f["key"]: f for f in client.get("/column-settings").json()["fields"]}
    return p, r, fields


def test_column_settings_hide_and_reorder():
    cs = client.get("/column-settings").json()
    assert len(cs["fields"]) == 14
    a, b = cs["fields"][0], cs["fields"][1]
    client.patch(
        "/column-settings",
        json={
            "order": [{"id": a["id"], "sort": 1}, {"id": b["id"], "sort": 0}],
            "hidden": [{"id": a["id"], "hidden": True}],
        },
    )
    cs2 = client.get("/column-settings").json()["fields"]
    assert cs2[0]["id"] == b["id"]
    assert next(x for x in cs2 if x["id"] == a["id"])["hidden"] is True
    # restore for later tests
    client.patch(
        "/column-settings",
        json={
            "order": [{"id": a["id"], "sort": 0}, {"id": b["id"], "sort": 1}],
            "hidden": [{"id": a["id"], "hidden": False}],
        },
    )


def test_column_option_delete_clears_cell():
    p, r, fields = _setup()
    priority = fields["priority"]
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    assert (
        client.put(
            f"/nodes/scene/{sc['id']}/values",
            json=[{"fieldId": priority["id"], "value": "P0"}],
        ).status_code
        == 200
    )
    client.patch(
        "/column-settings",
        json={"options": [{"id": priority["id"], "options": ["P1", "P2", "P3"]}]},
    )
    vals = client.get(f"/nodes/scene/{sc['id']}/values").json()
    got = next((v for v in vals if v["fieldId"] == priority["id"]), None)
    assert got is None or got["value"] in (None, "")
    # restore options
    client.patch(
        "/column-settings",
        json={"options": [{"id": priority["id"], "options": ["P0", "P1", "P2", "P3"]}]},
    )


def test_scene_checkpoint_case_can_store_values():
    p, r, fields = _setup()
    remark = fields["remark"]
    created = fields["created_at"]
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K"}).json()
    for et, eid in [("scene", sc["id"]), ("checkpoint", cp["id"]), ("case", case["id"])]:
        assert (
            client.put(
                f"/nodes/{et}/{eid}/values",
                json=[{"fieldId": remark["id"], "value": et}],
            ).status_code
            == 200
        )
        vals = client.get(f"/nodes/{et}/{eid}/values").json()
        assert any(v["fieldId"] == remark["id"] and v["value"] == et for v in vals)
    assert (
        client.put(
            f"/nodes/case/{case['id']}/values",
            json=[{"fieldId": created["id"], "value": "x"}],
        ).status_code
        == 400
    )


def test_clear_audits_by_range():
    p, r, fields = _setup()
    before = client.get("/audits").json()["total"]
    assert before >= 1
    res = client.delete("/audits", params={"range": "all"})
    assert res.status_code == 200
    assert client.get("/audits").json()["total"] == 0


def test_audits_filter_by_requirement():
    p, r, fields = _setup()
    p2 = client.post("/projects", json={"name": "P-other"}).json()
    r2 = client.post(f"/projects/{p2['id']}/requirements", json={"name": "R2"}).json()
    client.post(f"/requirements/{r['id']}/scenes", json={"name": "S-here"})
    client.post(f"/requirements/{r2['id']}/scenes", json={"name": "S-there"})
    scoped = client.get("/audits", params={"requirementId": r["id"]}).json()
    other = client.get("/audits", params={"requirementId": r2["id"]}).json()
    assert scoped["total"] >= 1
    scene_here = client.get(f"/requirements/{r['id']}/tree").json()["scenes"][0]["id"]
    for item in scoped["items"]:
        if item["entity_type"] == "scene":
            assert item["entity_id"] == scene_here
    assert any(i["entity_type"] == "scene" for i in other["items"])


def test_delete_scene_keeps_permanent_codes():
    """永久编号：删除场景后，剩下场景的编号原样保留，不重排。"""
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "B"}).json()
    s3 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "C"}).json()
    # 新建置顶：树序为 C → B → A；编号按创建先后永久分配
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert [s["code"] for s in tree["scenes"]] == ["SC-0003", "SC-0002", "SC-0001"]
    assert [s["id"] for s in tree["scenes"]] == [s3["id"], s2["id"], s1["id"]]
    assert client.delete(f"/scenes/{s2['id']}").status_code == 200
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    codes = [s["code"] for s in tree["scenes"]]
    assert codes == ["SC-0003", "SC-0001"]  # 断号保留，不补位
    assert {s["id"] for s in tree["scenes"]} == {s1["id"], s3["id"]}


def test_unique_and_scene_code():
    p, r, fields = _setup()
    assert client.post("/projects", json={"name": f"P{_seq}"}).status_code == 409
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "登录"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "注册"}).json()
    assert s1["code"] == "SC-0001"
    assert s2["code"] == "SC-0002"  # 永久流水号：后建的号更大，但树里置顶
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert [s["id"] for s in tree["scenes"]] == [s2["id"], s1["id"]]
    assert [s["code"] for s in tree["scenes"]] == ["SC-0002", "SC-0001"]
    assert client.post(f"/requirements/{r['id']}/scenes", json={"name": "登录"}).status_code == 409
    patched = client.patch(f"/scenes/{s1['id']}", json={"name": "登录流程"}).json()
    assert patched["code"] == "SC-0001"  # 改名不改编号
    assert patched["name"] == "登录流程"


def test_search_paginate_preview_audit():
    p, r, fields = _setup()
    remark = fields["remark"]
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "登录"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "密码"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "错误密码"}).json()
    client.put(f"/nodes/case/{case['id']}/values", json=[{"fieldId": remark["id"], "value": "x"}])
    listed = client.get(f"/requirements/{r['id']}/cases", params={"q": "错误", "page": 1, "pageSize": 10}).json()
    assert listed["total"] == 1
    assert listed["items"][0]["sceneCode"] == "SC-0001"
    assert listed["items"][0]["code"] == "TC-0001"
    preview = client.post("/exports/preview", json={"requirementId": r["id"]}).json()
    excel = client.post("/exports/excel", json={"requirementId": r["id"]})
    assert excel.status_code == 200
    keys = [c["key"] for c in preview["sheets"][0]["columns"]]
    assert keys[:3] == ["scene", "checkpoint", "case"]
    assert any(c["name"] == "前置条件" for c in preview["sheets"][0]["columns"])
    audits = client.get("/audits", params={"entityType": "case"}).json()
    assert "items" in audits and audits["total"] >= 1


def test_batch_delete_keeps_codes():
    """永久编号：批量删除后，幸存用例编号不变。"""
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    a = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "A"}).json()
    b = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "B"}).json()
    # 新建置顶：B 排最前；编号按创建先后，B 是 TC-0002
    assert a["code"] == "TC-0001"
    assert b["code"] == "TC-0002"
    listed = client.get(f"/requirements/{r['id']}/cases").json()
    assert [i["id"] for i in listed["items"]] == [b["id"], a["id"]]
    client.post("/cases/batch-delete", json={"caseIds": [a["id"]]})
    listed = client.get(f"/requirements/{r['id']}/cases").json()
    assert listed["total"] == 1
    assert listed["items"][0]["code"] == "TC-0002"  # 不重排、不补位
    assert listed["items"][0]["id"] == b["id"]


def test_batch_update_case_values():
    p, r, fields = _setup()
    priority = fields["priority"]
    platforms = fields["platforms"]
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
    a = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "A"}).json()
    b = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "B"}).json()

    # 单选字段：批量覆盖（不存在的用例计入 skipped）
    res = client.put(
        "/cases/batch-values",
        json={"caseIds": [a["id"], b["id"], 999999], "fieldId": priority["id"], "value": "P1"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["updated"] == 2 and body["skipped"] == 1
    for cid in (a["id"], b["id"]):
        vals = {v["fieldId"]: v["value"] for v in client.get(f"/nodes/case/{cid}/values").json()}
        assert vals.get(priority["id"]) == "P1"

    # 多选字段：整体替换为一组值
    client.put(
        "/cases/batch-values",
        json={"caseIds": [a["id"]], "fieldId": platforms["id"], "value": ["Web", "iOS"]},
    )
    vals = {v["fieldId"]: v["value"] for v in client.get(f"/nodes/case/{a['id']}/values").json()}
    assert vals.get(platforms["id"]) == ["Web", "iOS"]

    # value 为 null 表示清空
    client.put(
        "/cases/batch-values",
        json={"caseIds": [a["id"]], "fieldId": priority["id"], "value": None},
    )
    vals = {v["fieldId"]: v["value"] for v in client.get(f"/nodes/case/{a['id']}/values").json()}
    assert vals.get(priority["id"]) in (None, "")

    # 文本字段 / 系统时间字段不允许批量修改
    assert (
        client.put(
            "/cases/batch-values",
            json={"caseIds": [a["id"]], "fieldId": fields["steps"]["id"], "value": "x"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            "/cases/batch-values",
            json={"caseIds": [a["id"]], "fieldId": fields["created_at"]["id"], "value": "x"},
        ).status_code
        == 400
    )


def test_scene_drag_keeps_codes():
    """拖拽只改顺序，编号是永久身份，不随位置变。"""
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "B"}).json()
    # 新建置顶后当前序：B(SC-0002) 在前，A(SC-0001) 在后
    tree0 = client.get(f"/requirements/{r['id']}/tree").json()
    assert [s["name"] for s in tree0["scenes"]] == ["B", "A"]
    tree = client.put(
        f"/requirements/{r['id']}/scenes/order",
        json=[{"id": s1["id"], "sort": 0}, {"id": s2["id"], "sort": 1}],
    ).json()
    codes = [s["code"] for s in tree["scenes"]]
    names = [s["name"] for s in tree["scenes"]]
    assert names == ["A", "B"]
    assert codes == ["SC-0001", "SC-0002"]  # 编号跟人走，不跟位置走


def test_recycle_project_and_restore():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "case"})
    assert client.delete(f"/projects/{p['id']}").json()["recycled"] is True
    names = [x["name"] for x in client.get("/projects").json()]
    assert p["name"] not in names
    recycled = client.get("/recycle", params={"entityType": "project"}).json()
    assert recycled["total"] >= 1
    assert any(x["id"] == p["id"] for x in recycled["items"])
    assert client.post(f"/recycle/project/{p['id']}/restore").json()["ok"] is True
    names = [x["name"] for x in client.get("/projects").json()]
    assert p["name"] in names
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert tree["scenes"][0]["code"] == "SC-0001"
    assert tree["scenes"][0]["checkpoints"][0]["cases"][0]["code"] == "TC-0001"


def test_recycle_case_purge():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    a = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "A"}).json()
    b = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "B"}).json()
    client.delete(f"/cases/{a['id']}")
    listed = client.get(f"/requirements/{r['id']}/cases").json()
    assert listed["total"] == 1
    assert listed["pageCount"] == 1
    assert listed["items"][0]["code"] == "TC-0002"  # b 幸存，保留自己的永久编号
    assert listed["items"][0]["id"] == b["id"]
    bin_ = client.get("/recycle", params={"entityType": "case"}).json()
    assert any(x["id"] == a["id"] for x in bin_["items"])
    assert client.delete(f"/recycle/case/{a['id']}").json()["ok"] is True
    bin2 = client.get("/recycle", params={"entityType": "case"}).json()
    assert all(x["id"] != a["id"] for x in bin2["items"])
    listed = client.get(f"/requirements/{r['id']}/cases").json()
    assert listed["items"][0]["id"] == b["id"]


def test_recycle_batch_purge_parent_and_children():
    """选中场景+其子验证点/用例批量彻底删除时，不应因级联 404 整笔回滚。"""
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K"}).json()
    assert client.delete(f"/scenes/{scene['id']}").json()["recycled"] is True
    res = client.post(
        "/recycle/purge",
        json={
            "items": [
                {"entityType": "scene", "id": scene["id"]},
                {"entityType": "checkpoint", "id": cp["id"]},
                {"entityType": "case", "id": case["id"]},
            ]
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True
    bin_ = client.get("/recycle").json()
    ids = {(x["entityType"], x["id"]) for x in bin_["items"]}
    assert ("scene", scene["id"]) not in ids
    assert ("checkpoint", cp["id"]) not in ids
    assert ("case", case["id"]) not in ids


def test_tree_keeps_gapped_codes():
    """永久编号：即便编号出现断档（手改/残留），树也原样展示，不做「补号 heal」。

    编号是外部世界的锚（缺陷单、口头沟通引用它），悄悄改写反而制造指错。
    """
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "B"}).json()
    cp = client.post(f"/scenes/{s1['id']}/checkpoints", json={"name": "C"}).json()
    c1 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "X"}).json()
    c2 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "Y"}).json()
    from app.db import SessionLocal
    from app.models import Case, Scene

    db = SessionLocal()
    db.get(Scene, s2["id"]).code = "SC-008"
    db.get(Case, c2["id"]).code = "TC-009"
    db.commit()
    db.close()
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    # 新建置顶：s2 在前；断档编号原样保留
    assert [s["code"] for s in tree["scenes"]] == ["SC-008", "SC-0001"]
    codes = [c["code"] for s in tree["scenes"] for cp in s["checkpoints"] for c in cp["cases"]]
    assert codes == ["TC-009", "TC-0001"]


def test_delete_only_child_keeps_parent_and_codes():
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "B"}).json()
    # 置顶后 B 在前；给 A 挂验证点/用例
    cp = client.post(f"/scenes/{s1['id']}/checkpoints", json={"name": "Only"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "solo"}).json()
    out = client.delete(f"/cases/{case['id']}").json()
    assert out["parentKept"] is True
    tree = out["tree"]
    scenes = {s["id"]: s for s in tree["scenes"]}
    assert s1["id"] in scenes and s2["id"] in scenes
    assert scenes[s1["id"]]["checkpoints"][0]["id"] == cp["id"]
    assert scenes[s1["id"]]["checkpoints"][0]["cases"] == []
    out = client.delete(f"/checkpoints/{cp['id']}").json()
    assert out["parentKept"] is True
    scenes = {s["id"]: s for s in out["tree"]["scenes"]}
    assert s1["id"] in scenes
    assert scenes[s1["id"]]["checkpoints"] == []
    out = client.delete(f"/scenes/{s1['id']}").json()
    codes = [s["code"] for s in out["tree"]["scenes"]]
    assert codes == ["SC-0002"]  # s2 保留自己的永久编号，不补位成 SC-0001
    assert out["tree"]["scenes"][0]["id"] == s2["id"]


def test_purge_keeps_remaining_codes():
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    s2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "B"}).json()
    client.delete(f"/scenes/{s1['id']}")
    assert client.delete(f"/recycle/scene/{s1['id']}").json()["ok"] is True
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert [s["code"] for s in tree["scenes"]] == ["SC-0002"]  # 永久编号不补位
    assert tree["scenes"][0]["id"] == s2["id"]


def test_batch_recycle_does_not_delete_parent():
    p, r, fields = _setup()
    s1 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "A"}).json()
    cp = client.post(f"/scenes/{s1['id']}/checkpoints", json={"name": "Only"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "solo"}).json()
    out = client.post("/tree/batch-recycle", json={"checkpointIds": [cp["id"]]}).json()
    tree = out["trees"][str(r["id"])]
    assert tree["scenes"][0]["id"] == s1["id"]
    assert tree["scenes"][0]["checkpoints"] == []
    bin_ = client.get("/recycle", params={"entityType": "case"}).json()
    assert any(x["id"] == case["id"] for x in bin_["items"])


def test_duplicate_checkpoint_skips_soft_deleted_cases():
    p, r, _fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "solo"}).json()
    assert client.delete(f"/cases/{case['id']}").status_code == 200
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert tree["scenes"][0]["checkpoints"][0]["cases"] == []
    dup = client.post(f"/checkpoints/{cp['id']}/duplicate").json()
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    copies = [c for s in tree["scenes"] for c in s["checkpoints"] if c["id"] == dup["id"]]
    assert len(copies) == 1
    assert copies[0]["cases"] == []


def test_batch_recycle_empty_scene_and_checkpoint():
    p, r, _fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "EmptyS"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "EmptyCp"}).json()
    out = client.post(
        "/tree/batch-recycle",
        json={"sceneIds": [], "checkpointIds": [cp["id"]], "caseIds": []},
    ).json()
    tree = out["trees"][str(r["id"])]
    assert tree["scenes"][0]["id"] == scene["id"]
    assert tree["scenes"][0]["checkpoints"] == []
    out2 = client.post("/tree/batch-recycle", json={"sceneIds": [scene["id"]]}).json()
    assert out2["trees"][str(r["id"])]["scenes"] == []


def test_duplicate_requirement_copies_tree():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "case"})
    dup = client.post(f"/requirements/{r['id']}/duplicate").json()
    assert dup["id"] != r["id"]
    assert "副本" in dup["name"]
    tree = client.get(f"/requirements/{dup['id']}/tree").json()
    # 编号作用域 = 项目：副本里的节点拿的是**新**的永久编号（不与原件撞号）
    assert tree["scenes"][0]["code"] == "SC-0002"
    nc = tree["scenes"][0]["checkpoints"][0]["cases"][0]
    assert nc["code"] == "TC-0002"
    assert nc["createdAt"]
    assert nc["updatedAt"]
    listed = client.get(f"/requirements/{dup['id']}/cases").json()
    assert listed["items"][0]["createdAt"]
    assert client.get(f"/requirements/{r['id']}/tree").json()["scenes"][0]["code"] == "SC-0001"


def test_delete_requirement_recycle_and_duplicate_project():
    p, r, fields = _setup()
    client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"})
    assert client.delete(f"/requirements/{r['id']}").json()["recycled"] is True
    names = [x["name"] for x in client.get(f"/projects/{p['id']}/requirements").json()]
    assert r["name"] not in names
    bin_ = client.get("/recycle", params={"entityType": "requirement"}).json()
    assert any(x["id"] == r["id"] for x in bin_["items"])
    client.post(f"/recycle/requirement/{r['id']}/restore")
    proj = client.post(f"/projects/{p['id']}/duplicate").json()
    assert proj["id"] != p["id"]
    reqs = client.get(f"/projects/{proj['id']}/requirements").json()
    assert len(reqs) >= 1


def test_list_cases_q_searches_module_and_remark():
    p, r, fields = _setup()
    module = fields["module"]
    remark = fields["remark"]
    steps = fields["steps"]
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "case-a"}).json()
    client.put(
        f"/nodes/case/{case['id']}/values",
        json=[
            {"fieldId": module["id"], "value": "pay-module"},
            {"fieldId": remark["id"], "value": "remark-XYZ"},
            {"fieldId": steps["id"], "value": "steps-should-not-match-qqq"},
        ],
    )
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "pay-module"}).json()["total"] == 1
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "remark-XYZ"}).json()["total"] == 1
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "steps-should-not-match-qqq"}).json()["total"] == 0
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "nope"}).json()["total"] == 0


def test_list_cases_sort_by_code_desc():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "A"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "B"}).json()
    listed = client.get(
        f"/requirements/{r['id']}/cases",
        params={"sortBy": "code", "sortOrder": "asc", "pageSize": 20},
    ).json()
    codes = [i["code"] for i in listed["items"]]
    assert codes == sorted(codes)


def test_list_cases_filter_single_or_within_column():
    p, r, fields = _setup()
    priority = fields["priority"]
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    c0 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p0"}).json()
    c1 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p1"}).json()
    c2 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p2"}).json()
    client.put(f"/nodes/case/{c0['id']}/values", json=[{"fieldId": priority["id"], "value": "P0"}])
    client.put(f"/nodes/case/{c1['id']}/values", json=[{"fieldId": priority["id"], "value": "P1"}])
    client.put(f"/nodes/case/{c2['id']}/values", json=[{"fieldId": priority["id"], "value": "P2"}])
    listed = client.get(
        f"/requirements/{r['id']}/cases",
        params={"filterFieldId": priority["id"], "filterValues": ["P0", "P1"]},
    ).json()
    assert listed["totalScenes"] == 1
    assert listed["totalCases"] == 2
    assert listed["total"] == 1  # 分页器按场景
    names = {i["name"] for i in listed["items"]}
    assert names == {"p0", "p1"}


def test_list_cases_filter_rejects_text_field():
    p, r, fields = _setup()
    remark = fields["remark"]
    res = client.get(
        f"/requirements/{r['id']}/cases",
        params={"filterFieldId": remark["id"], "filterValues": ["x"]},
    )
    assert res.status_code == 400


def test_project_nav_counts_and_groups():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K1"})
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K2"})
    nav = client.get(f"/projects/{p['id']}/nav").json()
    assert nav["totalCaseCount"] == 2
    assert any(x["id"] == r["id"] and x["caseCount"] == 2 for x in nav["ungrouped"])
    g = client.post(f"/projects/{p['id']}/groups", json={"name": "迭代1"}).json()
    assert client.patch(f"/requirements/{r['id']}", json={"groupId": g["id"]}).status_code == 200
    nav2 = client.get(f"/projects/{p['id']}/nav").json()
    assert nav2["ungrouped"] == []
    grp = next(x for x in nav2["groups"] if x["id"] == g["id"])
    assert any(x["id"] == r["id"] and x["caseCount"] == 2 for x in grp["requirements"])
    assert client.delete(f"/groups/{g['id']}").status_code == 200
    nav3 = client.get(f"/projects/{p['id']}/nav").json()
    assert any(x["id"] == r["id"] for x in nav3["ungrouped"])


def test_project_list_cases_across_requirements():
    p, r, fields = _setup()
    r2 = client.post(f"/projects/{p['id']}/requirements", json={"name": "R2"}).json()
    for req in (r, r2):
        sc = client.post(f"/requirements/{req['id']}/scenes", json={"name": "S"}).json()
        cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
        client.post(f"/checkpoints/{cp['id']}/cases", json={"name": f"c-{req['id']}"})
    listed = client.get(f"/projects/{p['id']}/cases", params={"pageSize": 50}).json()
    assert listed["totalScenes"] == 2
    assert listed["totalCases"] == 2
    assert listed["total"] == 2
    assert {i["requirementId"] for i in listed["items"]} == {r["id"], r2["id"]}


def test_list_cases_paginate_by_scene():
    p, r, _ = _setup()
    for i in range(12):
        sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": f"S{i}"}).json()
        if i < 3:
            cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
            client.post(f"/checkpoints/{cp['id']}/cases", json={"name": f"K{i}"})
    page1 = client.get(f"/requirements/{r['id']}/cases", params={"page": 1, "pageSize": 10}).json()
    assert page1["totalScenes"] == 12
    assert page1["totalCases"] == 3
    assert page1["pageSceneCount"] == 10
    assert len(page1["pageSceneIds"]) == 10
    page2 = client.get(f"/requirements/{r['id']}/cases", params={"page": 2, "pageSize": 10}).json()
    assert page2["pageSceneCount"] == 2
    # 新建场景置顶，带用例的 S0/S1/S2 落在靠后页
    assert page1["pageCaseCount"] + page2["pageCaseCount"] == 3


def test_excel_template_and_import_incremental():
    from io import BytesIO

    from openpyxl import Workbook

    p, r, fields = _setup()
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "自选首页"}).json()
    cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "展示校验"}).json()
    c0 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "用例A"}).json()
    pre = fields["precondition"]
    client.put(f"/nodes/case/{c0['id']}/values", json=[{"fieldId": pre["id"], "value": "旧前置"}])

    tpl = client.get(f"/requirements/{r['id']}/imports/template")
    assert tpl.status_code == 200
    assert "spreadsheet" in tpl.headers.get("content-type", "")

    wb = Workbook()
    ws = wb.active
    ws.append(["测试场景", "验证点", "用例名称", "前置条件"])
    ws.append(["自选首页", "展示校验", "用例A", "新前置-覆盖"])
    ws.append(["自选首页", "展示校验", "用例B", "B前置"])
    ws.append(["自选首页", "激活流程", "用例C", "C前置"])
    buf = BytesIO()
    wb.save(buf)
    raw = buf.getvalue()

    prev = client.post(
        f"/requirements/{r['id']}/imports/preview",
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert prev.status_code == 200, prev.text
    body = prev.json()
    assert body["summary"]["conflicts"] == 1
    assert body["summary"]["createCases"] == 2

    commit = client.post(
        f"/requirements/{r['id']}/imports/commit",
        data={"overwriteMode": "none", "overwriteCaseIds": "[]"},
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200, commit.text
    res = commit.json()
    assert res["createdCases"] == 2
    assert res["overwritten"] == 0
    assert res["skipped"] >= 1

    vals = client.get(f"/nodes/case/{c0['id']}/values").json()
    m = {x["fieldId"]: x["value"] for x in vals}
    assert m.get(pre["id"]) == "旧前置"

    commit2 = client.post(
        f"/requirements/{r['id']}/imports/commit",
        data={"overwriteMode": "all", "overwriteCaseIds": "[]"},
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit2.status_code == 200
    assert commit2.json()["overwritten"] >= 1
    vals2 = client.get(f"/nodes/case/{c0['id']}/values").json()
    m2 = {x["fieldId"]: x["value"] for x in vals2}
    assert m2.get(pre["id"]) == "新前置-覆盖"

    prev_exp = client.post("/exports/preview", json={"requirementId": r["id"]}).json()
    names = [c["name"] for c in prev_exp["sheets"][0]["columns"]]
    assert names[:3] == ["测试场景", "验证点", "用例名称"]
    assert "场景编号" not in names and "用例编号" not in names


def test_excel_sparse_hierarchy_like_cases_xlsx():
    """对齐 cases.xlsx：空场景/验证点延续；无用例名结构行；导出不重复填满。"""
    from io import BytesIO
    from pathlib import Path

    from openpyxl import Workbook, load_workbook

    p, r, _fields = _setup()
    sample = Path(__file__).resolve().parents[2] / "cases.xlsx"
    if sample.is_file():
        raw = sample.read_bytes()
    else:
        wb = Workbook()
        ws = wb.active
        ws.append(["测试场景", "验证点", "用例名称", "前置条件", "优先级"])
        ws.append(["场景1", "验证点1", "test1", None, "T"])
        ws.append([None, "验证点2", "test2", None, None])
        ws.append([None, None, "test3", None, None])
        ws.append([None, None, "test4", None, None])
        ws.append(["场景2", "验证点1", None, None, None])
        ws.append([None, "验证点2", "test1", None, None])
        buf = BytesIO()
        wb.save(buf)
        raw = buf.getvalue()

    prev = client.post(
        f"/requirements/{r['id']}/imports/preview",
        files={"file": ("cases.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert prev.status_code == 200, prev.text
    body = prev.json()
    assert body["summary"]["errors"] == 0
    assert body["summary"]["createCases"] == 5  # test1,2,3,4 + 场景2/验证点2/test1
    assert body["summary"]["createScenes"] == 2
    assert body["summary"]["createCheckpoints"] >= 3
    assert any(x["status"] == "structure" for x in body["rows"])

    commit = client.post(
        f"/requirements/{r['id']}/imports/commit",
        data={"overwriteMode": "none", "overwriteCaseIds": "[]"},
        files={"file": ("cases.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["createdCases"] == 5

    tree = client.get(f"/requirements/{r['id']}/tree").json()
    scenes = {s["name"]: s for s in tree["scenes"]}
    assert "场景1" in scenes and "场景2" in scenes
    s1_cps = {c["name"]: c for c in scenes["场景1"]["checkpoints"]}
    assert set(s1_cps) >= {"验证点1", "验证点2"}
    assert {c["name"] for c in s1_cps["验证点2"]["cases"]} >= {"test2", "test3", "test4"}
    s2_cps = {c["name"]: c for c in scenes["场景2"]["checkpoints"]}
    assert "验证点1" in s2_cps and s2_cps["验证点1"]["cases"] == []
    assert any(c["name"] == "test1" for c in s2_cps["验证点2"]["cases"])

    exp = client.post("/exports/excel", json={"requirementId": r["id"]})
    assert exp.status_code == 200
    ewb = load_workbook(BytesIO(exp.content), data_only=True)
    erows = list(ewb.active.iter_rows(values_only=True))
    # 表头 + 数据；同场景后续行场景列应为空
    data_rows = erows[1:]
    assert data_rows[0][0] == "场景1"
    assert data_rows[1][0] in (None, "")
    assert data_rows[1][1] == "验证点2"
    # 同验证点下后续用例验证点列为空
    assert data_rows[2][1] in (None, "")
    assert data_rows[2][2] in ("test3", "test4")


def test_export_project_splits_requirements_into_sheets():
    from io import BytesIO

    from openpyxl import load_workbook

    p, r1, _fields = _setup()
    r2 = client.post(f"/projects/{p['id']}/requirements", json={"name": "需求二"}).json()
    s1 = client.post(f"/requirements/{r1['id']}/scenes", json={"name": "S1"}).json()
    cp1 = client.post(f"/scenes/{s1['id']}/checkpoints", json={"name": "C1"}).json()
    client.post(f"/checkpoints/{cp1['id']}/cases", json={"name": "用例甲"})
    s2 = client.post(f"/requirements/{r2['id']}/scenes", json={"name": "S2"}).json()
    cp2 = client.post(f"/scenes/{s2['id']}/checkpoints", json={"name": "C2"}).json()
    client.post(f"/checkpoints/{cp2['id']}/cases", json={"name": "用例乙"})

    preview = client.post("/exports/preview", json={"projectId": p["id"]}).json()
    assert [s["name"] for s in preview["sheets"]] == ["R", "需求二"]
    # 每个需求一个 sheet 后，不再需要「所属需求」列
    assert all(c["key"] != "requirement" for s in preview["sheets"] for c in s["columns"])

    # 只导出指定需求
    only = client.post(
        "/exports/preview", json={"projectId": p["id"], "requirementIds": [r2["id"]]}
    ).json()
    assert [s["name"] for s in only["sheets"]] == ["需求二"]

    exp = client.post("/exports/excel", json={"projectId": p["id"]})
    assert exp.status_code == 200
    wb = load_workbook(BytesIO(exp.content), data_only=True)
    assert wb.sheetnames == ["R", "需求二"]
    header = [c.value for c in next(wb["需求二"].iter_rows(min_row=1, max_row=1))]
    assert header[:3] == ["测试场景", "验证点", "用例名称"]
    assert "所属需求" not in header
    flat = [str(x) for row in wb["需求二"].iter_rows(values_only=True) for x in row if x is not None]
    assert "用例乙" in flat


def test_export_sheet_names_sanitized_and_unique():
    p, r, _fields = _setup()
    client.post(f"/projects/{p['id']}/requirements", json={"name": "A/B"})
    client.post(f"/projects/{p['id']}/requirements", json={"name": "A?B"})
    preview = client.post("/exports/preview", json={"projectId": p["id"]}).json()
    names = [s["name"] for s in preview["sheets"]]
    # Excel 工作表名去非法字符（/ ?），重名自动加序号
    assert "AB" in names and "AB(2)" in names


def test_excel_template_importable_fields_and_aliases():
    from io import BytesIO

    from openpyxl import Workbook, load_workbook

    p, r, fields = _setup()
    tpl = client.get(f"/requirements/{r['id']}/imports/template")
    assert tpl.status_code == 200
    wb = load_workbook(BytesIO(tpl.content), data_only=True)
    headers = [c.value for c in next(wb.active.iter_rows(min_row=1, max_row=1))]
    assert "测试结果" in headers
    assert "备注" in headers
    assert "所属模块" in headers
    assert "创建时间" not in headers
    assert "更新时间" not in headers

    # hide a column then export should omit it
    rem = fields["remark"]
    client.patch("/column-settings", json={"hidden": [{"id": rem["id"], "hidden": True}]})
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K"})
    prev = client.post("/exports/preview", json={"requirementId": r["id"]}).json()
    names = [c["name"] for c in prev["sheets"][0]["columns"]]
    assert "备注" not in names
    client.patch("/column-settings", json={"hidden": [{"id": rem["id"], "hidden": False}]})

    # 步骤描述别名 + 备注可导入
    wb2 = Workbook()
    ws = wb2.active
    ws.append(["测试场景", "验证点", "用例名称", "步骤描述", "备注", "优先级"])
    ws.append(["场景X", "点Y", "用例Z", "点一下按钮", "这是备注内容", "自定义优先级XYZ"])
    buf = BytesIO()
    wb2.save(buf)
    raw = buf.getvalue()
    commit = client.post(
        f"/requirements/{r['id']}/imports/commit",
        data={"overwriteMode": "none", "overwriteCaseIds": "[]"},
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    case = tree["scenes"][-1]["checkpoints"][0]["cases"][0]
    vals = {x["fieldId"]: x["value"] for x in client.get(f"/nodes/case/{case['id']}/values").json()}
    assert vals.get(fields["steps"]["id"]) == "点一下按钮"
    assert vals.get(fields["remark"]["id"]) == "这是备注内容"
    assert vals.get(fields["priority"]["id"]) == "自定义优先级XYZ"
    # options unchanged
    pri = next(f for f in client.get("/column-settings").json()["fields"] if f["key"] == "priority")
    assert "自定义优先级XYZ" not in (pri.get("options") or [])


def test_excel_export_selection_and_project():
    p, r, _ = _setup()
    sc = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S1"}).json()
    cp1 = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C1"}).json()
    cp2 = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C2"}).json()
    c1 = client.post(f"/checkpoints/{cp1['id']}/cases", json={"name": "A"}).json()
    client.post(f"/checkpoints/{cp2['id']}/cases", json={"name": "B"})
    # only case A
    prev = client.post(
        "/exports/preview",
        json={"requirementId": r["id"], "caseIds": [c1["id"]]},
    ).json()
    assert len([row for row in prev["sheets"][0]["rows"] if row.get("case")]) == 1
    assert any(row.get("case") == "A" or row.get("case") == "" for row in prev["sheets"][0]["rows"])
    # sparsified but scene/cp present logically in first data row
    assert prev["sheets"][0]["rows"][0]["scene"] == "S1"
    assert prev["sheets"][0]["rows"][0]["checkpoint"] == "C1"

    # project export has 所属需求
    prev_p = client.post("/exports/preview", json={"projectId": p["id"]}).json()
    # 项目导出：每个需求一个 sheet，不再有「所属需求」列
    assert [s["name"] for s in prev_p["sheets"]] == ["R"]
    assert all(c["name"] != "所属需求" for c in prev_p["sheets"][0]["columns"])


def test_excel_scene_only_import_export():
    from io import BytesIO

    from openpyxl import Workbook

    p, r, fields = _setup()
    # empty scene in DB
    client.post(f"/requirements/{r['id']}/scenes", json={"name": "仅场景A"}).json()
    # empty checkpoint (no cases)
    sc2 = client.post(f"/requirements/{r['id']}/scenes", json={"name": "场景有点无用例"}).json()
    client.post(f"/scenes/{sc2['id']}/checkpoints", json={"name": "空验证点"}).json()
    prev = client.post("/exports/preview", json={"requirementId": r["id"]}).json()
    assert any(
        row.get("scene") == "仅场景A" and not row.get("checkpoint") and not row.get("case")
        for row in prev["sheets"][0]["rows"]
    )
    created_k = f"f_{fields['created_at']['id']}"
    updated_k = f"f_{fields['updated_at']['id']}"
    scene_only = next(
        row
        for row in prev["sheets"][0]["rows"]
        if row.get("scene") == "仅场景A" and not row.get("checkpoint") and not row.get("case")
    )
    assert scene_only.get(created_k)
    assert scene_only.get(updated_k)
    empty_cp = next(
        row
        for row in prev["sheets"][0]["rows"]
        if row.get("scene") == "场景有点无用例"
        and row.get("checkpoint") == "空验证点"
        and not row.get("case")
    )
    assert empty_cp.get(created_k)
    assert empty_cp.get(updated_k)

    wb = Workbook()
    ws = wb.active
    ws.append(["测试场景", "验证点", "用例名称"])
    ws.append(["仅场景B", None, None])
    buf = BytesIO()
    wb.save(buf)
    raw = buf.getvalue()
    prev_i = client.post(
        f"/requirements/{r['id']}/imports/preview",
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    ).json()
    assert prev_i["summary"]["errors"] == 0
    assert prev_i["summary"]["createScenes"] == 1
    assert prev_i["summary"]["createCases"] == 0
    assert any(x["status"] == "structure" and x["case"] == "" for x in prev_i["rows"])

    commit = client.post(
        f"/requirements/{r['id']}/imports/commit",
        data={"overwriteMode": "none", "overwriteCaseIds": "[]"},
        files={"file": ("t.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200
    assert commit.json()["createdScenes"] == 1
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    names = {s["name"] for s in tree["scenes"]}
    assert "仅场景B" in names
    s = next(s for s in tree["scenes"] if s["name"] == "仅场景B")
    assert s["checkpoints"] == []


def _xlsx_multi(sheets: dict[str, list[list]]):
    """sheets: name -> rows including header."""
    from io import BytesIO

    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_multi_sheet_inspect_preview_commit():
    import json

    p, r, _ = _setup()
    # 同名需求占位
    client.post(f"/projects/{p['id']}/requirements", json={"name": "登录"}).json()

    raw = _xlsx_multi(
        {
            "登录": [
                ["测试场景", "验证点", "用例名称"],
                ["S1", "C1", "K1"],
            ],
            "注册": [
                ["测试场景", "验证点", "用例名称"],
                ["S2", "C2", "K2"],
            ],
            "坏表": [
                ["随便", "列"],
                ["x", "y"],
            ],
        }
    )
    insp = client.post(
        f"/projects/{p['id']}/imports/inspect",
        files={"file": ("m.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert insp.status_code == 200
    sheets = {s["name"]: s for s in insp.json()["sheets"]}
    assert sheets["登录"]["ok"] is True
    assert sheets["注册"]["ok"] is True
    assert sheets["坏表"]["ok"] is False

    prev = client.post(
        f"/projects/{p['id']}/imports/preview",
        data={
            "sheetNames": json.dumps(["登录", "注册", "坏表"]),
            "newGroupName": "导入组A",
        },
        files={"file": ("m.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert prev.status_code == 200
    body = prev.json()
    by = {s["sheetName"]: s for s in body["sheets"]}
    assert by["登录"]["ok"] is True
    assert by["登录"]["requirementName"] == "登录 (2)"
    assert by["注册"]["requirementName"] == "注册"
    assert by["坏表"]["ok"] is False
    assert body["summary"]["createRequirements"] == 2

    # 只导入登录+注册
    commit = client.post(
        f"/projects/{p['id']}/imports/commit",
        data={
            "sheetNames": json.dumps(["登录", "注册"]),
            "newGroupName": "导入组A",
            "overwriteMode": "none",
            "overwriteCaseIds": "[]",
        },
        files={"file": ("m.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200, commit.text
    res = commit.json()
    assert len(res["createdRequirements"]) == 2
    names = {x["requirementName"] for x in res["createdRequirements"]}
    assert "登录 (2)" in names
    assert "注册" in names
    assert res["groupId"] is not None

    nav = client.get(f"/projects/{p['id']}/nav").json()
    g = next(g for g in nav["groups"] if g["name"] == "导入组A")
    g_names = {x["name"] for x in g["requirements"]}
    assert "登录 (2)" in g_names and "注册" in g_names

    rid = next(x["requirementId"] for x in res["createdRequirements"] if x["requirementName"] == "注册")
    tree = client.get(f"/requirements/{rid}/tree").json()
    assert tree["scenes"][0]["name"] == "S2"


def test_multi_sheet_unique_vs_soft_deleted_requirement():
    """回收站同名不挡导入：可再建同名未删除需求。"""
    import json

    p, _, _ = _setup()
    old = client.post(f"/projects/{p['id']}/requirements", json={"name": "软删同名"}).json()
    assert client.delete(f"/requirements/{old['id']}").status_code == 200

    raw = _xlsx_multi(
        {
            "软删同名": [
                ["测试场景", "验证点", "用例名称"],
                ["S", "C", "K"],
            ],
        }
    )
    commit = client.post(
        f"/projects/{p['id']}/imports/commit",
        data={
            "sheetNames": json.dumps(["软删同名"]),
            "overwriteMode": "none",
            "overwriteCaseIds": "[]",
        },
        files={"file": ("m.xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200, commit.text
    names = [x["requirementName"] for x in commit.json()["createdRequirements"]]
    assert names == ["软删同名"]
    # 回收站旧的仍在
    bin_items = client.get("/recycle", params={"type": "requirement"}).json()
    assert any(x.get("name") == "软删同名" for x in bin_items.get("items", bin_items if isinstance(bin_items, list) else []))


# ---------------------------------------------------------------------------
# 创建时间 / 更新时间的语义
#
# 两条不变量，缺一条用户就会看到「时间不对」：
#   1) 出口一律带 UTC 标记 —— 库里存的是 naive UTC，不标记就会被当本地时间读，整列早 8 小时；
#   2) 更新时间只在**内容真的变了**时前进 —— 空操作刷它等于把信号变成噪声。
# ---------------------------------------------------------------------------


def _tree_case(rid: int, index: int = 0) -> dict:
    """取该需求下第 index 条用例的树节点（含 createdAt / updatedAt）。"""
    tree = client.get(f"/requirements/{rid}/tree").json()
    cases = [
        c
        for s in tree["scenes"]
        for cp in s["checkpoints"]
        for c in cp["cases"]
    ]
    return cases[index]


def _new_case():
    """建一条干净的 场景 → 验证点 → 用例，返回 (requirement, scene, checkpoint, case, fields)。"""
    _p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K"}).json()
    return r, scene, cp, case, fields


def test_system_datetime_is_serialized_as_explicit_utc():
    """创建/更新时间出口必须带时区标记，且就是「此时此刻」的 UTC。"""
    from datetime import datetime, timezone

    r, _scene, cp, case, _fields = _new_case()

    tree = client.get(f"/requirements/{r['id']}/tree").json()
    scene_node = tree["scenes"][0]
    cp_node = scene_node["checkpoints"][0]
    case_node = cp_node["cases"][0]

    # 树接口（前端表格真正读的那份）：camelCase
    for label, iso in (
        ("scene.createdAt", scene_node["createdAt"]),
        ("scene.updatedAt", scene_node["updatedAt"]),
        ("checkpoint.createdAt", cp_node["createdAt"]),
        ("checkpoint.updatedAt", cp_node["updatedAt"]),
        ("case.createdAt", case_node["createdAt"]),
        ("case.updatedAt", case_node["updatedAt"]),
    ):
        assert iso and iso.endswith("+00:00"), f"{label} 缺少 UTC 标记：{iso!r}"

    # 创建接口直接返回 ORM 对象：snake_case，同样不能漏标记
    for iso in (cp["created_at"], case["created_at"], case["updated_at"]):
        assert iso and iso.endswith("+00:00"), f"创建接口缺少 UTC 标记：{iso!r}"

    # 补上标记后应贴近当前 UTC 时刻；若把 naive 当本地时间，会正好差一个时区偏移
    delta = abs((datetime.now(timezone.utc) - datetime.fromisoformat(scene_node["updatedAt"])).total_seconds())
    assert delta < 180, f"时间戳与真实时刻相差 {delta}s，时区口径可能不对"


def test_updated_at_moves_only_when_content_changes():
    """更新时间：真变更才前进，空操作一律不动。"""
    r, _scene, _cp, case, fields = _new_case()
    cid = case["id"]
    prio = fields["priority"]["id"]

    t0 = _tree_case(r["id"])["updatedAt"]

    # 同名保存 —— 不算更新
    assert client.patch(f"/cases/{cid}", json={"name": "K"}).status_code == 200
    assert _tree_case(r["id"])["updatedAt"] == t0, "同名重命名不该刷更新时间"

    # 首次写入某字段值 —— 算更新
    client.put(f"/nodes/case/{cid}/values", json=[{"fieldId": prio, "value": "P0"}])
    t1 = _tree_case(r["id"])["updatedAt"]
    assert t1 > t0

    # 写入同一个值 —— 不算更新
    client.put(f"/nodes/case/{cid}/values", json=[{"fieldId": prio, "value": "P0"}])
    assert _tree_case(r["id"])["updatedAt"] == t1, "同值回写不该刷更新时间"

    # 空 body —— 不算更新
    client.put(f"/nodes/case/{cid}/values", json=[])
    assert _tree_case(r["id"])["updatedAt"] == t1, "空提交不该刷更新时间"

    # 改成真的名字 —— 算更新
    client.patch(f"/cases/{cid}", json={"name": "K2"})
    t2 = _tree_case(r["id"])["updatedAt"]
    assert t2 > t1, "真实重命名必须刷更新时间"

    # 改成真的值 —— 算更新
    client.put(f"/nodes/case/{cid}/values", json=[{"fieldId": prio, "value": "P1"}])
    assert _tree_case(r["id"])["updatedAt"] > t2, "字段值真变更必须刷更新时间"


def test_scene_and_checkpoint_updated_at_move_on_rename():
    """场景 / 验证点重命名同样要刷更新时间（此前只有用例会刷，是不一致的）。"""
    r, scene, cp, _case, _fields = _new_case()

    before = {x["id"]: x["updatedAt"] for x in client.get(f"/requirements/{r['id']}/tree").json()["scenes"]}
    s0 = before[scene["id"]]

    client.patch(f"/scenes/{scene['id']}", json={"name": "S"})  # 同名
    after_same = {x["id"]: x["updatedAt"] for x in client.get(f"/requirements/{r['id']}/tree").json()["scenes"]}
    assert after_same[scene["id"]] == s0, "场景同名保存不该刷更新时间"

    client.patch(f"/scenes/{scene['id']}", json={"name": "S2"})
    tree = client.get(f"/requirements/{r['id']}/tree").json()
    assert tree["scenes"][0]["updatedAt"] > s0, "场景改名必须刷更新时间"

    cp_before = tree["scenes"][0]["checkpoints"][0]["updatedAt"]
    client.patch(f"/checkpoints/{cp['id']}", json={"name": "C2"})
    cp_after = client.get(f"/requirements/{r['id']}/tree").json()["scenes"][0]["checkpoints"][0]["updatedAt"]
    assert cp_after > cp_before, "验证点改名必须刷更新时间"


def test_legacy_case_values_path_uses_same_updated_at_rule():
    """旧入口 `PUT /cases/{id}/values` 与新入口行为一致（判据只留一份，不能各刷各的）。"""
    r, _scene, _cp, case, fields = _new_case()
    cid = case["id"]
    prio = fields["priority"]["id"]

    client.put(f"/cases/{cid}/values", json=[{"fieldId": prio, "value": "P1"}])
    t = _tree_case(r["id"])["updatedAt"]

    client.put(f"/cases/{cid}/values", json=[{"fieldId": prio, "value": "P1"}])
    assert _tree_case(r["id"])["updatedAt"] == t, "旧入口的同值回写也不该刷更新时间"

    client.put(f"/cases/{cid}/values", json=[{"fieldId": prio, "value": "P2"}])
    assert _tree_case(r["id"])["updatedAt"] > t, "旧入口的真变更必须刷更新时间"


def test_audit_timestamps_carry_utc_marker():
    """审计时间线的时间同样要带 UTC 标记（否则前端会早 8 小时）。"""
    _new_case()
    items = client.get("/audits", params={"page": 1, "pageSize": 1}).json()["items"]
    assert items, "应有审计记录"
    assert items[0]["created_at"].endswith("+00:00"), items[0]["created_at"]


# ---------------------------------------------------------------------------
# 嵌套分组（组套组）与执行批次的必填语义
# ---------------------------------------------------------------------------


def test_nested_groups_create_cycle_guard_and_delete_promotes_children():
    """组套组：可建子分组、需求可挂进嵌套分组；成环拒绝；删除父组子组上移一级。"""
    p, _r, _f = _setup()
    a = client.post(f"/projects/{p['id']}/groups", json={"name": "A"}).json()
    b = client.post(f"/projects/{p['id']}/groups", json={"name": "B", "parentId": a["id"]}).json()
    assert b["parentId"] == a["id"]

    nav = client.get(f"/projects/{p['id']}/nav").json()
    gb = {g["id"]: g for g in nav["groups"]}
    assert gb[b["id"]]["parentId"] == a["id"]

    # 需求可以挂进嵌套分组
    req = client.post(f"/projects/{p['id']}/requirements", json={"name": "R-nested"}).json()
    client.patch(f"/requirements/{req['id']}", json={"groupId": b["id"]})
    nav = client.get(f"/projects/{p['id']}/nav").json()
    gb = {g["id"]: g for g in nav["groups"]}
    assert [x["id"] for x in gb[b["id"]]["requirements"]] == [req["id"]]

    # 成环拒绝：A 的父组不能是 B（B 的父组是 A）
    resp = client.patch(f"/groups/{a['id']}", json={"parentId": b["id"]})
    assert resp.status_code == 400, resp.text

    # 删除 A：B 上移为顶级；挂在 B 下的需求**留在 B**（只删分组，不动需求归属）
    client.delete(f"/groups/{a['id']}")
    nav = client.get(f"/projects/{p['id']}/nav").json()
    gb = {g["id"]: g for g in nav["groups"]}
    assert gb[b["id"]]["parentId"] is None
    assert [x["id"] for x in gb[b["id"]]["requirements"]] == [req["id"]]


def test_run_requires_version_env_owner_and_platforms():
    """批次必填：需求(路径)/版本/环境/负责人缺一不可；执行端默认 Web 且可改；结论可置空。"""
    p, r, _f = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K"}).json()

    resp = client.post(f"/requirements/{r['id']}/runs", json={})
    assert resp.status_code == 400
    for word in ("版本", "环境", "负责人"):
        assert word in resp.json()["detail"], resp.json()["detail"]

    run = client.post(
        f"/requirements/{r['id']}/runs",
        json={"versionName": "V1", "environmentName": "测试", "owner": "张三"},
    ).json()
    assert run["run"]["counts"]["total"] == 1
    # 不传执行端：默认 Web；台账行不再有 executor 字段
    assert run["run"]["platforms"] == ["Web"]
    assert "executor" not in run["items"][0]
    assert run["run"]["version"]["name"] == "V1"
    assert run["run"]["environment"]["name"] == "测试"

    rid, cid = run["run"]["id"], case["id"]
    client.put(f"/runs/{rid}/items/{cid}", json={"result": "通过"})
    detail = client.get(f"/runs/{rid}").json()
    assert detail["items"][0]["result"] == "通过"
    assert detail["items"][0]["executedAt"]

    # 编辑批次：执行端多选可改
    patched = client.patch(f"/runs/{rid}", json={"platforms": ["Web", "Android"]}).json()
    assert patched["run"]["platforms"] == ["Web", "Android"]

    # 结论置空：回到未测，执行时间随之清掉
    client.put(f"/runs/{rid}/items/{cid}", json={"result": None})
    detail = client.get(f"/runs/{rid}").json()
    assert detail["items"][0]["result"] is None
    assert detail["items"][0]["executedAt"] is None

    # 执行概览：桶内带 runItems，可跳批次详情
    stats = client.get(f"/projects/{p['id']}/runs/stats").json()
    bucket = next(b for b in stats["buckets"] if b["version"] == "V1")
    assert [ri["id"] for ri in bucket["runItems"]] == [rid]
