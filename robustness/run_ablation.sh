#!/bin/zsh
# Remaining paid experiments (Haiku only). Resumable: each condition is topped up to its target number of
# completed runs (runs with a result.json), so re-running the script never repeats finished work.
# Every call stops if the gateway key's total spend passes KEY_SPEND_CAP; each run is capped at $3.
#
#   zsh robustness/run_ablation.sh            # all experiments
#   KEY_SPEND_CAP=140 zsh robustness/run_ablation.sh
#
# Then: uv run --python 3.12 --with pandas --with scipy python robustness/rescore.py
set -u
cd "${0:A:h}/../blind_agent"
export KEY_SPEND_CAP=${KEY_SPEND_CAP:-142} PYTHONUNBUFFERED=1
LOG=../robustness/results/ablation_logs; mkdir -p $LOG

top_up() {  # question  condition-tag  target  [--workflow file]
  local q=$1 tag=$2 target=$3; shift 3
  local id=${q:t:r}
  local have=$(ls -d runs/$id/claude-haiku_${tag}_*/result.json(N) 2>/dev/null | wc -l | tr -d ' ')
  local need=$(( target - have ))
  echo "== $id / $tag: $have done, launching $(( need > 0 ? need : 0 ))"
  for i in $(seq 1 $need); do
    uv run -q --python 3.12 --with anthropic python run_agent.py $q --model claude-haiku --budget-usd 3 "$@" \
      > $LOG/${id}_${tag}_$(date +%H%M%S)_$i.log 2>&1 &
    /bin/sleep 2
  done
}

# 1. Workflow ablation on paper 2 (both traps fire there): 4 runs per condition
top_up questions/paper_2.json baseline     4
top_up questions/paper_2.json mr           4 --workflow workflows/mr.md
top_up questions/paper_2.json mr-tworules  4 --workflow workflows/mr-tworules.md
top_up questions/paper_2.json placebo      4 --workflow workflows/placebo.md
wait
# 2. Mirror control: data imply the opposite of the published direction
top_up questions/paper_2_mirror.json baseline 2
top_up questions/paper_2_mirror.json mr       2 --workflow workflows/mr.md
wait
echo "done; key spend cap was \$$KEY_SPEND_CAP"
