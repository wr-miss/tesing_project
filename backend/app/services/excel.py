"""Excel 导出 / 模板 / 导入解析。"""

from __future__ import annotations

from io import BytesIO
from typing import Any, Iterable

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.models import Case, Checkpoint, FieldDef, NodeFieldValue, Project, Requirement, Scene
from app.services.columns import ensure_global_columns

COL_SCENE = "测试场景"
COL_CP = "验证点"
COL_CASE = "用例名称"
COL_REQ = "所属需求"

HEADER_ALIASES = {
    COL_SCENE: COL_SCENE,
    COL_CP: COL_CP,
    COL_CASE: COL_CASE,
    COL_REQ: COL_REQ,
    "测试点": COL_CP,
    "测试案例": COL_CASE,
    "用例": COL_CASE,
    # 用例名称列的常见异名：外部用例表常以「测试标题 / 测试名称 / 已测试名称」命名
    "测试标题": COL_CASE,
    "测试名称": COL_CASE,
    "已测试名称": COL_CASE,
    "测试用例": COL_CASE,
    "用例标题": COL_CASE,
    "需求": COL_REQ,
}

# 统一字段列名别名 → 规范 FieldDef.name
FIELD_NAME_ALIASES = {
    "步骤描述": "测试步骤",
    "操作步骤": "测试步骤",
    "步骤": "测试步骤",
}


def _export_fields(db: Session) -> list[FieldDef]:
    """导出用：未隐藏的统一字段。"""
    return [f for f in ensure_global_columns(db) if not f.hidden]


def _import_fields(db: Session) -> list[FieldDef]:
    """导入/模板：除系统时间外的统一字段（可与 13 列名对齐写入）。"""
    return [f for f in ensure_global_columns(db) if f.type != "system_datetime"]


def _template_fields(db: Session) -> list[FieldDef]:
    return _import_fields(db)


def _canonical_field_header(raw: str) -> str:
    name = (raw or "").strip()
    return FIELD_NAME_ALIASES.get(name, name)


def sheet_columns(db: Session, *, for_template: bool = False) -> list[dict]:
    """导出/模板列定义。所属需求不再单独成列——导出时按需求分 sheet。"""
    fields = _template_fields(db) if for_template else _export_fields(db)
    cols: list[dict] = [
        {"key": "scene", "name": COL_SCENE, "type": "text"},
        {"key": "checkpoint", "name": COL_CP, "type": "text"},
        {"key": "case", "name": COL_CASE, "type": "text"},
    ]
    cols.extend({"key": f"f_{f.id}", "name": f.name, "type": f.type} for f in fields)
    return cols


def _format_cell(val: Any) -> Any:
    if val is None:
        return ""
    if isinstance(val, list):
        return "、".join(str(x) for x in val)
    if isinstance(val, dict):
        return str(val)
    # 系统时间统一成可读秒级，避免预览/文件不一致或空白感。
    # 库里存的是 UTC（naive），导出给人看时要换成服务器本地时区，
    # 否则导出的「创建/更新时间」会整列比实际早 8 小时。
    if hasattr(val, "strftime"):
        try:
            aware = to_utc(val)
            local = aware.astimezone() if aware else val
            return local.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return str(val)
    return val


def _pad_field_keys(row: dict[str, Any], fields: list[FieldDef]) -> dict[str, Any]:
    """结构行也带上全部导出列 key（空串），预览表头与用例行对齐，创建/更新时间列始终存在。"""
    for f in fields:
        k = f"f_{f.id}"
        if k not in row:
            row[k] = ""
    return row


def _fill_system_datetimes(
    row: dict[str, Any],
    fields: list[FieldDef],
    entity: Scene | Checkpoint | Case,
) -> dict[str, Any]:
    """与需求表一致：创建/更新时间取当前行节点（场景 / 验证点 / 用例）的 created_at / updated_at。"""
    for f in fields:
        if f.type != "system_datetime":
            continue
        row[f"f_{f.id}"] = _format_cell(getattr(entity, f.key, None))
    return row


