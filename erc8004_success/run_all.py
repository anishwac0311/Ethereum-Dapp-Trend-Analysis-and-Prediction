"""Run the ERC-8004 success pipeline end to end.

  python erc8004_success/run_all.py                 # everything
  python erc8004_success/run_all.py --from build    # rebuild labels/features/model only
  python erc8004_success/run_all.py --daily         # scheduled refresh: new outcome events,
                                                    # file + endpoint snapshots, rebuild
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = [
    ("registry", ["collect_registry.py", "--chain", "base", "eth"]),
    ("files", ["collect_files.py", "--chain", "base", "eth"]),
    ("probe", ["probe_endpoints.py", "--chain", "base", "eth"]),
    ("payments", ["collect_payments.py", "--chain", "base"]),
    ("build", ["build_dataset.py"]),
    ("model", ["model.py"]),
    ("external", ["external_8004scan.py"]),
    ("dashboard", ["../demo/script/build_agents.py"]),
]
DAILY = {"registry", "files", "probe", "build", "dashboard"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default=STEPS[0][0], choices=[s for s, _ in STEPS])
    ap.add_argument("--daily", action="store_true")
    args = ap.parse_args()
    names = [s for s, _ in STEPS]
    for name, cmd in STEPS[names.index(args.start):]:
        if args.daily and name not in DAILY:
            continue
        print(f"\n=== {name} ===", flush=True)
        subprocess.run([sys.executable, "-W", "ignore", str(HERE / cmd[0]), *cmd[1:]], check=True, cwd=HERE.parent)


if __name__ == "__main__":
    main()
