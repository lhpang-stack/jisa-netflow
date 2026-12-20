from pathlib import Path
import sys
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch, FancyArrowPatch
LANGUAGE='en'
COLORS={'negative':'#B91C1C','positive':'#009E73','ordinary_ae':'#6B7280','gc_fiw':'#0072B2','hard_selection_ae':'#D55E00'}

def save_figure(fig, stem, figure_dir):
    figure_dir.mkdir(exist_ok=True, parents=True)
    fig.savefig(figure_dir / (stem+'.pdf'),bbox_inches='tight',pad_inches=.04)
    plt.close(fig)

def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    width: float,
    height: float,
    text: str,
    facecolor: str,
    edgecolor: str = "#4B5563",
    fontsize: float = 10.5,
) -> None:
    patch = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0.015,rounding_size=0.025",
        linewidth=1.3,
        facecolor=facecolor,
        edgecolor=edgecolor,
    )
    ax.add_patch(patch)
    ax.text(x + width / 2, y + height / 2, text, ha="center", va="center", fontsize=fontsize)

def arrow(
    ax: plt.Axes, start: tuple[float, float], end: tuple[float, float], color: str = "#64748B"
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=12,
            linewidth=1.25,
            color=color,
            shrinkA=3,
            shrinkB=3,
        )
    )

def figure_workflow(figure_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(13.4, 5.4))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    headings = ["1  ASSIGN SOURCE RECORDS", "2  ALLOCATE CAPACITY", "3  FREEZE AND EVALUATE"] if LANGUAGE == "en" else ["1  隔离数据角色", "2  分配重构容量", "3  冻结并评估"]
    for x, heading in zip([0.02, 0.36, 0.72], headings, strict=True):
        ax.text(x, 0.93, heading, fontsize=9, weight="bold", color="#263442")
        ax.plot([x, x + 0.26], [0.905, 0.905], color="#263442", lw=1.0)

    source = "4 NetFlow v2 domains\n75,987,976 source records" if LANGUAGE == "en" else "四个 NetFlow v2 域\n75,987,976 条源记录"
    draw_box(ax, 0.02, 0.69, 0.26, 0.13, source, "#F5F7FA", edgecolor="#8A96A3", fontsize=9)
    roles = [
        ("Normal AE fit", "50k", "#E9EEF3"),
        ("Labeled importance", "30k", "#E7F3EF"),
        ("Development", "30k", "#F3F1E8"),
        ("Normal calibration", "15k", "#E9EEF3"),
        ("Balanced test", "60k", "#F4ECEC"),
        ("Natural test", "100k", "#F4ECEC"),
    ] if LANGUAGE == "en" else [
        ("正常 AE 训练", "5万", "#E9EEF3"), ("带标签重要性", "3万", "#E7F3EF"),
        ("开发验证", "3万", "#F3F1E8"), ("正常阈值校准", "1.5万", "#E9EEF3"),
        ("平衡测试", "6万", "#F4ECEC"), ("自然测试", "10万", "#F4ECEC"),
    ]
    for i, (name, n, color) in enumerate(roles):
        y = 0.60 - i * 0.083
        ax.add_patch(Rectangle((0.02, y), 0.26, 0.064, facecolor=color, edgecolor="white", lw=0.8))
        ax.text(0.032, y + 0.032, name, va="center", fontsize=7.8)
        ax.text(0.267, y + 0.032, n, va="center", ha="right", fontsize=7.8, weight="semibold")
    ax.text(0.02, 0.055, "Distinct source rows and 41-field signatures" if LANGUAGE == "en" else "模式与源行双重隔离", fontsize=7.5, color="#596674")

    method_specs = [
        ("Ordinary AE", "Uniform reconstruction", COLORS["ordinary_ae"], 0.71),
        ("GC-FIW", "Continuous group-mass allocation", COLORS["gc_fiw"], 0.49),
        ("Hard selection", "Discrete semantic support", COLORS["hard_selection_ae"], 0.27),
    ] if LANGUAGE == "en" else [
        ("普通 AE", "均匀重构", COLORS["ordinary_ae"], 0.71),
        ("GC-FIW", "连续组质量分配", COLORS["gc_fiw"], 0.49),
        ("硬筛选", "离散语义支持", COLORS["hard_selection_ae"], 0.27),
    ]
    for name, desc, color, y in method_specs:
        ax.add_patch(Rectangle((0.38, y), 0.27, 0.13, facecolor="white", edgecolor=color, lw=1.3))
        ax.add_patch(Rectangle((0.38, y), 0.012, 0.13, facecolor=color, edgecolor=color))
        ax.text(0.408, y + 0.083, name, fontsize=9, weight="semibold")
        ax.text(0.408, y + 0.040, desc, fontsize=7.4, color="#596674")
    ax.text(0.38, 0.12, "Labels: importance + development selection" if LANGUAGE == "en" else "标签用于重要性估计及开发选择", fontsize=7.0, color=COLORS["positive"])
    ax.text(0.38, 0.075, "AE parameter updates remain normal-only" if LANGUAGE == "en" else "AE 参数更新始终仅用正常样本", fontsize=7.4, color="#596674")

    eval_specs = [
        ("Exploration", "4 domains × 5 seeds", "breadth and trade-offs", "#F3F1E8", 0.69),
        ("Within-archive confirmation", "2 domains × 5 seeds × 3 methods", "frozen models, thresholds, and samples", "#E7F3EF", 0.43),
        ("Input audit", "Check full inputs and hard supports", "Report shared records and affected families", "#ECEAF2", 0.17),
    ] if LANGUAGE == "en" else [
        ("探索", "4 域 × 5 种子", "广度与方法取舍", "#F3F1E8", 0.69),
        ("独立确认", "2 域 × 5 种子 × 3 方法", "冻结模型、阈值和样本", "#E7F3EF", 0.43),
        ("有边界的结论", "总体 + 家族 + FPR", "效应与解释边界", "#ECEAF2", 0.17),
    ]
    for title, scale, note, color, y in eval_specs:
        ax.add_patch(Rectangle((0.74, y), 0.24, 0.16, facecolor=color, edgecolor="#8A96A3", lw=0.8))
        ax.text(0.758, y + 0.108, title, fontsize=8.8, weight="semibold")
        ax.text(0.758, y + 0.071, scale, fontsize=7.5)
        ax.text(0.758, y + 0.032, note, fontsize=7, color="#596674")
    arrow(ax, (0.28, 0.52), (0.36, 0.52))
    arrow(ax, (0.65, 0.52), (0.72, 0.52))
    arrow(ax, (0.86, 0.43), (0.86, 0.34))
    arrow(ax, (0.86, 0.69), (0.86, 0.60))
    save_figure(fig, "fig01_research_workflow", figure_dir)