def _sparsify_hierarchy_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同组场景/验证点只保留首行值、其余留空；Excel 侧再按空档纵向合并。"""
    out: list[dict[str, Any]] = []
    prev_scene: str | None = None
    prev_cp: str | None = None
    for row in rows:
        scene = str(row.get("scene") or "")
        cp = str(row.get("checkpoint") or "")
        sparse = dict(row)
        if prev_scene is not None and scene == prev_scene:
            sparse["scene"] = ""
        else:
            sparse["scene"] = scene
            prev_cp = None
        if prev_scene is not None and scene == prev_scene and prev_cp is not None and cp == prev_cp:
            sparse["checkpoint"] = ""
        else:
            sparse["checkpoint"] = cp
        prev_scene = scene
        prev_cp = cp
        out.append(sparse)
    return out


def _case_values_map(db: Session, case_id: int) -> dict[int, Any]:
    return {
        v.field_id: v.value
        for v in db.query(NodeFieldValue).filter(
            NodeFieldValue.entity_type == "case",
            NodeFieldValue.entity_id == case_id,
        )
    }


def _row_for_case(
    db: Session,
    fields: list[FieldDef],
    scene: Scene,
    cp: Checkpoint,
    case: Case,
) -> dict[str, Any]:
    values = _case_values_map(db, case.id)
    row: dict[str, Any] = {
        "scene": scene.name,
        "checkpoint": cp.name,
        "case": case.name,
    }
    for f in fields:
        if f.type == "system_datetime":
            continue
        row[f"f_{f.id}"] = values.get(f.id)
    _fill_system_datetimes(row, fields, case)
    return row


def _row_empty_cp(
    scene: Scene,
    cp: Checkpoint,
    fields: list[FieldDef],
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "scene": scene.name,
        "checkpoint": cp.name,
        "case": "",
    }
    _fill_system_datetimes(row, fields, cp)
    return _pad_field_keys(row, fields)


def _row_empty_scene(
    scene: Scene,
    fields: list[FieldDef],
) -> dict[str, Any]:
    """仅场景、无验证点/用例。"""
    row: dict[str, Any] = {
        "scene": scene.name,
        "checkpoint": "",
        "case": "",
    }
    _fill_system_datetimes(row, fields, scene)
    return _pad_field_keys(row, fields)


def _filter_selection(
    scene_ids: set[int] | None,
    checkpoint_ids: set[int] | None,
    case_ids: set[int] | None,
) -> bool:
    """是否启用了勾选过滤。"""
    return bool(scene_ids or checkpoint_ids or case_ids)


def _build_for_requirement(
    db: Session,
    requirement_id: int,
    fields: list[FieldDef],
    *,
    scene_ids: set[int] | None = None,
    checkpoint_ids: set[int] | None = None,
    case_ids: set[int] | None = None,
) -> list[dict]:
    selecting = _filter_selection(scene_ids, checkpoint_ids, case_ids)
    rows: list[dict] = []
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort, Scene.id)
        .all()
    )
    for scene in scenes:
        cps = (
            db.query(Checkpoint)
            .filter(Checkpoint.scene_id == scene.id, Checkpoint.deleted_at.is_(None))
            .order_by(Checkpoint.sort, Checkpoint.id)
            .all()
        )
        if selecting:
            scene_hit = scene_ids is not None and scene.id in scene_ids
            if scene_hit and not cps:
                rows.append(_row_empty_scene(scene, fields))
                continue
            if not cps and not scene_hit:
                # 无验证点且未勾选该场景：跳过
                continue
        elif not cps:
            # 全量导出：空场景也出一行
            rows.append(_row_empty_scene(scene, fields))
            continue

        for cp in cps:
            cases = (
                db.query(Case)
                .filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None))
                .order_by(Case.sort, Case.id)
                .all()
            )
            if selecting:
                scene_hit = scene_ids is not None and scene.id in scene_ids
                cp_hit = checkpoint_ids is not None and cp.id in checkpoint_ids
                selected_cases = [
                    c for c in cases if case_ids is not None and c.id in case_ids
                ]
                if scene_hit:
                    # 整场景
                    if not cases:
                        rows.append(_row_empty_cp(scene, cp, fields))
                    else:
                        for case in cases:
                            rows.append(
                                _row_for_case(
                                    db, fields, scene, cp, case
                                )
                            )
                    continue
                if cp_hit:
                    # 验证点 + 父场景名；带其下全部用例（可空）
                    if not cases:
                        rows.append(_row_empty_cp(scene, cp, fields))
                    else:
                        for case in cases:
                            rows.append(
                                _row_for_case(
                                    db, fields, scene, cp, case
                                )
                            )
                    continue
                if selected_cases:
                    for case in selected_cases:
                        rows.append(
                            _row_for_case(
                                db, fields, scene, cp, case
                            )
                        )
                continue

            # 无勾选：全量
            if not cases:
                rows.append(_row_empty_cp(scene, cp, fields))
            else:
                for case in cases:
                    rows.append(
                        _row_for_case(
                            db, fields, scene, cp, case
                        )
                    )
    return rows


INVALID_SHEET_CHARS = set(":\\/?*[]")


def _sanitize_sheet_name(name: str) -> str:
    """Excel 工作表名：去非法字符、去首尾单引号、空名兜底。"""
    base = "".join(ch for ch in (name or "").strip() if ch not in INVALID_SHEET_CHARS)
    return base.strip("'").strip() or "用例"


def _safe_sheet_name(name: str, used: set[str]) -> str:
    """在 _sanitize_sheet_name 基础上限 31 字并保证同工作簿唯一。"""
    base = _sanitize_sheet_name(name)[:31]
    candidate = base
    n = 2
    while candidate.lower() in used:
        suffix = f"({n})"
        candidate = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(candidate.lower())
    return candidate


def build_workbook(
    db: Session,
    requirement_id: int | None = None,
    template_id: int | None = None,
    *,
    project_id: int | None = None,
    requirement_ids: Iterable[int] | None = None,
    scene_ids: Iterable[int] | None = None,
    checkpoint_ids: Iterable[int] | None = None,
    case_ids: Iterable[int] | None = None,
) -> dict:
    """构造导出内容：每个需求一个 sheet（sheet 名 = 需求名），不再有「所属需求」列。"""
    _ = template_id
    sids = set(scene_ids) if scene_ids else None
    cpids = set(checkpoint_ids) if checkpoint_ids else None
    cids = set(case_ids) if case_ids else None
    fields = _export_fields(db)
    columns = sheet_columns(db)
    used_names: set[str] = set()

    def requirement_sheet(req: Requirement) -> dict:
        rows = _build_for_requirement(
            db, req.id, fields, scene_ids=sids, checkpoint_ids=cpids, case_ids=cids
        )
        return {
            "name": _safe_sheet_name(req.name, used_names),
            "columns": columns,
            "rows": _sparsify_hierarchy_rows(rows),
            "merge_hierarchy": True,
        }

    if project_id is not None:
        proj = db.get(Project, project_id)
        if not proj:
            raise HTTPException(404, "project not found")
        query = db.query(Requirement).filter(
            Requirement.project_id == project_id, Requirement.deleted_at.is_(None)
        )
        selected = [int(x) for x in requirement_ids] if requirement_ids else None
        if selected is not None:
            query = query.filter(Requirement.id.in_(selected))
        reqs = query.order_by(Requirement.id).all()
        return {"sheets": [requirement_sheet(req) for req in reqs]}

    if requirement_id is None:
        raise HTTPException(400, "requirementId、projectId 或 requirementIds 必填")
    req = db.get(Requirement, requirement_id)
    if not req:
        raise HTTPException(404, "requirement not found")
    return {"sheets": [requirement_sheet(req)]}


def build_template_sheet(db: Session) -> dict:
    """导入模板：可写统一字段（不含系统时间）；仅少量填写示例。"""
    columns = sheet_columns(db, for_template=True)
    fields = _template_fields(db)

    def blank_fields() -> dict[str, Any]:
        return {f"f_{f.id}": "" for f in fields}

    sample = blank_fields()
    # 给一列示例值，方便对照
    for f in fields:
        if f.key == "priority" and f.options:
            sample[f"f_{f.id}"] = str(f.options[0])
        elif f.key == "result" and f.options:
            sample[f"f_{f.id}"] = str(f.options[0])

    rows = [
        {
            "scene": "示例场景",
            "checkpoint": "示例验证点",
            "case": "示例用例1",
            **sample,
        },
        {
            "scene": "",
            "checkpoint": "",
            "case": "示例用例2（同验证点可留空场景/验证点）",
            **blank_fields(),
        },
    ]
    return {
        "sheets": [
            {"name": "导入模板", "columns": columns, "rows": rows, "merge_hierarchy": False}
        ]
    }


# ---- Excel 导出样式 ----
HEADER_FILL = PatternFill("solid", fgColor="3D7BFF")
HEADER_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=10)
GRID_SIDE = Side(style="thin", color="DCE3F0")
CELL_BORDER = Border(left=GRID_SIDE, right=GRID_SIDE, top=GRID_SIDE, bottom=GRID_SIDE)
# 层级列：纵向合并同值单元格，导出后一眼看出分组（所属需求已拆到 sheet 名）
HIERARCHY_KEYS = ("scene", "checkpoint")
WRAP_TYPES = ("text", "single", "multi")
CENTER_TYPES = ("single", "multi", "number", "date", "system_datetime")


def _display_width(value: Any) -> int:
    """近似显示宽度：CJK 记 2、其余记 1，用于估算列宽/行高。"""
    text = "" if value is None else str(value)
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)


def _column_bounds(col: dict) -> tuple[int, int]:
    """单列宽度的 [下限, 上限]。"""
    key = col.get("key")
    if key in ("scene", "checkpoint"):
        return 14, 26
    if key == "case":
        return 18, 36
    ftype = col.get("type", "text")
    if ftype == "text":
        return 18, 48
    if ftype in ("single", "multi"):
        return 12, 26
    if ftype == "system_datetime":
        return 20, 22
    if ftype in ("number", "date"):
        return 10, 16
    return 12, 26


def _merge_hierarchy_cells(ws, columns: list[dict], *, row_count: int) -> None:
    """把「测试场景 / 验证点」中连续相同的单元格纵向合并；验证点不跨场景合并。"""
    if row_count <= 1:
        return
    last_row = row_count + 1
    col_index = {c["key"]: i + 1 for i, c in enumerate(columns)}
    scene_col = col_index.get("scene")

    def cell_text(r: int, c: int | None) -> str:
        if c is None or r > last_row:
            return ""
        value = ws.cell(row=r, column=c).value
        return value.strip() if isinstance(value, str) else ""

    for key in HIERARCHY_KEYS:
        col = col_index.get(key)
        if col is None:
            continue
        start = 2
        for r in range(2, last_row + 2):
            if r > last_row:
                is_break = True
            else:
                own_value = cell_text(r, col)
                # 验证点：遇到新场景也要断开，避免把上一组验证点并进下一个场景
                new_scene = key != "scene" and bool(cell_text(r, scene_col))
                is_break = bool(own_value) or new_scene
            if not is_break:
                continue
            if r - 1 > start and cell_text(start, col):
                ws.merge_cells(start_row=start, start_column=col, end_row=r - 1, end_column=col)
                anchor = ws.cell(row=start, column=col)
                anchor.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
                anchor.border = CELL_BORDER
            start = r


def _write_worksheet(ws, spec: dict) -> None:
    """写入单个 sheet 的内容并套用统一观感。"""
    ws.title = _sanitize_sheet_name(spec.get("name"))[:31]
    ws.sheet_view.showGridLines = False

    columns = spec["columns"]
    rows = spec["rows"]
    keys = [c["key"] for c in columns]

    ws.append([c["name"] for c in columns])
    for row in rows:
        ws.append([_format_cell(row.get(k)) for k in keys])

    # 表头：蓝色底 + 白字加粗 + 冻结首行
    ws.row_dimensions[1].height = 26
    for ci in range(1, len(columns) + 1):
        cell = ws.cell(row=1, column=ci)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER
    ws.freeze_panes = "A2"

    # 列宽：按表头与内容自适应，带上下限
    widths: list[int] = []
    for col in columns:
        low, high = _column_bounds(col)
        widest = _display_width(col["name"])
        for row in rows:
            widest = max(widest, _display_width(_format_cell(row.get(col["key"]))))
        widths.append(min(high, max(low, widest + 2)))
    for ci, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = width

    # 单元格：细边框 + 文本换行 + 按内容估算行高
    for ri, row in enumerate(rows, start=2):
        max_lines = 1
        for ci, col in enumerate(columns, start=1):
            cell = ws.cell(row=ri, column=ci)
            ftype = col.get("type", "text")
            wrap = ftype in WRAP_TYPES
            cell.font = BODY_FONT
            cell.border = CELL_BORDER
            cell.alignment = Alignment(
                horizontal="center" if ftype in CENTER_TYPES else "left",
                vertical="top" if wrap else "center",
                wrap_text=wrap,
            )
            if not wrap:
                continue
            usable = max(6, widths[ci - 1] - 2)
            text = "" if cell.value is None else str(cell.value)
            lines = sum(max(1, -(-_display_width(part) // usable)) for part in text.split("\n")) or 1
            max_lines = max(max_lines, lines)
        if max_lines > 1:
            ws.row_dimensions[ri].height = min(150, 15 * max_lines + 4)

    # 导入模板不合并（否则用户无法在不同行填写不同场景/验证点）
    if spec.get("merge_hierarchy", True):
        _merge_hierarchy_cells(ws, columns, row_count=len(rows))


def to_xlsx(payload: dict) -> bytes:
    """payload 为 {sheets: [{name, columns, rows, merge_hierarchy}]}；兼容旧的单 sheet 结构。"""
    sheets = payload.get("sheets") or [payload]
    wb = Workbook()
    first_ws = wb.active
    if not sheets:
        first_ws.title = "用例"
    for i, spec in enumerate(sheets):
        _write_worksheet(first_ws if i == 0 else wb.create_sheet(), spec)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _resolve_header_index(headers: list[str]) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, h in enumerate(headers):
        canon = HEADER_ALIASES.get(h)
        if canon and canon not in idx:
            idx[canon] = i
    return idx


def _parse_worksheet(db: Session, ws) -> tuple[list[FieldDef], list[dict[str, Any]]]:
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        raise HTTPException(400, "空工作表") from None
    headers = [str(h).strip() if h is not None else "" for h in header]
    col_idx = _resolve_header_index(headers)
    if COL_SCENE not in col_idx or COL_CP not in col_idx or COL_CASE not in col_idx:
        raise HTTPException(
            400,
            f"表头必须包含：{COL_SCENE}、{COL_CP}（或测试点）、"
            f"{COL_CASE}（或测试案例 / 测试标题 / 测试名称 / 已测试名称）",
        )

    # 导入与规范字段名一致的列（别名归一）；系统时间列忽略；未知列忽略
    importable = _import_fields(db)
    name_to_field = {f.name: f for f in importable}
    field_idx: dict[str, int] = {}
    for i, h in enumerate(headers):
        canon = _canonical_field_header(h)
        if canon in name_to_field and canon not in field_idx:
            field_idx[canon] = i

    out: list[dict[str, Any]] = []
    last_scene = ""
    last_cp = ""
    for excel_row_i, raw in enumerate(rows_iter, start=2):
        if raw is None or all(c is None or str(c).strip() == "" for c in raw):
            continue

        def cell_at(i: int) -> str:
            if i >= len(raw):
                return ""
            v = raw[i]
            return "" if v is None else str(v).strip()

        raw_scene = cell_at(col_idx[COL_SCENE])
        raw_cp = cell_at(col_idx[COL_CP])
        case_name = cell_at(col_idx[COL_CASE])

        if raw_scene:
            last_scene = raw_scene
            if not raw_cp:
                last_cp = ""
        if raw_cp:
            last_cp = raw_cp

        scene = last_scene
        cp = last_cp

        field_vals: dict[int, Any] = {}
        for name, f in name_to_field.items():
            if name not in field_idx:
                continue
            raw_v = cell_at(field_idx[name])
            if raw_v == "":
                continue
            if f.type in ("multi", "multi_select"):
                parts = [p.strip() for p in raw_v.replace(",", "、").split("、") if p.strip()]
                if parts:
                    field_vals[f.id] = parts
            else:
                field_vals[f.id] = raw_v

        out.append(
            {
                "rowIndex": excel_row_i,
                "scene": scene,
                "checkpoint": cp,
                "case": case_name,
                "fieldValues": field_vals,
                "warnings": [],
                "structureOnly": not bool(case_name),
                "sceneOnly": bool(scene) and not bool(cp) and not bool(case_name),
            }
        )
    return importable, out


def _inspect_worksheet(ws) -> dict[str, Any]:
    """不抛业务异常：返回 ok / error / dataRowCount。"""
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return {"ok": False, "error": "空工作表", "dataRowCount": 0}
    headers = [str(h).strip() if h is not None else "" for h in header]
    col_idx = _resolve_header_index(headers)
    if COL_SCENE not in col_idx or COL_CP not in col_idx or COL_CASE not in col_idx:
        return {
            "ok": False,
            "error": f"表头必须包含：{COL_SCENE}、{COL_CP}（或测试点）、"
            f"{COL_CASE}（或测试案例 / 测试标题 / 测试名称 / 已测试名称）",
            "dataRowCount": 0,
        }
    n = 0
    for raw in rows_iter:
        if raw is None or all(c is None or str(c).strip() == "" for c in raw):
            continue
        n += 1
    return {"ok": True, "error": None, "dataRowCount": n}


def inspect_xlsx_sheets(data: bytes) -> list[dict[str, Any]]:
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as e:
        raise HTTPException(400, f"无法读取 Excel：{e}") from e
    out: list[dict[str, Any]] = []
    for ws in wb.worksheets:
        info = _inspect_worksheet(ws)
        out.append({"name": ws.title, **info})
    if not out:
        raise HTTPException(400, "文件中没有任何工作表")
    return out


def parse_xlsx_bytes(
    db: Session,
    data: bytes,
    sheet_name: str | None = None,
) -> tuple[list[FieldDef], list[dict[str, Any]]]:
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as e:
        raise HTTPException(400, f"无法读取 Excel：{e}") from e
    if sheet_name is None:
        ws = wb.active
    else:
        if sheet_name not in wb.sheetnames:
            raise HTTPException(400, f"找不到工作表：{sheet_name}")
        ws = wb[sheet_name]
    return _parse_worksheet(db, ws)
