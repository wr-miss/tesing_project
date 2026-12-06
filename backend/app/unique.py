from fastapi import HTTPException
from sqlalchemy.orm import Session

SCENE_PREFIX = "SC-"
CASE_PREFIX = "TC-"
# 编号位数（零填充）。固定宽度还有个附带好处：字符串排序 == 数值排序。
CODE_DIGITS = 4


def alive(model):
    return model.deleted_at.is_(None)


def ensure_unique(db: Session, model, *filters, message: str, exclude_id: int | None = None):
    q = db.query(model).filter(*filters)
    if hasattr(model, "deleted_at"):
        q = q.filter(model.deleted_at.is_(None))
    if exclude_id is not None:
        q = q.filter(model.id != exclude_id)
    if q.first():
        raise HTTPException(status_code=409, detail=message)


def format_code(prefix: str, n: int) -> str:
    return f"{prefix}{n:0{CODE_DIGITS}d}"


def project_id_of_requirement(db: Session, requirement_id: int) -> int:
    from app.models import Requirement

    req = db.get(Requirement, requirement_id)
    if not req:
        raise HTTPException(404, "requirement not found")
    return req.project_id


def _take_seq(db: Session, project_id: int, field: str) -> int:
    """取走下一个序号：读计数器 → +1 → 写回。

    计数器挂在项目上（`projects.case_seq` / `scene_seq`），**只增不减**。
    删除、拖拽、回收站恢复都不会把它退回去 —— 号码发出去就不收回，像发票号。

    注意：SQLite 单写者模型下这样的「读-改-写」是安全的（同一事务串行提交）。
    """
    from app.models import Project

    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(404, "project not found")
    n = (getattr(proj, field) or 0) + 1
    setattr(proj, field, n)
    db.flush()
    return n


def next_scene_code(db: Session, requirement_id: int) -> str:
    """分配一个新的**永久**场景编号。作用域 = 项目（见 docs §8.4 选项 A）。

    参数仍是 requirement_id，是为了让所有既有调用点无需改动；
    作用域已由「需求内」升级为「项目内」。
    """
    project_id = project_id_of_requirement(db, requirement_id)
    return format_code(SCENE_PREFIX, _take_seq(db, project_id, "scene_seq"))


def next_case_code(db: Session, requirement_id: int) -> str:
    """分配一个新的**永久**用例编号。作用域 = 项目（见 docs §8.4 选项 A）。

    为什么必须是项目内流水号而非需求内：你要的是「靠编号记录某条案例」。
    只有单号即可唯一定位，才能被单独写进缺陷单而不附上下文。
    需求内编号会把问题从「会变」降级成「会撞」——撞号一样会指错人。
    """
    project_id = project_id_of_requirement(db, requirement_id)
    return format_code(CASE_PREFIX, _take_seq(db, project_id, "case_seq"))


def code_num(code: str | None) -> int:
    if not code:
        return 10**9
    s = str(code)
    tail = s.split("-")[-1]
    return int(tail) if tail.isdigit() else 10**9


def requirement_id_of_case(db: Session, case) -> int | None:
    from app.models import Checkpoint, Scene

    cp = db.get(Checkpoint, case.checkpoint_id)
    if not cp:
        return None
    scene = db.get(Scene, cp.scene_id)
    return scene.requirement_id if scene else None


def same_requirement(
    db: Session,
    scene_id: int | None = None,
    checkpoint_id: int | None = None,
    case_id: int | None = None,
) -> int | None:
    from app.models import Case, Checkpoint, Scene

    if case_id:
        case = db.get(Case, case_id)
        return requirement_id_of_case(db, case) if case else None
    if checkpoint_id:
        cp = db.get(Checkpoint, checkpoint_id)
        if not cp:
            return None
        scene = db.get(Scene, cp.scene_id)
        return scene.requirement_id if scene else None
    if scene_id:
        scene = db.get(Scene, scene_id)
        return scene.requirement_id if scene else None
    return None


# ---------------------------------------------------------------------------
# 归一化：只动「位置」（sort），绝不碰「身份」（code）
#
# 这两个函数从前叫 renumber_scenes / renumber_cases —— 名字本身就是隐患：
# 它们会在每次删除/新建/拖拽后把所有 code 按树序重写一遍，于是
# TC-001 的真实语义变成「当前树里的第 1 条」，一个位置冒充了身份。
# 改名是刻意的：让「重排编号」这件事不能再被误用。
# ---------------------------------------------------------------------------


def normalize_scene_sort(db: Session, requirement_id: int) -> int:
    """把该需求下存活场景的 sort 归一化为 0..n-1（保持既有相对次序）。"""
    from app.models import Scene

    db.flush()
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort, Scene.id)
        .all()
    )
    for i, scene in enumerate(scenes):
        scene.sort = i
    return len(scenes)


def normalize_case_sort(db: Session, requirement_id: int) -> int:
    """把各验证点内存活用例的 sort 归一化为 0..n-1（保持既有相对次序）。返回用例数。"""
    from app.models import Case, Checkpoint, Scene

    db.flush()
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort, Scene.id)
        .all()
    )
    n = 0
    for scene in scenes:
        cps = (
            db.query(Checkpoint)
            .filter(Checkpoint.scene_id == scene.id, Checkpoint.deleted_at.is_(None))
            .order_by(Checkpoint.sort, Checkpoint.id)
            .all()
        )
        for cp in cps:
            cases = (
                db.query(Case)
                .filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None))
                .order_by(Case.sort, Case.id)
                .all()
            )
            for i, case in enumerate(cases):
                case.sort = i
                n += 1
    return n


def normalize_requirement_sort(db: Session, requirement_id: int) -> dict:
    return {
        "scenes": normalize_scene_sort(db, requirement_id),
        "cases": normalize_case_sort(db, requirement_id),
    }


def touch(obj) -> None:
    """把节点的「更新时间」推到当前时刻。

    只在**内容真的变了**的时候调用：更新时间是「这一行被别人动过」的信号，
    空操作也刷一次会让它变成噪声，反而没人看。
    """
    from app.models import utcnow

    if obj is not None and hasattr(obj, "updated_at"):
        obj.updated_at = utcnow()


def touch_case(case) -> None:
    touch(case)


def iso_dt(dt) -> str | None:
    """兼容旧调用名；实现统一走 models.utc_iso（补回 UTC 标记）。"""
    from app.models import utc_iso

    return utc_iso(dt)
