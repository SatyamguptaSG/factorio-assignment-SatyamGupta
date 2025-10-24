#!/usr/bin/env python3
"""
verify_factory.py input.json output.json
- Checks conservation, raw caps, machine caps, non-negativity, and reported counts.
- For infeasible outputs, cross-checks against our solver's feasibility.
"""
import sys, json, math, pathlib

TOL = 1e-9

# import solver from factory
def load_solver():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "factory"))
    import importlib
    return importlib.import_module("main")

def eff_crafts_per_min(base_cpm: float, speed: float, time_s: float) -> float:
    return base_cpm * (1.0 + speed) * 60.0 / float(time_s)

def main():
    if len(sys.argv) != 3:
        print("usage: verify_factory.py input.json output.json", file=sys.stderr); sys.exit(2)
    inp = json.loads(pathlib.Path(sys.argv[1]).read_text())
    out = json.loads(pathlib.Path(sys.argv[2]).read_text())

    # Precompute helpers
    machines = inp["machines"]; recipes = inp["recipes"]
    modules = inp.get("modules", {}); limits = inp.get("limits", {})
    raw_caps = limits.get("raw_supply_per_min", {}); max_machines = limits.get("max_machines", {})
    target_item = inp["target"]["item"]; target_rate = float(inp["target"]["rate_per_min"])
    rnames = sorted(recipes.keys())
    r2m = {r: recipes[r]["machine"] for r in recipes}
    prod_by_m = {m: float(modules.get(m, {}).get("prod", 0.0)) for m in machines}
    eff = {}
    for r in rnames:
        m = r2m[r]
        eff[r] = eff_crafts_per_min(float(machines[m]["crafts_per_min"]), float(modules.get(m, {}).get("speed", 0.0)), float(recipes[r]["time_s"]))

    # Build item sets
    produced, consumed = set(), set()
    for r in rnames:
        produced |= set(recipes[r].get("out", {}).keys())
        consumed |= set(recipes[r].get("in",  {}).keys())
    intermediates = (produced & consumed) - set(raw_caps.keys()) - {target_item}

    errors = []

    if out["status"] == "ok":
        xmap = out["per_recipe_crafts_per_min"]
        # Non-negativity
        for r in rnames:
            if r not in xmap or xmap[r] < -1e-12:
                errors.append(f"negative or missing crafts for recipe {r}")

        # Conservation checks
        def net(item):
            s = 0.0
            for r in rnames:
                x = xmap.get(r, 0.0); m = r2m[r]
                prod = 1.0 + prod_by_m.get(m, 0.0)
                s += (recipes[r].get("out", {}).get(item, 0.0)*prod - recipes[r].get("in", {}).get(item, 0.0)) * x
            return s

        # Target exact
        if abs(net(target_item) - target_rate) > TOL:
            errors.append("target conservation mismatch")

        # Intermediates zero
        for it in sorted(intermediates):
            if abs(net(it)) > TOL:
                errors.append(f"intermediate leak for {it}")

        # Raw <= 0
        for raw, cap in sorted(raw_caps.items()):
            n = net(raw)
            if n > TOL: errors.append(f"raw {raw} has net production {n}")
            cons = max(0.0, -n)
            if cons - float(cap) > TOL: errors.append(f"raw {raw} consumption {cons} exceeds cap {cap}")

        # Machine caps
        mcounts = {m:0.0 for m in machines}
        for r in rnames:
            mcounts[r2m[r]] += xmap.get(r, 0.0) / eff[r]
        for m, cap in max_machines.items():
            if mcounts[m] - float(cap) > TOL:
                errors.append(f"machine {m} usage {mcounts[m]} exceeds cap {cap}")
        # Report matching
        rep = out.get("per_machine_counts", {})
        for m in mcounts:
            if abs(mcounts[m] - rep.get(m, 0.0)) > 1e-6:
                errors.append(f"reported per_machine_counts mismatch for {m}")

        # Raw report matching
        rep_raw = out.get("raw_consumption_per_min", {})
        for raw, cap in raw_caps.items():
            n = net(raw); cons = max(0.0, -n)
            if abs(rep_raw.get(raw, 0.0) - cons) > 1e-6:
                errors.append(f"reported raw consumption mismatch for {raw}")

    elif out["status"] == "infeasible":
        solver = load_solver()
        recomputed = solver.solve_factory(inp)
        if recomputed["status"] != "infeasible":
            errors.append("solver found feasible but output says infeasible")
        else:
            want = out.get("max_feasible_target_per_min", None)
            got = recomputed.get("max_feasible_target_per_min", None)
            if want is None or got is None or abs(float(want) - float(got)) > 1e-6 * max(1.0, float(got)):
                errors.append(f"max feasible mismatch: output={want}, solver={got}")

    else:
        errors.append("status must be 'ok' or 'infeasible'")

    if errors:
        print(json.dumps({"verified": False, "errors": errors}, indent=2))
        sys.exit(1)
    else:
        print(json.dumps({"verified": True}, indent=2))

if __name__ == "__main__":
    main()
