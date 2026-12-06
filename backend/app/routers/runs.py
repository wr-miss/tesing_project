"""执行层：测试批次（TestRun）与批次内执行台账。

设计见 `docs/解决方案-测试执行闭环.md` §3.3。核心是三句话：

1. 批次只**引用**用例，不复制正文 —— 用例库是唯一真源，改用例只改一处；
2. 建批次时为每条用例落一份**内容快照 + 修订号** —— 事后能还原「当时测的是什么」；
3. 执行页**只有填结论**，没有编辑正文的入口 —— 结构上杜绝「改在执行的副本上」。

第 3 条是这套方案最值钱的地方：你们团队「总在执行文档上改」的习惯，
靠开会叮嘱改不掉；但那个页面根本没有可改的正文时，它自己就消失了。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor
from app.models import (
    Case,
    Checkpoint,
    Environment,
    ExecutionResult,
    FieldDef,
    NodeFieldValue,
    Project,
    Requirement,
    Scene,
    TestRun,
    Version,
    utc_iso,
    utcnow,
)
from app.schemas import RunCreate, RunItemIn, RunItemsAdd, RunPatch
from app.services.snapshots import case_body, case_snapshot

router = APIRouter()

RESULT_CHOICES = ("通过", "失败", "阻塞", "跳过", "未测")
ENV_TYPES = ("测试", "仿真", "灰度", "预发", "生产")


# ---------------------------------------------------------------------------
# 读取辅助
# ---------------------------------------------------------------------------


def _get_run(db: Session, run_id: int) -> TestRun:
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(404, "测试批次不存在")
    return run


def _live_cases(db: Session, requirement_id: int) -> list[Case]:
    return (
        db.query(Case)
        .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
        .join(Scene, Checkpoint.scene_id == Scene.id)
        .filter(
            Scene.requirement_id == requirement_id,
            Case.deleted_at.is_(None),
            Checkpoint.deleted_at.is_(None),
            Scene.deleted_at.is_(None),
        )
        .order_by(Scene.sort, Scene.id, Checkpoint.sort, Checkpoint.id, Case.sort, Case.id)
        .all()
    )


def _counts(results: list[str | None]) -> dict:
    c = {"total": len(results), "passed": 0, "failed": 0, "blocked": 0, "skipped": 0, "untested": 0}
    for r in results:
        if r == "通过":
            c["passed"] += 1
        elif r == "失败":
            c["failed"] += 1
        elif r == "阻塞":
            c["blocked"] += 1
        elif r == "跳过":
            c["skipped"] += 1
        else:
            c["untested"] += 1
    c["tested"] = c["total"] - c["untested"]
    # 通过率只对「已执行」求比：把未测算进分母会让进度看起来像质量崩了
    c["passRate"] = round(c["passed"] / c["tested"] * 100, 1) if c["tested"] else 0.0
    return c


def _dt(v) -> str | None:
    # 统一补回 UTC 标记：不加的话前端会把这串当本地时间，整体早 8 小时
    return utc_iso(v)


def _env_brief(db: Session, env_id: int | None) -> dict | None:
    if not env_id:
        return None
    env = db.get(Environment, env_id)
    if not env:
        return None
    return {"id": env.id, "name": env.name, "type": env.type, "baseUrl": env.base_url}


def _version_brief(db: Session, version_id: int | None) -> dict | None:
    if not version_id:
        return None
    v = db.get(Version, version_id)
    return {"id": v.id, "name": v.name} if v else None


def _req_brief(db: Session, requirement_id: int) -> dict | None:
    req = db.get(Requirement, requirement_id)
    return {"id": req.id, "name": req.name} if req else None


def _summary(db: Session, run: TestRun, results: list[str | None]) -> dict:
    return {
        "id": run.id,
        "projectId": run.project_id,
        "requirementId": run.requirement_id,
        "requirementName": (_req_brief(db, run.requirement_id) or {}).get("name"),
        "version": _version_brief(db, run.version_id),
        "environment": _env_brief(db, run.environment_id),
        "round": run.round,
        "title": run.title,
        "owner": run.owner,
        "platforms": list(run.platforms or []),
        "status": run.status,
        "note": run.note,
        "startedAt": _dt(run.started_at),
        "finishedAt": _dt(run.finished_at),
        "counts": _counts(results),
    }


# ---------------------------------------------------------------------------
# 建批次
# ---------------------------------------------------------------------------


def _resolve_version(db: Session, req: Requirement, body: RunCreate) -> Version | None:
    if body.versionId:
        v = db.get(Version, body.versionId)
        if not v or v.requirement_id != req.id:
            raise HTTPException(400, "该版本不属于此需求")
        return v
    name = (body.versionName or "").strip()
    if not name:
        return None
    v = (
        db.query(Version)
        .filter(Version.requirement_id == req.id, Version.name == name)
        .first()
    )
    if v:
        return v
    v = Version(requirement_id=req.id, name=name)
    db.add(v)
    db.flush()
    return v


def _resolve_environment(db: Session, project_id: int, body: RunCreate) -> Environment | None:
    if body.environmentId:
        env = db.get(Environment, body.environmentId)
        if not env or env.project_id != project_id or env.deleted_at:
            raise HTTPException(400, "该环境不属于此项目")
        if body.environmentType and env.type != body.environmentType:
            env.type = body.environmentType
        return env
    name = (body.environmentName or "").strip()
    if not name:
        return None
    env = (
        db.query(Environment)
        .filter(
            Environment.project_id == project_id,
            Environment.name == name,
            Environment.deleted_at.is_(None),
        )
        .first()
    )
    if env:
        return env
    env = Environment(project_id=project_id, name=name, type=body.environmentType)
    db.add(env)
    db.flush()
    return env


def _next_round(
    db: Session, requirement_id: int, version_id: int | None, environment_id: int | None
) -> int:
    """同一「需求 × 版本 × 环境」下顺序递增的轮次。

    「重测一遍」与「又一个环境」是两件不同的事，轮次把它们区分开：
    前者在同一个批次序列里 +1，后者自成一条序列。
    """
    q = db.query(TestRun).filter(
        TestRun.requirement_id == requirement_id,
        TestRun.version_id == version_id,
        TestRun.environment_id == environment_id,
    )
    last = q.order_by(TestRun.round.desc()).first()
    return (last.round + 1) if last else 1


@router.post("/requirements/{id}/runs", status_code=201)
def create_run(
    id: int, body: RunCreate, db: Session = Depends(get_db), who: str = Depends(actor)
):
    req = db.get(Requirement, id)
    if not req or req.deleted_at:
        raise HTTPException(404, "需求不存在")

    # 必填项校验：批次是要对外的执行承诺，四要素缺一个，台账就回答不了
    # 「谁、在哪个版本、哪个环境、测的哪个需求」。前端也校验，这里是兜底。
    missing = []
    if not (body.versionId or (body.versionName or "").strip()):
        missing.append("版本")
    if not (body.environmentId or (body.environmentName or "").strip()):
        missing.append("环境")
    if not (body.owner or "").strip():
        missing.append("负责人")
    if missing:
        raise HTTPException(400, f"必填项未填：{'、'.join(missing)}")

    version = _resolve_version(db, req, body)
    env = _resolve_environment(db, req.project_id, body)

    if body.caseIds:
        wanted = {int(c) for c in body.caseIds}
        cases = [c for c in _live_cases(db, id) if c.id in wanted]
        if not cases:
            raise HTTPException(400, "所选用例均已不存在，请重新选择")
    else:
        cases = _live_cases(db, id)
    if not cases:
        raise HTTPException(400, "该需求下还没有用例，先编写或导入用例再建批次")

    owner = (body.owner or "").strip()
    platforms = [str(p).strip() for p in (body.platforms or []) if str(p).strip()] or ["Web"]
    run = TestRun(
        project_id=req.project_id,
        requirement_id=id,
        version_id=version.id if version else None,
        environment_id=env.id if env else None,
        round=_next_round(db, id, version.id if version else None, env.id if env else None),
        owner=owner,
        platforms=platforms,
        note=body.note,
        status="running",
        started_at=utcnow(),
    )
    run.title = (body.title or "").strip() or None
    db.add(run)
    db.flush()
    if not run.title:
        parts = [req.name]
        parts.append(version.name if version else "未指定版本")
        parts.append(env.name if env else "未指定环境")
        run.title = " · ".join(parts) + f" · 第{run.round}轮"

    for case in cases:
        db.add(
            ExecutionResult(
                run_id=run.id,
                case_id=case.id,
                environment_id=env.id if env else None,
                result=None,
                remark=None,
                case_revision=case.revision or 1,
                snapshot=case_snapshot(db, case),
            )
        )

    write_audit(
        db,
        entity_type="test_run",
        entity_id=run.id,
        action="create",
        actor=who,
        after={
            "requirementId": id,
            "version": version.name if version else None,
            "environment": env.name if env else None,
            "round": run.round,
            "cases": len(cases),
        },
    )
    db.commit()
    db.refresh(run)
    return _run_detail(db, run)


# ---------------------------------------------------------------------------
# 列表 / 详情
# ---------------------------------------------------------------------------


@router.get("/projects/{id}/runs")
def list_runs(
    id: int,
    requirementId: int | None = Query(None),
    versionId: int | None = Query(None),
    environmentId: int | None = Query(None),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
):
    project = db.get(Project, id)
    if not project or project.deleted_at:
        raise HTTPException(404, "项目不存在")

    q = db.query(TestRun).filter(TestRun.project_id == id)
    if requirementId is not None:
        q = q.filter(TestRun.requirement_id == requirementId)
    if versionId is not None:
        q = q.filter(TestRun.version_id == versionId)
    if environmentId is not None:
        q = q.filter(TestRun.environment_id == environmentId)
    if status:
        q = q.filter(TestRun.status == status)
    runs = q.order_by(TestRun.started_at.desc(), TestRun.id.desc()).all()

    by_run: dict[int, list[str | None]] = {}
    if runs:
        for run_id, result in (
            db.query(ExecutionResult.run_id, ExecutionResult.result)
            .filter(ExecutionResult.run_id.in_([r.id for r in runs]))
            .all()
        ):
            by_run.setdefault(run_id, []).append(result)

    return [_summary(db, r, by_run.get(r.id, [])) for r in runs]


def _run_detail(db: Session, run: TestRun) -> dict:
    items = (
        db.query(ExecutionResult)
        .filter(ExecutionResult.run_id == run.id)
        .order_by(ExecutionResult.id)
        .all()
    )
    case_ids = [i.case_id for i in items]
    cases: dict[int, Case] = {}
    if case_ids:
        cases = {c.id: c for c in db.query(Case).filter(Case.id.in_(case_ids)).all()}

    cp_ids = {c.checkpoint_id for c in cases.values()}
    cps: dict[int, Checkpoint] = {}
    if cp_ids:
        cps = {cp.id: cp for cp in db.query(Checkpoint).filter(Checkpoint.id.in_(cp_ids)).all()}
    scene_ids = {cp.scene_id for cp in cps.values()}
    scenes: dict[int, Scene] = {}
    if scene_ids:
        scenes = {s.id: s for s in db.query(Scene).filter(Scene.id.in_(scene_ids)).all()}

    fdefs = db.query(FieldDef).filter(FieldDef.type != "system_datetime").order_by(FieldDef.sort, FieldDef.id).all()
    key_of = {f.id: f.key for f in fdefs}
    field_labels = {f.key: f.name for f in fdefs}
    field_order = [f.key for f in fdefs]

    live: dict[int, dict] = {}
    if case_ids:
        for v in db.query(NodeFieldValue).filter(
            NodeFieldValue.entity_type == "case",
            NodeFieldValue.entity_id.in_(case_ids),
        ):
            key = key_of.get(v.field_id)
            if key and v.value not in (None, "", []):
                live.setdefault(v.entity_id, {})[key] = v.value

    out_items = []
    for item in items:
        case = cases.get(item.case_id)
        snap = item.snapshot or {}
        snap_fields = snap.get("fields") or {}
        live_body = live.get(item.case_id, {}) if case else {}
        changed = sorted(
            k
            for k in set(snap_fields) | set(live_body)
            if snap_fields.get(k) != live_body.get(k)
        )
        cp = cps.get(case.checkpoint_id) if case else None
        scene = scenes.get(cp.scene_id) if cp else None
        live_rev = (case.revision or 1) if case else None
        snap_rev = item.case_revision
        out_items.append(
            {
                "caseId": item.case_id,
                "code": (case.code if case else snap.get("code")),
                "name": (case.name if case else snap.get("name")),
                "revision": live_rev,
                "snapshotRevision": snap_rev,
                # 用例在测完之后被改过 —— 结论仍然有效，但它对应的是快照那份正文
                "stale": bool(case and snap_rev is not None and live_rev is not None and live_rev > snap_rev),
                "caseDeleted": case is None or case.deleted_at is not None,
                "sceneId": scene.id if scene else None,
                "sceneName": scene.name if scene else None,
                "sceneCode": scene.code if scene else None,
                "checkpointId": cp.id if cp else None,
                "checkpointName": cp.name if cp else None,
                # 优先级从现场取（用例还在时），否则回退快照 —— 执行时最先看的就是它
                "priority": (live_body.get("priority") if case else None) or snap_fields.get("priority"),
                "result": item.result,
                "remark": item.remark,
                "executedAt": _dt(item.executed_at),
                "snapshot": snap or None,
                "liveBody": live_body,
                "changedFields": changed,
            }
        )

    return {
        "run": _summary(db, run, [i.result for i in items]),
        "fieldLabels": field_labels,
        "fieldOrder": field_order,
        "resultChoices": list(RESULT_CHOICES),
        "items": out_items,
    }


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    return _run_detail(db, _get_run(db, run_id))


@router.patch("/runs/{run_id}")
def patch_run(
    run_id: int, body: RunPatch, db: Session = Depends(get_db), who: str = Depends(actor)
):
    run = _get_run(db, run_id)
    before = {"title": run.title, "owner": run.owner, "note": run.note, "platforms": run.platforms}
    data = body.model_dump(exclude_unset=True)
    if "title" in data:
        run.title = (data["title"] or "").strip() or run.title
    if "owner" in data:
        run.owner = (data["owner"] or "").strip() or None
    if "note" in data:
        run.note = data["note"]
    if "platforms" in data:
        run.platforms = [str(p).strip() for p in (data["platforms"] or []) if str(p).strip()] or None
    write_audit(
        db,
        entity_type="test_run",
        entity_id=run.id,
        action="update",
        actor=who,
        before=before,
        after={"title": run.title, "owner": run.owner, "note": run.note, "platforms": run.platforms},
    )
    db.commit()
    return _run_detail(db, run)


@router.delete("/runs/{run_id}")
def delete_run(run_id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    """删除批次（含台账明细）。

    与「用例」不同，批次是**一次执行活动**，它不是长期资产的唯一真源，
    删错了重开一轮即可 —— 所以这里不设回收站，避免制造第二个需要维护的垃圾桶。
    """
    run = _get_run(db, run_id)
    write_audit(
        db,
        entity_type="test_run",
        entity_id=run.id,
        action="delete",
        actor=who,
        before={"title": run.title, "round": run.round},
    )
    db.delete(run)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# 台账：填结论、补用例、收尾
# ---------------------------------------------------------------------------


@router.put("/runs/{run_id}/items/{case_id}")
def put_run_item(
    run_id: int,
    case_id: int,
    body: RunItemIn,
    db: Session = Depends(get_db),
    who: str = Depends(actor),
):
    """填一条台账的结论 / 备注。

    「只增不改」的边界说清楚：**不可改的是用例正文**（这个端点根本没有正文参数）；
    结论与备注允许修正 —— 点错了要能改，否则人会绕过系统去别处记。
    但每次修改都写 AuditLog，改了什么、谁改的，都留痕。
    """
    run = _get_run(db, run_id)
    if run.status == "done":
        raise HTTPException(409, "批次已完成，如需继续填写请先「重新打开」")

    item = (
        db.query(ExecutionResult)
        .filter(ExecutionResult.run_id == run_id, ExecutionResult.case_id == case_id)
        .first()
    )
    if not item:
        raise HTTPException(404, "该用例不在本批次中")

    if body.result is not None and body.result not in RESULT_CHOICES:
        raise HTTPException(400, f"结论须为 {'/'.join(RESULT_CHOICES)} 之一")

    before = {"result": item.result, "remark": item.remark}
    data = body.model_dump(exclude_unset=True)
    if "result" in data:
        item.result = data["result"]
        # 一旦填了结论就落执行时间；置空回未测时随之清掉
        item.executed_at = utcnow() if data["result"] else None
    if "remark" in data:
        item.remark = data["remark"]

    write_audit(
        db,
        entity_type="test_run_item",
        entity_id=item.id,
        action="update",
        actor=who,
        before=before,
        after={"result": item.result, "remark": item.remark},
    )
    db.commit()
    return _run_detail(db, run)


@router.post("/runs/{run_id}/items")
def add_run_items(
    run_id: int, body: RunItemsAdd, db: Session = Depends(get_db), who: str = Depends(actor)
):
    """把用例补进已有批次。

    用例库之后新增的用例，也该能纳入正在执行的那一轮 —— 否则「引用用例」
    就变成了「开批次那一刻的冻结名单」，用起来会逼人重开批次。
    补进来时同样落快照。
    """
    run = _get_run(db, run_id)
    if run.status == "done":
        raise HTTPException(409, "批次已完成，如需继续补充请先「重新打开」")

    have = {
        cid
        for (cid,) in db.query(ExecutionResult.case_id).filter(ExecutionResult.run_id == run_id)
    }
    added = 0
    for case in _live_cases(db, run.requirement_id):
        if case.id in have or case.id not in {int(c) for c in body.caseIds}:
            continue
        db.add(
            ExecutionResult(
                run_id=run.id,
                case_id=case.id,
                environment_id=run.environment_id,
                case_revision=case.revision or 1,
                snapshot=case_snapshot(db, case),
            )
        )
        added += 1
    write_audit(
        db,
        entity_type="test_run",
        entity_id=run.id,
        action="add_items",
        actor=who,
        after={"added": added},
    )
    db.commit()
    return {"ok": True, "added": added, **_run_detail(db, run)}


@router.post("/runs/{run_id}/finish")
def finish_run(run_id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    run = _get_run(db, run_id)
    run.status = "done"
    run.finished_at = utcnow()
    write_audit(
        db, entity_type="test_run", entity_id=run.id, action="finish", actor=who
    )
    db.commit()
    return _run_detail(db, run)


@router.post("/runs/{run_id}/reopen")
def reopen_run(run_id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    run = _get_run(db, run_id)
    run.status = "running"
    run.finished_at = None
    write_audit(
        db, entity_type="test_run", entity_id=run.id, action="reopen", actor=who
    )
    db.commit()
    return _run_detail(db, run)


# ---------------------------------------------------------------------------
# 快照与现状的对比
# ---------------------------------------------------------------------------


@router.get("/runs/{run_id}/diff/{case_id}")
def run_item_diff(run_id: int, case_id: int, db: Session = Depends(get_db)):
    """把「当时测的」与「现在库里的」并排返回，供回溯与确认。

    这是「快照」真正的用处：不是防止改动，而是让改动**可见**。
    """
    run = _get_run(db, run_id)
    item = (
        db.query(ExecutionResult)
        .filter(ExecutionResult.run_id == run_id, ExecutionResult.case_id == case_id)
        .first()
    )
    if not item:
        raise HTTPException(404, "该用例不在本批次中")
    case = db.get(Case, case_id)
    fdefs = db.query(FieldDef).filter(FieldDef.type != "system_datetime").all()
    labels = {f.key: f.name for f in fdefs}
    snap_fields = (item.snapshot or {}).get("fields") or {}
    live = case_body(db, case) if case else {}
    rows = []
    for key in sorted(set(snap_fields) | set(live)):
        rows.append(
            {
                "key": key,
                "label": labels.get(key, key),
                "snapshot": snap_fields.get(key),
                "live": live.get(key),
                "changed": snap_fields.get(key) != live.get(key),
            }
        )
    return {
        "runId": run.id,
        "caseId": case_id,
        "code": (case.code if case else (item.snapshot or {}).get("code")),
        "name": (case.name if case else (item.snapshot or {}).get("name")),
        "snapshotRevision": item.case_revision,
        "liveRevision": (case.revision or 1) if case else None,
        "caseDeleted": case is None or case.deleted_at is not None,
        "rows": rows,
    }


@router.get("/projects/{id}/runs/stats")
def project_run_stats(id: int, db: Session = Depends(get_db)):
    """项目执行概览：按「版本 × 环境」汇总，供负责人一屏看全局。"""
    project = db.get(Project, id)
    if not project or project.deleted_at:
        raise HTTPException(404, "项目不存在")
    runs = db.query(TestRun).filter(TestRun.project_id == id).all()
    by_run: dict[int, list[str | None]] = {}
    if runs:
        for run_id, result in (
            db.query(ExecutionResult.run_id, ExecutionResult.result)
            .filter(ExecutionResult.run_id.in_([r.id for r in runs]))
            .all()
        ):
            by_run.setdefault(run_id, []).append(result)

    buckets: dict[tuple, dict] = {}
    for run in runs:
        version = _version_brief(db, run.version_id)
        env = _env_brief(db, run.environment_id)
        key = (version["name"] if version else "未指定版本", env["name"] if env else "未指定环境")
        b = buckets.setdefault(
            key,
            {
                "version": key[0],
                "environment": key[1],
                "environmentType": env["type"] if env else None,
                "runs": 0,
                "counts": {"total": 0, "passed": 0, "failed": 0, "blocked": 0, "skipped": 0, "untested": 0},
                # 桶内的批次明细：点击概览记录可跳到对应批次详情
                "runItems": [],
            },
        )
        c = _counts(by_run.get(run.id, []))
        b["runs"] += 1
        b["runItems"].append(
            {
                "id": run.id,
                "title": run.title,
                "round": run.round,
                "owner": run.owner,
                "status": run.status,
                "startedAt": _dt(run.started_at),
                "counts": c,
            }
        )
        for k in ("total", "passed", "failed", "blocked", "skipped", "untested"):
            b["counts"][k] += c[k]

    out = []
    for b in buckets.values():
        c = b["counts"]
        c["tested"] = c["total"] - c["untested"]
        c["passRate"] = round(c["passed"] / c["tested"] * 100, 1) if c["tested"] else 0.0
        b["runItems"].sort(key=lambda x: x["round"])
        out.append(b)
    out.sort(key=lambda x: (x["version"], x["environment"]))
    return {"buckets": out, "totalRuns": len(runs)}
