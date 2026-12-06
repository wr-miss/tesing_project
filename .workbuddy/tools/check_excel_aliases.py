"""校验「测试数据」字段与列名别名的导入/导出行为（直接调用后端服务函数）。

运行：backend/.venv/Scripts/python.exe .workbuddy/tools/check_excel_aliases.py
（需在 backend 目录下执行，或由脚本自行 chdir）
"""

from __future__ import annotations

import os
import sys
from io import BytesIO

BACKEND = r"D:\test_projects-main\backend"
os.chdir(BACKEND)
sys.path.insert(0, BACKEND)

from openpyxl import Workbook  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.services.columns import ensure_global_columns  # noqa: E402
from app.services.excel import parse_xlsx_bytes, sheet_columns, to_xlsx  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{('  -> ' + detail) if detail else ''}")
    if not ok:
        failures.append(label)


def build_xlsx(header: list[str], rows: list[list[str]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def main() -> int:
    db = SessionLocal()
    try:
        fields = ensure_global_columns(db)
        by_key = {f.key: f for f in fields}

        # 1) 测试数据字段已存在且名字正确
        td = by_key.get("test_data")
        check("测试数据字段已创建", td is not None and td.name == "测试数据", td and f"id={td.id}")

        # 2) 顺序：紧跟在「预期结果」之后
        ordered = [f.key for f in fields]
        check(
            "测试数据紧跟在预期结果之后",
            ordered.index("test_data") == ordered.index("expected") + 1,
            " -> ".join(ordered[:7]),
        )

        # 3) 导出列包含测试数据
        cols = sheet_columns(db)
        col_names = [c["name"] for c in cols]
        check("导出/模板列包含测试数据", "测试数据" in col_names, str(col_names))

        # 4) 用例名称列的三个别名都能导入
        for alias in ("测试标题", "测试名称", "已测试名称"):
            data = build_xlsx(
                ["测试场景", "测试点", alias, "测试数据", "预期结果"],
                [["场景A", "验证点A", f"用例-{alias}", "用户名=admin", "登录成功"]],
            )
            try:
                _, parsed = parse_xlsx_bytes(db, data)
            except Exception as e:  # noqa: BLE001
                check(f"别名「{alias}」可导入", False, f"异常: {e}")
                continue
            row = parsed[0] if parsed else {}
            case_ok = row.get("case") == f"用例-{alias}"
            vals = row.get("fieldValues") or {}
            td_value = vals.get(td.id) if td else None
            check(
                f"别名「{alias}」→ 用例名称",
                case_ok,
                f"case={row.get('case')!r}",
            )
            check(
                f"别名「{alias}」同行「测试数据」列被解析",
                td_value == "用户名=admin",
                f"testData={td_value!r}",
            )

        # 5) 导出后能再导入（往返）：表头应含「测试数据」
        payload = to_xlsx(
            {
                "sheets": [
                    {
                        "name": "往返",
                        "columns": cols,
                        "rows": [
                            {
                                "scene": "场景A",
                                "checkpoint": "验证点A",
                                "case": "用例A",
                                **{f"f_{f.id}": "" for f in fields},
                                **({f"f_{td.id}": "数据X"} if td else {}),
                            }
                        ],
                        "merge_hierarchy": False,
                    }
                ]
            }
        )
        from openpyxl import load_workbook

        ws = load_workbook(BytesIO(payload), read_only=True).active
        header = [c.value for c in next(ws.iter_rows(max_row=1))]
        check("导出的表头包含「测试数据」", "测试数据" in [str(h) for h in header])

        # 6) 导出→再导入，测试数据列值不丢
        _, round_trip = parse_xlsx_bytes(db, payload)
        rt_vals = (round_trip[0].get("fieldValues") or {}) if round_trip else {}
        check(
            "导出→导入后「测试数据」值保持",
            td is not None and rt_vals.get(td.id) == "数据X",
            f"got={rt_vals.get(td.id) if td else None!r}",
        )
    finally:
        db.close()

    print()
    if failures:
        print(f"共 {len(failures)} 项失败：")
        for f in failures:
            print("  -", f)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
