#!/usr/bin/env python3
"""
Factory Steady State — JSON-in/JSON-out CLI (Python only).
- Deterministic two‑phase simplex (Bland’s rule).
- Modules (speed/prod) per machine type.
- Cycles, byproducts, raw caps, machine caps.
"""
from __future__ import annotations
import sys, json, math
from typing import List, Tuple

# Small constants
TOL = 1e-9
PIV_EPS = 1e-12
PHASE1_EPS = 1e-7
EPS_TIE = 1e-9  # tiny tie-break on recipe index for determinism

class SimplexResult:
    def __init__(self, status: str, x=None, obj=None):
        self.status, self.x, self.obj = status, x, obj

class Simplex:
    """Two‑phase simplex for: min c^T x  s.t.  A_eq x=b,  A_ub x<=b,  x>=0 (deterministic)."""
    def __init__(self, c, A_eq, b_eq, A_ub, b_ub):
        self.c = [float(v) for v in c]
        self.A_eq = [[float(x) for x in row] for row in A_eq]
        self.b_eq = [float(v) for v in b_eq]
        self.A_ub = [[float(x) for x in row] for row in A_ub]
        self.b_ub = [float(v) for v in b_ub]

    def solve(self) -> SimplexResult:
        tableau, basis, n = self._build_standard()
        obj1 = self._phase1_objective(tableau, basis)
        res = self._iterate(tableau, obj1, basis)
        if res is None: return SimplexResult("infeasible")
        tableau, obj1, basis = res
        if obj1[-1] > PHASE1_EPS: return SimplexResult("infeasible")
        tableau, basis = self._strip_artificials(tableau, basis, n)
        obj2 = self._phase2_objective(tableau, basis, n)
        res2 = self._iterate(tableau, obj2, basis)
        if res2 is None: return SimplexResult("infeasible")
        tableau, obj2, basis = res2
        x = [0.0]*n
        for r,b in enumerate(basis):
            if b < n: x[b] = tableau[r][-1]
        return SimplexResult("optimal", x=x, obj=obj2[-1])

    # Build standard form with slacks/surplus + artificials
    def _build_standard(self):
        n = len(self.c)
        rows, basis = [], []
        slack_cols, surplus_cols, art_cols = [], [], []

        def add_row(coeffs, rhs, bidx):
            rows.append([coeffs, rhs]); basis.append(bidx)

        # <= constraints → slack
        for row, b in zip(self.A_ub, self.b_ub):
            if b >= -PIV_EPS:
                slack_idx = n + len(slack_cols)
                coeffs = list(row) + [0.0]*len(slack_cols) + [1.0] + [0.0]*len(surplus_cols) + [0.0]*len(art_cols)
                slack_cols.append(slack_idx)
                add_row(coeffs, b, slack_idx)
            else:
                # Flip sign to '≥', then add surplus and artificial
                row_neg = [-v for v in row]; bpos = -b
                surplus_idx = n + len(slack_cols) + len(surplus_cols)
                coeffs = row_neg + [0.0]*len(slack_cols) + [0.0]*len(surplus_cols) + [-1.0]
                surplus_cols.append(surplus_idx)
                art_idx = n + len(slack_cols) + len(surplus_cols) + len(art_cols)
                coeffs += [0.0]*len(art_cols) + [1.0]
                art_cols.append(art_idx)
                add_row(coeffs, bpos, art_idx)

        # = constraints → artificial
        for row, b in zip(self.A_eq, self.b_eq):
            if b < -PIV_EPS: row = [-v for v in row]; b = -b
            coeffs = list(row) + [0.0]*len(slack_cols) + [0.0]*len(surplus_cols)
            art_idx = n + len(slack_cols) + len(surplus_cols) + len(art_cols)
            coeffs += [0.0]*len(art_cols) + [1.0]
            art_cols.append(art_idx)
            add_row(coeffs, b, art_idx)

        total_vars = n + len(slack_cols) + len(surplus_cols) + len(art_cols)
        tableau = []
        for coeffs, rhs in rows:
            row = coeffs + [0.0]*(total_vars - len(coeffs)) + [rhs]
            tableau.append(row)
        return tableau, basis, n

    # Phase I objective: sum of artificials adjusted for the current basis
    def _phase1_objective(self, tableau, basis):
        num_cols = len(tableau[0]) - 1
        num_art = num_cols - len(self.c)
        obj = [0.0]*(num_cols - num_art) + [1.0]*num_art + [0.0]
        for r, b in enumerate(basis):
            if obj[b] != 0.0:
                cb = obj[b]
                for j in range(num_cols+1):
                    obj[j] -= cb * tableau[r][j]
        return obj

    # Remove artificial columns and pivot them out if basic
    def _strip_artificials(self, tableau, basis, n):
        num_cols = len(tableau[0]) - 1
        num_art = num_cols - n
        for r in range(len(tableau)):
            del tableau[r][num_cols - num_art : num_cols]
        new_num_cols = len(tableau[0]) - 1
        for i,b in enumerate(list(basis)):
            if b >= new_num_cols:
                piv = next((j for j in range(new_num_cols) if abs(tableau[i][j]) > PIV_EPS), None)
                if piv is not None:
                    tableau, basis = self._pivot(tableau, basis, i, piv)
        return tableau, basis

    # Phase II objective from original c
    def _phase2_objective(self, tableau, basis, n):
        num_cols = len(tableau[0]) - 1
        obj = list(self.c) + [0.0]*(num_cols - len(self.c)) + [0.0]
        for r, b in enumerate(basis):
            cb = obj[b]
            if abs(cb) > PIV_EPS:
                for j in range(num_cols+1):
                    obj[j] -= cb * tableau[r][j]
        return obj

    # Iterate simplex with Bland's rule
    def _iterate(self, tableau, obj_row, basis):
        num_vars = len(tableau[0]) - 1
        while True:
            entering = next((j for j in range(num_vars) if obj_row[j] < -PIV_EPS), None)
            if entering is None: return tableau, obj_row, basis
            leaving, best = None, None
            for i in range(len(tableau)):
                a = tableau[i][entering]
                if a > PIV_EPS:
                    ratio = tableau[i][-1] / a
                    if ratio < -PIV_EPS: continue
                    if (best is None) or (ratio < best - PIV_EPS) or (abs(ratio-best) <= PIV_EPS and basis[i] < basis[leaving]):
                        best, leaving = ratio, i
            if leaving is None: return None
            tableau, basis = self._pivot(tableau, basis, leaving, entering)
            factor = obj_row[entering]
            if abs(factor) > PIV_EPS:
                for j in range(num_vars+1):
                    obj_row[j] -= factor * tableau[leaving][j]

    # Pivot (row,col) into basis
    @staticmethod
    def _pivot(tableau, basis, row, col):
        num_cols = len(tableau[0])
        inv = 1.0 / tableau[row][col]
        for j in range(num_cols): tableau[row][j] *= inv
        for i in range(len(tableau)):
            if i == row: continue
            factor = tableau[i][col]
            if abs(factor) > PIV_EPS:
                for j in range(num_cols):
                    tableau[i][j] -= factor * tableau[row][j]
        basis[row] = col
        return tableau, basis

