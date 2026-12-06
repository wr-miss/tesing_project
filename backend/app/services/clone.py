from sqlalchemy.orm import Session

from app.models import (
    Case,
    Checkpoint,
    NodeFieldValue,
    Project,
    Requirement,
    Scene,
    utcnow,
)
from app.unique import next_case_code, next_scene_code, normalize_requirement_sort


def _copy_name(db: Session, model, base: str, *filters) -> str:
    name = f"{base} (副本)"
    n = 2
    if hasattr(model, "deleted_at"):
        q_fn = lambda nm: db.query(model).filter(*filters, model.name == nm, model.deleted_at.is_(None)).first()
    else:
        q_fn = lambda nm: db.query(model).filter(*filters, model.name == nm).first()
    while q_fn(name):
        name = f"{base} (副本{n})"
        n += 1
    return name


def _copy_node_values(db: Session, entity_type: str, src_id: int, dest_id: int) -> None:
    for v in db.query(NodeFieldValue).filter(
        NodeFieldValue.entity_type == entity_type,
        NodeFieldValue.entity_id == src_id,
    ):
        db.add(
            NodeFieldValue(
                entity_type=entity_type,
                entity_id=dest_id,
                field_id=v.field_id,
                value=v.value,
            )
        )


def clone_requirement(
    db: Session,
    src: Requirement,
    project_id: int,
    name: str | None = None,
    group_id: int | None = None,
    keep_group: bool = False,
) -> Requirement:
    dest_name = name or _copy_name(db, Requirement, src.name, Requirement.project_id == project_id)
    dest = Requirement(project_id=project_id, name=dest_name)
    # 复制需求应留在原分组（同项目复制时）；跨项目克隆由调用方显式传映射后的组 id
    if keep_group or group_id is not None:
        dest.group_id = group_id if group_id is not None else src.group_id
    db.add(dest)
    db.flush()

    now = utcnow()
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id == src.id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort, Scene.id)
    )
    for scene in scenes:
        # 副本**分配新号**，不继承原号（见 docs §8.3 第 5 条）：
        # 继承会把两条不同的用例绑在同一个编号上，正是要消灭的「张冠李戴」。
        ns = Scene(
            requirement_id=dest.id,
            name=scene.name,
            code=next_scene_code(db, dest.id),
            sort=scene.sort,
            created_at=now,
            updated_at=now,
        )
        db.add(ns)
        db.flush()
        _copy_node_values(db, "scene", scene.id, ns.id)
        cps = (
            db.query(Checkpoint)
            .filter(Checkpoint.scene_id == scene.id, Checkpoint.deleted_at.is_(None))
            .order_by(Checkpoint.sort, Checkpoint.id)
        )
        for cp in cps:
            ncp = Checkpoint(
                scene_id=ns.id,
                name=cp.name,
                sort=cp.sort,
                created_at=now,
                updated_at=now,
            )
            db.add(ncp)
            db.flush()
            _copy_node_values(db, "checkpoint", cp.id, ncp.id)
            cases = (
                db.query(Case)
                .filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None))
                .order_by(Case.sort, Case.id)
            )
            for case in cases:
                nc = Case(
                    checkpoint_id=ncp.id,
                    name=case.name,
                    code=next_case_code(db, dest.id),
                    sort=case.sort,
                    created_at=now,
                    updated_at=now,
                )
                db.add(nc)
                db.flush()
                _copy_node_values(db, "case", case.id, nc.id)

    normalize_requirement_sort(db, dest.id)
    return dest


def clone_project(db: Session, src: Project) -> Project:
    dest = Project(name=_copy_name(db, Project, src.name))
    db.add(dest)
    db.flush()

    # 分组结构一并复制：先建所有组（含嵌套 parent 映射），再把需求挂回对应的**新**组
    from app.models import RequirementGroup

    group_map: dict[int, int] = {}
    groups = (
        db.query(RequirementGroup)
        .filter(RequirementGroup.project_id == src.id)
        .order_by(RequirementGroup.id)
        .all()
    )
    for g in groups:
        ng = RequirementGroup(
            project_id=dest.id,
            # 父组可能还没建（按 id 序遍历，父组 id 必然更小，天然满足先父后子）
            parent_id=group_map.get(g.parent_id) if g.parent_id is not None else None,
            name=g.name,
            sort=g.sort,
        )
        db.add(ng)
        db.flush()
        group_map[g.id] = ng.id

    reqs = (
        db.query(Requirement)
        .filter(Requirement.project_id == src.id, Requirement.deleted_at.is_(None))
        .order_by(Requirement.id)
    )
    for req in reqs:
        mapped_group = group_map.get(req.group_id) if req.group_id is not None else None
        clone = clone_requirement(db, req, dest.id, name=req.name)
        if mapped_group is not None:
            clone.group_id = mapped_group
    return dest
