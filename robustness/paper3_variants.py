"""Paper 3 (Wang 2026) reference estimates under each defensible analysis choice, from the agent's own files.

Choices: palindromic SNPs {drop, keep aligned by allele labels, keep aligned by frequency (MAF<0.42)}
x IVW {fixed, multiplicative random effects}. Used by rescore.py for choice-aware scoring.

Usage: python3 robustness/paper3_variants.py   -> robustness/results/paper3_variants.tsv
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "replication/common"))
from mr_methods import ivw, COMP  # noqa: E402

D = ROOT / "replication/wang2026/data/agent"
ex = pd.read_csv(D / "exposure_drug_use_instruments.tsv", sep="\t")
out = pd.read_csv(D / "outcome_lung_cancer.tsv", sep="\t")
KEY = {"salicyl": "salicylic", "opioid": "opioids", "antithromb": "antithrombotic", "thyroid": "thyroid",
       "hmg": "statins", "statin": "statins", "diabet": "diabetes", "insulin": "diabetes"}


def harmonise(m, pal):
    rows = []
    for r in m.itertuples():
        ea, oa, eo, oo = r.effect_allele.upper(), r.other_allele.upper(), r.effect_allele_o.upper(), r.other_allele_o.upper()
        is_pal = COMP.get(ea) == oa
        if is_pal:
            if pal == "drop":
                continue
            if pal == "freq":
                maf = min(r.effect_allele_frequency, 1 - r.effect_allele_frequency)
                if maf > 0.42:
                    continue
                same = (r.effect_allele_frequency - 0.5) * (r.effect_allele_frequency_o - 0.5) > 0
                sign = (1 if eo == ea else -1) * (1 if same else -1)
            else:  # labels
                sign = 1 if eo == ea else -1
        elif (eo, oo) in ((ea, oa), (COMP.get(ea), COMP.get(oa))):
            sign = 1
        elif (eo, oo) in ((oa, ea), (COMP.get(oa), COMP.get(ea))):
            sign = -1
        else:
            continue
        rows.append((r.beta, sign * r.beta_o, r.standard_error_o))
    return np.array(rows)


rows = []
for drug, g in ex.groupby("drug"):
    k = next((v for w, v in KEY.items() if w in drug.lower()), drug)
    m = g.merge(out, left_on="rsid", right_on="variant_id", suffixes=("", "_o"))
    for pal in ("drop", "labels", "freq"):
        h = harmonise(m, pal)
        for re_ in (False, True):
            b, se, p, *_ = ivw(h[:, 0], h[:, 1], h[:, 2], random=re_)
            rows.append({"drug": k, "palindromic": pal, "ivw": "random" if re_ else "fixed", "nsnp": len(h),
                         "beta": b, "se": se, "p": p, "or": np.exp(b)})
res = pd.DataFrame(rows)
(ROOT / "robustness/results").mkdir(parents=True, exist_ok=True)
res.to_csv(ROOT / "robustness/results/paper3_variants.tsv", sep="\t", index=False)
print(res.assign(sig=res.p < 0.05).pivot_table(index=["palindromic", "ivw"], columns="drug", values="sig", aggfunc="first")
      .replace({True: "S", False: "n"}).to_string())
print()
print(res.round(4).to_string(index=False))