# Effective crafts/min with modules
def eff_crafts_per_min(base_cpm: float, speed: float, time_s: float) -> float:
    return base_cpm * (1.0 + speed) * 60.0 / float(time_s)

# Build LP for a given target rate
def build_lp(inp: dict, target_rate: float):
    machines = inp["machines"]; recipes = inp["recipes"]
    modules = inp.get("modules", {}); limits = inp.get("limits", {})
    raw_caps = limits.get("raw_supply_per_min", {})
    max_machines = limits.get("max_machines", {})
    target_item = inp["target"]["item"]

    recipe_names = sorted(recipes.keys())
    machine_names = sorted(machines.keys())
    r2m = {r: recipes[r]["machine"] for r in recipes}

    # Precompute effective rates per recipe
    eff = {}
    for r in recipe_names:
        m = r2m[r]
        base_cpm = float(machines[m]["crafts_per_min"])
        speed = float(modules.get(m, {}).get("speed", 0.0))
        eff[r] = eff_crafts_per_min(base_cpm, speed, float(recipes[r]["time_s"]))

    # Productivity per machine type (outputs only)
    prod_by_m = {m: float(modules.get(m, {}).get("prod", 0.0)) for m in machines}

    # Collect item roles
    produced, consumed = set(), set()
    for r in recipe_names:
        produced |= {k for k,v in recipes[r].get("out", {}).items() if v}
        consumed |= {k for k,v in recipes[r].get("in", {}).items() if v}
    raw_items = set(raw_caps.keys())
    intermediates = (produced & consumed) - raw_items - {target_item}

    # Net coefficient for an item in each recipe
    def net(item: str):
        row = []
        for r in recipe_names:
            m = r2m[r]; prod = 1.0 + prod_by_m.get(m, 0.0)
            outv = float(recipes[r].get("out", {}).get(item, 0.0))
            inv  = float(recipes[r].get("in",  {}).get(item, 0.0))
            row.append(outv*prod - inv)
        return row

    A_eq, b_eq, A_ub, b_ub = [], [], [], []
    for it in sorted(intermediates):
        A_eq.append(net(it)); b_eq.append(0.0)           # intermediates balance
    A_eq.append(net(target_item)); b_eq.append(float(target_rate))  # target exact

    for it in sorted(raw_items):
        nc = net(it)
        A_ub.append(nc);               b_ub.append(0.0)                # net <= 0
        A_ub.append([-v for v in nc]); b_ub.append(float(raw_caps[it]))# -net <= cap

    for m in machine_names:
        cap = float(max_machines.get(m, float('inf')))
        if math.isfinite(cap):
            row = [0.0]*len(recipe_names)
            for j,r in enumerate(recipe_names):
                if r2m[r]==m: row[j] = 1.0/eff[r]
            A_ub.append(row); b_ub.append(cap)            # machine cap

    c = [(1.0/eff[r]) + EPS_TIE*(i+1) for i,r in enumerate(recipe_names)]  # minimize machines
    meta = (recipe_names, machine_names, r2m, eff, prod_by_m)
    return c, A_eq, b_eq, A_ub, b_ub, meta

