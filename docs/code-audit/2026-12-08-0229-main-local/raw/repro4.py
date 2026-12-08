import os, sys, tempfile, json
d = tempfile.mkdtemp(prefix="qc_repro4_"); os.environ["QC_DATA_DIR"] = d; sys.path.insert(0, ".")
from app.database import init_db; init_db()
from app.services.orchestration import file_ingestion as fi
from app.services import projects as ps, context_packet as cp
p = ps.create_project(name="XSS probe", owner="admin", objective="x")
evil = b'<img src=x onerror=alert(document.domain)>,amount\nA,10\nB,20\n'
fi.ingest_uploaded_file("budget.csv", evil, project_id=p["id"])
pkt = cp.build_project_context_packet(project_id=p["id"], user_instruction="summarize the budget", token_budget=4000)
sec = [s for s in pkt["sections"] if s["name"] == "Uploaded Files & Datasets"][0]
preview = sec["content"][:300]   # exactly what app/routes/chat.py:386 sends to the browser
print(json.dumps({"raw_html_tag_in_first_300_chars_sent_to_innerHTML": "<img src=x onerror=" in preview, "preview_head": preview[:260]}, indent=1))
