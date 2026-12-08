import json, ast, subprocess, re, collections, sys
from pathlib import Path
s = json.load(open(sys.argv[1] + "/scan.json"))
print("tracked", s["tracked_files"], "py", s["tracked_py"], "py LOC", s["total_py_loc"], "non-test LOC", s["first_party_py_loc_excluding_tests"])
print("top dirs", dict(s["file_counts_by_top_dir"]))
print("py dirs", dict(s["py_counts_by_top_dir"]))
print("LOC top", [(a.split('/')[-1], b) for a,b in s["loc_top_20"][:12]])
print("long funcs", [(f["file"].split('/')[-1], f["name"], f["length"]) for f in s["long_functions_ge_120"][:12]])
print("bare_except", len(s["bare_except"]), "swallowed", len(s["swallowed_exceptions"]), "(non-test:", sum(1 for x in s["swallowed_exceptions"] if not x["test"]), ")")
print("shell_true", s["shell_true"], "verify_false", s["verify_false"], "eval", [(e["file"], e["line"], e["call"]) for e in s["eval_exec_pickle"] if not e["test"]])
print("sql f-string execute", len(s["sql_fstring_execute"]), "prints in app", s["print_in_app_count"], "todo", s["todo_count"])
print("secret-like", [(h["file"], h["line"], h["redacted"][:90]) for h in s["hardcoded_secret_like_redacted"][:12]])
print("UNREF candidates:")
for u in s["unreferenced_definitions_candidates"]: print("  ", u["file"], u["line"], u["kind"], u["name"], u["refs_total"])
# route auth coverage
routes = s["routes"]
by_file = collections.defaultdict(list)
for r in routes: by_file[r["file"]].append(r)
unauth = []
for f, rs in by_file.items():
    src = Path(f).read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(src)
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for r in rs:
        n = funcs.get(r["handler"])
        seg = ast.get_source_segment(src, n) or ""
        has_auth = any(k in seg for k in ("_auth(", "get_current_user", "require_", "verify_session", "Depends(", "_require", "authenticate", "worker_auth", "verify_worker", "get_admin"))
        has_csrf = ("verify_csrf" in seg) or ("_auth(request, True" in seg)
        if not has_auth: unauth.append((r["method"], r["path"], f, r["line"], r["handler"]))
print("routes", len(routes), "handlers w/o obvious auth call:", len(unauth))
for u in unauth: print("  UNAUTH?", u)
mut_nocsrf = []
for f, rs in by_file.items():
    src = Path(f).read_text(encoding="utf-8", errors="replace"); tree = ast.parse(src)
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for r in rs:
        if r["method"] in ("POST","PUT","DELETE","PATCH"):
            seg = ast.get_source_segment(src, funcs[r["handler"]]) or ""
            if not any(k in seg for k in ("verify_csrf", "_auth(request, True", "_auth(request,True", "verify_worker", "worker_auth", "Authorization", "_body(")):
                mut_nocsrf.append((r["method"], r["path"], f, r["line"]))
print("mutating routes w/o obvious csrf/token indicator:", len(mut_nocsrf))
for m in mut_nocsrf[:40]: print("  NOCSRF?", m)
