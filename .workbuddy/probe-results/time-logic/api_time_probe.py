"""临时验证脚本：探明白「创建时间 / 更新时间」的维护语义是否存在问题。

只针对副本库（DATABASE_URL 指向 data/_probe_tmp.db）运行，不碰正式数据。
"""
from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8011"
DB = "data/_probe_tmp.db"


def req(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "X-Actor": "probe"},
    )
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def ts(table: str, id_: int):
    con = sqlite3.connect(DB)
    try:
        row = con.execute(
            f"select created_at, updated_at from {table} where id=?", (id_,)
        ).fetchone()
        return row
    finally:
        con.close()


def show(label: str, before, after, ok: bool):
    flag = "OK  " if ok else "**BAD**"
    print(f"  [{flag}] {label}")
    print(f"          before updated_at = {before[1]}")
    print(f"          after  updated_at = {after[1]}")


print("=" * 78)
print("A. 场景重命名（真实变更）应刷新 更新时间")
sid = sqlite3.connect(DB).execute(
    "select id, name from scenes where deleted_at is null order by id limit 1"
).fetchone()
b = ts("scenes", sid[0])
st, _ = req("PATCH", f"/scenes/{sid[0]}", {"name": sid[1] + "·改"})
a = ts("scenes", sid[0])
show(f"PATCH /scenes/{sid[0]}  name: {sid[1]!r} -> {sid[1] + '·改'!r} (HTTP {st})", b, a,
     a[1] != b[1])
# 还原名字
req("PATCH", f"/scenes/{sid[0]}", {"name": sid[1]})

print()
print("B. 验证点重命名（真实变更）应刷新 更新时间")
cpid = sqlite3.connect(DB).execute(
    "select id, name from checkpoints where deleted_at is null order by id limit 1"
).fetchone()
b = ts("checkpoints", cpid[0])
st, _ = req("PATCH", f"/checkpoints/{cpid[0]}", {"name": cpid[1] + "·改"})
a = ts("checkpoints", cpid[0])
show(f"PATCH /checkpoints/{cpid[0]} (HTTP {st})", b, a, a[1] != b[1])
req("PATCH", f"/checkpoints/{cpid[0]}", {"name": cpid[1]})

print()
print("C. 用例重命名「改成同一个名字」（空操作）不应刷新 更新时间")
kid = sqlite3.connect(DB).execute(
    "select id, name from cases where deleted_at is null order by id limit 1"
).fetchone()
b = ts("cases", kid[0])
st, _ = req("PATCH", f"/cases/{kid[0]}", {"name": kid[1]})
a = ts("cases", kid[0])
show(f"PATCH /cases/{kid[0]} 名字未变 (HTTP {st})", b, a, a[1] == b[1])

print()
print("D. 用例字段值「写成同一个值」（空操作）不应刷新 更新时间")
fid = sqlite3.connect(DB).execute(
    "select f.id from field_defs f where f.type='single' and f.key='priority' limit 1"
).fetchone()[0]
st, cur_vals = req("GET", f"/cases/{kid[0]}/values")
cur = next((v["value"] for v in cur_vals if v["fieldId"] == fid), None)
b = ts("cases", kid[0])
st, _ = req("PUT", f"/cases/{kid[0]}/values", [{"fieldId": fid, "value": cur}])
a = ts("cases", kid[0])
show(f"PUT /cases/{kid[0]}/values  priority 未变 = {cur!r} (HTTP {st})", b, a, a[1] == b[1])

print()
print("E. 字段值真实变更（写入不同值）应刷新 更新时间")
other = "P1" if cur != "P1" else "P2"
b = ts("cases", kid[0])
st, _ = req("PUT", f"/cases/{kid[0]}/values", [{"fieldId": fid, "value": other}])
a = ts("cases", kid[0])
show(f"PUT /cases/{kid[0]}/values  priority {cur!r} -> {other!r} (HTTP {st})", b, a,
     a[1] != b[1])
req("PUT", f"/cases/{kid[0]}/values", [{"fieldId": fid, "value": cur}])

print()
print("F. 空 body 的字段值提交不应刷新 更新时间")
b = ts("cases", kid[0])
st, _ = req("PUT", f"/cases/{kid[0]}/values", [])
a = ts("cases", kid[0])
show(f"PUT /cases/{kid[0]}/values  body=[] (HTTP {st})", b, a, a[1] == b[1])

print()
print("G. 拖拽排序不应改写「更新时间」（排序不是内容变更）")
con = sqlite3.connect(DB)
cpa = con.execute("select checkpoint_id from cases where id=?", (kid[0],)).fetchone()[0]
rows = con.execute(
    "select id, sort from cases where deleted_at is null and checkpoint_id=? order by sort, id limit 2",
    (cpa,),
).fetchall()
con.close()
if len(rows) == 2:
    b = ts("cases", rows[0][0])
    st, _ = req("PUT", f"/checkpoints/{cpa}/cases/order",
                [{"id": rows[0][0], "sort": rows[1][1]},
                 {"id": rows[1][0], "sort": rows[0][1]}])
    a = ts("cases", rows[0][0])
    print(f"  ----  PUT /checkpoints/{cpa}/cases/order 交换 sort (HTTP {st})")
    print(f"          before updated_at = {b[1]}")
    print(f"          after  updated_at = {a[1]}")
    print(f"          -> {'刷新了' if a[1] != b[1] else '未刷新'}（排序是否算「更新」属产品口味，先如实记录）")
else:
    print("  (跳过：该验证点下不足 2 条用例)")

print()
print("=" * 78)
print("H. 接口返回的时间串必须带时区标记（否则会被当成本地时间，早 8 小时）")
con = sqlite3.connect(DB)
rid = con.execute("select id from requirements where deleted_at is null limit 1").fetchone()[0]
con.close()
st, tree = req("GET", f"/requirements/{rid}/tree")
s0 = tree["scenes"][0]
ok_c = bool(s0["createdAt"]) and (s0["createdAt"].endswith("+00:00") or s0["createdAt"].endswith("Z"))
ok_u = bool(s0["updatedAt"]) and (s0["updatedAt"].endswith("+00:00") or s0["updatedAt"].endswith("Z"))
print(f"  scene.createdAt = {s0['createdAt']!r}  {'OK' if ok_c else '**BAD**'}")
print(f"  scene.updatedAt = {s0['updatedAt']!r}  {'OK' if ok_u else '**BAD**'}")

# 再验一次：接口给的串换算到本地时区后，应该贴近「刚刚」或合理的本地时刻
from datetime import datetime as _dt
if ok_u:
    aware = _dt.fromisoformat(s0["updatedAt"])
    print(f"  → 本地换算后 = {aware.astimezone().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  → 服务器本地当前时刻 = {_dt.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 78)
