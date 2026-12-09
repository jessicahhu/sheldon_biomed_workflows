#!/bin/zsh
# Wait for the gateway to recover (one tiny Haiku call every 10 min, up to 24 h), then run every remaining
# paid experiment. Safe to re-run: each step resumes or tops up.
set -u
ROOT=${0:A:h}/..
cd $ROOT
export KEY_SPEND_CAP=${KEY_SPEND_CAP:-142} PYTHONUNBUFFERED=1
LOG=robustness/results/wait_and_run.log
healthy() {
  (cd blind_agent && uv run -q --python 3.12 --with anthropic python - <<'PY'
import run_agent as ra, sys
c = ra.make_client(ra.load_env()).with_options(timeout=45, max_retries=0)
try:
    c.messages.create(model="claude-haiku", max_tokens=5, messages=[{"role": "user", "content": "OK"}]); sys.exit(0)
except Exception as e:
    print(str(e)[:120]); sys.exit(1)
PY
  )
}
for i in $(seq 1 144); do
  if healthy >> $LOG 2>&1; then echo "$(date) gateway healthy" >> $LOG; break; fi
  echo "$(date) gateway down (check $i)" >> $LOG
  [ $i -eq 144 ] && { echo "gave up after 24 h" >> $LOG; exit 2; }
  /bin/sleep 600
done
echo "$(date) checker benchmark" >> $LOG
uv run -q --python 3.12 --with anthropic python robustness/checker_benchmark.py --samples 3 >> $LOG 2>&1
for pass in 1 2; do
  echo "$(date) ablation pass $pass" >> $LOG
  healthy >> $LOG 2>&1 || { echo "gateway down again" >> $LOG; break; }
  zsh robustness/run_ablation.sh >> $LOG 2>&1
done
uv run -q --python 3.12 --with pandas --with scipy python robustness/rescore.py > robustness/results/rescore_report.txt 2>&1
echo "$(date) all done" >> $LOG
