import json, urllib.request, urllib.error, time
from pathlib import Path

BASE = "http://127.0.0.1:8000"

def req(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if body is not None:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw) if raw else None
        except Exception:
            payload = raw
        return e.code, payload

suffix = str(int(time.time()) % 100000)
_, projects = req("GET", "/projects")
proj = projects[0]
_, reqs = req("GET", f"/projects/{proj['id']}/requirements")
r = reqs[0]

_, cases = req("GET", f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print("cases_total", cases.get("total"))
print("codes", [i.get("code") for i in cases.get("items", [])])

st, scene = req("POST", f"/requirements/{r['id']}/scenes", {"name": f"v03场景{suffix}"})
print("scene", st, scene)
st, cp = req("POST", f"/scenes/{scene['id']}/checkpoints", {"name": f"v03点{suffix}"})
print("cp", st, cp.get("id") if isinstance(cp, dict) else cp)
st, case = req("POST", f"/checkpoints/{cp['id']}/cases", {"name": f"v03用例{suffix}"})
print("case_create", st, {k: case.get(k) for k in ("id", "code", "name")} if isinstance(case, dict) else case)
if isinstance(case, dict):
    st2, patched = req("PATCH", f"/cases/{case['id']}", {"code": "HACK-999", "name": case["name"]})
    print("patch_case_code", st2, {k: patched.get(k) for k in ("id", "code", "name")} if isinstance(patched, dict) else patched)
    assert isinstance(patched, dict)
    assert patched.get("code") == case.get("code") and patched.get("code") != "HACK-999"
    print("case_code_readonly PASS")

# create fresh api
st, api = req("POST", "/apis", {"name": f"验收接口{suffix}", "method": "GET", "path": f"/x{suffix}"})
print("create_api", st, api if not isinstance(api, dict) else api.get("id"))
aid = api["id"] if isinstance(api, dict) else None
st, detail = req("GET", f"/apis/{aid}")
print("api_detail", st, "refCount" in (detail or {}), detail.get("refCount") if isinstance(detail, dict) else detail)
st, patched_api = req("PATCH", f"/apis/{aid}", {"description": "edited"})
print("api_patch", st, patched_api.get("description") if isinstance(patched_api, dict) else patched_api)

cid = case["id"]
st, link = req("POST", f"/cases/{cid}/apis", {"apiId": aid})
print("link", st)
st, linked = req("GET", f"/apis/{aid}/cases")
print("api_cases", st, linked if not isinstance(linked, list) else [x.get("id") for x in linked])
st, del1 = req("DELETE", f"/apis/{aid}")
print("delete_while_ref", st, del1)
assert st == 409, st
print("delete_blocked PASS")
st, un = req("POST", f"/apis/{aid}/unlink", {"caseIds": [cid]})
print("unlink", st, un)
st, linked2 = req("GET", f"/apis/{aid}/cases")
print("api_cases_after", st, linked2 if not isinstance(linked2, list) else len(linked2))
st, del2 = req("DELETE", f"/apis/{aid}")
print("delete_after_unlink", st)
assert st in (200, 204) or st == 200
print("delete_ok PASS")

# db objects same pattern briefly
st, dbo = req("POST", "/db-objects", {"name": f"验收库表{suffix}", "db_name": "d", "table_name": f"t{suffix}"})
print("create_db", st, dbo.get("id") if isinstance(dbo, dict) else dbo)
did = dbo["id"]
st, _ = req("POST", f"/cases/{cid}/db-objects", {"dbObjectId": did})
print("db_link", st)
st, ddel = req("DELETE", f"/db-objects/{did}")
print("db_delete_while_ref", st)
assert st == 409
st, _ = req("POST", f"/db-objects/{did}/unlink", {"caseIds": [cid]})
st, ddel2 = req("DELETE", f"/db-objects/{did}")
print("db_delete_after_unlink", st)

print("===FE_COPY_SELECT===")
text = Path(r"F:\test_projects\frontend\src\components\CaseTable.tsx").read_text(encoding="utf-8")
print("showCopy=!isSelect", "showCopy={!isSelect}" in text)
print("ALL_CORE_API PASS")
