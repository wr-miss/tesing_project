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
from app.services.run_service import (
    ENV_TYPES,
    RESULT_CHOICES,
    counts as _counts,
    dt as _dt,
    env_brief as _env_brief,
    get_run_or_404 as _get_run,
    live_cases as _live_cases,
    next_round as _next_round,
    req_brief as _req_brief,
    resolve_environment as _resolve_environment,
    resolve_version as _resolve_version,
    run_detail as _run_detail,
    summary as _summary,
    version_brief as _version_brief,
)
from app.services.snapshots import case_body, case_snapshot

router = APIRouter()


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
