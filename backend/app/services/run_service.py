"""Test run query, summary, detail, and resolution helpers extracted from routers/runs.py."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import (
    Case,
    Checkpoint,
    Environment,
    ExecutionResult,
    FieldDef,
    NodeFieldValue,
    Requirement,
    Scene,
    TestRun,
    Version,
    utc_iso,
)
from app.schemas import RunCreate

RESULT_CHOICES = ("通过", "失败", "阻塞", "跳过", "未测")
ENV_TYPES = ("测试", "仿真", "灰度", "预发", "生产")


def get_run_or_404(db: Session, run_id: int) -> TestRun:
    run = db.get(TestRun, run_id)
    if not run:
        raise HTTPException(404, "测试批次不存在")
    return run


def live_cases(db: Session, requirement_id: int) -> list[Case]:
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


def counts(results: list[str | None]) -> dict:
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
    c["passRate"] = round(c["passed"] / c["tested"] * 100, 1) if c["tested"] else 0.0
    return c


def dt(v) -> str | None:
    return utc_iso(v)


def env_brief(db: Session, env_id: int | None) -> dict | None:
    if not env_id:
        return None
    env = db.get(Environment, env_id)
    if not env:
        return None
    return {"id": env.id, "name": env.name, "type": env.type, "baseUrl": env.base_url}


def version_brief(db: Session, version_id: int | None) -> dict | None:
    if not version_id:
        return None
    v = db.get(Version, version_id)
    return {"id": v.id, "name": v.name} if v else None


def req_brief(db: Session, requirement_id: int) -> dict | None:
    req = db.get(Requirement, requirement_id)
    return {"id": req.id, "name": req.name} if req else None


def summary(db: Session, run: TestRun, results: list[str | None]) -> dict:
    return {
        "id": run.id,
        "projectId": run.project_id,
        "requirementId": run.requirement_id,
        "requirementName": (req_brief(db, run.requirement_id) or {}).get("name"),
        "version": version_brief(db, run.version_id),
        "environment": env_brief(db, run.environment_id),
        "round": run.round,
        "title": run.title,
        "owner": run.owner,
        "platforms": list(run.platforms or []),
        "status": run.status,
        "note": run.note,
        "startedAt": dt(run.started_at),
        "finishedAt": dt(run.finished_at),
        "counts": counts(results),
    }


def resolve_version(db: Session, req: Requirement, body: RunCreate) -> Version | None:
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


def resolve_environment(db: Session, project_id: int, body: RunCreate) -> Environment | None:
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


def next_round(
    db: Session, requirement_id: int, version_id: int | None, environment_id: int | None
) -> int:
    q = db.query(TestRun).filter(
        TestRun.requirement_id == requirement_id,
        TestRun.version_id == version_id,
        TestRun.environment_id == environment_id,
    )
    last = q.order_by(TestRun.round.desc()).first()
    return (last.round + 1) if last else 1


def run_detail(db: Session, run: TestRun) -> dict:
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

    fdefs = (
        db.query(FieldDef)
        .filter(FieldDef.type != "system_datetime")
        .order_by(FieldDef.sort, FieldDef.id)
        .all()
    )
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
                "stale": bool(case and snap_rev is not None and live_rev is not None and live_rev > snap_rev),
                "caseDeleted": case is None or case.deleted_at is not None,
                "sceneId": scene.id if scene else None,
                "sceneName": scene.name if scene else None,
                "sceneCode": scene.code if scene else None,
                "checkpointId": cp.id if cp else None,
                "checkpointName": cp.name if cp else None,
                "priority": (live_body.get("priority") if case else None) or snap_fields.get("priority"),
                "result": item.result,
                "remark": item.remark,
                "executedAt": dt(item.executed_at),
                "snapshot": snap or None,
                "liveBody": live_body,
                "changedFields": changed,
            }
        )

    return {
        "run": summary(db, run, [i.result for i in items]),
        "fieldLabels": field_labels,
        "fieldOrder": field_order,
        "resultChoices": list(RESULT_CHOICES),
        "items": out_items,
    }
