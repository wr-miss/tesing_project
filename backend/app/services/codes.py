"""永久编号：DDL 补列、回填、一次性迁移与作用域唯一索引。

背景与取舍见 `docs/解决方案-测试执行闭环.md` §8。

一句话说明为什么要有这个模块：
`code` 从前是「按树序重排的位置」，所以 `TC-001` 每天可能指向另一条用例，
无法充当「靠编号记录某条案例」的引用键。现在把它改成**只增不复用的永久编号**，
并让数据库约束来兜住它，而不是靠约定。
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.unique import CASE_PREFIX, SCENE_PREFIX, format_code


def rebuild_legacy_execution_table(engine) -> bool:
    """旧 `execution_results` 骨架（无 run_id、environment_id NOT NULL）无法用
    ALTER 放宽约束，只能重建。仅在**表为空**时重建，有数据则原样保留。

    必须在 `Base.metadata.create_all` **之前**调用，create_all 会把新表建回来。
    """
    insp = inspect(engine)
    if "execution_results" not in set(insp.get_table_names()):
        return False
    cols = {c["name"] for c in insp.get_columns("execution_results")}
    if "run_id" in cols:
        return False
    with engine.begin() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM execution_results")).scalar() or 0
        if n:
            return False
        conn.execute(text("DROP TABLE execution_results"))
    return True


def ensure_code_schema(engine) -> None:
    """给既有表补列（create_all 不会 ALTER 已存在的表），并回填 project_id。

    必须在 `Base.metadata.create_all` **之后**调用。
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "projects" in tables:
            cols = {c["name"] for c in insp.get_columns("projects")}
            if "case_seq" not in cols:
                conn.execute(text("ALTER TABLE projects ADD COLUMN case_seq INTEGER"))
            if "scene_seq" not in cols:
                conn.execute(text("ALTER TABLE projects ADD COLUMN scene_seq INTEGER"))

        if "environments" in tables:
            cols = {c["name"] for c in insp.get_columns("environments")}
            if "type" not in cols:
                conn.execute(text("ALTER TABLE environments ADD COLUMN type VARCHAR(40)"))
            if "deleted_at" not in cols:
                conn.execute(text("ALTER TABLE environments ADD COLUMN deleted_at DATETIME"))

        if "scenes" in tables:
            cols = {c["name"] for c in insp.get_columns("scenes")}
            if "project_id" not in cols:
                conn.execute(text("ALTER TABLE scenes ADD COLUMN project_id INTEGER"))

        if "cases" in tables:
            cols = {c["name"] for c in insp.get_columns("cases")}
            if "project_id" not in cols:
                conn.execute(text("ALTER TABLE cases ADD COLUMN project_id INTEGER"))
            if "revision" not in cols:
                # SQLite 加 NOT NULL 列必须给常量默认值，正好把历史行定为第 1 版
                conn.execute(text("ALTER TABLE cases ADD COLUMN revision INTEGER DEFAULT 1"))
                conn.execute(text("UPDATE cases SET revision = 1 WHERE revision IS NULL"))

        # 回填 project_id：编号作用域是项目，唯一索引要靠它才建得起来
        conn.execute(
            text(
                """
                UPDATE scenes
                   SET project_id = (
                       SELECT r.project_id FROM requirements r WHERE r.id = scenes.requirement_id
                   )
                 WHERE project_id IS NULL
                """
            )
        )
        conn.execute(
            text(
                """
                UPDATE cases
                   SET project_id = (
                       SELECT r.project_id
                         FROM checkpoints cp
                         JOIN scenes s ON s.id = cp.scene_id
                         JOIN requirements r ON r.id = s.requirement_id
                        WHERE cp.id = cases.checkpoint_id
                   )
                 WHERE project_id IS NULL
                """
            )
        )


