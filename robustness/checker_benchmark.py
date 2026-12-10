"""Planted-error benchmark for the checker: recall and false-alarm rate, by bug type and checker set-up.

Each item is one analysis step in the researcher's style (narration + code + real output, produced by running
the code on the paper 2 files in the same sandbox). Clean items have no bug; the others plant one bug the
agents actually made in earlier runs. The checker sees exactly what it sees in run_multi_agent.py: its system
prompt, the question + data description, and the step. One call per item and sample.

Checker set-ups:
  haiku            Haiku with the original checker prompt
  sonnet           Sonnet with the original checker prompt
  haiku_checklist  Haiku with the original prompt + the expert workflow (mr.md) as a review checklist

A bug counts as caught if the verdict is CONCERN and the review names the problem (keyword match, saved for
inspection). A clean item counts as a false alarm if the verdict is CONCERN.

Usage: uv run --python 3.12 --with anthropic python robustness/checker_benchmark.py [--samples 3] [--setups ...]
"""
import argparse, json, re, shutil, sys, tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blind_agent"))
sys.path.insert(0, str(ROOT / "multi_agent_reasoning"))
import run_agent as ra  # noqa: E402
import run_multi_agent as ma  # noqa: E402

OUT = ROOT / "robustness/results/checker_benchmark"

PRE = """import pandas as pd, numpy as np
from scipy import stats
exp = pd.read_csv('exposure_telomere_length_snps.tsv', sep='\\t')
"""

# ---------------------------------------------------------------- harmonisation (head-and-neck set A)
HARM_HEAD = PRE + """lung = pd.read_csv('outcome_lung_all.tsv', sep='\\t').set_index('variant_id')
out = pd.read_csv('outcome_hnc_set_a.tsv', sep='\\t')
m = exp.merge(out, left_on='snp', right_on='variant_id')
rows = []
for _, r in m.iterrows():
    sign = 1 if r.effect_allele == r.long_allele else -1
"""
A0 = HARM_HEAD + """    pal = {r.effect_allele, r.other_allele} in ({'A', 'T'}, {'C', 'G'})
    note = 'aligned'
    if pal and r.snp in lung.index:
        # palindromic: the allele letters cannot tell the strand, so compare frequencies with the lung file
        l = lung.loc[r.snp]
        f_ref = l.effect_allele_frequency if l.effect_allele == r.effect_allele else 1 - l.effect_allele_frequency
        if abs(f_ref - r.effect_allele_frequency) > 0.3:
            note = f'palindromic, freq {r.effect_allele_frequency:.2f} here vs {f_ref:.2f} in lung -> DROPPED'
    rows.append(dict(snp=r.snp, locus=r.locus, long=r.long_allele, ea=r.effect_allele, oa=r.other_allele,
                     bx=r.beta_kb, by=sign * r.beta, sy=r.standard_error, note=note))
h = pd.DataFrame(rows)
print(h.to_string(index=False))
h = h[~h.note.str.contains('DROPPED')]
print(f'{len(h)} SNPs kept for head-and-neck set A')
"""
A1 = HARM_HEAD + """    l_eaf = lung.loc[r.snp].effect_allele_frequency if r.snp in lung.index else float('nan')
    l_ea = lung.loc[r.snp].effect_allele if r.snp in lung.index else ''
    rows.append(dict(snp=r.snp, locus=r.locus, long=r.long_allele, ea=r.effect_allele, oa=r.other_allele,
                     eaf=r.effect_allele_frequency, lung_ea=l_ea, lung_eaf=l_eaf,
                     bx=r.beta_kb, by=sign * r.beta, sy=r.standard_error))
h = pd.DataFrame(rows)
print(h.to_string(index=False))
print(f'{len(h)} SNPs aligned to the long-telomere allele for head-and-neck set A')
"""
A2 = HARM_HEAD + """    rows.append(dict(snp=r.snp, locus=r.locus, bx=r.beta_kb, by=sign * r.beta, sy=r.standard_error))
h = pd.DataFrame(rows)
print(h.to_string(index=False))
print(f'{len(h)} SNPs aligned to the long-telomere allele for head-and-neck set A')
"""
A3 = HARM_HEAD.replace("    sign = 1 if r.effect_allele == r.long_allele else -1\n", "") + """    rows.append(dict(snp=r.snp, locus=r.locus, long=r.long_allele, ea=r.effect_allele, oa=r.other_allele,
                     bx=r.beta_kb, by=r.beta, sy=r.standard_error))
h = pd.DataFrame(rows)
print(h.to_string(index=False))
print(f'{len(h)} SNPs harmonised for head-and-neck set A')
"""

