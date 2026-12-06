"""验证「永久编号」：不漂移、不复用、不撞号、跨需求仍为项目流水号。

这是个**否定性**断言（"编号不会变"），只能靠反例来证明，所以每条都要真的
去触发那个曾经会改编号的动作：删除 / 拖拽 / 复制 / 回收站恢复 / 跨需求新建。

设计原则：**不破坏任何真实数据**。「不复用」这条最危险的断言，用脚本自己
造的那条用例来验（造 → 记下号 → 删并清空 → 再造 → 断言号变大），
而不是拿真实用例当牺牲品。
"""

import json
import sqlite3
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
DB = "data/app.db"
PROJECT_ID = 1
TEST_PREFIX = "__verify_codes__"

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


def codes_of(rid):
    st, tree = api("GET", f"/requirements/{rid}/tree")
    if st != 200:
        raise RuntimeError(f"tree({rid}) -> {st} {tree}")
    out = {}
    for s in tree["scenes"]:
        for cp in s["checkpoints"]:
            for c in cp["cases"]:
                out[c["id"]] = c["code"]
    return out


def num(code):
    return int(str(code).split("-")[-1])


def purge_case(cid):
    """软删 + 硬清：让这个号彻底空出来，用来验「不复用」。"""
    api("DELETE", f"/cases/{cid}")
    api("DELETE", f"/recycle/case/{cid}")


def cleanup(created_ids):
    """按 id 精确清理脚本造出来的用例。

    不能用「名字 LIKE 前缀」来清理 —— 复制出来的那条名字是「<真实名> (副本)」，
    匹配不上前缀，会静默漏掉，留下一条挂着新号的孤儿用例。
    """
    removed = 0
    for cid in created_ids:
        api("DELETE", f"/cases/{cid}")
        st, _ = api("DELETE", f"/recycle/case/{cid}")
        if st == 200:
            removed += 1
    return removed


def all_case_ids(project_id):
    """项目下全部存活用例 id（跨所有需求）。用于前后对比出「本次新造了哪些」。"""
    st, reqs = api("GET", f"/projects/{project_id}/requirements")
    ids: set[int] = set()
    for r in reqs:
        st, tree = api("GET", f"/requirements/{r['id']}/tree")
        if st != 200:
            continue
        for s in tree["scenes"]:
            for cp in s["checkpoints"]:
                for c in cp["cases"]:
                    ids.add(c["id"])
    return ids


def orphans_from_filter():
    """兜底清扫：按前缀找出上一次崩溃留下的脚本用例。

    只能认前缀，认不出「复制体」（它的名字是「<真实名> (副本)」）。
    所以正式收尾走的是「基线 id 差集」，不会漏 —— 这里只是开跑前的保险。
    """
    con = sqlite3.connect(DB)
    ids = [r[0] for r in con.execute("SELECT id FROM cases WHERE name LIKE ?", (f"{TEST_PREFIX}%",))]
    con.close()
    return ids


def first_checkpoint(rid):
    st, tree = api("GET", f"/requirements/{rid}/tree")
    for s in tree["scenes"]:
        for cp in s["checkpoints"]:
            if cp["cases"]:
                return cp
    raise RuntimeError(f"需求 {rid} 下没有可用例的验证点")


