#!/usr/bin/env python3
"""
Belts with Bounds & Node Caps — JSON-in/JSON-out CLI (Python only).
- Lower bounds via standard transform.
- Node caps via node-splitting.
- Multiple sources, single sink.
"""
from __future__ import annotations
import sys, json
from collections import deque, defaultdict
from typing import Dict, List, Tuple, Set

TOL = 1e-9
RES_EPS = 1e-12

class Edge:
    __slots__ = ("to","rev","cap","flow","is_real","name","lo","hi")
    def __init__(self, to:int, rev:int, cap:float, is_real:bool=False, name:str="", lo:float=0.0, hi:float=0.0):
        self.to, self.rev, self.cap = to, rev, cap
        self.flow = 0.0
        self.is_real = is_real
        self.name = name
        self.lo, self.hi = lo, hi

class Dinic:
    def __init__(self, n:int):
        self.n = n
        self.g: List[List[Edge]] = [[] for _ in range(n)]
        self.level = [0]*n
        self.it = [0]*n

    def add_edge(self, u:int, v:int, cap:float, *, is_real=False, name="", lo=0.0, hi=0.0) -> int:
        a = Edge(v, len(self.g[v]), cap, is_real, name, lo, hi)
        b = Edge(u, len(self.g[u]), 0.0)
        self.g[u].append(a); self.g[v].append(b)
        return len(self.g[u]) - 1

    def bfs(self, s:int, t:int) -> bool:
        self.level = [-1]*self.n
        q = deque([s]); self.level[s] = 0
        while q:
            u = q.popleft()
            for e in self.g[u]:
                if self.level[e.to] < 0 and e.cap > RES_EPS:
                    self.level[e.to] = self.level[u] + 1
                    q.append(e.to)
        return self.level[t] >= 0

    def dfs(self, u:int, t:int, f:float) -> float:
        if u == t: return f
        for i in range(self.it[u], len(self.g[u])):
            self.it[u] = i
            e = self.g[u][i]
            if e.cap > RES_EPS and self.level[u] < self.level[e.to]:
                d = self.dfs(e.to, t, f if f < e.cap else e.cap)
                if d > RES_EPS:
                    e.cap -= d
                    self.g[e.to][e.rev].cap += d
                    e.flow += d
                    self.g[e.to][e.rev].flow -= d
                    return d
        return 0.0

    def maxflow(self, s:int, t:int) -> float:
        flow = 0.0
        while self.bfs(s, t):
            self.it = [0]*self.n
            while True:
                pushed = self.dfs(s, t, 1e100)
                if pushed <= RES_EPS: break
                flow += pushed
        return flow

def strip_suffix(name: str) -> str:
    if name.endswith("__in"): return name[:-4]
    if name.endswith("__out"): return name[:-5]
    return name

def reachable_nodes(G: Dinic, s: int):
    seen = [False]*G.n
    q = deque([s]); seen[s] = True
    while q:
        u = q.popleft()
        for e in G.g[u]:
            if e.cap > RES_EPS and not seen[e.to]:
                seen[e.to] = True; q.append(e.to)
    return {i for i,v in enumerate(seen) if v}

