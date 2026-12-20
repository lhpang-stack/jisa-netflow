"""Display historical confirmation observations. This program uses model-level JSON only."""
import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

METHODS = ["ordinary_ae", "gc_fiw", "hard_selection_ae"]
LABELS = ["Ordinary AE", "GC-FIW", "Hard"]
COLORS = ["#575966", "#155786", "#b05824"]


def family_plot(datasets, destination):
    fig, axes = plt.subplots(1, 2, figsize=(7.25, 4.7), gridspec_kw={"width_ratios":[1.1, 1]})
    fig.subplots_adjust(left=.259, right=.99, bottom=.045, top=.87, wspace=.52)
    cmap = LinearSegmentedColormap.from_list("recall", ["#f4f6f5","#b1cdd3","#548c9b","#13475b"])
    for ax, dataset, name in zip(axes, datasets, ["CSE-CIC-IDS2018", "ToN-IoT"], strict=True):
        models = dataset["models"]
        names = sorted(models[0]["metrics"]["attack_recall"])
        values = np.array([[100*np.mean([m["metrics"]["attack_recall"][family]["recall"]
                                         for m in models if m["method"] == method])
                            for method in METHODS] for family in names])
        ax.imshow(values, aspect="auto", interpolation="nearest", cmap=cmap, vmin=0, vmax=100)
        for (i, j), v in np.ndenumerate(values):
            ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8.4,
                    color="white" if v > 65 else "#152b36")
        ax.set_xticks(range(3), ["AE","GC-FIW","Hard"], fontsize=8.5)
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(names)), names, fontsize=7.5)
        ax.set_title(name, loc="left", pad=21, fontweight="bold", fontsize=10)
        ax.tick_params(length=0, pad=3)
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.savefig(destination, bbox_inches="tight", pad_inches=.05)
    plt.close(fig)


def fpr_plot(datasets, destination):
    ton = next(d for d in datasets if d["dataset_id"] == "nf_ton_iot_v2")
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.65), sharey=True)
    fig.subplots_adjust(left=.17, right=.98, bottom=.24, top=.82, wspace=.27)
    for ax, nominal, limits in zip(axes, [1,5], [(.8,1.85),(4.5,9)], strict=True):
        for i, (method, color) in enumerate(zip(METHODS, COLORS, strict=True)):
            units = sorted((m for m in ton["models"] if m["method"] == method), key=lambda m:m["seed"])
            vals = [100*m["metrics"]["threshold_metrics"][f"fixed_fpr_{nominal}pct"]["false_positive_rate"] for m in units]
            ax.scatter(vals, i+np.linspace(-.13,.13,len(vals)), color=color, marker="o", s=23,
                       edgecolor="white", linewidths=.4, zorder=3)
            ax.plot([np.mean(vals)]*2, [i-.2,i+.2], color=color, linewidth=1.5)
        ax.set_xlim(limits)
        ax.axvline(nominal, linestyle="--", color=".35", linewidth=1)
        ax.set_xlabel("Observed FPR (%)", fontsize=9)
        ax.set_title(f"Nominal {nominal}%", loc="left", fontsize=10, fontweight="bold")
        ax.set_yticks([0,1,2], ["Ordinary AE","GC-FIW","Hard selection"])
        ax.tick_params(length=2, labelsize=8)
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="x", alpha=.17)
    axes[0].set_ylim(2.45,-.45)
    fig.savefig(destination, bbox_inches="tight", pad_inches=.05)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("historical", type=Path)
    parser.add_argument("figure_dir", type=Path)
    args = parser.parse_args()
    datasets = json.loads(args.historical.read_text())["datasets"]
    if [d["dataset_id"] for d in datasets] != ["nf_cse_cic_ids2018_v2","nf_ton_iot_v2"]:
        raise ValueError("Check dataset ordering")
    plt.rcParams.update({"pdf.fonttype":42,"font.family":"DejaVu Sans"})
    args.figure_dir.mkdir(parents=True, exist_ok=True)
    family_plot(datasets, args.figure_dir/"family-recall.pdf")
    fpr_plot(datasets, args.figure_dir/"ton-frozen-fpr.pdf")
