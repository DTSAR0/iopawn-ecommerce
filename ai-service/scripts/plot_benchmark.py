"""Plot measured benchmark JSON; no chart is generated without results."""

import argparse
import json
from pathlib import Path


def plot(report_path: Path, output_path: Path) -> None:
    import matplotlib.pyplot as plt

    report = json.loads(report_path.read_text())
    results = report.get("results")
    if not results:
        raise ValueError("Benchmark report has no measured results")
    names = list(results)
    precision = [results[name]["precision_at_k"] for name in names]
    latency = [results[name]["median_latency_ms"] for name in names]
    figure, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].bar(names, precision, color="#4d6aff")
    axes[0].set_ylim(0, 1)
    axes[0].set_title("Measured Precision@K")
    axes[1].bar(names, latency, color="#74839b")
    axes[1].set_title("Measured median latency (ms)")
    for axis in axes:
        axis.tick_params(axis="x", rotation=25)
    figure.tight_layout()
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.report, args.output)