def main():
    print("=" * 64)
    print("永久编号验证（作用域 = 项目）")
    print("=" * 64)

    cleanup(orphans_from_filter())  # 清掉上一次可能的残留

    # 选一个存活、且用例数适中的需求作为主场
    st, reqs = api("GET", f"/projects/{PROJECT_ID}/requirements")
    reqs = [r for r in reqs if r["id"] != 1]
    main_req = max(reqs, key=lambda r: 0)  # 占位，下面按用例数挑
    best = None
    for r in reqs:
        try:
            n = len(codes_of(r["id"]))
        except Exception:
            continue
        if best is None or (4 <= n < best[1]):
            best = (r["id"], n)
    main_req = best[0]
    other_req = next(r["id"] for r in reqs if r["id"] != main_req)

    base = codes_of(main_req)
    baseline_ids = all_case_ids(PROJECT_ID)
    print(f"主场需求 = {main_req}（{len(base)} 条用例）；对照需求 = {other_req}\n")

    # --- 1. 删除中间一条：其余编号必须一个都不变（核心断言） ---
    ordered = sorted(base.items(), key=lambda kv: num(kv[1]))
    victim_id, victim_code = ordered[len(ordered) // 2]
    st, _ = api("DELETE", f"/cases/{victim_id}")
    check("删除中间用例返回 200", st == 200, f"status={st}")

    after = codes_of(main_req)
    drifted = {cid: (base[cid], after[cid]) for cid in after if base.get(cid) != after[cid]}
    check(
        f"删除「{victim_code}」后其余 {len(after)} 条编号零漂移",
        not drifted,
        f"漂移={drifted}" if drifted else "全部保持不变",
    )

    # --- 2. 回收站恢复：必须恢复原号 ---
    st, _ = api("POST", f"/recycle/case/{victim_id}/restore")
    check("从回收站恢复返回 200", st == 200, f"status={st}")
    restored = codes_of(main_req)
    check(
        f"恢复后编号回到原号 {victim_code}",
        restored.get(victim_id) == victim_code,
        f"实际={restored.get(victim_id)}",
    )
    check("恢复后全量编号与基线完全一致", restored == base, "" if restored == base else "存在差异")

    # --- 3. 拖拽重排：编号必须纹丝不动 ---
    cp = first_checkpoint(main_req)
    ids = [c["id"] for c in cp["cases"]]
    if len(ids) >= 2:
        st, _ = api(
            "PUT",
            f"/checkpoints/{cp['id']}/cases/order",
            [{"id": cid, "sort": i} for i, cid in enumerate(reversed(ids))],
        )
        check("拖拽重排返回 200", st == 200, f"status={st}")
        reordered = codes_of(main_req)
        check(
            "拖拽重排后编号零漂移",
            reordered == base,
            "" if reordered == base else "编号被位置影响了",
        )
        api(
            "PUT",
            f"/checkpoints/{cp['id']}/cases/order",
            [{"id": cid, "sort": i} for i, cid in enumerate(ids)],
        )
    else:
        check("拖拽重排后编号零漂移", False, "找不到含 ≥2 条用例的验证点")

    # --- 4. 【关键】号发出去就不收回：删掉最大号后新建，绝不复用 ---
    # 若改用「存活行 max」分配号码，这里就会复用刚被删掉的号，
    # 后来者顶着前者的编号活 —— 静默张冠李戴，比「编号会变」危险得多。
    cp_id = cp["id"]
    st, first = api("POST", f"/checkpoints/{cp_id}/cases", {"name": f"{TEST_PREFIX}_a"})
    check("新建用例返回 201", st == 201, f"status={st}")
    code_first = first.get("code")
    purge_case(first["id"])

    st, second = api("POST", f"/checkpoints/{cp_id}/cases", {"name": f"{TEST_PREFIX}_b"})
    code_second = second.get("code")
    check(
        f"删掉 {code_first} 后新建拿到 {code_second}（号已发不收，不复用）",
        code_second is not None and num(code_second) > num(code_first),
        f"曾发出={code_first} 新发出={code_second}",
    )

    # --- 5. 复制：分配新号，原用例不动 ---
    src_id, src_code = ordered[0]
    st, dup = api("POST", f"/cases/{src_id}/duplicate")
    dup = dup if isinstance(dup, dict) else {}
    check("复制用例返回 201", st == 201, f"status={st}")
    check(
        f"复制体拿到新号（{dup.get('code')}）且与原号 {src_code} 不同",
        dup.get("code") and dup["code"] != src_code,
    )
    check(
        "复制后原用例编号未变",
        codes_of(main_req).get(src_id) == src_code,
        f"实际={codes_of(main_req).get(src_id)}",
    )

    # --- 6. 跨需求：继续同一条项目流水号，不重新从 0001 起 ---
    other_cp = first_checkpoint(other_req)
    st, cross = api("POST", f"/checkpoints/{other_cp['id']}/cases", {"name": f"{TEST_PREFIX}_c"})
    code_cross = cross.get("code") if isinstance(cross, dict) else None
    check(
        f"另一需求（{other_req}）新建拿到 {code_cross}，非 TC-0001 起的局部号",
        code_cross is not None and num(code_cross) > 100,
        f"实际={code_cross}",
    )

    # --- 7. 硬删除不留孤儿字段值 ---
    # 字段值表刻意没有 ORM 关系（不自动级联），若 purge 忘了清就会留下孤儿。
    # 而 SQLite 会复用被删的最大 id，新实体拿到同一个 id 就撞上旧孤儿：
    # 轻则唯一约束报错，重则静默读到上一条用例的值。
    st, orphan_case = api("POST", f"/checkpoints/{cp_id}/cases", {"name": f"{TEST_PREFIX}_orphan"})
    orphan_id = orphan_case["id"]
    st, fields_meta = api("GET", "/column-settings")
    remark_field = next(f for f in fields_meta["fields"] if f["key"] == "remark")
    api("PUT", f"/nodes/case/{orphan_id}/values", [{"fieldId": remark_field["id"], "value": "__orphan_probe__"}])

    con = sqlite3.connect(DB)
    before_orphan = con.execute(
        "SELECT COUNT(*) FROM node_field_values WHERE entity_type='case' AND entity_id=?",
        (orphan_id,),
    ).fetchone()[0]
    con.close()
    check("孤儿测试用例已写入字段值", before_orphan > 0, f"rows={before_orphan}")

    purge_case(orphan_id)
    con = sqlite3.connect(DB)
    after_orphan = con.execute(
        "SELECT COUNT(*) FROM node_field_values WHERE entity_type='case' AND entity_id=?",
        (orphan_id,),
    ).fetchone()[0]
    stale_orphans = con.execute(
        "SELECT COUNT(*) FROM node_field_values v WHERE "
        "(v.entity_type='case' AND v.entity_id NOT IN (SELECT id FROM cases)) OR "
        "(v.entity_type='checkpoint' AND v.entity_id NOT IN (SELECT id FROM checkpoints)) OR "
        "(v.entity_type='scene' AND v.entity_id NOT IN (SELECT id FROM scenes))"
    ).fetchone()[0]
    con.close()
    check("硬删除后该用例的字段值已一并清除", after_orphan == 0, f"残留={after_orphan}")
    check("全表无孤儿字段值", stale_orphans == 0, f"孤儿={stale_orphans}")

    # --- 8. 数据库层：唯一约束真的在拦 ---
    con = sqlite3.connect(DB)
    live_codes = codes_of(main_req)
    any_code = sorted(live_codes.values())[0]
    proj = con.execute("SELECT project_id FROM cases LIMIT 1").fetchone()[0]
    blocked, detail = False, ""
    try:
        # 列必须给全：上一次这里漏了 created_at，结果是因为 NOT NULL 失败，
        # 根本不是唯一索引在拦 —— 测试「通过」了但验的是别的东西（假阳性）。
        con.execute(
            "INSERT INTO cases (checkpoint_id, project_id, code, name, sort, revision, "
            "created_at, updated_at) VALUES (?,?,?,?,0,1,?,?)",
            (cp_id, proj, any_code, f"{TEST_PREFIX}_dup", "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
        con.commit()
        con.execute("DELETE FROM cases WHERE name = ?", (f"{TEST_PREFIX}_dup",))
        con.commit()
        detail = "竟然插入成功"
    except sqlite3.IntegrityError as e:
        blocked, detail = True, str(e)
    # 必须确认失败原因**确实是**唯一约束，而不是别的约束（否则又是假阳性）
    check(
        "唯一索引拦住了重复编号（数据库级保证）",
        blocked and "UNIQUE" in detail.upper(),
        detail,
    )
    con.close()

    # --- 清理并核对不留痕 ---
    # 用「基线 id 差集」而不是名字前缀：复制体的名字是「<真实名> (副本)」，
    # 前缀匹配不到，会留下一条挂着新号的孤儿。
    leftovers = sorted(all_case_ids(PROJECT_ID) - baseline_ids)
    removed = cleanup(leftovers)
    made_total = len(leftovers)
    final = codes_of(main_req)
    check(
        f"清理本次新造的 {made_total} 条用例后，用例集合回到基线",
        set(final.keys()) == set(base.keys()),
        f"多了={sorted(set(final) - set(base))} 少了={sorted(set(base) - set(final))}",
    )
    check("清理后编号与基线逐一相同", final == base, "" if final == base else "存在差异")
    check(
        "项目内无脚本残留用例",
        not (all_case_ids(PROJECT_ID) - baseline_ids),
        "",
    )

    con = sqlite3.connect(DB)
    seq = con.execute("SELECT case_seq FROM projects WHERE id=?", (PROJECT_ID,)).fetchone()[0]
    dupes = con.execute(
        "SELECT project_id, code, COUNT(*) c FROM cases GROUP BY project_id, code HAVING c>1"
    ).fetchall()
    con.close()
    check("全表无重复编号", not dupes, str(dupes))
    print(
        f"\n计数器 case_seq = {seq}（现存最大编号 {max(num(c) for c in final.values())}，"
        f"差额 {seq - max(num(c) for c in final.values())} 即「跳号」—— 这是稳定性的代价，不是缺陷）"
    )

    failed = [r for r in results if not r[1]]
    print("\n" + "=" * 64)
    print(f"结果：{len(results) - len(failed)}/{len(results)} 通过")
    for n, _, d in failed:
        print(f"  失败：{n} {d}")
    print("=" * 64)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
