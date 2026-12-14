from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor, require_user
from app.models import (
    Environment,
    ExecutionResult,
    Project,
    ProjectMember,
    Requirement,
    RequirementGroup,
    TestRun,
    User,
    Version,
    utcnow,
)
from app.services.access import (
    add_member,
    legacy_role_from_permissions,
    project_id_for_requirement,
    require_permission,
    require_role,
    user_permissions,
)
from app.schemas import EnvironmentIn, EnvironmentPatch, NameIn, NamePatch, RequirementPatch, ResultIn
from app.services.clone import clone_project, clone_requirement
from app.services.recycle import soft_delete_project, soft_delete_requirement
from app.unique import ensure_unique

router = APIRouter()


def _get(db: Session, model, id_, name):
    obj = db.get(model, id_)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{name} not found")
    return obj


@router.get("/projects")
def list_projects(db: Session = Depends(get_db), user: User = Depends(require_user)):
    rows = (
        db.query(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .filter(Project.deleted_at.is_(None), ProjectMember.user_id == user.id)
        .order_by(Project.id)
        .all()
    )
    out = []
    for p in rows:
        perms = user_permissions(db, user.id, p.id)
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "role": legacy_role_from_permissions(perms),
                "permissions": sorted(perms),
            }
        )
    return out


@router.post("/projects", status_code=201)
def create_project(
    body: NameIn,
    db: Session = Depends(get_db),
    who: str = Depends(actor),
    user: User = Depends(require_user),
):
    ensure_unique(db, Project, Project.name == body.name, message="项目名称已存在")
    obj = Project(name=body.name)
    db.add(obj)
    db.flush()
    add_member(db, obj.id, user.id, "manage")
    write_audit(db, entity_type="project", entity_id=obj.id, action="create", actor=who, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "name": obj.name, "role": "manage"}


@router.patch("/projects/{id}")
def patch_project(
    id: int, body: NamePatch, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Project, id, "project")
    require_permission(db, user, id, "project:manage")
    before = {"name": obj.name}
    if body.name is not None:
        ensure_unique(db, Project, Project.name == body.name, message="项目名称已存在", exclude_id=obj.id)
        obj.name = body.name
    write_audit(db, entity_type="project", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/projects/{id}")
def delete_project(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Project, id, "project")
    require_permission(db, user, id, "project:manage")
    write_audit(db, entity_type="project", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name})
    soft_delete_project(db, obj)
    db.commit()
    return {"ok": True, "recycled": True}