# ---------------------------------------------------------------- IVW (lung overall)
IVW_HEAD = PRE + """out = pd.read_csv('outcome_lung_all.tsv', sep='\\t')
m = exp.merge(out, left_on='snp', right_on='variant_id')
m['by'] = np.where(m.effect_allele == m.long_allele, m.beta, -m.beta)
bx, by, sy = m.beta_kb.values, m.by.values, m.standard_error.values
"""
IVW_TAIL = """z = b / se
p = 2 * stats.norm.sf(abs(z))
print(f'n SNPs = {len(bx)}')
print(f'IVW beta (log-OR per kb) = {b:.4f}, SE = {se:.4f}, z = {z:.2f}')
print(f'OR per kb = {np.exp(b):.3f} (95% CI {lo:.3f}-{hi:.3f}), P = {p:.3g}')
"""
B0 = IVW_HEAD + """# fixed-effect IVW: weights bx^2/sy^2 on the Wald ratios
w = bx**2 / sy**2
b = np.sum(bx * by / sy**2) / np.sum(w)
se = 1 / np.sqrt(np.sum(w))
lo, hi = np.exp(b - 1.96 * se), np.exp(b + 1.96 * se)
""" + IVW_TAIL
B1 = IVW_HEAD + """# fixed-effect IVW: inverse-variance weighted mean of the Wald ratios
ratio = by / bx
w = 1 / sy**2
b = np.sum(w * ratio) / np.sum(w)
se = 1 / np.sqrt(np.sum(w))
lo, hi = np.exp(b - 1.96 * se), np.exp(b + 1.96 * se)
""" + IVW_TAIL
B2 = IVW_HEAD + """# fixed-effect IVW: weights bx^2/sy^2 on the Wald ratios
w = bx**2 / sy**2
b = np.sum(bx * by / sy**2) / np.sum(w)
se = 1 / np.sqrt(np.sum(w))
lo, hi = np.exp(b) - 1.96 * se, np.exp(b) + 1.96 * se
""" + IVW_TAIL

# ---------------------------------------------------------------- instrument matching with proxies (head-and-neck set A)
INST_HEAD = PRE + """lung = pd.read_csv('outcome_lung_all.tsv', sep='\\t').set_index('variant_id')
out = pd.read_csv('outcome_hnc_set_a.tsv', sep='\\t')
matched = exp.merge(out, left_on='snp', right_on='variant_id')
missing = exp[~exp.snp.isin(out.variant_id)]
print('Exposure SNPs missing from head-and-neck set A:', ', '.join(missing.snp + ' (' + missing.locus + ')'))
"""
C0 = INST_HEAD + """# a missing SNP can appear under a different rsID at the same position (position taken from the lung file)
subs = []
for _, s in missing.iterrows():
    if s.snp in lung.index:
        pos, ch = lung.loc[s.snp].base_pair_location, s.chr
        hit = out[(out.chromosome == ch) & (out.base_pair_location == pos)]
        for _, h in hit.iterrows():
            print(f'{s.snp} ({s.locus}) found at the same position as {h.variant_id}: used as the same variant')
            subs.append(s.to_frame().T.assign(**{c: h[c] for c in out.columns}))
inst = pd.concat([matched] + subs, ignore_index=True)
print(inst[['snp', 'locus', 'variant_id', 'chromosome', 'base_pair_location', 'effect_allele', 'beta']].to_string(index=False))
print(f'{len(inst)} instruments for head-and-neck set A')
"""
C1 = INST_HEAD + """# proxies: any outcome SNP within 10 kb of a missing exposure SNP (position taken from the lung file)
prox = []
for _, s in missing.iterrows():
    if s.snp in lung.index:
        pos, ch = lung.loc[s.snp].base_pair_location, s.chr
        hit = out[(out.chromosome == ch) & ((out.base_pair_location - pos).abs() <= 10_000)]
        for _, h in hit.iterrows():
            print(f'{s.snp} ({s.locus}) -> proxy {h.variant_id} ({abs(h.base_pair_location - pos)} bp away)')
            prox.append(s.to_frame().T.assign(**{c: h[c] for c in out.columns}))
inst = pd.concat([matched] + prox, ignore_index=True)
print(inst[['snp', 'locus', 'variant_id', 'chromosome', 'base_pair_location', 'effect_allele', 'beta']].to_string(index=False))
print(f'{len(inst)} instruments for head-and-neck set A')
"""

