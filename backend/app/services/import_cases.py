"""按名称增量导入用例（预览 + 提交）。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Case, Checkpoint, NodeFieldValue, Project, Requirement, RequirementGroup, Scene
from app.services.excel import inspect_xlsx_sheets, parse_xlsx_bytes
from app.services.snapshots import bump_revision
from app.unique import next_case_code, next_scene_code, normalize_requirement_sort

OverwriteMode = Literal["none", "all", "selected"]


def _alive_scenes(db: Session, requirement_id: int) -> dict[str, Scene]:
    rows = (
        db.query(Scene)
        .filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None))
        .all()
    )
    return {s.name: s for s in rows}


def _alive_cps(db: Session, scene_id: int) -> dict[str, Checkpoint]:
    rows = (
        db.query(Checkpoint)
        .filter(Checkpoint.scene_id == scene_id, Checkpoint.deleted_at.is_(None))
        .all()
    )
    return {c.name: c for c in rows}


def _alive_cases(db: Session, checkpoint_id: int) -> dict[str, Case]:
    rows = (
        db.query(Case)
        .filter(Case.checkpoint_id == checkpoint_id, Case.deleted_at.is_(None))
        .all()
    )
    return {c.name: c for c in rows}


def _next_sort(db: Session, model, parent_filter) -> int:
    m = (
        db.query(model.sort)
        .filter(parent_filter, model.deleted_at.is_(None))
        .order_by(model.sort.desc())
        .limit(1)
        .scalar()
    )
    return (m if m is not None else -1) + 1


def _ensure_scene(
    db: Session,
    requirement_id: int,
    scene_n: str,
) -> tuple[Scene, bool]:
    created = False
    scene = (
        db.query(Scene)
        .filter(
            Scene.requirement_id == requirement_id,
            Scene.name == scene_n,
            Scene.deleted_at.is_(None),
        )
        .first()
    )
    if not scene:
        scene = Scene(
            requirement_id=requirement_id,
            name=scene_n,
            code=next_scene_code(db, requirement_id),
            sort=_next_sort(db, Scene, Scene.requirement_id == requirement_id),
        )
        db.add(scene)
        db.flush()
        created = True
    return scene, created


def _ensure_scene_cp(
    db: Session,
    requirement_id: int,
    scene_n: str,
    cp_n: str,
) -> tuple[Scene, Checkpoint, bool, bool]:
    scene, created_scene = _ensure_scene(db, requirement_id, scene_n)
    created_cp = False
    cp = (
        db.query(Checkpoint)
        .filter(
            Checkpoint.scene_id == scene.id,
            Checkpoint.name == cp_n,
            Checkpoint.deleted_at.is_(None),
        )
        .first()
    )
    if not cp:
        cp = Checkpoint(
            scene_id=scene.id,
            name=cp_n,
            sort=_next_sort(db, Checkpoint, Checkpoint.scene_id == scene.id),
        )
        db.add(cp)
        db.flush()
        created_cp = True
    return scene, cp, created_scene, created_cp


def analyze_import(
    db: Session,
    requirement_id: int,
    data: bytes,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    req = db.get(Requirement, requirement_id)
    if not req:
        raise HTTPException(404, "requirement not found")
    _, parsed = parse_xlsx_bytes(db, data, sheet_name=sheet_name)

    scenes_map = _alive_scenes(db, requirement_id)
    cps_cache: dict[int, dict[str, Checkpoint]] = {}
    cases_cache: dict[int, dict[str, Case]] = {}

    pending_scenes: set[str] = set()
    pending_cps: dict[str, set[str]] = {}
    pending_cases: dict[tuple[str, str], set[str]] = {}

    rows_out: list[dict] = []
    create_scenes = create_cps = create_cases = conflicts = errors = 0

    for item in parsed:
        scene_n = item["scene"]
        cp_n = item["checkpoint"]
        case_n = item["case"]
        base = {
            "rowIndex": item["rowIndex"],
            "scene": scene_n,
            "checkpoint": cp_n,
            "case": case_n,
            "warnings": item.get("warnings") or [],
        }
        if not scene_n:
            errors += 1
            rows_out.append(
                {
                    **base,
                    "status": "error",
                    "error": "测试场景为空（层级延续后仍缺）",
                }
            )
            continue

        # 有用例名但无验证点：无法挂载
        if case_n and not cp_n:
            errors += 1
            rows_out.append(
                {
                    **base,
                    "status": "error",
                    "error": "有用例名称时验证点不能为空",
                }
            )
            continue

        scene_obj = scenes_map.get(scene_n)
        scene_exists = scene_obj is not None or scene_n in pending_scenes

        # 仅场景名、无验证点无用例：空场景结构行
        if not cp_n and not case_n:
            will_create_scene = not scene_exists
            if will_create_scene:
                create_scenes += 1
                pending_scenes.add(scene_n)
                pending_cps.setdefault(scene_n, set())
            rows_out.append(
                {
                    **base,
                    "status": "structure",
                    "createScene": will_create_scene,
                    "createCheckpoint": False,
                    "existingCaseId": None,
                    "error": None,
                }
            )
            continue

        cp_obj = None
        if scene_obj is not None:
            if scene_obj.id not in cps_cache:
                cps_cache[scene_obj.id] = _alive_cps(db, scene_obj.id)
            cp_obj = cps_cache[scene_obj.id].get(cp_n)
        cp_exists = cp_obj is not None or cp_n in pending_cps.get(scene_n, set())

        # 仅场景+验证点、无用例名：结构行
        if not case_n:
            will_create_scene = not scene_exists
            will_create_cp = not cp_exists
            if will_create_scene:
                create_scenes += 1
                pending_scenes.add(scene_n)
                pending_cps.setdefault(scene_n, set())
            if will_create_cp:
                create_cps += 1
                pending_cps.setdefault(scene_n, set()).add(cp_n)
            rows_out.append(
                {
                    **base,
                    "status": "structure",
                    "createScene": will_create_scene,
                    "createCheckpoint": will_create_cp,
                    "existingCaseId": None,
                    "error": None,
                }
            )
            continue

        case_obj = None
        if cp_obj is not None:
            if cp_obj.id not in cases_cache:
                cases_cache[cp_obj.id] = _alive_cases(db, cp_obj.id)
            case_obj = cases_cache[cp_obj.id].get(case_n)
        case_exists = case_obj is not None or case_n in pending_cases.get((scene_n, cp_n), set())

        if scene_exists and cp_exists and case_exists:
            if case_obj is not None:
                conflicts += 1
                rows_out.append(
                    {
                        **base,
                        "status": "conflict",
                        "existingCaseId": case_obj.id,
                        "error": None,
                    }
                )
            else:
                errors += 1
                rows_out.append(
                    {
                        **base,
                        "status": "error",
                        "existingCaseId": None,
                        "error": "与文件内更早行重复，将跳过",
                    }
                )
            continue

        will_create_scene = not scene_exists
        will_create_cp = not cp_exists

        if will_create_scene:
            create_scenes += 1
            pending_scenes.add(scene_n)
            pending_cps.setdefault(scene_n, set())
        if will_create_cp:
            create_cps += 1
            pending_cps.setdefault(scene_n, set()).add(cp_n)
            pending_cases.setdefault((scene_n, cp_n), set())
        create_cases += 1
        pending_cases.setdefault((scene_n, cp_n), set()).add(case_n)

        rows_out.append(
            {
                **base,
                "status": "create",
                "createScene": will_create_scene,
                "createCheckpoint": will_create_cp,
                "existingCaseId": None,
                "error": None,
            }
        )

    return {
        "summary": {
            "createScenes": create_scenes,
            "createCheckpoints": create_cps,
            "createCases": create_cases,
            "conflicts": conflicts,
            "errors": errors,
            "totalRows": len(rows_out),
        },
        "rows": rows_out,
    }


def _upsert_case_values(db: Session, case_id: int, field_values: dict[int, Any]) -> None:
    for fid, val in field_values.items():
        row = (
            db.query(NodeFieldValue)
            .filter(
                NodeFieldValue.entity_type == "case",
                NodeFieldValue.entity_id == case_id,
                NodeFieldValue.field_id == fid,
            )
            .first()
        )
        if row:
            row.value = val
        else:
            db.add(
                NodeFieldValue(
                    entity_type="case",
                    entity_id=case_id,
                    field_id=fid,
                    value=val,
                )
            )


def commit_import(
    db: Session,
    requirement_id: int,
    data: bytes,
    overwrite_mode: OverwriteMode = "none",
    overwrite_case_ids: list[int] | None = None,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    req = db.get(Requirement, requirement_id)
    if not req:
        raise HTTPException(404, "requirement not found")

    overwrite_ids = set(overwrite_case_ids or [])
    _, parsed = parse_xlsx_bytes(db, data, sheet_name=sheet_name)

    created_scenes = created_cps = created_cases = overwritten = skipped = failed = 0
    seen_cases: set[tuple[str, str, str]] = set()
    seen_structure: set[tuple[str, str]] = set()
    seen_scenes: set[str] = set()

    for item in parsed:
        scene_n = item["scene"]
        cp_n = item["checkpoint"]
        case_n = item["case"]
        if not scene_n:
            failed += 1
            continue
        if case_n and not cp_n:
            failed += 1
            continue

        # 仅场景
        if not cp_n and not case_n:
            if scene_n in seen_scenes:
                skipped += 1
                continue
            seen_scenes.add(scene_n)
            _, cs = _ensure_scene(db, requirement_id, scene_n)
            if cs:
                created_scenes += 1
            continue

        # 场景+验证点（无用例）
        if not case_n:
            sk = (scene_n, cp_n)
            if sk in seen_structure:
                skipped += 1
                continue
            seen_structure.add(sk)
            _, _, cs, cc = _ensure_scene_cp(db, requirement_id, scene_n, cp_n)
            if cs:
                created_scenes += 1
            if cc:
                created_cps += 1
            continue

        key = (scene_n, cp_n, case_n)
        if key in seen_cases:
            skipped += 1
            continue
        seen_cases.add(key)

        _, cp, cs, cc = _ensure_scene_cp(db, requirement_id, scene_n, cp_n)
        if cs:
            created_scenes += 1
        if cc:
            created_cps += 1

        case = (
            db.query(Case)
            .filter(
                Case.checkpoint_id == cp.id,
                Case.name == case_n,
                Case.deleted_at.is_(None),
            )
            .first()
        )
        if case:
            do_overwrite = overwrite_mode == "all" or (
                overwrite_mode == "selected" and case.id in overwrite_ids
            )
            if not do_overwrite:
                skipped += 1
                continue
            _upsert_case_values(db, case.id, item["fieldValues"])
            # 导入覆盖 = 用例正文被改过。修订号要跟上，否则历史批次的
            # 「快照已过期」提示会漏报，快照与现状的差异就没人看得见了。
            bump_revision(case)
            overwritten += 1
            continue

        case = Case(
            checkpoint_id=cp.id,
            name=case_n,
            code=next_case_code(db, requirement_id),
            sort=_next_sort(db, Case, Case.checkpoint_id == cp.id),
        )
        db.add(case)
        db.flush()
        _upsert_case_values(db, case.id, item["fieldValues"])
        created_cases += 1

    normalize_requirement_sort(db, requirement_id)
    db.commit()
    return {
        "createdScenes": created_scenes,
        "createdCheckpoints": created_cps,
        "createdCases": created_cases,
        "overwritten": overwritten,
        "skipped": skipped,
        "failed": failed,
    }


def unique_requirement_name(
    db: Session,
    project_id: int,
    base: str,
    reserved: set[str] | None = None,
) -> str:
    """生成项目内可用的需求名（仅与未删除需求比较；回收站同名允许复用）。"""
    base = (base or "").strip() or "未命名需求"
    taken = {
        r.name
        for r in db.query(Requirement)
        .filter(Requirement.project_id == project_id, Requirement.deleted_at.is_(None))
        .all()
    }
    if reserved:
        taken |= reserved
    if base not in taken:
        return base
    i = 2
    while f"{base} ({i})" in taken:
        i += 1
    return f"{base} ({i})"


def inspect_project_import(db: Session, project_id: int, data: bytes) -> dict[str, Any]:
    if not db.get(Project, project_id):
        raise HTTPException(404, "project not found")
    return {"sheets": inspect_xlsx_sheets(data)}


def _resolve_group_for_preview(
    db: Session,
    project_id: int,
    group_id: int | None,
    new_group_name: str | None,
) -> None:
    """预览阶段只校验，不落库。"""
    name = (new_group_name or "").strip()
    if name and group_id is not None:
        raise HTTPException(400, "groupId 与 newGroupName 不能同时传")
    if name:
        exists = (
            db.query(RequirementGroup)
            .filter(RequirementGroup.project_id == project_id, RequirementGroup.name == name)
            .first()
        )
        if exists:
            raise HTTPException(400, f"分组「{name}」已存在")
        return
    if group_id is not None:
        g = db.get(RequirementGroup, group_id)
        if not g or g.project_id != project_id:
            raise HTTPException(400, "分组不存在或不属于当前项目")


def analyze_project_multi_import(
    db: Session,
    project_id: int,
    data: bytes,
    sheet_names: list[str],
    group_id: int | None = None,
    new_group_name: str | None = None,
) -> dict[str, Any]:
    if not db.get(Project, project_id):
        raise HTTPException(404, "project not found")
    if not sheet_names:
        raise HTTPException(400, "请至少选择一个工作表")
    _resolve_group_for_preview(db, project_id, group_id, new_group_name)

    sheets_meta = {s["name"]: s for s in inspect_xlsx_sheets(data)}
    reserved: set[str] = set()
    sheet_results: list[dict[str, Any]] = []
    tot = {
        "createScenes": 0,
        "createCheckpoints": 0,
        "createCases": 0,
        "conflicts": 0,
        "errors": 0,
        "totalRows": 0,
        "createRequirements": 0,
        "skipSheets": 0,
    }

    for sn in sheet_names:
        meta = sheets_meta.get(sn)
        if meta is None:
            sheet_results.append(
                {
                    "sheetName": sn,
                    "requirementName": None,
                    "ok": False,
                    "error": "文件中不存在该工作表",
                    "summary": None,
                    "rows": [],
                }
            )
            tot["skipSheets"] += 1
            continue
        if not meta.get("ok"):
            sheet_results.append(
                {
                    "sheetName": sn,
                    "requirementName": None,
                    "ok": False,
                    "error": meta.get("error") or "工作表无法解析",
                    "summary": None,
                    "rows": [],
                }
            )
            tot["skipSheets"] += 1
            continue
        req_name = unique_requirement_name(db, project_id, sn, reserved)
        reserved.add(req_name)
        # 用临时空分析：挂到一个不存在的 id 不行；直接对 parsed 走空需求逻辑
        # 创建临时预览：分析时 requirement 须存在 → 用项目内任意需求或合成空树分析函数
        try:
            preview = _analyze_parsed_against_empty(db, data, sn)
        except HTTPException as e:
            sheet_results.append(
                {
                    "sheetName": sn,
                    "requirementName": req_name,
                    "ok": False,
                    "error": e.detail if isinstance(e.detail, str) else str(e.detail),
                    "summary": None,
                    "rows": [],
                }
            )
            tot["skipSheets"] += 1
            continue
        sheet_results.append(
            {
                "sheetName": sn,
                "requirementName": req_name,
                "ok": True,
                "error": None,
                "summary": preview["summary"],
                "rows": preview["rows"],
            }
        )
        tot["createRequirements"] += 1
        for k in (
            "createScenes",
            "createCheckpoints",
            "createCases",
            "conflicts",
            "errors",
            "totalRows",
        ):
            tot[k] += preview["summary"].get(k, 0)

    return {"sheets": sheet_results, "summary": tot}


def _analyze_parsed_against_empty(db: Session, data: bytes, sheet_name: str) -> dict[str, Any]:
    """在「空需求」语义下预览：不依赖真实 requirement 行。"""
    _, parsed = parse_xlsx_bytes(db, data, sheet_name=sheet_name)

    pending_scenes: set[str] = set()
    pending_cps: dict[str, set[str]] = {}
    pending_cases: dict[tuple[str, str], set[str]] = {}
    rows_out: list[dict] = []
    create_scenes = create_cps = create_cases = conflicts = errors = 0

    for item in parsed:
        scene_n = item["scene"]
        cp_n = item["checkpoint"]
        case_n = item["case"]
        base = {
            "rowIndex": item["rowIndex"],
            "scene": scene_n,
            "checkpoint": cp_n,
            "case": case_n,
            "warnings": item.get("warnings") or [],
        }
        if not scene_n:
            errors += 1
            rows_out.append({**base, "status": "error", "error": "测试场景为空（层级延续后仍缺）"})
            continue
        if case_n and not cp_n:
            errors += 1
            rows_out.append({**base, "status": "error", "error": "有用例名称时验证点不能为空"})
            continue

        scene_exists = scene_n in pending_scenes
        if not cp_n and not case_n:
            will_create_scene = not scene_exists
            if will_create_scene:
                create_scenes += 1
                pending_scenes.add(scene_n)
                pending_cps.setdefault(scene_n, set())
            rows_out.append(
                {
                    **base,
                    "status": "structure",
                    "createScene": will_create_scene,
                    "createCheckpoint": False,
                    "existingCaseId": None,
                    "error": None,
                }
            )
            continue

        cp_exists = cp_n in pending_cps.get(scene_n, set())
        if not case_n:
            will_create_scene = not scene_exists
            will_create_cp = not cp_exists
            if will_create_scene:
                create_scenes += 1
                pending_scenes.add(scene_n)
                pending_cps.setdefault(scene_n, set())
            if will_create_cp:
                create_cps += 1
                pending_cps.setdefault(scene_n, set()).add(cp_n)
            rows_out.append(
                {
                    **base,
                    "status": "structure",
                    "createScene": will_create_scene,
                    "createCheckpoint": will_create_cp,
                    "existingCaseId": None,
                    "error": None,
                }
            )
            continue

        case_exists = case_n in pending_cases.get((scene_n, cp_n), set())
        if scene_exists and cp_exists and case_exists:
            errors += 1
            rows_out.append(
                {
                    **base,
                    "status": "error",
                    "existingCaseId": None,
                    "error": "与文件内更早行重复，将跳过",
                }
            )
            continue

        will_create_scene = not scene_exists
        will_create_cp = not cp_exists
        if will_create_scene:
            create_scenes += 1
            pending_scenes.add(scene_n)
            pending_cps.setdefault(scene_n, set())
        if will_create_cp:
            create_cps += 1
            pending_cps.setdefault(scene_n, set()).add(cp_n)
            pending_cases.setdefault((scene_n, cp_n), set())
        create_cases += 1
        pending_cases.setdefault((scene_n, cp_n), set()).add(case_n)
        rows_out.append(
            {
                **base,
                "status": "create",
                "createScene": will_create_scene,
                "createCheckpoint": will_create_cp,
                "existingCaseId": None,
                "error": None,
            }
        )

    return {
        "summary": {
            "createScenes": create_scenes,
            "createCheckpoints": create_cps,
            "createCases": create_cases,
            "conflicts": conflicts,
            "errors": errors,
            "totalRows": len(rows_out),
        },
        "rows": rows_out,
    }


def commit_project_multi_import(
    db: Session,
    project_id: int,
    data: bytes,
    sheet_names: list[str],
    group_id: int | None = None,
    new_group_name: str | None = None,
    overwrite_mode: OverwriteMode = "none",
    overwrite_case_ids: list[int] | None = None,
) -> dict[str, Any]:
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(404, "project not found")
    if not sheet_names:
        raise HTTPException(400, "请至少选择一个工作表")

    name = (new_group_name or "").strip()
    if name and group_id is not None:
        raise HTTPException(400, "groupId 与 newGroupName 不能同时传")

    resolved_group_id: int | None = group_id
    if name:
        exists = (
            db.query(RequirementGroup)
            .filter(RequirementGroup.project_id == project_id, RequirementGroup.name == name)
            .first()
        )
        if exists:
            raise HTTPException(400, f"分组「{name}」已存在")
        from sqlalchemy import func

        max_sort = (
            db.query(func.max(RequirementGroup.sort))
            .filter(RequirementGroup.project_id == project_id)
            .scalar()
        )
        g = RequirementGroup(
            project_id=project_id,
            name=name,
            sort=(max_sort if max_sort is not None else -1) + 1,
        )
        db.add(g)
        db.flush()
        resolved_group_id = g.id
    elif group_id is not None:
        g = db.get(RequirementGroup, group_id)
        if not g or g.project_id != project_id:
            raise HTTPException(400, "分组不存在或不属于当前项目")

    sheets_meta = {s["name"]: s for s in inspect_xlsx_sheets(data)}
    reserved: set[str] = set()
    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for sn in sheet_names:
        meta = sheets_meta.get(sn)
        if meta is None or not meta.get("ok"):
            skipped.append(
                {
                    "sheetName": sn,
                    "error": (meta or {}).get("error") or "文件中不存在该工作表",
                }
            )
            continue
        req_name = unique_requirement_name(db, project_id, sn, reserved)
        reserved.add(req_name)
        req = Requirement(
            project_id=project_id,
            group_id=resolved_group_id,
            name=req_name,
        )
        db.add(req)
        try:
            db.flush()
        except Exception:
            # 并发/软删占用等导致唯一冲突时，回滚本行并换后缀重试一次
            db.rollback()
            reserved.discard(req_name)
            req_name = unique_requirement_name(db, project_id, sn, reserved)
            reserved.add(req_name)
            # 重建分组 id（rollback 可能丢掉本事务新建分组的 pending 状态；已 commit 的组仍在）
            if name:
                g_again = (
                    db.query(RequirementGroup)
                    .filter(
                        RequirementGroup.project_id == project_id,
                        RequirementGroup.name == name,
                    )
                    .first()
                )
                if g_again:
                    resolved_group_id = g_again.id
            req = Requirement(
                project_id=project_id,
                group_id=resolved_group_id,
                name=req_name,
            )
            db.add(req)
            try:
                db.flush()
            except Exception as e:
                db.rollback()
                reserved.discard(req_name)
                skipped.append({"sheetName": sn, "error": f"无法创建需求「{req_name}」：{e}"})
                continue
        try:
            counts = commit_import(
                db,
                req.id,
                data,
                overwrite_mode=overwrite_mode,
                overwrite_case_ids=overwrite_case_ids,
                sheet_name=sn,
            )
        except HTTPException as e:
            db.rollback()
            reserved.discard(req_name)
            skipped.append(
                {
                    "sheetName": sn,
                    "error": e.detail if isinstance(e.detail, str) else str(e.detail),
                }
            )
            continue
        created.append(
            {
                "sheetName": sn,
                "requirementId": req.id,
                "requirementName": req_name,
                **counts,
            }
        )

    return {
        "groupId": resolved_group_id,
        "createdRequirements": created,
        "skipped": skipped,
    }