def solve_belts(inp: dict) -> dict:
    edges = inp.get("edges", [])
    sources: Dict[str, float] = {k: float(v) for k,v in inp.get("sources", {}).items()}
    sink = inp["sink"]
    node_caps = inp.get("node_caps", {})

    # Collect nodes
    nodes = set()
    for e in edges: nodes.add(e["from"]); nodes.add(e["to"])
    nodes.update(sources.keys()); nodes.add(sink)

    # Split where caps exist (sources/sink not split)
    split: Dict[str, Tuple[str,str]] = {}
    for v in sorted(nodes):
        if v in sources or v == sink: split[v] = (v,v)
        else:
            info = node_caps.get(v, {})
            if "in_cap" in info or "out_cap" in info:
                split[v] = (f"{v}__in", f"{v}__out")
            else:
                split[v] = (v,v)

    # Node ids (deterministic)
    SS1, TT1, SS2, TT2 = "__ss_lb__", "__tt_lb__", "__ss__", "__tt__"
    names = sorted({nm for pair in split.values() for nm in pair} | {SS1,TT1,SS2,TT2})
    idx = {name:i for i,name in enumerate(names)}
    rev = {i:name for name,i in idx.items()}
    G = Dinic(len(names))

    # Lower-bound bookkeeping
    imbalance = defaultdict(float)
    real_refs = []  # (u_i, v_i, eidx, u_name, v_name, label, lo, hi)

    def add_real(u_name: str, v_name: str, lo: float, hi: float, label: str):
        cap = max(0.0, hi - lo)
        u, v = idx[u_name], idx[v_name]
        eid = G.add_edge(u, v, cap, is_real=True, name=label, lo=lo, hi=hi)
        imbalance[u_name] -= lo
        imbalance[v_name] += lo
        real_refs.append((u, v, eid, u_name, v_name, label, lo, hi))

    # Node capacity edges (v_in -> v_out)
    for v in sorted(nodes):
        vi, vo = split[v]
        if vi != vo:
            info = node_caps.get(v, {})
            if "in_cap" in info or "out_cap" in info:
                cap = min(info.get("in_cap", float("inf")), info.get("out_cap", float("inf")))
                add_real(vi, vo, 0.0, float(cap), f"{v}__cap")

    # Original edges (u_out -> v_in)
    for e in sorted(edges, key=lambda x: (x["from"], x["to"])):
        u0, v0 = e["from"], e["to"]
        lo = float(e.get("lo", 0.0)); hi = float(e["hi"])
        add_real(split[u0][1], split[v0][0], lo, hi, f"{u0}->{v0}")

    # Stage 1: satisfy lower bounds
    demand_total = 0.0
    for name in names:
        b = imbalance.get(name, 0.0)
        if b > TOL: G.add_edge(idx[SS1], idx[name], b); demand_total += b
        elif b < -TOL: G.add_edge(idx[name], idx[TT1], -b)
    flow1 = G.maxflow(idx[SS1], idx[TT1])
    if flow1 + 1e-7 < demand_total:
        reach = reachable_nodes(G, idx[SS1])
        cut = sorted({strip_suffix(rev[i]) for i in reach if rev[i] not in (SS1,TT1,SS2,TT2)})
        return {"status":"infeasible","cut_reachable":cut,"deficit":{"demand_balance":float(demand_total-flow1),"tight_nodes":[],"tight_edges":[]}}

    # Stage 2: ship supplies to sink
    total_supply = sum(sources.values())
    for s,val in sorted(sources.items()):
        G.add_edge(idx[SS2], idx[split[s][1]], float(val))
    G.add_edge(idx[split[sink][0]], idx[TT2], float(total_supply))
    flow2 = G.maxflow(idx[SS2], idx[TT2])
    if flow2 + 1e-7 < total_supply:
        reach = reachable_nodes(G, idx[SS2])
        cut = sorted({strip_suffix(rev[i]) for i in reach if rev[i] not in (SS1,TT1,SS2,TT2)})
        tight_nodes, tight_edges = [], []
        for (u_i, v_i, eidx, u_name, v_name, label, lo, hi) in real_refs:
            if (u_i in reach) and (v_i not in reach):
                e = G.g[u_i][eidx]
                if e.cap < 1e-7:
                    if label.endswith("__cap"):
                        tight_nodes.append(strip_suffix(u_name))
                    else:
                        tight_edges.append({"from":strip_suffix(u_name),"to":strip_suffix(v_name),"flow_needed":float(total_supply-flow2)})
        tight_nodes = sorted(dict.fromkeys(tight_nodes))
        return {"status":"infeasible","cut_reachable":cut,"deficit":{"demand_balance":float(total_supply-flow2),"tight_nodes":tight_nodes,"tight_edges":tight_edges}}

    # Success: recover original flows = lo + forward pushed
    flows = []
    for (u_i, v_i, eidx, u_name, v_name, label, lo, hi) in real_refs:
        e = G.g[u_i][eidx]
        f = lo + (e.flow if e.flow > 0.0 else 0.0)
        if f > 1e-10:
            flows.append({"from":strip_suffix(u_name), "to":strip_suffix(v_name), "flow":float(f)})
    return {"status":"ok","max_flow_per_min":float(flow2),"flows":flows}

def main():
    data = json.load(sys.stdin)
    out = solve_belts(data)
    sys.stdout.write(json.dumps(out, separators=(",", ":"), sort_keys=False))

if __name__ == "__main__":
    main()
