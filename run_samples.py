#!/usr/bin/env python3
import json, subprocess, sys, shlex, pathlib

def run(cmd, payload):
    p = subprocess.Popen(shlex.split(cmd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(pathlib.Path(__file__).resolve().parent))
    out, err = p.communicate(input=json.dumps(payload).encode("utf-8"))
    if err not in (b"", None):
        print(err.decode("utf-8"), file=sys.stderr)
    return json.loads(out.decode("utf-8"))

def main(factory_cmd, belts_cmd):
    # Factory sample
    factory_input = {
        "machines": {"assembler_1": {"crafts_per_min": 30}, "chemical": {"crafts_per_min": 60}},
        "recipes": {
            "iron_plate": {"machine":"chemical","time_s":3.2,"in":{"iron_ore":1},"out":{"iron_plate":1}},
            "copper_plate":{"machine":"chemical","time_s":3.2,"in":{"copper_ore":1},"out":{"copper_plate":1}},
            "green_circuit":{"machine":"assembler_1","time_s":0.5,"in":{"iron_plate":1,"copper_plate":3},"out":{"green_circuit":1}}
        },
        "modules": {"assembler_1":{"prod":0.1,"speed":0.15},"chemical":{"prod":0.2,"speed":0.1}},
        "limits": {"raw_supply_per_min":{"iron_ore":5000,"copper_ore":5000},"max_machines":{"assembler_1":300,"chemical":300}},
        "target":{"item":"green_circuit","rate_per_min":1800}
    }
    print(json.dumps(run(factory_cmd, factory_input), indent=2))

    # Belts sample
    belts_input = {
        "edges": [
            {"from":"s1","to":"a","lo":0,"hi":900},
            {"from":"a","to":"b","lo":0,"hi":900},
            {"from":"b","to":"sink","lo":0,"hi":900},
            {"from":"s2","to":"a","lo":0,"hi":600},
            {"from":"a","to":"c","lo":0,"hi":600},
            {"from":"c","to":"sink","lo":0,"hi":600}
        ],
        "sources": {"s1":900,"s2":600},
        "sink":"sink"
    }
    print(json.dumps(run(belts_cmd, belts_input), indent=2))

if __name__=="__main__":
    if len(sys.argv)!=3:
        print("Usage: python run_samples.py '<factory_cmd>' '<belts_cmd>'", file=sys.stderr)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