# Try solve at a fixed target rate
def try_rate(inp, rate):
    c, A_eq, b_eq, A_ub, b_ub, meta = build_lp(inp, rate)
    res = Simplex(c, A_eq, b_eq, A_ub, b_ub).solve()
    return res, meta

# Assemble success JSON
def assemble_ok(inp, x: List[float], meta):
    recipe_names, machine_names, r2m, eff, prod_by_m = meta
    per_recipe = {r: float(x[i]) for i,r in enumerate(recipe_names)}
    per_machine = {m: 0.0 for m in machine_names}
    for r, xr in per_recipe.items():
        per_machine[r2m[r]] += xr / eff[r]
    raw_caps = inp.get("limits", {}).get("raw_supply_per_min", {})
    raw_use = {}
    for raw in sorted(raw_caps.keys()):
        net = 0.0
        for i,r in enumerate(recipe_names):
            m = r2m[r]; prod = 1.0 + prod_by_m.get(m, 0.0)
            outv = float(inp["recipes"][r].get("out", {}).get(raw, 0.0))
            inv  = float(inp["recipes"][r].get("in",  {}).get(raw, 0.0))
            net += (outv*prod - inv) * x[i]
        raw_use[raw] = max(0.0, -net)
    return {"status":"ok","per_recipe_crafts_per_min":per_recipe,"per_machine_counts":per_machine,"raw_consumption_per_min":raw_use}

# Assemble infeasible JSON
def assemble_infeasible(inp, best_rate: float, x: List[float] | None, meta):
    recipe_names, machine_names, r2m, eff, prod_by_m = meta
    hints = []
    if x is not None:
        per_machine = {m: 0.0 for m in machine_names}
        for i,r in enumerate(recipe_names):
            per_machine[r2m[r]] += x[i] / eff[r]
        max_mach = inp.get("limits", {}).get("max_machines", {})
        for m in machine_names:
            cap = float(max_mach.get(m, float('inf')))
            if math.isfinite(cap) and per_machine[m] >= cap - 1e-8:
                hints.append(f"{m} cap")
        raw_caps = inp.get("limits", {}).get("raw_supply_per_min", {})
        for raw, cap in sorted(raw_caps.items()):
            net = 0.0
            for i,r in enumerate(recipe_names):
                m = r2m[r]; prod = 1.0 + prod_by_m.get(m, 0.0)
                outv = float(inp["recipes"][r].get("out", {}).get(raw, 0.0))
                inv  = float(inp["recipes"][r].get("in",  {}).get(raw, 0.0))
                net += (outv*prod - inv) * x[i]
            if max(0.0, -net) >= float(cap) - 1e-8:
                hints.append(f"{raw} supply")
    return {"status":"infeasible","max_feasible_target_per_min":float(best_rate),"bottleneck_hint":sorted(list(dict.fromkeys(hints)))}

# Solve end-to-end (try target, else binary search max feasible)
def solve_factory(inp: dict):
    target = float(inp["target"]["rate_per_min"])
    res, meta = try_rate(inp, target)
    if res.status == "optimal": return assemble_ok(inp, res.x, meta)
    lo, hi = 0.0, target
    best = (0.0, None, meta)
    for _ in range(30):
        mid = (lo+hi)/2.0
        r, m = try_rate(inp, mid)
        if r.status == "optimal": lo = mid; best = (mid, r.x, m)
        else: hi = mid
    br, bx, bm = best
    return assemble_infeasible(inp, br, bx, bm)

def main():
    data = json.load(sys.stdin)
    out = solve_factory(data)
    sys.stdout.write(json.dumps(out, separators=(",", ":"), sort_keys=False))

if __name__ == "__main__":
    main()
