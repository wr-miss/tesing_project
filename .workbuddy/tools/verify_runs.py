"""验证「执行层」（批次 / 台账 / 快照解耦 / 只增不改）。

这里最要紧的一条断言是**结构性**的，不是靠纪律：
  执行页面上根本没有「改用例正文」的入口 —— 台账端点的入参里连正文参数都没有。
所以本脚本的核心是：拿真用例跑一轮完整流程，然后证明
  (1) 填结论不会动到用例正文；
  (2) 用例正文在测完之后被改过 → 台账能标出 stale 并给出差异字段；
  (3) 批次收尾后不能继续填；
  (4) 删批次不产生第二个垃圾桶（不进回收站）。

设计原则同 verify_codes：**不破坏真实数据**。批次本身是「一次执行活动」，
用完即删；对真实用例只读 + 只在一条自己造出来的探针用例上验证 stale。
"""

import json
import sqlite3
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
DB = "data/app.db"
PROJECT_ID = 1
TEST_PREFIX = "__verify_runs__"

# 主场需求：verify_codes 里确认过 req 7 有 10 条存活用例
REQ_ID = 7

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req) as r:
            txt = r.read().decode()
            return r.status, (json.loads(txt) if txt else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def case_ids_of(rid):
    st, tree = api("GET", f"/requirements/{rid}/tree")
    if st != 200:
        raise RuntimeError(f"tree({rid}) -> {st} {tree}")
    out = []
    for s in tree["scenes"]:
        for cp in s["checkpoints"]:
            for c in cp["cases"]:
                out.append(c["id"])
    return out


def canon(values):
    """把「取值列表」规范化成可比较的字符串。

    接口返回的是 [{fieldId, value}] 列表 —— 列表顺序不保证稳定，
    直接比 JSON 会把「换了顺序」误报成「改了内容」。
    """
    rows = sorted(values, key=lambda r: r.get("fieldId") or 0)
    return json.dumps(rows, sort_keys=True, ensure_ascii=False)


def body_of(cid):
    st, values = api("GET", f"/cases/{cid}/values")
    if st != 200:
        raise RuntimeError(f"values({cid}) -> {st} {values}")
    return canon(values)


def pick_writable_field():
    """找一个非系统、可写的字段 (id, key)，用来在探针用例上改正文以触发 stale。"""
    con = sqlite3.connect(DB)
    try:
        return con.execute(
            "SELECT id, key FROM field_defs WHERE type != 'system_datetime' ORDER BY sort, id LIMIT 1"
        ).fetchone()
    finally:
        con.close()


def revision_of(cid):
    con = sqlite3.connect(DB)
    try:
        row = con.execute("SELECT revision FROM cases WHERE id=?", (cid,)).fetchone()
        return row[0] if row else None
    finally:
        con.close()


def purge_case(cid):
    api("DELETE", f"/cases/{cid}")
    api("DELETE", f"/recycle/case/{cid}")


# ---------------------------------------------------------------------------
print("=" * 64)
print("执行层验证（批次 / 台账 / 快照解耦）")
print("=" * 64)

live = case_ids_of(REQ_ID)
print(f"主场需求 = {REQ_ID}（{len(live)} 条存活用例）")
if not live:
    print("该需求下没有存活用例，无法验证。")
    sys.exit(2)

created_runs = []
created_cases = []

# 基准：先记下全部用例正文，事后证明「一条都没被动过」
baseline = {cid: body_of(cid) for cid in live}

# --- 1. 建批次 -------------------------------------------------------------
st, detail = api("POST", f"/requirements/{REQ_ID}/runs", {
    "versionName": f"{TEST_PREFIX}V1",
    "environmentName": f"{TEST_PREFIX}测试环境",
    "owner": "张三",
    "note": "冒烟",
})
check("建批次返回 201", st == 201, f"status={st}")
if st != 201:
    print(detail)
    sys.exit(1)

run = detail["run"]
run_id = run["id"]
created_runs.append(run_id)
items = detail["items"]

check("台账条数 = 该需求存活用例数", len(items) == len(live), f"{len(items)} vs {len(live)}")
check("批次自动为第 1 轮", run.get("round") == 1, f"round={run.get('round')}")
check("批次标题自动生成且含版本/环境", TEST_PREFIX in (run.get("title") or ""), f"title={run.get('title')}")
check("初始结论全部为空（未测）", all(i["result"] is None for i in items))
check("每条台账都带快照", all(i.get("snapshot") for i in items))
check("初始无人 stale", all(not i["stale"] for i in items))
check("批次初始为 running", run.get("status") == "running", f"status={run.get('status')}")

first_case = items[0]["caseId"]
first_code = items[0]["code"]

# --- 2. 轮次语义：重测 +1；换环境自成一序 -----------------------------------
st, d2 = api("POST", f"/requirements/{REQ_ID}/runs", {
    "versionName": f"{TEST_PREFIX}V1",
    "environmentName": f"{TEST_PREFIX}测试环境",
})
check("同版本同环境再建一批返回 201", st == 201, f"status={st}")
if st == 201:
    created_runs.append(d2["run"]["id"])
    check("同序列轮次递增为第 2 轮", d2["run"].get("round") == 2, f"round={d2['run'].get('round')}")

st, d3 = api("POST", f"/requirements/{REQ_ID}/runs", {
    "versionName": f"{TEST_PREFIX}V1",
    "environmentName": f"{TEST_PREFIX}另一个环境",
})
check("换环境再建一批返回 201", st == 201, f"status={st}")
if st == 201:
    created_runs.append(d3["run"]["id"])
    check("换环境后轮次从第 1 轮起（自成一序）", d3["run"].get("round") == 1, f"round={d3['run'].get('round')}")

# --- 3. 列表与筛选 ---------------------------------------------------------
st, lst = api("GET", f"/projects/{PROJECT_ID}/runs?requirementId={REQ_ID}")
check("按需求列批次返回 200", st == 200, f"status={st}")
ids_in_list = {r["id"] for r in (lst or [])}
check("刚建的批次都在列表里", all(rid in ids_in_list for rid in created_runs))

st, lst_run = api("GET", f"/projects/{PROJECT_ID}/runs?requirementId={REQ_ID}&status=running")
check("按状态 running 筛选可用",
      st == 200 and lst_run and all(r["status"] == "running" for r in lst_run), f"status={st}")

# --- 4. 台账：填结论，且必须不动用例正文 ------------------------------------
baseline_first = baseline[first_case]
st, after = api("PUT", f"/runs/{run_id}/items/{first_case}", {
    "result": "通过",
    "remark": "网关正常",
    "executor": "李四",
})
check("填结论返回 200", st == 200, f"status={st}")
if st == 200:
    it = next(i for i in after["items"] if i["caseId"] == first_case)
    check("结论已写入", it["result"] == "通过", f"result={it['result']}")
    check("备注已写入", it["remark"] == "网关正常")
    check("执行人使用指定值（非默认 actor）", it["executor"] == "李四", f"executor={it['executor']}")
    check("填结论后落执行时间", bool(it.get("executedAt")), f"executedAt={it.get('executedAt')}")

# 结构性保证：台账入参里根本没有正文参数，硬塞 name 也改不动正文
st, _ = api("PUT", f"/runs/{run_id}/items/{first_case}", {"result": "失败", "name": "改名试试"})
check("结论可修正（点错能改）返回 200", st == 200, f"status={st}")
check("硬塞正文参数 name 也改不动用例正文", body_of(first_case) == baseline_first)

drifted = [cid for cid in live if body_of(cid) != baseline[cid]]
check("整轮填结论后，全部用例正文零改动", drifted == [], f"漂移={drifted}")

# --- 5. 非法结论被拒 -------------------------------------------------------
st, _ = api("PUT", f"/runs/{run_id}/items/{first_case}", {"result": "也许吧"})
check("非法结论被拒 400", st == 400, f"status={st}")

# --- 6. 快照解耦：改正文后标 stale + 给差异 --------------------------------
fid, fkey = pick_writable_field()
st, tree = api("GET", f"/requirements/{REQ_ID}/tree")
cp_id = tree["scenes"][0]["checkpoints"][0]["id"]
st, newcase = api("POST", f"/checkpoints/{cp_id}/cases", {"name": f"{TEST_PREFIX}探针"})
check("在需求内新建探针用例返回 201", st == 201, f"status={st}")
probe = None
if st == 201:
    probe = newcase["id"]
    created_cases.append(probe)

if probe:
    # 顺带验证乱码修复：同名用例应被拒，且提示是**可读中文**
    st, dup = api("POST", f"/checkpoints/{cp_id}/cases", {"name": f"{TEST_PREFIX}探针"})
    msg = (dup or {}).get("detail") if isinstance(dup, dict) else str(dup)
    # 乱码字（「UTF-8 被当 GBK 解」的产物）本身也是 CJK，落在 4E00-9FFF 里，
    # 所以拿「是否中文」判可读性是错的 —— 只能拿已知的乱码字做黑名单。
    MOJI = ("閲", "鍚", "楠", "鐐", "笅", "涓嶅彲", "鎷栨嫿", "鍦烘櫙")
    check("重名用例被拒 409", st == 409, f"status={st}")
    check("重名提示是可读中文（乱码修复生效）",
          msg == "同一验证点下用例名称不可重复" and not any(m in str(msg) for m in MOJI),
          f"detail={msg}")

    # 把探针补进批次
    st, after = api("POST", f"/runs/{run_id}/items", {"caseIds": [probe]})
    check("把新用例补进进行中的批次返回 200", st == 200, f"status={st}")
    if st == 200:
        item = next((i for i in after["items"] if i["caseId"] == probe), None)
        check("补进来的用例出现在台账里", item is not None)
        check("新补的用例初始不 stale", item is not None and not item["stale"])
        check("补用例后台账条数 = 原用例数 + 1", len(after["items"]) == len(live) + 1,
              f"{len(after['items'])} vs {len(live) + 1}")

    api("PUT", f"/runs/{run_id}/items/{probe}", {"result": "通过"})
    rev_before = revision_of(probe)

    st, _ = api("PUT", f"/cases/{probe}/values", [{"fieldId": fid, "value": "改动后的值"}])
    check("改探针正文返回 200", st == 200, f"status={st}")
    rev_after = revision_of(probe)
    check("改正文后 revision 递增", bool(rev_after and rev_before and rev_after > rev_before),
          f"{rev_before} -> {rev_after}")

    st, det = api("GET", f"/runs/{run_id}")
    item = next((i for i in det["items"] if i["caseId"] == probe), None)
    check("改过之后台账标出 stale（结论仍有效，但对应旧快照）", item is not None and item["stale"],
          f"stale={item and item['stale']}")
    check("stale 行给出差异字段 key", item is not None and fkey in (item.get("changedFields") or []),
          f"changedFields={item and item.get('changedFields')}")

    st, diff = api("GET", f"/runs/{run_id}/diff/{probe}")
    check("差异接口返回 200", st == 200, f"status={st}")
    if st == 200:
        changed = {r["key"] for r in diff.get("rows", []) if r.get("changed")}
        check("差异接口列出被改的字段", fkey in changed, f"changed={changed}")

    st, det = api("GET", f"/runs/{run_id}")
    mislabelled = [i["code"] for i in det["items"] if i["stale"] and i["caseId"] != probe]
    check("真实用例未被误标 stale", mislabelled == [], f"误标={mislabelled}")

# --- 7. 收尾 / 重开 --------------------------------------------------------
st, fin = api("POST", f"/runs/{run_id}/finish")
check("收尾返回 200", st == 200, f"status={st}")
if st == 200:
    check("批次状态变为 done", fin["run"]["status"] == "done", f"status={fin['run']['status']}")
    check("收尾后落完成时间", bool(fin["run"].get("finishedAt")))

st, _ = api("PUT", f"/runs/{run_id}/items/{first_case}", {"result": "通过"})
check("已收尾批次继续填结论被拒 409", st == 409, f"status={st}")

st, again = api("POST", f"/runs/{run_id}/reopen")
check("重新打开返回 200", st == 200, f"status={st}")
if st == 200:
    check("重开后状态回到 running", again["run"]["status"] == "running")

st, _ = api("PUT", f"/runs/{run_id}/items/{first_case}", {"result": "通过"})
check("重开后可以继续填", st == 200, f"status={st}")

# --- 8. 统计 --------------------------------------------------------------
st, stats = api("GET", f"/projects/{PROJECT_ID}/runs/stats")
check("项目执行统计返回 200", st == 200, f"status={st}")

# --- 9. 删批次不产生第二个垃圾桶 -------------------------------------------
st, _ = api("DELETE", f"/runs/{run_id}")
check("删批次返回 200", st == 200, f"status={st}")
st, _ = api("GET", f"/runs/{run_id}")
check("删掉的批次查不到了 404", st == 404, f"status={st}")

st, rec = api("GET", "/recycle")
if st == 200:
    entries = rec.get("items") if isinstance(rec, dict) else rec
    entries = entries or []
    kinds = {str(e.get("entityType")) for e in entries}
    hits = [e for e in entries if str(e.get("entityType")) in ("run", "test_run")
            or (e.get("id") == run_id and str(e.get("entityType")) == "run")]
    check("批次不进回收站（不留第二个垃圾桶）", not hits, f"回收站类型={kinds}")
created_runs = [r for r in created_runs if r != run_id]

# --- 清理 ------------------------------------------------------------------
# 探针自己写的数据要自己收拾干净。批次之外，建批次时「给名字即现场建档」
# 会顺手造出 版本 / 环境 —— 这两样不会随批次删除而消失，必须显式清掉，
# 否则每跑一次验证就往项目里留几个 __verify_runs__ 开头的配置项。
for rid in created_runs:
    api("DELETE", f"/runs/{rid}")
for cid in created_cases:
    purge_case(cid)

st, vs = api("GET", f"/requirements/{REQ_ID}/versions")
purged_v = 0
if st == 200:
    for v in vs or []:
        if str(v.get("name") or "").startswith(TEST_PREFIX):
            if api("DELETE", f"/versions/{v['id']}")[0] == 200:
                purged_v += 1

st, es = api("GET", f"/projects/{PROJECT_ID}/environments")
purged_e = 0
if st == 200:
    for e in es or []:
        if str(e.get("name") or "").startswith(TEST_PREFIX):
            if api("DELETE", f"/environments/{e['id']}")[0] == 200:
                purged_e += 1

st, vs = api("GET", f"/requirements/{REQ_ID}/versions")
st2, es = api("GET", f"/projects/{PROJECT_ID}/environments")
check("无脚本残留版本", not [v for v in (vs or []) if str(v.get("name") or "").startswith(TEST_PREFIX)],
      f"清理 {purged_v} 个")
check("无脚本残留环境", not [e for e in (es or []) if str(e.get("name") or "").startswith(TEST_PREFIX)],
      f"清理 {purged_e} 个")

after_live = set(case_ids_of(REQ_ID))
check("清理后需求 7 的用例集合回到基线", after_live == set(live),
      f"多了={list(after_live - set(live))} 少了={list(set(live) - after_live)}")

drifted2 = [cid for cid in live if body_of(cid) != baseline[cid]]
check("清理后全部用例正文仍与基线逐字相同", drifted2 == [], f"漂移={drifted2}")

con = sqlite3.connect(DB)
try:
    leaked = con.execute("SELECT COUNT(*) FROM cases WHERE name LIKE ?", (f"{TEST_PREFIX}%",)).fetchone()[0]
    check("项目内无脚本残留用例", leaked == 0, f"残留={leaked}")
    dangling = con.execute(
        "SELECT COUNT(*) FROM execution_results r LEFT JOIN test_runs t ON t.id=r.run_id WHERE t.id IS NULL"
    ).fetchone()[0]
    check("无游离台账行（批次删净不留孤儿）", dangling == 0, f"游离={dangling}")
    left_runs = con.execute("SELECT COUNT(*) FROM test_runs WHERE title LIKE ?", (f"%{TEST_PREFIX}%",)).fetchone()[0]
    check("无脚本残留批次", left_runs == 0, f"残留={left_runs}")
finally:
    con.close()

# --- 汇总 ------------------------------------------------------------------
passed = sum(1 for _, ok, _ in results if ok)
print()
print("=" * 64)
print(f"结果：{passed}/{len(results)} 通过")
print("=" * 64)
sys.exit(0 if passed == len(results) else 1)
