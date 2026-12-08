import ast, re, sys, json, subprocess, difflib, hashlib
from pathlib import Path
files = subprocess.check_output(["git","ls-files"], text=True).splitlines()
std = set(sys.stdlib_module_names)
req = {re.split(r"[<>=\[ ]", l.strip())[0].lower().replace("-", "_") for l in open("requirements.txt") if l.strip() and not l.startswith("#")}
alias = {"bs4":"beautifulsoup4","yaml":"pyyaml","dotenv":"python_dotenv","multipart":"python_multipart","pypdf":"pypdf","ddgs":"ddgs"}
local = {"app","qc_gpu_worker","vps_agent","worker","service","tests","scripts","scratch","audit_evidence","docs"}
imp = {}
for f in files:
    if not f.endswith(".py") or f.startswith(("tests/","docs/","scratch/","audit_evidence/")): continue
    try: t = ast.parse(Path(f).read_text(encoding="utf-8", errors="replace"))
    except Exception: continue
    for n in ast.walk(t):
        mods = []
        if isinstance(n, ast.Import): mods = [a.name.split(".")[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module: mods = [n.module.split(".")[0]]
        for m in mods:
            if m in std or m in local: continue
            imp.setdefault(m, set()).add(f)
print("THIRD-PARTY IMPORTS (first-party non-test):")
for m, fs in sorted(imp.items()):
    key = alias.get(m, m).lower().replace("-", "_")
    declared = key in req
    print(f"  {m:20} declared={declared!s:5} files={len(fs)} e.g. {sorted(fs)[0]}")
print("declared but never imported:", sorted(r for r in req if r not in {alias.get(m,m).lower().replace('-','_') for m in imp} and r not in ("pytest","python_multipart","uvicorn","pyyaml","xlrd")))
# routers registered vs route files
main = Path("app/main.py").read_text(encoding="utf-8")
rf = sorted(Path(f).stem for f in files if f.startswith("app/routes/") and f.endswith(".py") and not f.endswith("__init__.py"))
print("route files not included in main:", [r for r in rf if f"{r}.router" not in main])
# templates unreferenced
tpl = [f for f in files if f.startswith("app/templates/") and f.endswith(".html")]
alltxt = "\n".join(Path(f).read_text(encoding="utf-8", errors="replace") for f in files if f.endswith((".py",".html")))
unref_t = [t for t in tpl if t.replace("app/templates/","") not in alltxt and not t.endswith("base.html")]
print("templates with no string reference:", unref_t)
# duplicate modules between vps_agent/research_runtime and app/services/research
pairs = []
for f in files:
    if f.startswith("vps_agent/research_runtime/") and f.endswith(".py"):
        g = "app/services/research/" + Path(f).name
        if g in files:
            a = Path(f).read_text(encoding="utf-8", errors="replace"); b = Path(g).read_text(encoding="utf-8", errors="replace")
            pairs.append((f, g, round(difflib.SequenceMatcher(None, a, b, autojunk=False).quick_ratio(), 3), hashlib.sha256(a.encode()).hexdigest()==hashlib.sha256(b.encode()).hexdigest()))
print("vps_agent/research_runtime vs app/services/research:", pairs)
# CI / meta
print("CI workflows:", [f for f in files if f.startswith(".github/")] or "NONE")
print("lockfile/pyproject:", [f for f in files if f in ("pyproject.toml","requirements.lock","poetry.lock","Pipfile.lock","setup.cfg","pytest.ini","tox.ini","conftest.py","tests/conftest.py","Dockerfile")])
print("README:", [f for f in files if f.lower().startswith("readme")])
# root-level clutter
print("tracked root .py:", [f for f in files if "/" not in f and f.endswith(".py")][:60], "count", len([f for f in files if '/' not in f and f.endswith('.py')]))
print("tracked .db/.sqlite/.env/.pem/.key:", [f for f in files if re.search(r"\.(db|sqlite3?|env|pem|key|pfx)$", f)])
big = []
for f in files:
    p = Path(f)
    if p.exists() and p.stat().st_size > 1_000_000: big.append((f, p.stat().st_size))
print("tracked files >1MB:", big)
