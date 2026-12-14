from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(dt: datetime | None) -> datetime | None:
    """把库里的时间统一认作 UTC。

    SQLite 的 DATETIME 不保存 tzinfo，写进去的 UTC 时刻读回来是 naive，
    `isoformat()` 于是吐出一个**不带时区标记**的串。任何按「本地时间」解释它的
    消费方（浏览器 `new Date()`、切片显示）都会得到比真实时刻早 8 小时的结论。
    这里在出口处把 UTC 标记补回去，语义就不再靠调用方猜。
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def utc_iso(dt: datetime | None) -> str | None:
    """UTC 时刻 → 带时区标记的 ISO 串（前端/导出据此转本地时区）。"""
    aware = to_utc(dt)
    return aware.isoformat() if aware else None


class UTCDateTime(TypeDecorator):
    """所有时间列的**唯一**类型：库里存 naive UTC，进出 ORM 一律是 aware UTC。

    为什么非要有个类型来兜底，而不是在每个出口手动补标记：
    「库里是 naive UTC」这件事只要靠人记住，就一定会有人忘 —— 忘一次，
    那一路口的时间就被当成本地时间，整列早 8 小时，而且**只在某些接口**上错，
    极难排查。把口径钉在类型上，写入时归一化、读取时补标记，
    任何出口（FastAPI 直接序列化 ORM、`isoformat()`、Excel 导出…）都不可能再漏。
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        # naive 一律视为 UTC（本库的既有约定），再统一折算到 UTC 落盘
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    login: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    # 展示用用户名：创建人/更新人、审计里显示
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # view=只读；edit=可改用例与结构；manage=可分配成员、删项目
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="edit")

    project = relationship("Project", backref="members")
    user = relationship("User", backref="project_memberships")


class ProjectUserGroup(Base):
    """项目内用户组（预置 + 自定义），权限为 JSON 数组。"""

    __tablename__ = "project_user_groups"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_project_user_group_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    permissions: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    project = relationship("Project", backref="user_groups")


class ProjectMemberGroup(Base):
    """成员与用户组多对多（同一项目内权限取并集）。"""

    __table_args__ = (
        UniqueConstraint("project_id", "user_id", "group_id", name="uq_project_member_group"),
    )

    __tablename__ = "project_member_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("project_user_groups.id"), nullable=False)

    group = relationship("ProjectUserGroup")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    # 永久编号的计数器（作用域 = 项目）。**只增不减**。
    # 不能用「存活行的最大 code」来分配下一个号：删掉号最大的那条之后，
    # 下一条会复用它的编号，后来者顶着前者的号 —— 比「编号会变」更危险（张冠李戴）。
    # NULL 表示该项目的编号尚未迁移到「永久编号」体系（见 services/codes.py）。
    case_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scene_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    requirements = relationship("Requirement", back_populates="project", cascade="all, delete-orphan")
    groups = relationship("RequirementGroup", back_populates="project", cascade="all, delete-orphan")
    environments = relationship("Environment", back_populates="project", cascade="all, delete-orphan")


