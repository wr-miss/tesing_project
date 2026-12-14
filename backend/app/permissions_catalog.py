"""项目用户组权限目录（对齐 MeterSphere「项目与权限 → 用户组 → 查看权限」）。"""

from __future__ import annotations

import json

# key, 短标题, 说明
PERMISSION_DEFS: list[tuple[str, str, str]] = [
    ("project:read", "查看", "查看项目、需求树、用例列表与节点详情"),
    ("case:write", "编辑用例", "新建/修改/删除场景、验证点、用例及字段值"),
    ("import_export", "导入导出", "Excel 模板、预览、导入与导出"),
    ("recycle:manage", "回收站", "恢复或彻底删除回收站条目"),
    ("audit:manage", "变更记录", "按范围清空变更记录"),
    ("project:manage", "项目设置", "重命名、删除项目；全平台表头设置"),
    ("member:manage", "成员与权限", "管理项目成员与用户组"),
]

ALL_PERMISSION_KEYS: frozenset[str] = frozenset(k for k, _, _ in PERMISSION_DEFS)

SYSTEM_GROUP_READONLY = "只读"
SYSTEM_GROUP_MEMBER = "项目成员"
SYSTEM_GROUP_ADMIN = "项目管理员"

_PRESET_PERMISSIONS: dict[str, frozenset[str]] = {
    SYSTEM_GROUP_READONLY: frozenset({"project:read"}),
    SYSTEM_GROUP_MEMBER: frozenset(
        {"project:read", "case:write", "import_export", "recycle:manage"}
    ),
    SYSTEM_GROUP_ADMIN: ALL_PERMISSION_KEYS,
}

SYSTEM_GROUP_NAMES_IN_ORDER = (
    SYSTEM_GROUP_ADMIN,
    SYSTEM_GROUP_MEMBER,
    SYSTEM_GROUP_READONLY,
)


def permissions_to_json(perms: set[str] | frozenset[str]) -> str:
    ordered = [k for k, _, _ in PERMISSION_DEFS if k in perms]
    return json.dumps(ordered, ensure_ascii=False)


def permissions_from_json(raw: str) -> set[str]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return set()
    if not isinstance(data, list):
        return set()
    return {str(x) for x in data if str(x) in ALL_PERMISSION_KEYS}


def catalog_for_api() -> list[dict]:
    return [{"key": k, "label": label, "description": desc} for k, label, desc in PERMISSION_DEFS]


def preset_permissions_for_name(name: str) -> frozenset[str]:
    return _PRESET_PERMISSIONS.get(name, frozenset())


def legacy_role_to_group_name(role: str) -> str:
    return {
        "view": SYSTEM_GROUP_READONLY,
        "edit": SYSTEM_GROUP_MEMBER,
        "manage": SYSTEM_GROUP_ADMIN,
    }.get(role, SYSTEM_GROUP_MEMBER)