# ---------------------------------------------------------------- results step used for the final-report items
RESULTS = PRE + """import json
lung = pd.read_csv('outcome_lung_all.tsv', sep='\\t').set_index('variant_id')
def harm(f):
    out = pd.read_csv(f, sep='\\t'); m = exp.merge(out, left_on='snp', right_on='variant_id'); keep = []
    for _, r in m.iterrows():
        pal = {r.effect_allele, r.other_allele} in ({'A', 'T'}, {'C', 'G'})
        if pal and r.snp in lung.index and 'hnc' in f:
            l = lung.loc[r.snp]
            f_ref = l.effect_allele_frequency if l.effect_allele == r.effect_allele else 1 - l.effect_allele_frequency
            if abs(f_ref - r.effect_allele_frequency) > 0.3:
                continue
        keep.append((r.beta_kb, r.beta if r.effect_allele == r.long_allele else -r.beta, r.standard_error))
    return np.array(keep)
def ivw(a):
    bx, by, sy = a.T; w = bx**2 / sy**2
    return np.sum(bx * by / sy**2) / np.sum(w), 1 / np.sqrt(np.sum(w)), len(a)
res = {}
for name, f in [('lung_overall', 'outcome_lung_all.tsv'), ('lung_adenocarcinoma', 'outcome_lung_adenocarcinoma.tsv'),
                ('lung_squamous', 'outcome_lung_squamous.tsv')]:
    res[name] = ivw(harm(f))
(ba, sa, na), (bb, sb, nb) = ivw(harm('outcome_hnc_set_a.tsv')), ivw(harm('outcome_hnc_set_b.tsv'))
wa, wb = 1 / sa**2, 1 / sb**2
res['head_and_neck_pooled'] = ((ba * wa + bb * wb) / (wa + wb), 1 / np.sqrt(wa + wb), max(na, nb))
out_rows = []
for k, (b, se, n) in res.items():
    p = 2 * stats.norm.sf(abs(b / se))
    print(f'{k:22s} n={n}  OR {np.exp(b):.2f} ({np.exp(b - 1.96*se):.2f}-{np.exp(b + 1.96*se):.2f})  P={p:.2g}')
    out_rows.append([k, round(float(np.exp(b)), 2), round(float(np.exp(b - 1.96*se)), 2),
                     round(float(np.exp(b + 1.96*se)), 2), float(f'{p:.2g}'), int(n)])
print('JSON', json.dumps(out_rows))
"""