class RequirementGroup(Base):
    __tablename__ = "requirement_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    # 嵌套分组：parent_id 为空 = 顶级分组。组套组时需求可挂在任意一层。
    # 删除父组时子组「上移一级」（见 routers/groups.py），需求不级联删。
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("requirement_groups.id"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project = relationship("Project", back_populates="groups")
    requirements = relationship("Requirement", back_populates="group")


class Requirement(Base):
    __tablename__ = "requirements"
    # 仅未删除行唯一：回收站同名不挡新建（SQLite 部分唯一索引）
    __table_args__ = (
        Index(
            "uq_req_name_alive",
            "project_id",
            "name",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("requirement_groups.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    project = relationship("Project", back_populates="requirements")
    group = relationship("RequirementGroup", back_populates="requirements")
    versions = relationship("Version", back_populates="requirement", cascade="all, delete-orphan")
    scenes = relationship("Scene", back_populates="requirement", cascade="all, delete-orphan")


class Version(Base):
    __tablename__ = "versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    template_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    requirement = relationship("Requirement", back_populates="versions")


class Environment(Base):
    """测试环境配置。

    P0 补强：`type`（测试 / 仿真 / 灰度 / 预发 / 生产）。
    `base_url` 即「系统地址」，`extra` 预留系统清单等（P2 的账号加密另做）。
    """

    __tablename__ = "environments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    project = relationship("Project", back_populates="environments")
    # 刻意不加 cascade：环境是可删可改的「配置」，而执行台账属于只增不改的「历史」。
    # 删掉一个环境的配置，不应该抹掉它记录过的执行事实。
    results = relationship("ExecutionResult", back_populates="environment")


class FieldDef(Base):
    """Global fixed columns (v0.8). No per-requirement templates."""

    __tablename__ = "field_defs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    key: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    options: Mapped[list | None] = mapped_column(JSON, nullable=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    values = relationship("NodeFieldValue", back_populates="field")


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (
        UniqueConstraint("requirement_id", "name", name="uq_scene_name"),
        UniqueConstraint("project_id", "code", name="uq_scene_code_scope"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id"), nullable=False)
    # 反范式：编号作用域是「项目」，而唯一索引无法跨表 join，
    # 所以把 project_id 落到行上，才能用 (project_id, code) 唯一约束兜住编号不重复。
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    version_id: Mapped[int | None] = mapped_column(ForeignKey("versions.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    requirement = relationship("Requirement", back_populates="scenes")
    checkpoints = relationship("Checkpoint", back_populates="scene", cascade="all, delete-orphan")


class Checkpoint(Base):
    __tablename__ = "checkpoints"
    __table_args__ = (UniqueConstraint("scene_id", "name", name="uq_checkpoint_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    scene = relationship("Scene", back_populates="checkpoints")
    cases = relationship("Case", back_populates="checkpoint", cascade="all, delete-orphan")


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("checkpoint_id", "name", name="uq_case_name"),
        # 把「编号稳定」从约定升级为数据库保证：同一项目内 code 不可能重复。
        UniqueConstraint("project_id", "code", name="uq_case_code_scope"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    checkpoint_id: Mapped[int] = mapped_column(ForeignKey("checkpoints.id"), nullable=False)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    # 永久编号：只增不复用。语义是「身份」（这是哪条用例），不是「位置」（它排第几）。
    # 位置由 sort + 树序表达，本就该随增删变。
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # 内容修订号：正文（名称 / 字段值）每次变更 +1。批次快照记下当时的 revision，
    # 于是「这条用例在那一轮测的是什么」事后可还原，并与当前版本对比。
    revision: Mapped[int] = mapped_column(Integer, default=1)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    checkpoint = relationship("Checkpoint", back_populates="cases")
    results = relationship("ExecutionResult", back_populates="case", cascade="all, delete-orphan")


class NodeFieldValue(Base):
    __tablename__ = "node_field_values"
    __table_args__ = (UniqueConstraint("entity_type", "entity_id", "field_id", name="uq_node_field"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # scene|checkpoint|case
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field_id: Mapped[int] = mapped_column(ForeignKey("field_defs.id"), nullable=False)
    value: Mapped[object | None] = mapped_column(JSON, nullable=True)

    field = relationship("FieldDef", back_populates="values")


class Attachment(Base):
    """单元格截图附件（备注 / 测试数据）。

    文件落盘在 data/uploads/，库里只存元数据。刻意与 NodeFieldValue 分离：
    字段值保持纯文本，Excel 导出、批量编辑、筛选、排序都不受影响；
    附件数量也不受字段值结构限制（需求是「不限数量」）。
    """

    __tablename__ = "attachments"
    __table_args__ = (
        Index("ix_attachment_node", "entity_type", "entity_id", "field_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # scene|checkpoint|case
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field_id: Mapped[int] = mapped_column(ForeignKey("field_defs.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)  # 原始文件名（展示用）
    stored_name: Mapped[str] = mapped_column(String(120), nullable=False)  # 磁盘文件名（随机）
    mime: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class TestRun(Base):
    """测试批次 = 需求 × 版本 × 环境 × 第 N 轮。

    这是替代「复制云文档 → 改名某某版本什么环境测试执行」的实体。
    关键取舍（见 docs/解决方案-测试执行闭环.md §3.3）：
    批次只**引用**用例、不复制正文；建批次时为每条用例落一份内容快照。
    于是「改用例只改一处」「历史批次仍能还原当时测的正文」「在执行副本上改用例」
    这三件原本互斥的事同时成立 —— 用结构替代纪律。
    """

    __tablename__ = "test_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id"), nullable=False)
    version_id: Mapped[int | None] = mapped_column(ForeignKey("versions.id"), nullable=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"), nullable=True)
    round: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 执行端：这一轮在哪些端上跑（如 Web / Android / iOS），批次级多选
    platforms: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|done
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    version = relationship("Version")
    environment = relationship("Environment")
    items = relationship("ExecutionResult", back_populates="run", cascade="all, delete-orphan")


class ExecutionResult(Base):
    """批次内的一条执行台账：某轮里某条用例「测了什么、结论如何」。

    与旧骨架的区别：旧版是「用例 + 环境 + 结论」的孤立一行，没有批次、没有快照。
    现在它是**批次的明细行** —— `snapshot` 存建批次那一刻的用例正文，
    `case_revision` 存当时的修订号，于是可以判断「这条用例在测完之后被改过没有」。

    关于「只增不改」：**不可改的是用例正文**（执行页根本没有编辑正文的入口）；
    结论与备注允许修正（点错了要能改），但每次修改都写 AuditLog 留痕。
    """

    __tablename__ = "execution_results"
    __table_args__ = (Index("ix_result_run_case", "run_id", "case_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("test_runs.id"), nullable=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), nullable=False)
    # 冗余保留：批次已带环境，这里再存一份便于旧数据与按环境统计
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"), nullable=True)
    result: Mapped[str | None] = mapped_column(String(40), nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    case_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # executor 字段已废弃：执行人=批次负责人（run.owner），不再在台账行上重复存。
    # 旧库里的列保留但不再读写；执行时间仍保留。
    executed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    case = relationship("Case", back_populates="results")
    environment = relationship("Environment", back_populates="results")
    run = relationship("TestRun", back_populates="items")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), default="system")
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# ---------------------------------------------------------------------------
# 编号作用域的兜底：新行落库前补上 project_id
#
# 唯一索引是 `(project_id, code)`。SQLite（以及 SQL 标准）里 NULL 互不相等，
# 所以一旦某行 project_id 为 NULL，唯一约束对它**静默失效** —— 这正是
# 最危险的失败方式：约束看起来在，实际漏了一批行。
#
# 与其在 8 个创建点逐一记得赋值，不如把不变式收在一个地方。显式赋值仍然可以
# 存在（可读性好），这里只是「漏了就补」的保证。
# ---------------------------------------------------------------------------

from sqlalchemy import event  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def _project_of_scene(session: Session, scene: "Scene | None") -> int | None:
    if scene is None:
        return None
    if scene.project_id is not None:
        return scene.project_id
    if not scene.requirement_id:
        return None
    req = session.get(Requirement, scene.requirement_id)
    return req.project_id if req else None


@event.listens_for(Session, "before_flush")
def _fill_code_scope(session: Session, _flush_context, _instances) -> None:
    for obj in session.new:
        if isinstance(obj, Scene):
            if obj.project_id is None and obj.requirement_id:
                req = session.get(Requirement, obj.requirement_id)
                if req is not None:
                    obj.project_id = req.project_id
        elif isinstance(obj, Case):
            if obj.project_id is None and obj.checkpoint_id:
                cp = session.get(Checkpoint, obj.checkpoint_id)
                scene = session.get(Scene, cp.scene_id) if cp else None
                scope = _project_of_scene(session, scene)
                if scope is not None:
                    obj.project_id = scope