def migrate_permanent_codes(db: Session) -> dict:
    """一次性把编号迁移为「项目内永久编号」。幂等，可重跑。

    幂等标记：`projects.case_seq` / `scene_seq` 是否为 NULL。
    分配顺序是确定性的（需求 id → 场景 sort/id → 验证点 sort/id → 用例 sort/id），
    所以重跑结果一致。

    **包含已删除的行**：它们也占号。否则回收站恢复时会与后来者撞号，
    更糟的是 —— 有人可能复用它们曾经对外发布过的编号。
    """
    from app.models import Case, Checkpoint, Project, Requirement, Scene

    out = {"projects": 0, "scenes": 0, "cases": 0}
    for proj in db.query(Project).order_by(Project.id).all():
        if proj.case_seq is not None and proj.scene_seq is not None:
            continue

        scene_n = 0
        case_n = 0
        reqs = (
            db.query(Requirement)
            .filter(Requirement.project_id == proj.id)
            .order_by(Requirement.id)
            .all()
        )
        for req in reqs:
            scenes = (
                db.query(Scene)
                .filter(Scene.requirement_id == req.id)
                .order_by(Scene.sort, Scene.id)
                .all()
            )
            for scene in scenes:
                scene_n += 1
                scene.code = format_code(SCENE_PREFIX, scene_n)
                scene.project_id = proj.id
                cps = (
                    db.query(Checkpoint)
                    .filter(Checkpoint.scene_id == scene.id)
                    .order_by(Checkpoint.sort, Checkpoint.id)
                    .all()
                )
                for cp in cps:
                    cases = (
                        db.query(Case)
                        .filter(Case.checkpoint_id == cp.id)
                        .order_by(Case.sort, Case.id)
                        .all()
                    )
                    for case in cases:
                        case_n += 1
                        case.code = format_code(CASE_PREFIX, case_n)
                        case.project_id = proj.id

        proj.scene_seq = scene_n
        proj.case_seq = case_n
        out["projects"] += 1
        out["scenes"] += scene_n
        out["cases"] += case_n

    if out["projects"]:
        db.commit()
    return out


def ensure_code_indexes(engine) -> list[str]:
    """建作用域唯一索引，把「编号稳定」从约定升级为数据库保证。

    必须在 `migrate_permanent_codes` **之后**调用 —— 迁移前历史编号是重复的
    （老库里每个需求都从 TC-001 开始，同一项目内必然撞号），索引建不上。
    """
    created: list[str] = []
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "cases" in tables:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_case_code_scope "
                    "ON cases (project_id, code)"
                )
            )
            created.append("uq_case_code_scope")
        if "scenes" in tables:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_scene_code_scope "
                    "ON scenes (project_id, code)"
                )
            )
            created.append("uq_scene_code_scope")
    return created


def code_audit_report(engine) -> dict:
    """体检：报告编号是否出现重复 / 空洞，供验证脚本与排障使用。"""
    insp = inspect(engine)
    if "cases" not in set(insp.get_table_names()):
        return {"ok": True, "duplicates": [], "projects": []}
    with engine.connect() as conn:
        duplicates = [
            {"projectId": r[0], "code": r[1], "count": r[2]}
            for r in conn.execute(
                text(
                    "SELECT project_id, code, COUNT(*) c FROM cases "
                    "GROUP BY project_id, code HAVING c > 1 ORDER BY c DESC"
                )
            )
        ]
        projects = [
            {
                "projectId": r[0],
                "caseSeq": r[1],
                "maxCode": r[2],
                "rows": r[3],
            }
            for r in conn.execute(
                text(
                    """
                    SELECT p.id, p.case_seq,
                           (SELECT MAX(CAST(substr(c.code, 4) AS INTEGER))
                              FROM cases c WHERE c.project_id = p.id),
                           (SELECT COUNT(*) FROM cases c WHERE c.project_id = p.id)
                      FROM projects p ORDER BY p.id
                    """
                )
            )
        ]
    return {"ok": not duplicates, "duplicates": duplicates, "projects": projects}
