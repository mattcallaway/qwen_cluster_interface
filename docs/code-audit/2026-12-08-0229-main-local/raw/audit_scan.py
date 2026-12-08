"""Read-only audit scanner. Produces raw/scan.json. Does not modify the repo."""
import ast, json, re, subprocess, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent / "scan.json"

files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
py = [f for f in files if f.endswith(".py")]
top = collections.Counter(f.split("/")[0] if "/" in f else "(root)" for f in files)
py_top = collections.Counter(f.split("/")[0] if "/" in f else "(root)" for f in py)

texts = {}
for f in files:
    p = ROOT / f
    if p.suffix.lower() in (".py", ".html", ".md", ".txt", ".yaml", ".yml", ".json", ".toml", ".ps1", ".cmd", ".bat", ".sh", ".js", ".css", ".sql", ".ini", ".cfg"):
        try:
            texts[f] = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
alltext = "\n".join(texts.values())

res = {"file_counts_by_top_dir": top, "py_counts_by_top_dir": py_top,
       "tracked_files": len(files), "tracked_py": len(py)}
loc = {}
long_funcs, bare_except, swallow, shell_true, evals, prints, todo = [], [], [], [], [], [], []
sql_fstr, routes, verify_false, parse_errors = [], [], [], []
defs = []  # (file, name, lineno, kind)
imports_unused = []
sec_hits = []

SEC_PAT = re.compile(r"(secret|password|token|api[_-]?key)\s*[:=]\s*[\"'][^\"']{6,}[\"']", re.I)

for f in py:
    src = texts.get(f, "")
    loc[f] = src.count("\n") + 1
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        parse_errors.append({"file": f, "line": e.lineno, "msg": str(e)})
        continue
    is_test = f.startswith("tests/") or "/tests/" in f
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ln = (node.end_lineno or node.lineno) - node.lineno + 1
            if ln >= 120 and not is_test:
                long_funcs.append({"file": f, "name": node.name, "line": node.lineno, "length": ln})
            decs = [ast.unparse(d) for d in node.decorator_list]
            for d in decs:
                m = re.match(r"(\w+)\.(get|post|put|delete|patch)\((.*)", d)
                if m and m.group(1) in ("router", "app"):
                    path = re.match(r"[\"']([^\"']*)[\"']", m.group(3))
                    routes.append({"file": f, "line": node.lineno, "method": m.group(2).upper(),
                                   "path": path.group(1) if path else "?", "handler": node.name})
            defs.append((f, node.name, node.lineno, "func", bool(decs)))
        elif isinstance(node, ast.ClassDef):
            defs.append((f, node.name, node.lineno, "class", bool(node.decorator_list)))
        elif isinstance(node, ast.ExceptHandler):
            body = node.body
            is_pass = len(body) == 1 and isinstance(body[0], (ast.Pass, ast.Continue))
            if node.type is None:
                bare_except.append({"file": f, "line": node.lineno})
            elif (isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")) and is_pass:
                swallow.append({"file": f, "line": node.lineno, "test": is_test})
            elif is_pass and node.type is not None:
                swallow.append({"file": f, "line": node.lineno, "test": is_test, "typed": ast.unparse(node.type)})
        elif isinstance(node, ast.Call):
            fn = ast.unparse(node.func)
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    shell_true.append({"file": f, "line": node.lineno, "call": fn})
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                    verify_false.append({"file": f, "line": node.lineno, "call": fn})
            if fn in ("eval", "exec", "pickle.loads", "pickle.load", "yaml.load", "marshal.loads"):
                evals.append({"file": f, "line": node.lineno, "call": fn, "test": is_test})
            if fn == "print" and not is_test and not f.startswith(("scripts/", "scratch/")):
                prints.append({"file": f, "line": node.lineno})
            if fn.endswith(".execute") and node.args and isinstance(node.args[0], ast.JoinedStr) and not is_test:
                sql_fstr.append({"file": f, "line": node.lineno})
    for i, line in enumerate(src.splitlines(), 1):
        if re.search(r"\b(TODO|FIXME|XXX|HACK)\b", line) and not f.startswith(("tests/",)):
            todo.append({"file": f, "line": i, "text": line.strip()[:140]})
        if SEC_PAT.search(line) and not is_test:
            sec_hits.append({"file": f, "line": i, "redacted": re.sub(r"([\"'])[^\"']{3,}([\"'])", r"\1***REDACTED***\2", line.strip())[:140]})

# Unreferenced definitions: name appears only at its def site(s) across all tracked text
ident_counts = collections.Counter(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", alltext))
def count_refs(name):
    return ident_counts.get(name, 0)

def_name_freq = collections.Counter(d[1] for d in defs)
unref = []
for f, name, ln, kind, decorated in defs:
    if f.startswith(("tests/", "scratch/")) or name.startswith("test_") or (name.startswith("__") and name.endswith("__")):
        continue
    if decorated:
        continue
    refs = count_refs(name)
    if refs <= def_name_freq[name]:
        unref.append({"file": f, "name": name, "line": ln, "kind": kind, "refs_total": refs})

res.update({
    "loc_top_20": sorted(loc.items(), key=lambda x: -x[1])[:20],
    "total_py_loc": sum(loc.values()),
    "first_party_py_loc_excluding_tests": sum(v for k, v in loc.items() if not k.startswith("tests/")),
    "parse_errors": parse_errors,
    "long_functions_ge_120": sorted(long_funcs, key=lambda x: -x["length"])[:40],
    "bare_except": bare_except,
    "swallowed_exceptions": swallow,
    "shell_true": shell_true, "verify_false": verify_false, "eval_exec_pickle": evals,
    "print_in_app": prints[:60], "print_in_app_count": len(prints),
    "sql_fstring_execute": sql_fstr,
    "todo_fixme": todo[:80], "todo_count": len(todo),
    "hardcoded_secret_like_redacted": sec_hits[:40],
    "routes": routes, "route_count": len(routes),
    "unreferenced_definitions_candidates": unref,
})
OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
print("scan ok", len(py), "py files;", len(routes), "routes;", len(unref), "unref candidates;", len(parse_errors), "parse errors")
