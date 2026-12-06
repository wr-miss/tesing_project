from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

FieldType = Literal["text", "single_select", "multi_select", "number", "date"]


class NameIn(BaseModel):
    name: str


class NamePatch(BaseModel):
    name: str | None = None


class RequirementPatch(BaseModel):
    name: str | None = None
    groupId: int | None = None


class GroupCreate(BaseModel):
    name: str
    # 嵌套分组：挂在哪个父组下（空 = 顶级）
    parentId: int | None = None


class GroupPatch(BaseModel):
    name: str | None = None
    sort: int | None = None
    # 移动分组（组套组）
    parentId: int | None = None


class EnvironmentIn(BaseModel):
    name: str
    type: str | None = None
    base_url: str | None = None
    extra: dict | None = None


class EnvironmentPatch(BaseModel):
    name: str | None = None
    type: str | None = None
    base_url: str | None = None
    extra: dict | None = None


class EnvironmentOut(BaseModel):
    id: int
    project_id: int
    name: str
    base_url: str | None
    extra: dict | None

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# 执行批次（P0）
# ---------------------------------------------------------------------------


class RunCreate(BaseModel):
    """建批次。版本与环境都支持「给 id」或「给名字（不存在就现场建档）」。

    两种都支持，是因为流程上「先配好环境再开测」和「开测时才发现要加个环境」
    都真实存在。强制二选一都会逼用户跑一趟别的页面。
    """

    versionId: int | None = None
    versionName: str | None = None
    environmentId: int | None = None
    environmentName: str | None = None
    environmentType: str | None = None
    owner: str | None = None
    # 执行端：这一轮在哪些端上跑，多选（如 ["Web", "Android"]）
    platforms: list[str] | None = None
    note: str | None = None
    title: str | None = None
    # None = 该需求下全部存活用例
    caseIds: list[int] | None = None


class RunPatch(BaseModel):
    title: str | None = None
    owner: str | None = None
    note: str | None = None
    platforms: list[str] | None = None


class RunItemIn(BaseModel):
    """台账一行：只允许填结论 / 备注 —— 用例正文不在这里，也不该在这里。

    执行人字段已废弃：执行人=批次负责人，在批次上管，不在每行重复。
    """

    result: str | None = None
    remark: str | None = None


class RunItemsAdd(BaseModel):
    caseIds: list[int]


class FieldIn(BaseModel):
    name: str
    key: str | None = None
    type: FieldType = "text"
    options: list | None = None
    sort: int = 0
    width: int | None = None


class FieldPatch(BaseModel):
    name: str | None = None
    type: FieldType | None = None
    options: list | None = None
    sort: int | None = None
    width: int | None = None


class FieldOrderItem(BaseModel):
    id: int
    sort: int


class FieldOut(BaseModel):
    id: int
    template_id: int
    name: str
    key: str
    type: str
    options: list | None
    sort: int
    deleted_at: datetime | None

    class Config:
        from_attributes = True


class TemplateOut(BaseModel):
    id: int
    scope: str
    requirement_id: int
    version_id: int | None
    name: str
    source_template_id: int | None
    fields: list[FieldOut] = []

    class Config:
        from_attributes = True


class CaseValueIn(BaseModel):
    fieldId: int
    value: Any = None


class BatchValuesIn(BaseModel):
    items: list[dict]


class ExportIn(BaseModel):
    versionId: int
    templateId: int | None = None


class ResultIn(BaseModel):
    environment_id: int
    result: str
    remark: str | None = None
