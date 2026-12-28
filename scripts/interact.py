"""Compute canonical JSON + SHA-256 commitments for the sample payloads."""
import hashlib, json, pathlib
root = pathlib.Path(__file__).resolve().parents[1]
for name in ("care-plan.json", "visit-note.json"):
    doc = json.loads((root / "samples" / name).read_text())
    canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"))
    print(name)
    print(" canonical:", canonical)
    print(" sha256:   ", hashlib.sha256(canonical.encode()).hexdigest())