@router.get("/projects/{id}/requirements")
def list_requirements(id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get(db, Project, id, "project")
    require_role(db, user, id, "view")
    return db.query(Requirement).filter(Requirement.project_id == id, Requirement.deleted_at.is_(None)).order_by(Requirement.id).all()


@router.post("/projects/{id}/requirements", status_code=201)
def create_requirement(
    id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    _get(db, Project, id, "project")
    require_role(db, user, id, "edit")
    ensure_unique(db, Requirement, Requirement.project_id == id, Requirement.name == body.name, message="同一项目下需求名称不可重复")
    obj = Requirement(project_id=id, name=body.name)
    db.add(obj)
    db.flush()
    write_audit(db, entity_type="requirement", entity_id=obj.id, action="create", actor=who, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/requirements/{id}")
def patch_requirement(
    id: int,
    body: RequirementPatch,
    db: Session = Depends(get_db),
    who: str = Depends(actor),
    user: User = Depends(require_user),
):
    obj = _get(db, Requirement, id, "requirement")
    require_role(db, user, obj.project_id, "edit")
    before = {"name": obj.name, "groupId": obj.group_id}
    if body.name is not None:
        ensure_unique(db, Requirement, Requirement.project_id == obj.project_id, Requirement.name == body.name, message="同一项目下需求名称不可重复", exclude_id=obj.id)
        obj.name = body.name
    data = body.model_dump(exclude_unset=True)
    if "groupId" in data:
        gid = data["groupId"]
        if gid is not None:
            grp = db.get(RequirementGroup, gid)
            if not grp or grp.project_id != obj.project_id:
                raise HTTPException(400, "group not found in this project")
        obj.group_id = gid
    write_audit(
        db,
        entity_type="requirement",
        entity_id=obj.id,
        action="update",
        actor=who,
        before=before,
        after={"name": obj.name, "groupId": obj.group_id},
    )
    db.commit()
    db.refresh(obj)
    return obj


@router.post("/requirements/{id}/duplicate", status_code=201)
def duplicate_requirement(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    src = _get(db, Requirement, id, "requirement")
    require_role(db, user, src.project_id, "edit")
    dest = clone_requirement(db, src, src.project_id, keep_group=True)
    write_audit(db, entity_type="requirement", entity_id=dest.id, action="duplicate", actor=who, after={"from": src.id})
    db.commit()
    db.refresh(dest)
    return dest


@router.post("/projects/{id}/duplicate", status_code=201)
def duplicate_project(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    src = _get(db, Project, id, "project")
    require_role(db, user, id, "edit")
    dest = clone_project(db, src)
    add_member(db, dest.id, user.id, "manage")
    write_audit(db, entity_type="project", entity_id=dest.id, action="duplicate", actor=who, after={"from": src.id})
    db.commit()
    db.refresh(dest)
    return dest


@router.delete("/requirements/{id}")
def delete_requirement(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Requirement, id, "requirement")
    require_role(db, user, obj.project_id, "edit")
    write_audit(db, entity_type="requirement", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name})
    soft_delete_requirement(db, obj)
    db.commit()
    return {"ok": True, "recycled": True}


@router.get("/requirements/{id}/versions")
def list_versions(id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get(db, Requirement, id, "requirement")
    require_role(db, user, project_id_for_requirement(db, id), "view")
    return db.query(Version).filter(Version.requirement_id == id).order_by(Version.id).all()


@router.post("/requirements/{id}/versions", status_code=201)
def create_version(
    id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    _get(db, Requirement, id, "requirement")
    require_role(db, user, project_id_for_requirement(db, id), "edit")
    obj = Version(requirement_id=id, name=body.name)
    db.add(obj)
    db.flush()
    write_audit(db, entity_type="version", entity_id=obj.id, action="create", actor=who, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/versions/{id}")
def patch_version(
    id: int, body: NamePatch, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Version, id, "version")
    require_role(db, user, project_id_for_requirement(db, obj.requirement_id), "edit")
    before = {"name": obj.name}
    if body.name is not None:
        obj.name = body.name
    write_audit(db, entity_type="version", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/versions/{id}")
def delete_version(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Version, id, "version")
    require_role(db, user, project_id_for_requirement(db, obj.requirement_id), "edit")
    # 被引用的版本删不得：删了会让场景/批次指着空气，历史快照失去版本语境
    used_by_run = db.query(TestRun.id).filter(TestRun.version_id == id).first()
    if used_by_run:
        raise HTTPException(409, "该版本已被执行批次引用，不能删除")
    from app.models import Scene

    used_by_scene = db.query(Scene.id).filter(Scene.version_id == id).first()
    if used_by_scene:
        raise HTTPException(409, "该版本已被场景引用，不能删除")
    write_audit(db, entity_type="version", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name})
    db.delete(obj)
    db.commit()
    return {"ok": True}


@router.get("/projects/{id}/environments")
def list_envs(id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get(db, Project, id, "project")
    require_role(db, user, id, "view")
    return (
        db.query(Environment)
        .filter(Environment.project_id == id, Environment.deleted_at.is_(None))
        .order_by(Environment.id)
        .all()
    )


@router.post("/projects/{id}/environments", status_code=201)
def create_env(
    id: int, body: EnvironmentIn, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    _get(db, Project, id, "project")
    require_role(db, user, id, "edit")
    ensure_unique(
        db,
        Environment,
        Environment.project_id == id,
        Environment.name == body.name,
        message="同一项目下环境名称不可重复",
    )
    obj = Environment(
        project_id=id,
        name=body.name,
        type=body.type,
        base_url=body.base_url,
        extra=body.extra,
    )
    db.add(obj)
    db.flush()
    write_audit(db, entity_type="environment", entity_id=obj.id, action="create", actor=who, after={"name": obj.name, "type": obj.type})
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/environments/{id}")
def patch_env(
    id: int, body: EnvironmentPatch, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = _get(db, Environment, id, "environment")
    require_role(db, user, obj.project_id, "edit")
    before = {"name": obj.name, "type": obj.type, "baseUrl": obj.base_url}
    data = body.model_dump(exclude_unset=True)
    if data.get("name") is not None and data["name"] != obj.name:
        ensure_unique(
            db,
            Environment,
            Environment.project_id == obj.project_id,
            Environment.name == data["name"],
            message="同一项目下环境名称不可重复",
            exclude_id=obj.id,
        )
        obj.name = data["name"]
    if "type" in data:
        obj.type = data["type"]
    if "base_url" in data:
        obj.base_url = data["base_url"]
    if "extra" in data:
        obj.extra = data["extra"]
    write_audit(db, entity_type="environment", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name, "type": obj.type, "baseUrl": obj.base_url})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/environments/{id}")
def delete_env(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    """软删除：环境是可改的「配置」，执行台账才是只增不改的「历史」。

    硬删会让历史批次指向一个不存在的环境；软删则保住历史，同时从选择列表里消失。
    """
    obj = _get(db, Environment, id, "environment")
    require_role(db, user, obj.project_id, "edit")
    write_audit(db, entity_type="environment", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name, "type": obj.type})
    obj.deleted_at = utcnow()
    db.commit()
    return {"ok": True, "recycled": False}


@router.post("/cases/{id}/results", status_code=201)
def record_result(
    id: int, body: ResultIn, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    from app.models import Case
    from app.services.access import project_id_for_case

    _get(db, Case, id, "case")
    require_role(db, user, project_id_for_case(db, id), "edit")
    _get(db, Environment, body.environment_id, "environment")
    obj = ExecutionResult(case_id=id, environment_id=body.environment_id, result=body.result, remark=body.remark)
    db.add(obj)
    db.flush()
    write_audit(
        db,
        entity_type="execution_result",
        entity_id=obj.id,
        action="create",
        actor=who,
        after={"case_id": id, "environment_id": body.environment_id, "result": body.result},
    )
    db.commit()
    db.refresh(obj)
    return obj
