import os, sys, tempfile, json
d = tempfile.mkdtemp(prefix="qc_repro2_"); os.environ["QC_DATA_DIR"] = d; sys.path.insert(0, ".")
from app.database import init_db; init_db()
from app.services.orchestration import file_ingestion as fi
from app.services import projects as ps
pa = ps.create_project(name="A", owner="admin", objective="x"); pb = ps.create_project(name="B", owner="admin", objective="x")
for i in range(60):
    fi.ingest_uploaded_file(f"noise_{i}.txt", ("quartz tolerance quartz tolerance quartz tolerance " * 20).encode(), project_id=pb["id"], bind_working_memory=False)
fi.ingest_uploaded_file("target.txt", b"The quartz tolerance is 0.5 mm in the spec. " + b"filler words here " * 40, project_id=pa["id"], bind_working_memory=False)
ctx = fi.query_ingested_files_context(project_id=pa["id"], query="quartz tolerance", char_budget=6000)
print(json.dumps({"target_passage_in_ranked_excerpts": "[File: target.txt" in ctx["rendered_context"].split("Relevant Extracted Passages")[-1] if "Relevant Extracted Passages" in ctx["rendered_context"] else False, "fell_back_to_leading_sections": "Relevant Extracted Passages" in ctx["rendered_context"]}))
