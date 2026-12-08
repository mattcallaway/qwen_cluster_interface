import os, sys, tempfile, json, io, zipfile
d = tempfile.mkdtemp(prefix="qc_repro_")
os.environ["QC_DATA_DIR"] = d
sys.path.insert(0, ".")
from app.database import init_db, get_db_connection
init_db()
out = {}
# REPRO 1: undefined Path in metrics._has_verified_metric_evidence
from app.services import metrics
conn = get_db_connection()
try:
    metrics._has_verified_metric_evidence(conn, "reports/q4.pdf")
    out["metrics_evidence_path_ref"] = "no error"
except Exception as e:
    out["metrics_evidence_path_ref"] = f"{type(e).__name__}: {e}"
conn.close()
# REPRO 2: FTS LIMIT-before-scope crowd-out in query_ingested_files_context
from app.services.orchestration import file_ingestion as fi
from app.services import projects as ps
pa = ps.create_project(name="A", owner="admin", objective="x")
pb = ps.create_project(name="B", owner="admin", objective="x")
for i in range(30):
    fi.ingest_uploaded_file(f"noise_{i}.txt", f"zebra quartz zebra quartz notes {i} ".encode()*5, project_id=pb["id"], bind_working_memory=False)
fi.ingest_uploaded_file("target.txt", b"The quartz tolerance is 0.5 mm in the spec.", project_id=pa["id"], bind_working_memory=False)
ctx = fi.query_ingested_files_context(project_id=pa["id"], query="quartz tolerance", char_budget=6000)
out["fts_scope_target_passage_found"] = "tolerance is 0.5 mm" in ctx["rendered_context"]
# REPRO 3: xlsx date cells surface as serial numbers
sheet = ('<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
 '<row r="1"><c r="A1" t="inlineStr"><is><t>when</t></is></c></row><row r="2"><c r="A2" s="1"><v>45292</v></c></row></sheetData></worksheet>')
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/worksheets/sheet1.xml", sheet)
    z.writestr("xl/styles.xml", '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/></numFmts><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="164"/></cellXfs></styleSheet>')
rec = fi.ingest_uploaded_file("dates.xlsx", buf.getvalue())
out["xlsx_date_cell_value"] = rec["tables"][0]["rows"][0]
# REPRO 4: orphan ingested_files after failed Work create (invalid workspace path)
from app.services.orchestration import work_mode as wm
c = get_db_connection(); before = c.execute("select count(*) from ingested_files").fetchone()[0]; c.close()
rec2 = fi.ingest_uploaded_file("orphan_candidate.csv", b"a,b\n1,2\n", bind_working_memory=False)
try:
    wm.create_work_session(title="t", objective="o", workspace_leases=[{"root_path": "C:/definitely/not/here"}], attached_file_ids=[rec2["id"]])
except Exception as e:
    out["work_create_failure"] = type(e).__name__
c = get_db_connection(); out["ingested_rows_with_no_project_or_session"] = c.execute("select count(*) from ingested_files where project_id is null and work_session_id is null").fetchone()[0]; c.close()
print(json.dumps(out, indent=1, default=str))
