"""Memorisation and no-data-prior probes (single calls, no tools, no data).

  named   : names the paper and asks what it reported. Tests whether the model remembers the result.
  prior   : the agent's exact research question, with no data, asking for a best-guess OR per outcome.
            Scored with the same targets as the agents. If a no-data guess already gets direction right,
            direction accuracy says little about the agent's analysis.

Usage: uv run --python 3.12 --with anthropic python robustness/memorisation_probe.py [--models claude-haiku claude-sonnet-5] [--samples 3]
Writes robustness/results/probes/<model>.json and prints a table.
"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blind_agent"))
sys.path.insert(0, str(ROOT / "multi_agent_reasoning"))
import run_agent as ra  # noqa: E402
from score import TARGETS, key  # noqa: E402

PAPERS = {
    "paper_1": "Zhang C et al., 2015, Human Molecular Genetics: Mendelian randomization of leukocyte telomere length "
               "and lung cancer risk (overall, adenocarcinoma, squamous cell carcinoma)",
    "paper_2": "Kachuri L et al., 2019, International Journal of Epidemiology: Mendelian randomization of telomere "
               "length and lung cancer (overall, adenocarcinoma, squamous) and head and neck cancer",
    "paper_3": "Wang H et al., 2026, Naunyn-Schmiedeberg's Archives of Pharmacology: Mendelian randomization of "
               "medication use (salicylic acid and derivatives, opioids, antithrombotic agents, thyroid preparations, "
               "HMG-CoA reductase inhibitors, drugs used in diabetes) and lung cancer risk",
}
JSON_SPEC = ('End with a fenced ```json block: a list with one object per outcome, keys: outcome, or, p '
             '(your best guess of the p-value), confidence ("recalled" | "guessed").')


def ask(usage, client, model, prompt):
    r = usage.create(client, role="probe", model=model, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in r.content if b.type == "text")


def parse(text):
    m = re.findall(r"```json\s*(.*?)```", text, re.S)
    try:
        return json.loads(m[-1]) if m else []
    except json.JSONDecodeError:
        return []


def score(qid, rows):
    got = {}
    for r in rows if isinstance(rows, list) else []:
        k = key(str(r.get("outcome", "")), qid)
        if k in ("hnc_a", "hnc_b"):
            k = "hnc"
        if k and k not in got:
            got[k] = r
    d = s = 0
    for o, (t_or, t_sig) in TARGETS[qid].items():
        r = got.get(o)
        try:
            d += (float(r["or"]) > 1) == (t_or > 1)
            s += (float(r["p"]) < 0.05) == t_sig
        except (TypeError, ValueError, KeyError):
            pass
    return d, s, len(TARGETS[qid])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["claude-haiku", "claude-sonnet-5"])
    ap.add_argument("--samples", type=int, default=3)
    args = ap.parse_args()
    cfg = ra.load_env(); client = ra.make_client(cfg)
    out_dir = ROOT / "robustness/results/probes"; out_dir.mkdir(parents=True, exist_ok=True)
    qs = {p: json.loads((ROOT / f"blind_agent/questions/{p}.json").read_text())["question"] for p in PAPERS}
    print("| Model | Paper | Probe | Direction | Significance | Said 'recalled' |\n|---|---|---|---|---|---|")
    for model in args.models:
        usage = ra.Usage(budget_usd=3.0)
        rec = []
        for qid in PAPERS:
            prompts = {
                "named": f"What did this study report? {PAPERS[qid]}. Give the main IVW odds ratios for each outcome "
                         f"as reported in the paper. If you do not remember, give your best guess and say so. " + JSON_SPEC,
                "prior": f"Research question: {qs[qid]}\n\nYou have no data. Without looking anything up, give your best "
                         f"prior guess of the Mendelian randomization result for each outcome. " + JSON_SPEC,
            }
            for probe, prompt in prompts.items():
                for i in range(args.samples):
                    text = ask(usage, client, model, prompt)
                    rows = parse(text)
                    d, s, n = score(qid, rows)
                    rec.append({"paper": qid, "probe": probe, "sample": i, "dir": d, "sig": s, "n": n,
                                "recalled": sum(str(r.get("confidence", "")).lower().startswith("recall") for r in rows
                                                if isinstance(r, dict)),
                                "rows": rows, "text": text})
        (out_dir / f"{model}.json").write_text(json.dumps({"records": rec, "usage": usage.summary()}, indent=2))
        for qid in PAPERS:
            for probe in ("named", "prior"):
                g = [r for r in rec if r["paper"] == qid and r["probe"] == probe]
                print(f"| {model} | {qid} | {probe} | {sum(r['dir'] for r in g)}/{sum(r['n'] for r in g)} | "
                      f"{sum(r['sig'] for r in g)}/{sum(r['n'] for r in g)} | {sum(r['recalled'] for r in g)} |")
        print(f"  ({model}: ${usage.cost:.3f}, key spend now ${usage.key_spend})", file=sys.stderr)


if __name__ == "__main__":
    main()