def figure_method_flow_en(figure_dir: Path) -> None:
    """英文单页方法示意图，保持缩至正文宽度后公式仍可读。"""
    fig, ax = plt.subplots(figsize=(7.4, 7.2))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def box(x, y, width, height, color, edge):
        ax.add_patch(Rectangle((x, y), width, height, facecolor=color, edgecolor=edge, lw=1))

    for y, label in (
        (0.967, "a  ESTIMATE SEMANTIC IMPORTANCE"),
        (0.747, "b  MAP IMPORTANCE TO ENCODED COLUMNS"),
        (0.235, "c  SELECT AN ALLOCATION IN LABELED DEVELOPMENT"),
    ):
        ax.text(0.035, y, label, fontsize=10, weight="bold", color="#263442")
    box(0.035, 0.805, 0.93, 0.125, "#F5F7FA", "#8A96A3")
    ax.text(0.057, 0.894, "RF fitted on an isolated labeled role", fontsize=11, weight="semibold")
    ax.text(0.057, 0.852, r"Column importance $a_k$  $\longrightarrow$  group importance $I_j=\sum_{k\in G_j}a_k$", fontsize=10)
    arrow(ax, (0.50, 0.803), (0.50, 0.773))

    box(0.035, 0.425, 0.425, 0.285, "#F9F1F1", "#B96A70")
    box(0.505, 0.425, 0.46, 0.285, "#EFF6FA", COLORS["gc_fiw"])
    ax.text(0.055, 0.670, "Historical second floor", fontsize=10.5, weight="semibold", color=COLORS["negative"])
    ax.text(0.055, 0.612, r"Split floored group: $q_j/|G_j|$", fontsize=10.5)
    ax.text(0.055, 0.553, r"Floor each column again at $\epsilon$", fontsize=10.5)
    ax.text(0.055, 0.491, r"Group mass: $\max(q_j,|G_j|\epsilon)$", fontsize=10)
    ax.text(0.055, 0.450, "Width can inflate intended mass", fontsize=9, color=COLORS["negative"])
    ax.text(0.526, 0.670, "GC-FIW importance component", fontsize=10.5, weight="semibold", color=COLORS["gc_fiw"])
    ax.text(0.526, 0.612, r"Floor once: $q_j=\max(I_j/\bar I,\epsilon)$", fontsize=10)
    ax.text(0.526, 0.553, r"Distribute: $u_k=q_j/|G_j|$", fontsize=10.5)
    ax.text(0.526, 0.503, r"Conserved mass: $\sum_{k\in G_j}u_k=q_j$", fontsize=10)
    ax.text(0.526, 0.444, "Fixed semantic weights; before mixing", fontsize=9, color=COLORS["gc_fiw"])
    arrow(ax, (0.735, 0.424), (0.735, 0.399), COLORS["gc_fiw"])
    box(0.035, 0.282, 0.93, 0.11, "#F5F7FA", "#8A96A3")
    ax.text(0.055, 0.359, r"Mix with ordinary MSE: $w_k=1+\lambda(u_k/\bar u-1)$", fontsize=10.5)
    ax.text(0.055, 0.312, r"Final group share: $(1-\lambda)|G_j|/d+\lambda q_j/\sum_\ell q_\ell$", fontsize=10.5)

    for x, width, title, note, color in (
        (0.035, 0.425, "Continuous: loss + score", r"All columns; $\lambda=0.25,\ 0.50,\ 1.00$", COLORS["gc_fiw"]),
        (0.505, 0.46, "Hard: top-ranked groups", "Retain 25%, 50%, or 75%; refit AE", COLORS["hard_selection_ae"]),
    ):
        box(x, 0.095, width, 0.105, "white", color)
        ax.text(x + 0.020, 0.162, title, fontsize=10.5, weight="semibold", color=color)
        ax.text(x + 0.020, 0.121, note, fontsize=8.5)
    ax.text(0.035, 0.044, "AE updates and threshold calibration use normal records only.", fontsize=10)
    save_figure(fig, "fig02_gc_fiw_method_flow", figure_dir)

if __name__=='__main__':
    plt.rcParams.update({'pdf.fonttype':42,'font.family':'DejaVu Sans'})
    output=Path(sys.argv[1])
    figure_workflow(output)
    figure_method_flow_en(output)
