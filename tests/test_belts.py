import json, subprocess, os, pathlib

BELTS_CMD = os.environ.get("BELTS_CMD", "python belts/main.py")

def run_belts(payload: dict) -> dict:
    p = subprocess.Popen(BELTS_CMD.split(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(pathlib.Path(__file__).resolve().parents[1]))
    out, err = p.communicate(input=json.dumps(payload).encode("utf-8"), timeout=10)
    assert err in (b"", None), f"Belts printed to stderr: {err!r}"
    return json.loads(out.decode("utf-8"))

def test_feasible_flow_with_bounds_and_caps():
    payload = {
        "edges": [
            {"from":"s1","to":"a","lo":0,"hi":1000},
            {"from":"a","to":"b","lo":0,"hi":900},
            {"from":"b","to":"sink","lo":0,"hi":900},
            {"from":"s2","to":"a","lo":0,"hi":600},
            {"from":"a","to":"c","lo":0,"hi":600},
            {"from":"c","to":"sink","lo":0,"hi":600}
        ],
        "sources": {"s1":900, "s2":600},
        "sink": "sink",
        "node_caps": {"a": {"out_cap": 2000}}
    }
    res = run_belts(payload)
    assert res["status"] == "ok"
    assert abs(res["max_flow_per_min"] - 1500) < 1e-6

def test_infeasible_due_to_sink_edge():
    payload = {
        "edges": [
            {"from":"s1","to":"a","lo":0,"hi":800},
            {"from":"a","to":"sink","lo":0,"hi":700}
        ],
        "sources": {"s1":800},
        "sink": "sink"
    }
    res = run_belts(payload)
    assert res["status"] == "infeasible"
    assert res["deficit"]["demand_balance"] >= 100 - 1e-6
