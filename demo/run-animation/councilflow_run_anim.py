"""Terminal animation of a CouncilFlow run. Standard library only, no network, no files.

Usage:
    python councilflow_run_anim.py            # random run, about 20 seconds
    python councilflow_run_anim.py --seed 7   # repeatable run
    python councilflow_run_anim.py --fast     # shorter run

Ctrl+C restores the cursor and exits.
"""
import argparse
import random
import os
import sys
import time

ROLES = ["Owner", "Planner", "Manager", "Worker", "Tester", "Reviewer", "Manager", "Planner", "Owner"]
SPINNER = "|/-\\"
TASKS = ["parse goal", "draft contract", "split slices", "edit files", "run checks", "audit diff", "reconcile", "accept"]
ESC = "\x1b["


def pipeline(current, done):
    parts = []
    for i, role in enumerate(ROLES):
        if i < done:
            parts.append(f"\x1b[32m{role}\x1b[0m")
        elif i == current:
            parts.append(f"\x1b[1;33m[{role}]\x1b[0m")
        else:
            parts.append(f"\x1b[90m{role}\x1b[0m")
    return " > ".join(parts)


def bar(frac, width=30):
    filled = int(frac * width)
    return "#" * filled + "-" * (width - filled)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--print-schedule", action="store_true")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    budget = 8 if args.fast else 20
    # random seconds per stage, scaled to the budget
    weights = [rng.uniform(0.5, 1.5) for _ in ROLES]
    scale = budget / sum(weights)
    durations = [w * scale for w in weights]

    if args.print_schedule:
        for dur in durations:
            print(dur)
        return

    os.system("")  # enables ANSI on Windows consoles
    sys.stdout.write(f"{ESC}?25l")  # hide cursor
    try:
        tick = 0
        for stage, dur in enumerate(durations):
            task = rng.choice(TASKS)
            start = time.monotonic()
            while True:
                elapsed = time.monotonic() - start
                if elapsed >= dur:
                    break
                tick += 1
                spin = SPINNER[tick % len(SPINNER)]
                overall = (sum(durations[:stage]) + elapsed) / budget
                line = (
                    f"\r{ESC}2K CouncilFlow run  {spin}  [{bar(min(overall, 1.0))}] {int(min(overall,1)*100):3d}%\n"
                    f"{ESC}2K  {pipeline(stage, stage)}\n"
                    f"{ESC}2K  {ROLES[stage]}: {task}...\r{ESC}1A"
                )
                sys.stdout.write(line)
                sys.stdout.flush()
                time.sleep(0.08)
        sys.stdout.write(f"\r{ESC}2K CouncilFlow run  done  [{bar(1.0)}] 100%\n")
        sys.stdout.write(f"{ESC}2K  {pipeline(len(ROLES), len(ROLES))}\n")
        sys.stdout.write(f"{ESC}2K  Run complete (random sample, no real work done).\n")
    except KeyboardInterrupt:
        sys.stdout.write("\nStopped.\n")
    finally:
        sys.stdout.write(f"{ESC}?25h")  # show cursor
        sys.stdout.flush()


if __name__ == "__main__":
    main()
