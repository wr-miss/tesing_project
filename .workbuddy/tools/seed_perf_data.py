"""Create a throwaway project with enough rows to exercise the case table.

Usage:  .venv\\Scripts\\python.exe ..\\.workbuddy\\tools\\seed_perf_data.py
Then delete it later via the recycle API (see --purge).

Keeps the perf fixture out of the demo project so measurements are repeatable
and the seed data can be removed cleanly.
"""

from __future__ import annotations

import sys

import httpx

BASE = "http://127.0.0.1:8000"
PROJECT_NAME = "__perf__"
REQUIREMENT_NAME = "perf-req"
SCENES = 10
CHECKPOINTS_PER_SCENE = 3
CASES_PER_CHECKPOINT = 4

client = httpx.Client(base_url=BASE, timeout=60)


def find_or_create_project() -> int:
    for p in client.get("/projects").json():
        if p["name"] == PROJECT_NAME:
            return p["id"]
    return client.post("/projects", json={"name": PROJECT_NAME}).json()["id"]


def find_or_create_requirement(project_id: int) -> int:
    for r in client.get(f"/projects/{project_id}/requirements").json():
        if r["name"] == REQUIREMENT_NAME:
            return r["id"]
    return client.post(
        f"/projects/{project_id}/requirements", json={"name": REQUIREMENT_NAME}
    ).json()["id"]


def purge() -> None:
    """Hard-delete the fixture project so the demo data stays clean."""
    project_id = None
    for p in client.get("/projects").json():
        if p["name"] == PROJECT_NAME:
            project_id = p["id"]
    if project_id is None:
        print("no fixture project to purge")
        return
    client.delete(f"/projects/{project_id}")
    items = client.get("/recycle", params={"entityType": "project", "pageSize": 200}).json()["items"]
    targets = [i for i in items if i.get("name") == PROJECT_NAME]
    if targets:
        client.post(
            "/recycle/purge",
            json={"items": [{"entityType": "project", "id": t["id"]} for t in targets]},
        )
    print(f"purged fixture project {PROJECT_NAME} (id={project_id})")

    # remove any leftover requirements/scenes/cases that referenced it
    for entity in ("requirement", "scene", "checkpoint", "case"):
        left = client.get("/recycle", params={"entityType": entity, "pageSize": 500}).json()["items"]
        stale = [i for i in left if REQUIREMENT_NAME in str(i.get("name") or "") or "性能场景" in str(i.get("name") or "") or "用例 " in str(i.get("name") or "")]
        if stale:
            client.post(
                "/recycle/purge",
                json={"items": [{"entityType": entity, "id": s["id"]} for s in stale]},
            )
            print(f"  purged {len(stale)} leftover {entity}")


def main() -> None:
    if "--purge" in sys.argv:
        purge()
        return

    project_id = find_or_create_project()
    requirement_id = find_or_create_requirement(project_id)
    print(f"project={project_id} requirement={requirement_id}")

    tree = client.get(f"/requirements/{requirement_id}/tree").json()
    existing = len(tree["scenes"])
    if existing >= SCENES:
        print(f"already {existing} scenes, nothing to create")
        return

    for i in range(existing + 1, SCENES + 1):
        scene = client.post(
            f"/requirements/{requirement_id}/scenes", json={"name": f"性能场景 {i:02d}"}
        ).json()
        for j in range(1, CHECKPOINTS_PER_SCENE + 1):
            cp = client.post(
                f"/scenes/{scene['id']}/checkpoints", json={"name": f"验证点 {j}"}
            ).json()
            for k in range(1, CASES_PER_CHECKPOINT + 1):
                client.post(
                    f"/checkpoints/{cp['id']}/cases", json={"name": f"用例 {i}-{j}-{k}"}
                )
        print(f"  scene {i} done")

    # give a third of the cases real (multi-line) field values: taller rows make
    # the table rendering cost realistic instead of measuring empty cells.
    fields = client.get("/column-settings").json()["fields"]
    by_key = {f["key"]: f["id"] for f in fields}
    steps_f, expected_f, remark_f = by_key.get("steps"), by_key.get("expected"), by_key.get("remark")

    tree = client.get(f"/requirements/{requirement_id}/tree").json()
    filled = 0
    for si, scene in enumerate(tree["scenes"]):
        for cp in scene["checkpoints"]:
            for ci, case in enumerate(cp["cases"]):
                if (si + ci) % 3 != 0:
                    continue
                payload = []
                if steps_f:
                    payload.append(
                        {
                            "fieldId": steps_f,
                            "value": f"1. 打开页面 {case['name']}\n2. 输入测试账号\n3. 点击提交并观察结果",
                        }
                    )
                if expected_f:
                    payload.append({"fieldId": expected_f, "value": "提交成功，列表刷新且提示可见"})
                if remark_f:
                    payload.append({"fieldId": remark_f, "value": "自动化回归时重点关注边界值"})
                client.put(f"/nodes/case/{case['id']}/values", json=payload)
                filled += 1
    print(f"filled values on {filled} cases")


if __name__ == "__main__":
    main()
