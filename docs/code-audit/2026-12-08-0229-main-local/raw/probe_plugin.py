import pytest, json
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    if rep.when == "call" and rep.failed:
        from app.database import get_db_connection
        c = get_db_connection()
        try:
            print("\n=== PROBE: runs")
            for r in c.execute("select id,state,block_reason,planning_error from orchestration_runs order by created_at desc limit 3"):
                print(dict(r))
            print("=== PROBE: tasks")
            for r in c.execute("select plan_key,state,failure_class,substr(last_error,1,220) as err from orchestration_tasks order by updated_at desc limit 8"):
                print(dict(r))
            print("=== PROBE: last events")
            for r in c.execute("select event_type,new_state,substr(reason,1,200) as reason from orchestration_events order by id desc limit 8"):
                print(dict(r))
        finally:
            c.close()
