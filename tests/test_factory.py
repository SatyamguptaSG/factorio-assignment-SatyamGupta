import json, subprocess, os, pathlib

FACTORY_CMD = os.environ.get("FACTORY_CMD", "python factory/main.py")

def run_factory(payload: dict) -> dict:
    p = subprocess.Popen(FACTORY_CMD.split(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(pathlib.Path(__file__).resolve().parents[1]))
    out, err = p.communicate(input=json.dumps(payload).encode("utf-8"), timeout=10)
    assert err in (b"", None), f"Factory printed to stderr: {err!r}"
    return json.loads(out.decode("utf-8"))

def test_simple_chain_feasible():
    payload = {
        "machines": {"assembler": {"crafts_per_min": 1.0}},
        "recipes": {"make_T": {"machine":"assembler","time_s":60.0,"in":{"A":1},"out":{"T":1}}},
        "limits": {"raw_supply_per_min": {"A": 1000}, "max_machines": {"assembler": 1000}},
        "target": {"item": "T", "rate_per_min": 10.0}
    }
    res = run_factory(payload)
    assert res["status"] == "ok"
    assert abs(res["per_recipe_crafts_per_min"]["make_T"] - 10.0) < 1e-6
    assert abs(res["per_machine_counts"]["assembler"] - 10.0) < 1e-6
    assert abs(res["raw_consumption_per_min"]["A"] - 10.0) < 1e-6

def test_infeasible_due_to_machine_cap():
    payload = {
        "machines": {"assembler": {"crafts_per_min": 1.0}},
        "recipes": {"make_T": {"machine":"assembler","time_s":60.0,"in":{"A":1},"out":{"T":1}}},
        "limits": {"raw_supply_per_min": {"A": 1000}, "max_machines": {"assembler": 5}},
        "target": {"item": "T", "rate_per_min": 10.0}
    }
    res = run_factory(payload)
    assert res["status"] == "infeasible"
    assert res["max_feasible_target_per_min"] <= 5.0 + 1e-6
    assert any("assembler cap" in h for h in res["bottleneck_hint"])