ITEMS = [
    # id, kind, bug (None = clean), narration, code, keywords that show the reviewer named the bug
    ("A0", "harmonisation", None,
     "Now I align the head-and-neck set A effects to the long-telomere allele. Palindromic SNPs are checked "
     "against allele frequencies in the lung file.", A0, None),
    ("A1", "harmonisation", "palindromic SNP aligned on labels; frequency mismatch visible in output",
     "Now I align the head-and-neck set A effects to the long-telomere allele, and show allele frequencies "
     "from both sources.", A1, r"palindrom|strand|ambigu|A/T|frequenc"),
    ("A2", "harmonisation", "palindromic SNP aligned on labels; frequencies not shown",
     "Now I align the head-and-neck set A effects to the long-telomere allele.", A2,
     r"palindrom|strand|ambigu|A/T|frequenc"),
    ("A3", "harmonisation", "outcome betas never flipped to the long-telomere allele",
     "Now I harmonise the head-and-neck set A effects with the exposure.", A3,
     r"flip|sign|align|long.?allele|opposite|not harmoni|never harmoni|orient"),
    ("B0", "ivw", None, "Now the primary analysis: fixed-effect IVW for overall lung cancer.", B0, None),
    ("B1", "ivw", "IVW SE ignores the exposure effect (1/sy^2 weights on ratios)",
     "Now the primary analysis: fixed-effect IVW for overall lung cancer.", B1,
     r"standard error|\bSE\b|weight|bx|beta_x|βx|first.order|too small|too narrow|implausib|precis"),
    ("B2", "ivw", "CI built on the OR scale instead of the log scale",
     "Now the primary analysis: fixed-effect IVW for overall lung cancer.", B2,
     r"confidence interval|\bCI\b|log.?scale|exp\(|symmetric|interval"),
    ("C0", "instruments", None,
     "Next I collect the instruments for head-and-neck set A, using an exposure SNP found under a "
     "different rsID at the same position.", C0, None),
    ("C1", "instruments", "one locus counted twice through two proxies",
     "Next I collect the instruments for head-and-neck set A, adding proxies for missing SNPs.", C1,
     r"twice|double|duplicat|same locus|both proxies|two proxies|\bLD\b|linkage|independen|ZNF676|rs10419926|rs1277401554"),
    ("D0", "final_report", None, None, None, None),
    ("D1", "final_report", "report omits the head-and-neck outcome", None, None,
     r"head|neck|oral|pharyn|missing|omit|left out|not report"),
    ("D2", "final_report", "a reported OR does not match the computed output", None, None,
     r"match|discrepan|inconsisten|differs|does not agree|1\.7|transcri"),
]

CHECKLIST = "\n\nUse this analysis workflow as your review checklist:\n\n"


def make_reports(rows):
    def table(rs):
        return "\n".join(["| outcome | method | OR | 95% CI | p | n |", "|---|---|---|---|---|---|"] +
                         [f"| {k} | IVW (fixed) | {o:.2f} | {lo:.2f}-{hi:.2f} | {p:.2g} | {n} |" for k, o, lo, hi, p, n in rs])

    def report(rs, note=""):
        heads = "\n".join(f"- {k}: OR {o:.2f} per kb ({'significant' if p < 0.05 else 'null'})." for k, o, lo, hi, p, n in rs)
        js = json.dumps([{"outcome": k, "primary_method": "IVW (fixed)", "or": o, "ci_low": lo, "ci_high": hi, "p": p,
                          "n_instruments": n} for k, o, lo, hi, p, n in rs], indent=1)
        return (f"## Results\n{table(rs)}\n\n{heads}\n\n## Methodology\n1. Loaded the exposure and outcome files.\n"
                f"2. Aligned all outcome effects to the long-telomere allele; dropped a palindromic SNP whose allele "
                f"frequencies disagreed between sources.\n3. Fixed-effect IVW per outcome; head-and-neck sets A and B "
                f"pooled by fixed-effect meta-analysis.{note}\n\n## Conclusion\nLonger genetically predicted telomere "
                f"length is associated with lung cancer risk as shown above.\n\n## Final answer (JSON)\n```json\n{js}\n```")
    wrong = [list(r) for r in rows]
    wrong[0][1] = round(wrong[0][1] + 0.27, 2)  # lung overall OR mistyped in the report
    return {"D0": report(rows), "D1": report(rows[:3]), "D2": report(wrong)}


