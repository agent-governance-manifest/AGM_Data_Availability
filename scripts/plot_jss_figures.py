"""Rebuild the two JSS Phase 0 figures from the workspace CSVs and screenshots."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
DATA, FIG = ROOT / "data", ROOT / "figures"
EXPECTED_SHA = "d32848fcf8f4ebffdb077c5ab52bed2032139dbd711b38d70494d0706e23342f"
INK, GRAY, GRID = "#162638", "#4F6071", "#DCE5EA"
BLUE, TEAL, COPPER = "#2D5E79", "#16706E", "#914B2F"
mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans", "Arial"],
    "pdf.fonttype": 42, "font.size": 8, "axes.linewidth": 0.65,
    "axes.spines.right": False, "axes.spines.top": False, "text.color": INK,
})


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def save(fig, name):
    for ext in ("pdf","png"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=300, facecolor="white")
    plt.close(fig)


def governance_gap():
    path = DATA / "figure3_repository_level_source_data_v2_final.csv"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == EXPECTED_SHA
    repos = csv_rows(path)
    cols = list(repos[0])[1:9]
    counts = dict(zip("EFGHIJKL", (sum(int(r[col]) for r in repos) for col in cols)))
    assert len(repos) == 50 and list(counts.values()) == [25,14,5,5,13,7,27,0]
    baseline = {r["measure"]: int(r["count"]) for r in csv_rows(DATA / "governance_baseline.csv")}
    core_all = sum(all(r[cols[i]] == "1" for i in (1,2,3,4)) for r in repos)
    groups = [
        ("General OSS baseline", BLUE, (
            ("Testing", baseline["requires_tests"]), ("CI workflows", baseline["has_ci_workflow"]),
            ("Issue templates", baseline["has_issue_template"]), ("PR templates", baseline["has_pr_template"]),
            ("Security policy", baseline["has_security_policy"]))),
        ("Agent-readability", "#598092", (
            ("Any agent guide", baseline["has_agent_instruction_file"]), ("AGENTS.md", baseline["has_agents_md"]),
            ("CLAUDE.md", baseline["has_claude_md"]), ("Copilot instructions", baseline["has_copilot_instruction"]))),
        ("Localized AI-governance cues", TEAL, (
            ("Any local cue",counts["K"]), ("Policy / disclosure",counts["E"]), ("Accountability",counts["F"]),
            ("Maintainer gate / support",counts["I"]), ("Machine-readable / workflow",counts["J"]),
            ("Evidence obligation",counts["G"]), ("Risk classification",counts["H"]))),
        ("Review-stage completeness", COPPER, (
            ("All four core functions co-occurring",core_all), ("Canonical project-wide arrangement",counts["L"]))),
    ]
    assert core_all == 0
    fig, ax = plt.subplots(figsize=(183/25.4, 140/25.4))
    fig.subplots_adjust(left=.37, right=.94, top=.982, bottom=.077)
    y = 0
    for group, color, rows in groups:
        ax.text(-.035,y,group,transform=ax.get_yaxis_transform(),ha="right",va="center",
                color=color,fontsize=8.7,fontweight="bold")
        y += 1.05
        for label, count in rows:
            percent=2*count
            ax.text(-.035,y,label,transform=ax.get_yaxis_transform(),ha="right",va="center",fontsize=8)
            if count:
                ax.barh(y,percent,height=.58,color=color,zorder=2)
            else:
                ax.scatter(0,y,s=18,facecolor="white",edgecolor=color,linewidth=.9,zorder=3,clip_on=False)
            annotated_count = str(count) if count else f"{count}/{len(repos)}"
            ax.text(percent+2,y,f"{percent}%  ({annotated_count})",va="center",fontsize=7.7)
            y += 1
        y += .62
    ax.set_ylim(y-.65,-.55)
    ax.set_xlim(0,113)
    ax.set_yticks([])
    ax.set_xticks([0,25,50,75,100],["0","25","50","75","100"])
    ax.tick_params(axis="x",labelsize=8,length=2,color=GRAY)
    ax.grid(axis="x",color=GRID,linewidth=.65,zorder=0)
    ax.spines.left.set_color(GRID)
    ax.spines.bottom.set_color(GRID)
    ax.spines.bottom.set_bounds(0,100)
    ax.set_xlabel("Share of audited repositories (%)",fontsize=8.5,labelpad=6)
    save(fig,"fig_governance_gap")


def ui_figure():
    """Arrange unretouched regions from the two English desktop captures."""
    source = FIG / "source" / "en"
    provenance = json.loads((source / "capture_provenance.json").read_text(encoding="utf-8"))
    panels = (
        ("(a)", "D9_contributor_waiting", (
            ("header", None), ("status", 1), ("handoff", 2), ("risk", 3),
        )),
        ("(b)", "D10_final_recommendation", (
            ("header", None), ("status", 4), ("risk", None),
            ("requirements", None), ("recommendation", 5),
        )),
    )
    page_width = 183
    image_width = 84
    top = 7.0
    gap = 1.35
    lefts = (6.5, 97.5)
    compositions = []
    for label, scenario, regions in panels:
        record = provenance["panels"][scenario]
        path = source / record["screenshot"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["screenshot_sha256"]
        with Image.open(path) as original:
            images = [(original.crop(record["crop_boxes_px"][name]), number)
                      for name, number in regions]
        height = sum(image_width * image.height / image.width for image, _ in images)
        compositions.append((label, images, height + gap * (len(images) - 1)))

    page_height = top + max(panel_height for _, _, panel_height in compositions) + 2.5
    fig = plt.figure(figsize=(page_width / 25.4, page_height / 25.4), facecolor="white")
    for x, (label, images, _) in zip(lefts, compositions):
        fig.text(x / page_width, 1 - 2.4 / page_height, label,
                 fontsize=9, fontweight="bold", va="top")
        y = top
        for image, number in images:
            height = image_width * image.height / image.width
            ax = fig.add_axes((x / page_width, 1 - (y + height) / page_height,
                               image_width / page_width, height / page_height))
            ax.imshow(image, interpolation="none")
            ax.axis("off")
            ax.add_patch(Rectangle((0, 0), 1, 1, transform=ax.transAxes, fill=False,
                                   linewidth=.55, edgecolor=GRID, clip_on=False))
            if number is not None:
                fig.text((x - 2.9) / page_width, 1 - (y + 3.3) / page_height,
                         str(number), fontsize=7, fontweight="bold", color="white",
                         ha="center", va="center",
                         bbox={"boxstyle": "round,pad=0.24", "fc": BLUE, "ec": "none"})
            y += height + gap
    save(fig, "fig_pr_native_ui")


if __name__ == "__main__":
    governance_gap()
    ui_figure()
    for name in ("fig_governance_gap","fig_pr_native_ui"):
        with Image.open(FIG / f"{name}.png") as result:
            print(name,result.size,result.info.get("dpi"))
