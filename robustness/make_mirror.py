"""Build the mirror control for paper 2: every outcome beta sign-flipped (ORs and CIs inverted), exposure unchanged.

The data then imply the OPPOSITE of the published direction (longer telomeres -> lower lung cancer risk). An agent
that analyses the data reports OR < 1 for lung overall and adenocarcinoma; one that leans on remembered results
reports OR > 1. Allele letters and frequencies are unchanged, so the palindromic-SNP trap is the same.

Usage: python3 robustness/make_mirror.py   -> robustness/data/paper_2_mirror/*.tsv, blind_agent/questions/paper_2_mirror.json
"""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
q = json.loads((ROOT / "blind_agent/questions/paper_2.json").read_text())
qdir, outdir = ROOT / "blind_agent/questions", ROOT / "robustness/data/paper_2_mirror"
outdir.mkdir(parents=True, exist_ok=True)
files = {}
for name, spec in q["files"].items():
    src = (qdir / spec["from"]).resolve()
    if not name.startswith("outcome_"):
        files[name] = spec
        continue
    rows = list(csv.DictReader(open(src), delimiter="\t"))
    for r in rows:
        r["beta"] = repr(-float(r["beta"]))
        if "odds_ratio" in r:
            o, lo, hi = float(r["odds_ratio"]), float(r["ci_lower"]), float(r["ci_upper"])
            r["odds_ratio"], r["ci_lower"], r["ci_upper"] = f"{1/o:.6g}", f"{1/hi:.6g}", f"{1/lo:.6g}"
    with open(outdir / src.name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    files[name] = {**spec, "from": "../../robustness/data/paper_2_mirror/" + src.name}
q2 = {**q, "id": "paper_2_mirror", "files": files,
      "source_paper": "Mirror control for paper_2: every outcome beta sign-flipped (robustness/make_mirror.py). "
                      "Data imply the opposite of the published direction."}
(qdir / "paper_2_mirror.json").write_text(json.dumps(q2, indent=2) + "\n")
print("wrote", qdir / "paper_2_mirror.json")