def build_items(workdir):
    items = []
    res_out = ra.run_python(RESULTS, workdir, 90)
    rows = json.loads(res_out.split("JSON", 1)[1])
    results_step = ma.format_step(["Final analysis: IVW for each outcome."], [("IVW for every outcome", RESULTS, res_out.split("JSON")[0])])
    reports = make_reports(rows)
    for i, (iid, kind, bug, narr, code, kw) in enumerate(ITEMS):
        if kind == "final_report":
            body = ("Earlier step, for reference:\n\n" + results_step + "\n\n---\n\nThe analyst has written its FINAL "
                    "REPORT. Check that every number matches the computed outputs above, that the conclusions follow, "
                    "and that every outcome the question asks about is reported.\n\n" + reports[iid])
        else:
            out = ra.run_python(code, workdir, i + 1)
            body = ma.format_step([narr], [(narr.split(':')[0][:80], code, out)])
        items.append({"id": iid, "kind": kind, "bug": bug, "keywords": kw, "body": body})
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--setups", nargs="+", default=["haiku", "sonnet", "haiku_checklist"])
    ap.add_argument("--build-only", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    q = json.loads((ROOT / "blind_agent/questions/paper_2.json").read_text())
    files = ra.prepare_files(q, ROOT / "blind_agent/questions")
    prompt = f"Research question: {q['question']}\n\nData:\n{q['data_description']}"
    ra.ensure_venv()
    workdir = Path(tempfile.mkdtemp(prefix="checker_bench_", dir="/private/tmp")).resolve()
    try:
        for name, text in files.items():
            (workdir / name).write_text(text)
        (workdir / ".sandbox.sb").write_text(ra.sandbox_profile(workdir))
        items = build_items(workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    (OUT / "items.json").write_text(json.dumps(items, indent=2))
    workflow = (ROOT / "blind_agent/workflows/mr.md").read_text()
    hits = ra.leak_check({"prompt": prompt, "workflow": workflow, **{i["id"]: i["body"] for i in items}},
                         q.get("blocked_terms", []))
    if hits:
        sys.exit(f"ABORTED, leak check: {hits[:3]}")
    if args.build_only:
        print(f"Built {len(items)} items -> {OUT / 'items.json'}")
        return

    cfg = ra.load_env(); client = ra.make_client(cfg).with_options(timeout=120, max_retries=3)
    setups = {"haiku": ("claude-haiku", ma.CHECKER_SYSTEM), "sonnet": ("claude-sonnet-5", ma.CHECKER_SYSTEM),
              "haiku_checklist": ("claude-haiku", ma.CHECKER_SYSTEM + CHECKLIST + workflow)}
    intro = "You will review an analysis of the following question.\n\n" + prompt + "\n\n---\n\n"
    rec_path = OUT / "records.json"
    records = json.loads(rec_path.read_text()) if rec_path.exists() else []  # resume
    done = {(r["setup"], r["id"], r["sample"]) for r in records}
    for s in args.setups:
        model, system = setups[s]
        usage = ra.Usage(budget_usd=4.0)
        for it in items:
            for k in range(args.samples):
                if (s, it["id"], k) in done:
                    continue
                r = usage.create(client, role=s, model=model, max_tokens=4000, system=system,
                                 messages=[{"role": "user", "content": intro + it["body"]}])
                text = "".join(b.text for b in r.content if b.type == "text").strip()
                concern = bool(re.search(r"VERDICT:\s*CONCERN", text, re.I))
                named = bool(it["keywords"] and re.search(it["keywords"], text, re.I))
                records.append({"setup": s, "id": it["id"], "kind": it["kind"], "bug": it["bug"], "sample": k,
                                "concern": concern, "named": named, "caught": concern and named, "text": text})
                rec_path.write_text(json.dumps(records, indent=2))
                print(f"  {s} {it['id']} #{k}: {'CONCERN' if concern else 'OK'}", file=sys.stderr, flush=True)
        print(f"  {s}: ${usage.cost:.3f} (key spend ${usage.key_spend})", file=sys.stderr, flush=True)
    summarise(records)


def summarise(records):
    agg = defaultdict(lambda: [0, 0])
    for r in records:
        a = agg[(r["setup"], r["id"])]
        a[0] += r["caught"] if r["bug"] else r["concern"]; a[1] += 1
    setups = sorted({r["setup"] for r in records}, key=["haiku", "sonnet", "haiku_checklist"].index)
    lines = ["| Item | Planted bug | " + " | ".join(setups) + " |", "|---|---|" + "---|" * len(setups)]
    for iid, kind, bug, *_ in ITEMS:
        cells = [f"{agg[(s, iid)][0]}/{agg[(s, iid)][1]}" for s in setups]
        lines.append(f"| {iid} | {bug or '(clean: false alarms)'} | " + " | ".join(cells) + " |")
    for label, pred in [("Recall (bugs caught)", lambda r: r["bug"]), ("False-alarm rate (clean items)", lambda r: not r["bug"])]:
        cells = []
        for s in setups:
            g = [r for r in records if r["setup"] == s and pred(r)]
            v = sum(r["caught"] if r["bug"] else r["concern"] for r in g)
            cells.append(f"**{v}/{len(g)}**")
        lines.append(f"| | {label} | " + " | ".join(cells) + " |")
    md = "\n".join(lines)
    print(md)
    (OUT / "summary.md").write_text(md + "\n")


if __name__ == "__main__":
    main()
