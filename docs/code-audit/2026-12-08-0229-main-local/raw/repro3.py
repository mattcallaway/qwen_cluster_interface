import json, collections, sys, os, tempfile
b = json.load(open("docs/code-audit/2026-12-08-0229-main-local/raw/bandit.json", encoding="utf-8-sig"))
for i in b["results"]:
    if i["test_id"] in ("B314","B310","B104","B615","B108","B601"):
        print(i["test_id"], i["filename"].split("qwen-collective\\")[-1], i["line_number"], i["issue_text"][:70])
s = json.load(open("docs/code-audit/2026-12-08-0229-main-local/raw/scan.json"))
c = collections.Counter(x["file"] for x in s["swallowed_exceptions"] if not x["test"])
print("TOP SWALLOW FILES", c.most_common(10))
d = tempfile.mkdtemp(prefix="qc_repro3_"); os.environ["QC_DATA_DIR"] = d; sys.path.insert(0, ".")
from app.database import init_db; init_db()
from app.services.orchestration import file_ingestion as fi
rows = "id,amount\n" + "\n".join(f"{i},1.00" for i in range(3000))
rec = fi.ingest_uploaded_file("big.csv", rows.encode(), bind_working_memory=False)
t = rec["tables"][0]
print("TRUNCATION REPRO: uploaded_rows=3000 stored_row_count=", t["row_count"], "sum=", t["numeric_summary"]["amount"]["sum"], "truncation_flag_present=", any("trunc" in k.lower() for k in list(rec.keys()) + list(rec["metadata"].keys()) + list(t.keys())))
