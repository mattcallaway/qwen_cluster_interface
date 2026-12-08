import os, sys, tempfile, json
d = tempfile.mkdtemp(prefix="qc_orch_"); os.environ["QC_DATA_DIR"] = d; os.environ["QC_CONFIG_FILE"] = os.path.join(d, "e.env"); open(os.environ["QC_CONFIG_FILE"], "w").close()
os.environ["QC_SECRET_KEY"] = "test-secret-key-12345"
sys.path.insert(0, "."); sys.path.insert(0, "tests")
from app.config import ensure_directories; ensure_directories()
from app.database import init_db, get_db_connection; init_db()
from app.auth import ensure_default_admin; ensure_default_admin()
import test_orchestrator_units as T
import inspect
src = inspect.getsource(T.test_level1_requires_per_task_approval_then_completes)
print(src[:900])
