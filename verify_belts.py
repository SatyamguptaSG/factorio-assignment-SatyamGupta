#!/usr/bin/env python3
"""
verify_belts.py input.json output.json
- For 'ok': checks lower/upper bounds, node caps, and conservation.
- For 'infeasible': cross-checks with our solver's feasibility.
"""
import sys, json, pathlib
TOL = 1e-9

def load_solver():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "belts"))
    import importlib
    return importlib.import_module("main")

def main():
    if len(sys.argv) != 3:
        print("usage: verify_belts.py input.json output.json", file=sys.stderr); sys.exit(2)
    inp = json.loads(pathlib.Path(sys.argv[1]).read_text())
    out = json.loads(pathlib.Path(sys.argv[2]).read_text())

    edges = inp.get("edges", [])
    sources = {k: float(v) for k,v in inp.get("sources", {}).items()}
    sink = inp["sink"]
    node_caps = inp.get("node_caps", {})

    if out["status"] == "ok":
        flows = out["flows"]
        # Build flow map
        fmap = {}
        for f in flows:
            key = (f["from"], f["to"])
            fmap[key] = fmap.get(key, 0.0) + float(f["flow"])

        # Bounds check
        for e in edges:
            lo = float(e.get("lo", 0.0)); hi = float(e["hi"])
            f = fmap.get((e["from"], e["to"]), 0.0)
            if f + 1e-9 < lo or f - 1e-9 > hi:
                print(json.dumps({"verified": False, "errors":[f"edge {e['from']}->{e['to']} violates bounds lo={lo}, hi={hi}, f={f}"]}, indent=2)); sys.exit(1)

        # Conservation
        nodes = set()
        for e in edges: nodes.add(e["from"]); nodes.add(e["to"])
        nodes.update(sources.keys()); nodes.add(sink)

        inflow = {v:0.0 for v in nodes}
        outflow= {v:0.0 for v in nodes}
        for (u,v), f in fmap.items():
            inflow[v] += f; outflow[u] += f
        for s,val in sources.items():
            outflow[s] += 0.0; inflow[s] += 0.0
        total_supply = sum(sources.values())

        for v in nodes:
            supply = sources.get(v, 0.0)
            demand = total_supply if v==sink else 0.0
            if abs(inflow[v] + supply - (outflow[v] + demand)) > 1e-6:
                print(json.dumps({"verified": False, "errors":[f"conservation fails at {v}"]}, indent=2)); sys.exit(1)

        # Node caps
        for v, caps in node_caps.items():
            in_cap = caps.get("in_cap", float("inf"))
            out_cap= caps.get("out_cap", float("inf"))
            if inflow.get(v,0.0) - in_cap > 1e-6 or outflow.get(v,0.0) - out_cap > 1e-6:
                print(json.dumps({"verified": False, "errors":[f"node cap fails at {v}"]}, indent=2)); sys.exit(1)

        print(json.dumps({"verified": True}, indent=2))
        sys.exit(0)

    elif out["status"] == "infeasible":
        solver = load_solver()
        recomputed = solver.solve_belts(inp)
        if recomputed["status"] != "infeasible":
            print(json.dumps({"verified": False, "errors":["solver found feasible but output says infeasible"]}, indent=2)); sys.exit(1)
        else:
            print(json.dumps({"verified": True}, indent=2)); sys.exit(0)
    else:
        print(json.dumps({"verified": False, "errors":["status must be ok or infeasible"]}, indent=2)); sys.exit(1)

if __name__ == "__main__":
    main()
