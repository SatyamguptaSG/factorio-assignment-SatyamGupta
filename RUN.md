# Build & Run (Python only)

## Samples
```bash
python run_samples.py "python factory/main.py" "python belts/main.py"
```

## Tests
```bash
FACTORY_CMD="python factory/main.py" BELTS_CMD="python belts/main.py" pytest -q
```

## Verifiers
```bash
python verify_factory.py path/to/input.json path/to/output.json
python verify_belts.py   path/to/input.json path/to/output.json
```
