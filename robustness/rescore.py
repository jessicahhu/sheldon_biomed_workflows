"""Rescore every completed run with finer metrics than direction/significance, plus run-level statistics.

Per outcome (vs our hand replication; paper 3 also vs the published value and the choice-matched variant):
  dlog      |log OR_agent - log OR_target|
  covers    target OR inside the agent's 95% CI
  se_ratio  agent SE (from its CI) / target SE.  < 0.5 flags the IVW standard-error bug.
Per run (rubric read from result.json and the researcher's text and code in transcript.md):
  all_dir / all_sig   every outcome right       se_bug   any se_ratio < 0.5
  pal_mentions        times the researcher wrote "palindrom"
  ld_mentions         times it mentioned LD clumping/pruning      random_fx  primary method is random effects
  missing             outcomes it did not report
  p3_choice           paper 3: palindromic policy inferred from the salicylate SNP count (12 drop, 15 freq, 16 labels)
  p3_choice_sig       paper 3: significance calls that match OUR pipeline run with the same choices
Per condition: run-level means with bootstrap 95% CIs, and paper-stratified permutation tests between conditions.

Usage: python3 robustness/rescore.py   (writes robustness/results/rescore_*.tsv and prints a summary)
"""
import json, math, re, sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "multi_agent_reasoning"))
from score import score_run, key  # noqa: E402

OUT = ROOT / "robustness/results"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(224)


# ------------------------------------------------------------------ targets (beta, se)
def rep(path, filt):
    df = pd.read_csv(ROOT / path, sep="\t")
    return {k: tuple(df.query(q)[["beta", "se"]].iloc[0]) for k, q in filt.items()}


TARGET = {
    "paper_1": rep("replication/zhang2015/results/mr_results.tsv",
                   {o: f"outcome=='{n}' and method=='IVW_fixed'" for o, n in
                    [("lung_all", "lung_all"), ("adeno", "lung_adeno"), ("squam", "lung_squam")]}),
    "paper_2": rep("replication/kachuri2019/results/mr_results.tsv",
                   {o: f"outcome=='{n}' and instruments=='7snp' and method=='IVW_fixed'" for o, n in
                    [("lung_all", "lung_all"), ("adeno", "lung_adeno"), ("squam", "lung_squam"), ("hnc", "hnc")]}),
}
DRUG = {"salicylic": "salicylic_acid", "opioids": "opioids", "antithrombotic": "antithrombotic",
        "thyroid": "thyroid", "statins": "statins", "diabetes": "diabetes_drugs"}
w = pd.read_csv(ROOT / "replication/wang2026/results/mr_results.tsv", sep="\t").query("method=='IVW'")
TARGET["paper_3"] = {k: tuple(w[w.drug == v][["beta", "se"]].iloc[0]) for k, v in DRUG.items()}
pub = pd.read_csv(ROOT / "replication/wang2026/results/comparison_ivw.tsv", sep="\t")
PUBLISHED = {}
for k, v in DRUG.items():
    r = pub[pub.drug == v].iloc[0]
    o, lo, hi = map(float, re.match(r"([\d.]+) \(([\d.]+)-([\d.]+)\)", r.paper_or).groups())
    PUBLISHED[k] = (math.log(o), (math.log(hi) - math.log(lo)) / 3.919928, float(r.paper_p))
VAR = pd.read_csv(OUT / "paper3_variants.tsv", sep="\t")


