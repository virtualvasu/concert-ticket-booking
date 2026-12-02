"""Figure: offers and payment attempts per second, baseline vs bucket (experiment 1).

Usage: .venv/bin/python report/make_surge_figure.py runs/exp1_baseline-* runs/exp1_bucket-* report/figures/surge
"""

import collections
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"baseline": "#2563eb", "bucket": "#f59e0b"}


def per_second(run: Path, event: str) -> tuple[list[int], list[int]]:
    events = [json.loads(line) for line in (run / "trace.jsonl").open()]
    t0 = min(datetime.fromisoformat(e["ts"]) for e in events if e["type"] == "sale_started")
    counts = collections.Counter(
        int((datetime.fromisoformat(e["ts"]) - t0).total_seconds()) for e in events if e["type"] == event
    )
    end = max(counts) if counts else 0
    xs = list(range(end + 1))
    return xs, [counts.get(x, 0) for x in xs]


def main() -> None:
    baseline, bucket, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.4), sharey=True)
    for ax, (event, title) in zip(axes, [("offer_made", "Seats handed out (holds/s)"), ("payment_attempt", "Payment attempts/s")]):
        for name, run in [("baseline", baseline), ("bucket", bucket)]:
            xs, ys = per_second(run, event)
            ax.plot(xs, ys, color=COLORS[name], lw=1.3, label=f"{name} (peak {max(ys)})")
        ax.set_title(title, fontsize=9)
        ax.set_xlabel("Time since sale start (s)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(fontsize=7, frameon=False)
    axes[0].set_ylabel("per second", fontsize=8)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".png"), dpi=200)


if __name__ == "__main__":
    main()
