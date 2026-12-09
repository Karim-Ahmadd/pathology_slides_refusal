"""Method-section schematics (methodology §3-§6, §10, §15c, §17). SCHEMATICS: they show no data and no result numbers
(CLAUDE.md figures rule, "Schematic diagrams"); every figure is labelled "Schematic" in its own corner.

Outputs figures/out/<name>.{pdf,png,json}:
- schematic_pipeline   how one query is searched, voted on and answered or refused (§3, §5, §6)
- schematic_scores     what the three refusal scores look at (§5)
- schematic_combined   the two combined scores: r1 + r3, and layer consensus (§15c)
- schematic_threshold  answered vs refused, risk and coverage, and the strict-to-loose threshold scan (§4, §6)
- schematic_design     the three stages and the two post-study additions (§10, §15c, §17)
- schematic_concept    Fig. 1 (M6c; confirmed at M6d): a standard engine answers a query whose diagnosis the archive lacks;
                       an archive-aware engine refuses (§1, §6); plain coloured squares, no tile image

    python figures/fig_method.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import save_figure, use_style  # noqa: E402

INK, SOFT, BLUE, VERM, GREEN, GREY = "#14213D", "#4A5568", "#0072B2", "#D55E00", "#009E73", "#9A9A9A"
LIGHT_B, LIGHT_V, LIGHT_GREY = "#E3EEF7", "#FBE7DA", "#EFEFEC"
DIAG = {"A": BLUE, "B": VERM, "C": GREEN, "D": "#CC79A7"}


def _ax(fig, w: float, h: float):
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return ax


def box(ax, x, y, w, h, title, body="", fc=LIGHT_B, ec=BLUE, tsize=10.5, bsize=8.5):
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.25", fc=fc, ec=ec, lw=1.4))
    if body:
        ax.text(x + w / 2, y + h - 0.32, title, ha="center", va="top", fontsize=tsize, weight="bold", color=INK)
        ax.text(x + w / 2, y + h - 0.95, body, ha="center", va="top", fontsize=bsize, color=SOFT, linespacing=1.35)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=tsize, weight="bold", color=INK)


def arrow(ax, x1, y1, x2, y2, color=INK, text=None, tdx=0.0, tdy=0.18):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5, mutation_scale=14, shrinkA=0, shrinkB=0))
    if text:
        ax.text((x1 + x2) / 2 + tdx, (y1 + y2) / 2 + tdy, text, ha="center", va="bottom", fontsize=8.5, color=color,
                weight="bold")


def tag(ax, w, h):
    ax.text(w - 0.1, 0.1, "Schematic (no data)", ha="right", va="bottom", fontsize=7.5, color=GREY, style="italic")


def tiles(ax, x, y, n=6, s=0.32, color="#C9A3C4"):
    from matplotlib.patches import Rectangle
    for i in range(n):
        ax.add_patch(Rectangle((x + (i % 3) * (s + 0.06), y - (i // 3) * (s + 0.06)), s, s, fc=color, ec="white",
                               lw=0.8))


def fig_pipeline() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle
    W, H = 16.0, 6.4
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    box(ax, 0.2, 3.55, 3.0, 2.5, "1  Query patient", "tissue tiles from\nthe patient's slide\n\n\n", fc=LIGHT_GREY, ec=GREY)
    tiles(ax, 1.15, 4.25)
    arrow(ax, 3.2, 4.8, 4.0, 4.8)
    box(ax, 4.0, 3.55, 3.4, 2.5, "2  Frozen AI model",
        "turns each tile into a\nlist of numbers (features)\nCONCHv1.5 · UNI2-h ·\nVirchow2 · ResNet-50\n(M5: + TITAN, whole slide)")
    arrow(ax, 7.4, 4.8, 8.2, 4.8)
    box(ax, 8.2, 3.55, 3.6, 2.5, "3  Search the archive",
        "compare with every\narchive patient;\nkeep the 5 most similar\n(nearest = most alike)")
    ax.text(10.0, 6.25, "Archive: past patients with known diagnoses", ha="center", va="bottom", fontsize=8.5,
            color=SOFT, style="italic")
    arrow(ax, 11.8, 4.8, 12.6, 4.8)
    box(ax, 12.6, 3.55, 3.2, 2.5, "4  Top-5 and vote", "the most common\ndiagnosis among the\n5 is the suggestion\n\n")
    for i, d in enumerate("AAABC"):
        ax.add_patch(Rectangle((12.95 + i * 0.52, 3.8), 0.44, 0.44, fc=DIAG[d], ec="white"))
        ax.text(13.17 + i * 0.52, 4.02, d, ha="center", va="center", fontsize=8, color="white", weight="bold")
    arrow(ax, 14.2, 3.55, 14.2, 2.95)
    box(ax, 12.0, 0.75, 3.8, 2.2, "5  Refusal score", "how trustworthy is\nthis result? (from the\nsimilarities and the vote)")
    arrow(ax, 12.0, 1.85, 10.6, 1.85)
    ax.add_patch(Polygon([(8.9, 1.85), (9.75, 2.85), (10.6, 1.85), (9.75, 0.85)], closed=True, fc="white", ec=INK,
                         lw=1.4))
    ax.text(9.75, 1.85, "score\nabove the\nthreshold?", ha="center", va="center", fontsize=8.5, color=INK)
    arrow(ax, 8.9, 2.3, 7.0, 2.6, color=BLUE, text="yes", tdy=0.05)
    arrow(ax, 8.9, 1.4, 7.0, 1.1, color=VERM, text="no", tdy=-0.5)
    box(ax, 2.6, 2.05, 4.4, 1.1, "Answer: show the 5 cases", fc=LIGHT_B, ec=BLUE, tsize=9.5)
    box(ax, 2.6, 0.55, 4.4, 1.1, "Refuse: “no adequate match”", fc=LIGHT_V, ec=VERM, tsize=9.5)
    ax.text(0.25, 1.85, "6  Decide", ha="left", va="center", fontsize=10.5, weight="bold", color=INK)
    tag(ax, W, H)
    save_figure(fig, "schematic_pipeline", __file__, [])
    plt.close(fig)


def _list(ax, x, y, items, width=3.0):
    """A top-5 list: rank, coloured diagnosis square, similarity bar (no scale)."""
    from matplotlib.patches import Rectangle
    for i, (d, s) in enumerate(items):
        yy = y - i * 0.62
        ax.text(x, yy + 0.2, f"#{i + 1}", ha="left", va="center", fontsize=8, color=SOFT)
        ax.add_patch(Rectangle((x + 0.45, yy), 0.4, 0.4, fc=DIAG[d], ec="white"))
        ax.text(x + 0.65, yy + 0.2, d, ha="center", va="center", fontsize=8, color="white", weight="bold")
        ax.add_patch(Rectangle((x + 1.0, yy + 0.05), width * s, 0.3, fc="#B8C4D6", ec="none"))
    return [y - i * 0.62 for i in range(len(items))]


def fig_scores() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    W, H = 16.0, 6.6
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    items = [("A", 0.95), ("A", 0.90), ("B", 0.78), ("A", 0.74), ("C", 0.70)]
    heads = [("r₁  Closeness", "Is anything close?", "similarity of the best match"),
             ("r₂  Margin", "Is the winner clearly ahead?", "best match minus the best case\nwith another diagnosis"),
             ("r₃  Agreement", "Do the neighbours agree?", "share of the 5 with the\nvoted diagnosis")]
    for k, (t, q, d) in enumerate(heads):
        x0 = 0.3 + k * 5.25
        ax.add_patch(Rectangle((x0, 0.55), 5.0, 5.85, fc="#FBFAF7", ec="#D9D6CC", lw=1.0))
        ax.text(x0 + 0.25, 6.05, t, ha="left", va="center", fontsize=11, weight="bold", color=INK)
        ax.text(x0 + 0.25, 5.55, q, ha="left", va="center", fontsize=9, color=VERM, weight="bold")
        ys = _list(ax, x0 + 0.3, 4.6, items)
        if k == 0:
            ax.add_patch(Rectangle((x0 + 1.24, ys[0] - 0.01), 3.0 * 0.95 + 0.12, 0.42, fc="none", ec=INK, lw=1.6))
        if k == 1:
            xa, xb = x0 + 1.3 + 3.0 * 0.95, x0 + 1.3 + 3.0 * 0.78
            ax.plot([xa, xa], [ys[0] + 0.4, ys[2] - 0.05], color=INK, lw=0.9, ls=":")
            ax.plot([xb, xb], [ys[2] + 0.4, ys[2] - 0.05], color=INK, lw=0.9, ls=":")
            ax.annotate("", xy=(xb, ys[2] - 0.2), xytext=(xa, ys[2] - 0.2),
                        arrowprops=dict(arrowstyle="<->", color=INK, lw=1.3))
            ax.text((xa + xb) / 2, ys[2] - 0.45, "gap", ha="center", va="top", fontsize=8.5, color=INK, weight="bold")
        if k == 2:
            for i, (dd, _) in enumerate(items):
                ax.add_patch(Rectangle((x0 + 0.72, ys[i] - 0.03), 0.46, 0.46, fc="none",
                                       ec=INK if dd == "A" else "none", lw=1.6))
            ax.text(x0 + 2.6, ys[4] - 0.42, "3 of 5 agree with the vote (A)", ha="center", va="top", fontsize=8.5,
                    color=INK)
        ax.text(x0 + 0.25, 1.05, d, ha="left", va="center", fontsize=8.5, color=SOFT, linespacing=1.3)
    ax.text(0.3, 0.2, "Bars = similarity to the query (longer = more alike); letters = diagnoses. "
            "High score → answer; low score → refuse.", ha="left", va="bottom", fontsize=8, color=SOFT)
    tag(ax, W, H)
    save_figure(fig, "schematic_scores", __file__, [])
    plt.close(fig)


def fig_combined() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    W, H = 16.0, 6.6
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    # left: r1 + r3
    ax.add_patch(Rectangle((0.3, 0.55), 5.2, 5.85, fc="#FBFAF7", ec="#D9D6CC", lw=1.0))
    ax.text(0.55, 6.05, "r\u2081 + r\u2083 combination", ha="left", va="center", fontsize=11, weight="bold", color=INK)
    ax.text(0.55, 5.55, "Close AND agreeing?", ha="left", va="center", fontsize=9, color=VERM, weight="bold")
    for i, (lab, frac) in enumerate([("r\u2081 closeness", 0.8), ("r\u2083 agreement", 0.6)]):
        y = 4.5 - i * 1.0
        ax.text(0.55, y + 0.45, lab, ha="left", va="center", fontsize=8.5, color=SOFT)
        ax.add_patch(Rectangle((0.55, y - 0.05), 4.0, 0.3, fc="#E6E3DA", ec="none"))
        ax.add_patch(Rectangle((0.55, y - 0.05), 4.0 * frac, 0.3, fc=BLUE, ec="none"))
    ax.annotate("", xy=(2.55, 2.1), xytext=(2.55, 2.75), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3))
    ax.add_patch(Rectangle((0.55, 1.6), 4.0, 0.3, fc="#E6E3DA", ec="none"))
    ax.add_patch(Rectangle((0.55, 1.6), 4.0 * 0.7, 0.3, fc=VERM, ec="none"))
    ax.text(0.55, 1.15, "average of the two ranks \u2192 one score", ha="left", va="center", fontsize=8.5, color=INK,
            weight="bold")
    ax.text(0.55, 0.8, "rank = how high it is among the archive's own cases", ha="left", va="center", fontsize=7.5,
            color=SOFT)
    # right: layer consensus
    ax.add_patch(Rectangle((5.8, 0.55), 9.9, 5.85, fc="#FBFAF7", ec="#D9D6CC", lw=1.0))
    ax.text(6.05, 6.05, "Layer consensus", ha="left", va="center", fontsize=11, weight="bold", color=INK)
    ax.text(6.05, 5.55, "Does the model agree with itself at other layers?", ha="left", va="center", fontsize=9,
            color=VERM, weight="bold")
    rows = [("other layer 1", "AABCC"), ("other layer 2", "AAABC"), ("other layer 3", "AAAAB"),
            ("search layer (as before)", "AAABC")]
    for i, (lab, seq) in enumerate(rows):
        y = 4.85 - i * 0.78
        ax.add_patch(Rectangle((6.1, y - 0.28), 2.6, 0.56, fc=LIGHT_B if i < 3 else "#C9D9EC", ec=BLUE, lw=1.0))
        ax.text(7.4, y, lab, ha="center", va="center", fontsize=7.8, color=INK, weight="bold" if i == 3 else None)
        ax.annotate("", xy=(9.2, y), xytext=(8.75, y), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.1))
        ax.text(9.25, y + 0.42, "its own top-5" if i == 0 else "", ha="left", va="bottom", fontsize=7.5, color=SOFT)
        for j, d in enumerate(seq):
            ax.add_patch(Rectangle((9.3 + j * 0.5, y - 0.2), 0.42, 0.42, fc=DIAG[d], ec="white"))
            ax.text(9.51 + j * 0.5, y + 0.01, d, ha="center", va="center", fontsize=7.5, color="white", weight="bold")
        n = seq.count("A")
        ax.text(12.0, y, f"{n} of 5 say A", ha="left", va="center", fontsize=8.5, color=INK)
    ax.text(6.05, 1.55, "The vote (A) comes from the search layer, as before. Each other layer repeats the\n"
            "search; the more of them that also point to A, the more the answer is trusted.\n"
            "(ViTs: layers at 1/3, 1/2 and 3/4 depth; ResNet-50: layers 1, 2 and 4.)", ha="left", va="center",
            fontsize=8.3, color=INK)
    ax.text(6.05, 0.85, "Combined with r\u2081 and r\u2083 into one score (the \u201cr\u2081 + r\u2083 + layers\u201d score).",
            ha="left", va="center", fontsize=8.3, color=SOFT)
    tag(ax, W, H)
    save_figure(fig, "schematic_combined", __file__, [])
    plt.close(fig)


def fig_threshold() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    W, H = 16.0, 6.4
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    ax.text(0.3, 6.05, "Answer or refuse", ha="left", va="center", fontsize=11, weight="bold", color=INK)
    ax.annotate("", xy=(0.9, 5.4), xytext=(0.9, 0.7), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3))
    ax.text(0.6, 3.05, "refusal score", rotation=90, ha="center", va="center", fontsize=8.5, color=SOFT)
    pts = [(1.6, 5.0, "m"), (2.6, 4.7, "m"), (3.6, 4.4, "m"), (2.1, 4.1, "w"), (4.4, 3.9, "m"), (3.1, 3.6, "n"),
           (1.8, 2.7, "n"), (3.9, 2.4, "m"), (2.7, 2.0, "n"), (4.6, 1.6, "n"), (1.6, 1.2, "n"), (3.4, 1.1, "w")]
    sty = {"m": (BLUE, "o"), "w": (VERM, "X"), "n": (VERM, "s")}
    for x, y, k in pts:
        c, mk = sty[k]
        ax.scatter([x], [y], color=c, marker=mk, s=46, zorder=3)
    ax.plot([1.0, 5.2], [3.2, 3.2], color=INK, lw=2.0)
    ax.text(5.3, 3.2, "threshold", ha="left", va="center", fontsize=9, color=INK, weight="bold")
    ax.text(5.3, 4.4, "answered", ha="left", va="center", fontsize=9, color=BLUE, weight="bold")
    ax.text(5.3, 1.9, "refused", ha="left", va="center", fontsize=9, color=VERM, weight="bold")
    ax.scatter([0.55], [0.25], color=BLUE, marker="o", s=30)
    ax.text(0.75, 0.25, "match, right vote", fontsize=7.5, va="center", color=SOFT)
    ax.scatter([2.85], [0.25], color=VERM, marker="X", s=30)
    ax.text(3.05, 0.25, "match, wrong vote", fontsize=7.5, va="center", color=SOFT)
    ax.scatter([5.1], [0.25], color=VERM, marker="s", s=30)
    ax.text(5.3, 0.25, "no match", fontsize=7.5, va="center", color=SOFT)
    ax.add_patch(Rectangle((6.8, 2.2), 3.6, 3.4, fc="#FBFAF7", ec="#D9D6CC"))
    ax.text(7.05, 5.2, "Two numbers", ha="left", va="center", fontsize=10.5, weight="bold", color=INK)
    ax.text(7.05, 4.55, "Coverage = share answered", ha="left", va="center", fontsize=9, color=INK)
    ax.text(7.05, 3.85, "Risk = share wrong among\nthe answered", ha="left", va="center", fontsize=9, color=INK)
    ax.text(7.05, 2.85, "wrong = a wrong vote, or any\nanswer to a no-match query", ha="left", va="center",
            fontsize=8, color=SOFT)
    ax.text(11.0, 6.05, "Choosing the threshold with a guarantee", ha="left", va="center", fontsize=11, weight="bold",
            color=INK)
    ax.text(11.0, 5.45, "on calibration patients, strict → loose:", ha="left", va="center", fontsize=8.5,
            color=SOFT)
    res = [True, True, True, True, False, None]
    for i, ok in enumerate(res):
        y = 4.75 - i * 0.62
        ax.text(11.1, y, f"τ{chr(0x2081 + i)}", ha="left", va="center", fontsize=9.5, color=INK)
        if ok is None:
            ax.text(11.7, y, "not tested", ha="left", va="center", fontsize=8.5, color=GREY, style="italic")
            continue
        ax.text(11.7, y, "upper bound of risk ≤ α ?", ha="left", va="center", fontsize=8.5, color=SOFT)
        ax.text(14.45, y, "✓ pass" if ok else "✗ stop", ha="left", va="center", fontsize=9, weight="bold",
                color=GREEN if ok else VERM)
    ax.annotate("", xy=(15.35, 4.75 - 3 * 0.62), xytext=(15.85, 4.75 - 3 * 0.62),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3))
    ax.text(15.85, 4.75 - 3 * 0.62 - 0.35, "chosen", ha="right", va="top", fontsize=8.5, color=INK, weight="bold")
    ax.text(11.0, 0.95, "Promise: with 95% confidence, risk among answered ≤ α\n"
            "for new queries like the calibration ones (α = 5%, 10% or 20%)", ha="left", va="center",
            fontsize=8.5, color=INK)
    tag(ax, W, H)
    save_figure(fig, "schematic_threshold", __file__, [])
    plt.close(fig)


def fig_design() -> None:
    import matplotlib.pyplot as plt
    W, H = 16.0, 6.6
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    ax.text(0.3, 6.25, "Main study", ha="left", va="center", fontsize=11, weight="bold", color=INK)
    box(ax, 0.3, 3.3, 4.8, 2.6, "Stage 1 · seen hospitals  (RQ1)",
        "archive, calibration and test\nfrom the same hospitals\n\ndoes refusal work at all?")
    arrow(ax, 5.1, 4.6, 5.7, 4.6)
    box(ax, 5.7, 3.3, 4.8, 2.6, "Stage 2 · unseen hospitals  (RQ2)",
        "same frozen thresholds,\nqueries from hospitals\nthe archive never saw\n\ndoes it still work?")
    arrow(ax, 10.5, 4.6, 11.1, 4.6)
    box(ax, 11.1, 3.3, 4.6, 2.6, "Stage 3 · repairs  (RQ3)",
        "one at a time, at unseen hospitals:\nimage: stain normalisation\nfeatures: centring, ComBat\nscore: Z-normalisation\nthreshold: local recalibration",
        bsize=8)
    ax.text(0.3, 2.65, "Added after the main study (each fixed in advance)", ha="left", va="center", fontsize=11,
            weight="bold", color=INK)
    box(ax, 0.3, 0.55, 7.5, 1.75, "New refusal scores",
        "ideas tried on separate sandbox splits → winners tested once\non fresh “vault” splits: r₁ + r₃ combination, layer consensus",
        fc=LIGHT_V, ec=VERM)
    box(ax, 8.2, 0.55, 7.5, 1.75, "M5 confirmation",
        "new, independent patients and whole slides;\ntile models via slide mosaics, and TITAN",
        fc=LIGHT_V, ec=VERM)
    tag(ax, W, H)
    save_figure(fig, "schematic_design", __file__, [])
    plt.close(fig)


def fig_concept() -> None:
    """Fig. 1 (M6c; confirmed at M6d): why refusal is needed. Plain coloured squares stand for tissue tiles; no image, no data."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Rectangle
    W, H = 16.0, 7.0
    rare = DIAG["D"]                                    # the query's diagnosis, absent from the archive
    fig = plt.figure(figsize=(W * 0.6, H * 0.6))
    ax = _ax(fig, W, H)
    # left: the query patient
    box(ax, 0.2, 2.2, 3.2, 3.6, "Query patient", "rare diagnosis X\n(not in the archive)\n\n\n\n\n", fc=LIGHT_GREY,
        ec=GREY)
    tiles(ax, 1.15, 3.6, color=rare)
    # middle: the archive, other diagnoses only
    box(ax, 4.3, 1.4, 4.0, 5.2, "Archive", "past patients with known\ndiagnoses: A, B and C only", fc="#FBFAF7",
        ec="#B5B0A3")
    for i, d in enumerate("ABCABCBACCABACBA"):
        ax.add_patch(Rectangle((4.85 + (i % 4) * 0.75, 4.05 - (i // 4) * 0.68), 0.55, 0.55, fc=DIAG[d], ec="white"))
        ax.text(5.125 + (i % 4) * 0.75, 4.325 - (i // 4) * 0.68, d, ha="center", va="center", fontsize=7.5,
                color="white", weight="bold")
    arrow(ax, 3.4, 4.0, 4.3, 4.0, text="search")
    arrow(ax, 8.3, 4.6, 9.1, 5.1)
    arrow(ax, 8.3, 3.0, 9.1, 2.5)
    # top right: a standard engine always answers
    ax.add_patch(FancyBboxPatch((9.1, 3.75), 6.7, 3.0, boxstyle="round,pad=0,rounding_size=0.25", fc=LIGHT_V, ec=VERM,
                                lw=1.4))
    ax.text(12.45, 6.45, "Standard retrieval engine", ha="center", va="top", fontsize=10.5, weight="bold", color=INK)
    ax.text(12.45, 5.95, "always shows its five most similar cases", ha="center", va="top", fontsize=8.5, color=SOFT)
    for i, d in enumerate("BAACB"):
        x = 10.25 + i * 0.95
        ax.add_patch(Rectangle((x, 4.6), 0.6, 0.6, fc=DIAG[d], ec="white"))
        ax.text(x + 0.3, 4.9, d, ha="center", va="center", fontsize=8, color="white", weight="bold")
        ax.text(x + 0.3, 4.45, "✗", ha="center", va="top", fontsize=10, color=VERM, weight="bold")
    ax.text(12.45, 3.95, "all wrong (none is X), and no warning", ha="center", va="bottom", fontsize=8.5, color=VERM,
            weight="bold")
    # bottom right: an archive-aware engine refuses
    ax.add_patch(FancyBboxPatch((9.1, 0.45), 6.7, 2.95, boxstyle="round,pad=0,rounding_size=0.25", fc=LIGHT_B, ec=BLUE,
                                lw=1.4))
    ax.text(12.45, 3.1, "Archive-aware retrieval engine", ha="center", va="top", fontsize=10.5, weight="bold",
            color=INK)
    ax.text(12.45, 2.6, "checks whether the archive holds a close, consistent match", ha="center", va="top",
            fontsize=8.5, color=SOFT)
    ax.add_patch(FancyBboxPatch((10.0, 0.95), 4.9, 0.95, boxstyle="round,pad=0,rounding_size=0.2", fc="white", ec=BLUE,
                                lw=1.4))
    ax.text(12.45, 1.425, "“No adequate match in the archive”", ha="center", va="center", fontsize=9.5,
            weight="bold", color=BLUE)
    ax.text(0.25, 0.35, "Coloured squares stand for tissue tiles; letters are diagnoses.", ha="left", va="bottom",
            fontsize=7.5, color=SOFT)
    tag(ax, W, H)
    save_figure(fig, "schematic_concept", __file__, [])
    plt.close(fig)


def main() -> int:
    use_style()
    fig_pipeline()
    fig_scores()
    fig_combined()
    fig_threshold()
    fig_design()
    fig_concept()
    print("method schematics written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