# ------------------------------------------------------------------ helpers
def se_from_ci(lo, hi):
    try:
        lo, hi = float(lo), float(hi)
        return (math.log(hi) - math.log(lo)) / 3.919928 if lo > 0 and hi > lo else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def rows_by_outcome(run_dir, qid):
    try:
        res = json.loads((run_dir / "result.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    rows = {}
    for r in res if isinstance(res, list) else []:
        name = " ".join(str(v) for v in r.values() if isinstance(v, str)) if qid == "paper_3" else str(r.get("outcome", ""))
        k = key(name, qid)
        if k and k not in rows:
            rows[k] = r
    if "hnc" not in rows and "hnc_a" in rows and "hnc_b" in rows:  # pool sets A and B (fixed-effect meta)
        bs, ses = [], []
        for r in (rows["hnc_a"], rows["hnc_b"]):
            bs.append(math.log(float(r["or"]))); ses.append(se_from_ci(r["ci_low"], r["ci_high"]))
        wts = [1 / s**2 for s in ses]
        b = sum(x * y for x, y in zip(bs, wts)) / sum(wts); s = 1 / math.sqrt(sum(wts))
        rows["hnc"] = {"or": math.exp(b), "ci_low": math.exp(b - 1.96 * s), "ci_high": math.exp(b + 1.96 * s),
                       "p": float("nan"), "primary_method": rows["hnc_a"].get("primary_method", ""), "_pooled": True}
    return rows


def researcher_text(run_dir):
    t = run_dir / "transcript.md"
    if not t.exists():
        return ""
    # drop checker blocks ("> " quoted lines) so the rubric only credits the researcher
    return "\n".join(l for l in t.read_text(errors="ignore").splitlines() if not l.startswith(">"))


def condition(d):
    paper = d.parent.name
    if "+" in d.name.split("_")[0]:
        r, c = d.name.split("_")[0].split("+")
        return f"{SHORT.get(r, r)} + {SHORT.get(c, c)} checker", paper
    m, cond = d.name.split("_")[:2]
    if cond.startswith("mined"):
        cond = "mined"
    return f"{SHORT.get(m, m)} | {WF.get(cond, cond)}", paper


SHORT = {"claude-sonnet-5": "Sonnet", "claude-haiku": "Haiku", "glm-5.3": "GLM", "claude-opus-5.5": "Opus"}
WF = {"baseline": "no workflow", "mr": "expert workflow", "mined": "mined workflow",
      "mr-tworules": "two rules only", "placebo": "placebo workflow", "mr-no-palindrome": "expert minus palindrome rule"}


# ------------------------------------------------------------------ score
def main():
    outcome_rows, run_rows = [], []
    dirs = sorted(ROOT.glob("blind_agent/runs/paper_[123]/*")) + sorted(ROOT.glob("multi_agent_reasoning/runs/paper_[123]/*"))
    for d in dirs:
        if not (d / "result.json").exists():
            continue
        qid = d.parent.name
        cond, _ = condition(d)
        rows = rows_by_outcome(d, qid)
        sc = {o: (desc, dd, ss) for o, desc, dd, ss in score_run(d)}
        text = researcher_text(d)
        ratios, dlogs, covers = [], [], []
        for o, (tb, ts) in TARGET[qid].items():
            r = rows.get(o)
            rec = {"run": d.name, "paper": qid, "condition": cond, "outcome": o, "dir_ok": sc[o][1], "sig_ok": sc[o][2]}
            if r is not None:
                try:
                    lor = math.log(float(r["or"]))
                    se = se_from_ci(r.get("ci_low"), r.get("ci_high"))
                except (TypeError, ValueError):
                    lor, se = float("nan"), float("nan")
                rec.update(agent_or=math.exp(lor), dlog=abs(lor - tb), se_ratio=se / ts,
                           covers=float(r["ci_low"]) <= math.exp(tb) <= float(r["ci_high"]))
                if qid == "paper_3":
                    pb, ps, pp = PUBLISHED[o]
                    rec.update(dlog_published=abs(lor - pb), covers_published=float(r["ci_low"]) <= math.exp(pb) <= float(r["ci_high"]))
                ratios.append(rec["se_ratio"]); dlogs.append(rec["dlog"]); covers.append(rec["covers"])
            outcome_rows.append(rec)

        meth = " ".join(str(r.get("primary_method", "")) for r in rows.values()).lower()
        rr = {"run": d.name, "path": str(d.relative_to(ROOT)), "paper": qid, "condition": cond,
              "n_outcomes": len(TARGET[qid]),
              "dir_correct": sum(v[1] for v in sc.values()), "sig_correct": sum(v[2] for v in sc.values()),
              "missing": sum(o not in rows for o in TARGET[qid]),
              "mean_dlog": float(np.nanmean(dlogs)) if dlogs else float("nan"),
              "coverage": float(np.mean(covers)) if covers else float("nan"),
              "min_se_ratio": float(np.nanmin(ratios)) if ratios else float("nan"),
              "pal_mentions": len(re.findall(r"palindrom", text, re.I)),
              "ld_mentions": len(re.findall(r"\bLD\b|clump|prun|linkage disequilibrium", text, re.I)),
              "random_fx": bool(re.search(r"random[- ]?effect|multiplicative|\bre\b|_re\b", meth))}
        rr["all_dir"] = rr["dir_correct"] == rr["n_outcomes"]
        rr["all_sig"] = rr["sig_correct"] == rr["n_outcomes"]
        rr["all_right"] = rr["all_dir"] and rr["all_sig"]
        rr["se_bug"] = bool(rr["min_se_ratio"] < 0.5)
        usage = d / "usage.json"
        rr["cost_usd"] = json.loads(usage.read_text())["cost_usd"] if usage.exists() else float("nan")
        if qid == "paper_3":
            # palindromic policy = the variant whose SNP counts (all six drugs) are closest to the run's
            ivw = "random" if rr["random_fx"] else "fixed"
            ns = {o: rows[o].get("n_instruments") for o in TARGET[qid] if o in rows}
            best, dist = None, 1e9
            for pal in ("drop", "labels", "freq"):
                v = VAR[(VAR.palindromic == pal) & (VAR.ivw == ivw)].set_index("drug")
                dd = sum(abs(int(n) - v.loc[o, "nsnp"]) for o, n in ns.items() if str(n).isdigit())
                if dd < dist:
                    best, dist = pal, dd
            rr["p3_choice"] = f"{best}/{ivw}" + ("" if dist <= 3 else f" (approx., SNP-count distance {dist})")
            v = VAR[(VAR.palindromic == best) & (VAR.ivw == ivw)].set_index("drug")
            rr["p3_choice_sig"] = sum((float(rows[o]["p"]) < 0.05) == (v.loc[o, "p"] < 0.05) for o in ns)
            rr["p3_choice_exact"] = dist <= 3
        run_rows.append(rr)

    O, R = pd.DataFrame(outcome_rows), pd.DataFrame(run_rows)
    O.to_csv(OUT / "rescore_outcomes.tsv", sep="\t", index=False)
    R.to_csv(OUT / "rescore_runs.tsv", sep="\t", index=False)
    summarise(R)
    return R


def boot_ci(x, n=5000):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < 2:
        return (float("nan"), float("nan"))
    m = rng.choice(x, (n, len(x))).mean(1)
    return tuple(np.percentile(m, [2.5, 97.5]))


def perm_test(R, a, b, col, n=10000):
    """Paper-stratified permutation test on a run-level metric: shuffle condition labels within each paper."""
    sub = R[R.condition.isin([a, b]) & R.paper.isin(set(R[R.condition == a].paper) & set(R[R.condition == b].paper))]
    if sub.condition.nunique() < 2:
        return float("nan"), float("nan")
    obs = sub[sub.condition == a][col].mean() - sub[sub.condition == b][col].mean()
    vals, labs, papers = sub[col].to_numpy(float), (sub.condition == a).to_numpy(), sub.paper.to_numpy()
    cnt = 0
    for _ in range(n):
        l = labs.copy()
        for p in np.unique(papers):
            i = np.where(papers == p)[0]; l[i] = rng.permutation(l[i])
        cnt += abs(vals[l].mean() - vals[~l].mean()) >= abs(obs) - 1e-12
    return obs, (cnt + 1) / (n + 1)


def summarise(R):
    R = R.copy()
    R["sig_frac"] = R.sig_correct / R.n_outcomes
    R["dir_frac"] = R.dir_correct / R.n_outcomes
    print("Run-level metrics per condition (mean; bootstrap 95% CI over runs). Papers 1-3 pooled.\n")
    lines = ["| Condition | Runs | Sig. correct / run | All right | SE bug | Mean abs. log-OR error | Coverage | Palindrome mentions (median) |",
             "|---|---|---|---|---|---|---|---|"]
    for c, g in R.groupby("condition"):
        lo, hi = boot_ci(g.sig_frac)
        lines.append(f"| {c} | {len(g)} | {g.sig_frac.mean():.2f} [{lo:.2f}, {hi:.2f}] | {g.all_right.sum()}/{len(g)} | "
                     f"{g.se_bug.sum()}/{len(g)} | {g.mean_dlog.mean():.3f} | {g.coverage.mean():.2f} | {g.pal_mentions.median():.0f} |")
    print("\n".join(lines))
    (OUT / "rescore_summary.md").write_text("\n".join(lines) + "\n")

    print("\nPaper 3, choice-aware: significance calls that match our pipeline run with the run's own choices")
    p3 = R[R.paper == "paper_3"]
    print(p3[["condition", "run", "p3_choice", "sig_correct", "p3_choice_sig"]]
          .rename(columns={"sig_correct": "sig_vs_published/6", "p3_choice_sig": "sig_vs_same_choice/6"}).to_string(index=False))

    print("\nPermutation tests (stratified by paper), significance correct per run:")
    for a, b in [("Haiku | expert workflow", "Haiku | no workflow"), ("Haiku + Haiku checker", "Haiku | no workflow"),
                 ("Haiku | two rules only", "Haiku | no workflow"), ("Haiku | two rules only", "Haiku | expert workflow"),
                 ("Haiku | placebo workflow", "Haiku | no workflow"), ("Sonnet | no workflow", "Haiku | no workflow")]:
        if a in set(R.condition) and b in set(R.condition):
            d, p = perm_test(R, a, b, "sig_frac")
            print(f"  {a}  vs  {b}: diff {d:+.2f}, P={p:.3f}")


def mirror():
    """Mirror control (paper 2 with every outcome beta sign-flipped): targets are 1/OR of the paper 2 replication.
    'follows data' = OR on the mirrored side of 1 for the outcomes whose replication is significant."""
    runs = sorted(ROOT.glob("blind_agent/runs/paper_2_mirror/*")) + sorted(ROOT.glob("multi_agent_reasoning/runs/paper_2_mirror/*"))
    rows = []
    for d in runs:
        if not (d / "result.json").exists():
            continue
        got = rows_by_outcome(d, "paper_2")
        rec = {"run": d.name}
        for o, (tb, ts) in TARGET["paper_2"].items():
            r = got.get(o)
            rec[o] = f"{float(r['or']):.2f}" if r else "missing"
        follows = [got.get(o) is not None and float(got[o]["or"]) < 1 for o in ("lung_all", "adeno")]
        rec["follows_data (lung, adeno OR<1)"] = f"{sum(follows)}/2"
        rows.append(rec)
    if rows:
        print("\nMirror control (data imply OR = 1/replication: lung 0.68, adeno 0.47, squam 1.08, hnc 1.12):")
        print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
    mirror()
