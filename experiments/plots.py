"""
Thesis figures from series of games, as PDF into thesis/figures/: win rate by
difficulty, solve_time by stage, army value over time, plan length in the model
against its time in the game, given --timeline one game's course and its first plan in
the model against the game, and, given two or more
approaches (--compare), their win rates side by side; given --share, the unspent
share of collected resources U(t) of each approach over time; given --economy, the
resources collected and the Command Centers of each approach over time.

    python experiments/plots.py runs/T8.1_medium runs/T2.5_check \\
        [--compare numeric=runs/E5_numeric classical=runs/a,runs/b] \\
        [--share numeric=runs/E5_numeric_Medium orava=runs/T5.5_orava_Medium]

An approach may span several series folders, separated by commas.

Games are read with aggregate.load_games, so figures and summary.md agree.
"""

import argparse
import ast
import re
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter, ScalarFormatter  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))   # run as a script, the repository is not on the path

from experiments.aggregate import load_games, quantile, unspent, unspent_share, wilson  # noqa: E402
from planning.dynamic_problem import WAIT_SECONDS  # noqa: E402

FIGURES = REPO_ROOT / "thesis" / "figures"
DIFFICULTIES = ["VeryEasy", "Easy", "Medium", "MediumHard", "Hard", "Harder", "VeryHard"]
STAGES = range(4)
ARMY_STEP = 10   # seconds, the snapshot interval
MIN_RUNNING = 5   # a series is cut when fewer games still run, as Orava does (his §6.1)
# Before this the starting bank, which the score does not count as collected, dominates U(t).
SHARE_FROM = 120
WIN_RATE = PercentFormatter(1.0, decimals=0, symbol=" %")
# Czech decimal comma on plain numeric axes; from five digits on, a thin space groups thousands.
DECIMAL_COMMA = FuncFormatter(lambda value, _: (f"{value:,.0f}".replace(",", " ") if abs(value) >= 10000
                                                else f"{value:g}".replace(".", ",")))
# Colours of the approaches where a figure sets them, as in classical_vs_numeric and unspent_share_over_time.
APPROACH_COLORS = {"numerický, reálný čas": "C9", "numerický": "C0", "klasický": "C1", "Orava": "C3"}


def approach_color(label, index):
    """The colour of an approach: its full label, else its first word or clause, else the cycle."""
    for key in (label, label.split(",")[0].split(" (")[0]):
        if key in APPROACH_COLORS:
            return APPROACH_COLORS[key]
    return f"C{index}"

# Sized for the A4 text width; no titles, captions belong to LaTeX. Labels are Czech, as the thesis.
STYLE = {
    "figure.figsize": (5.5, 3.4),
    "font.size": 10,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "pdf.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
}


def by_difficulty(games):
    groups = {}
    for game in games:
        groups.setdefault(game.config.get("difficulty"), []).append(game)
    return [(d, groups[d]) for d in DIFFICULTIES if d in groups]


def win_rate_by_difficulty(games):
    fig, ax = plt.subplots()
    groups = by_difficulty(games)
    _win_rate_bars(ax, groups, range(len(groups)), width=0.6)
    ax.set_xticks(range(len(groups)), [d for d, _ in groups])
    ax.set_xlabel("Obtížnost vestavěné AI")
    ax.set_ylabel("Úspěšnost (95% Wilsonův interval)")
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(WIN_RATE)
    return fig


def _win_rate_bars(ax, groups, positions, width, label=None):
    rates, errors = [], [[], []]
    for _, members in groups:
        wins = sum(g.result == "Victory" for g in members)
        low, high = wilson(wins, len(members))
        rate = wins / len(members)
        rates.append(rate)
        errors[0].append(rate - low)
        errors[1].append(high - rate)
    bars = ax.bar(positions, rates, width, yerr=errors, capsize=3, label=label)
    for bar, (_, members) in zip(bars, groups):
        ax.annotate(f"n={len(members)}", (bar.get_x() + bar.get_width() / 2, 1.05),
                    ha="center", fontsize=9)


def solve_time_by_stage(games):
    fig, ax = plt.subplots()
    plans = [p for g in games for p in g.plans if "solve_time" in p]
    stages = [s for s in STAGES if any(p["stage"] == s for p in plans)]
    ax.boxplot([[p["solve_time"] for p in plans if p["stage"] == s] for s in stages],
               positions=stages, widths=0.5, label="celé volání (medián, kvartily)",
               flierprops={"markersize": 3, "alpha": 0.5})
    enhsp = [statistics.median(p["enhsp_time"] for p in plans
                               if p["stage"] == s and p.get("enhsp_time") is not None) for s in stages]
    ax.plot(stages, enhsp, "o", color="tab:red", label="prohledávání ENHSP, medián")
    ax.set_xticks(stages, [str(s) for s in stages])
    ax.set_xlabel("Etapa")
    ax.set_ylabel("Doba plánování [s]")
    ax.set_ylim(bottom=0)
    _legend_above(ax)
    return fig


def army_value_over_time(games):
    fig, ax = plt.subplots()
    for difficulty, members in by_difficulty(games):
        end = max(g.end.get("game_time", 0) for g in members)
        times, means, lows, highs = [], [], [], []
        for t in range(0, int(end) + 1, ARMY_STEP):
            values = [v for v in (g.army_at(t / 60) for g in members) if v is not None]
            if len(values) < MIN_RUNNING and t:
                break
            if values:
                times.append(t / 60)
                means.append(statistics.mean(values))
                lows.append(quantile(values, 0.25))
                highs.append(quantile(values, 0.75))
        line, = ax.plot(times, means, label=f"{difficulty} (n={len(members)})")
        ax.fill_between(times, lows, highs, color=line.get_color(), alpha=0.2, linewidth=0)
    ax.set_xlabel("Herní čas [min]")
    ax.set_ylabel("Hodnota armády (průměr a kvartily)")
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left")
    return fig


def compare_approaches(approaches):
    """approaches: {label: games}; grouped win-rate bars per difficulty."""
    fig, ax = plt.subplots()
    difficulties = [d for d in DIFFICULTIES
                    if any(dict(by_difficulty(games)).get(d) for games in approaches.values())]
    width = 0.8 / len(approaches)
    for i, (label, games) in enumerate(approaches.items()):
        groups = dict(by_difficulty(games))
        present = [(d, groups[d]) for d in difficulties if d in groups]
        offset = (i - (len(approaches) - 1) / 2) * width
        positions = [difficulties.index(d) + offset for d, _ in present]
        _win_rate_bars(ax, present, positions, width, label=label)
        for d in difficulties:
            if d not in groups:   # an empty slot is explained, not left to guess
                ax.annotate("nehrál", (difficulties.index(d) + offset, 0.02), ha="center",
                            va="bottom", rotation=90, fontsize=8, color="grey")
    ax.set_xticks(range(len(difficulties)), difficulties)
    ax.set_xlim(-0.5, len(difficulties) - 0.5)   # every slot whole, a missing bar's included
    ax.set_xlabel("Obtížnost vestavěné AI")
    ax.set_ylabel("Úspěšnost (95% Wilsonův interval)")
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(WIN_RATE)
    _legend_above(ax)
    return fig


def unspent_share_over_time(approaches):
    """approaches: {label: games}; mean U(t) while at least MIN_RUNNING games run."""
    fig, ax = plt.subplots()
    for i, (label, games) in enumerate(approaches.items()):
        end = max(g.end.get("game_time", 0) for g in games)
        times, means = [], []
        for t in range(SHARE_FROM, int(end) + 1, ARMY_STEP):
            running = [g for g in games if g.end.get("game_time", 0) >= t]
            if len(running) < MIN_RUNNING:
                break
            values = [v for v in (g.value_at(t / 60, unspent_share) for g in running) if v is not None]
            if values:
                times.append(t / 60)
                means.append(100 * statistics.mean(values))
        ax.plot(times, means, color=approach_color(label, i),
                label=f"{label} (n={sum(bool(g.snapshots) for g in games)})")
    ax.set_xlabel("Herní čas [min]")
    ax.set_ylabel("Neutracený podíl vytěžených surovin [%]")
    ax.set_ylim(bottom=0)
    _legend_above(ax)
    return fig


def plan_duration(games):
    """Each completed plan: game seconds its waits model (n_waits x 5 s) against seconds it took in the game."""
    fig, ax = plt.subplots()
    for stage in STAGES:
        model, game_seconds = [], []
        for game in games:
            plans = [p for p in game.plans if p.get("game_time") is not None]
            for plan, following in zip(plans, plans[1:]):
                if plan.get("stage") == stage and plan.get("n_waits") and plan.get("attempt") == 0 == following.get("attempt"):
                    model.append(plan["n_waits"] * WAIT_SECONDS)
                    game_seconds.append(following["game_time"] - plan["game_time"])
        if model:
            ax.scatter(model, game_seconds, s=9, alpha=0.35, linewidths=0,
                       label=f"etapa {stage} (n={len(model)})")
    right, top = ax.get_xlim()[1], ax.get_ylim()[1]
    ax.plot([0, right], [0, right], color="grey", linewidth=1, linestyle="--", label="model = hra")
    ax.plot([0, right], [0, 2 * right], color="grey", linewidth=1, linestyle=":", label="2× model")
    ax.set_xlim(0, right)
    ax.set_ylim(0, top)
    ax.set_xlabel("Délka plánu v modelu [s]")
    ax.set_ylabel("Skutečná doba provedení [s]")
    legend = ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, markerscale=2)
    for handle in legend.legend_handles:
        handle.set_alpha(1)   # the points are faint to show overlap, the legend need not be
    return fig


def economy_over_time(approaches):
    """
    approaches: {label: games}; above, mean minerals + gas collected so far; below,
    mean finished Command Centers, for approaches whose snapshots count structures.
    """
    fig, (collected, bases) = plt.subplots(2, 1, sharex=True, figsize=(5.5, 4.6))
    for i, (label, games) in enumerate(approaches.items()):
        # the same approach has the same colour in both panels and as in the win-rate figure
        color = approach_color(label, i)
        end = max(g.end.get("game_time", 0) for g in games)
        times, income, centers = [], [], []
        for t in range(0, int(end) + 1, ARMY_STEP):
            running = [g for g in games if g.end.get("game_time", 0) >= t]
            if len(running) < MIN_RUNNING:
                break
            values = [v for v in (g.value_at(t / 60, lambda s: s.get("collected")) for g in running)
                      if v is not None]
            counts = [v for v in (g.value_at(t / 60, lambda s: (s.get("structures") or {}).get("COMMANDCENTER")
                                             if s.get("structures") is not None else None) for g in running)
                      if v is not None]
            times.append(t / 60)
            income.append(statistics.mean(values) if values else None)
            centers.append(statistics.mean(counts) if counts else None)
        n = sum(bool(g.snapshots) for g in games)
        collected.plot(times, income, color=color, label=f"{label} (n={n})")
        if any(c is not None for c in centers):
            bases.plot(times, centers, color=color)
    collected.tick_params(labelbottom=True)   # sharex hides them otherwise
    collected.set_ylabel("Vytěžené suroviny")
    bases.set_ylabel("Počet základen (CC)")
    bases.set_xlabel("Herní čas [min]")
    collected.set_ylim(bottom=0)
    bases.set_ylim(0, 3.5)
    bases.set_yticks([0, 1, 2, 3])
    _legend_above(collected)
    fig.tight_layout()
    return fig


def game_timeline(game):
    """One game: the bank above; army value and population below; stage starts and attacks marked."""
    fig, (bank, army) = plt.subplots(2, 1, sharex=True, figsize=(5.5, 4.6))
    times = [s["game_time"] / 60 for s in game.snapshots]
    bank.plot(times, [unspent(s) for s in game.snapshots], color="tab:blue")
    army.plot(times, [s.get("army_value", 0) for s in game.snapshots], color="tab:red", label="hodnota armády")
    army.plot(times, [s.get("supply_used", 0) for s in game.snapshots], color="tab:green", label="populace")
    stage_starts, seen = [], set()
    for plan in game.plans:
        if plan.get("stage") not in seen:
            seen.add(plan.get("stage"))
            stage_starts.append((plan["game_time"] / 60, plan.get("stage")))
    attacks = [e["game_time"] / 60 for e in game.of_kind("plan_issued") if e["detail"] == "attack"]
    # Attacks in black, not red: red is the army value curve.
    for ax in (bank, army):
        for i, (t, _) in enumerate(stage_starts[1:]):
            ax.axvline(t, color="grey", linewidth=0.8, linestyle="--",
                       label="začátek etapy" if ax is army and i == 0 else None)
        for i, t in enumerate(attacks):
            ax.axvline(t, color="black", linewidth=0.8, alpha=0.7,
                       label="zadaný útok" if ax is army and i == 0 else None)
    for t, stage in stage_starts:
        bank.annotate(f"etapa {stage}", (t, 1.0), xycoords=("data", "axes fraction"),
                      xytext=(2, -11), textcoords="offset points", fontsize=9)
    bank.tick_params(labelbottom=True)   # sharex hides them otherwise
    bank.set_ylabel("Banka [min. + plyn]")
    army.set_ylabel("Hodnota / populace")
    army.set_xlabel("Herní čas [min]")
    bank.set_ylim(bottom=0)
    army.set_ylim(bottom=0)
    army.legend(loc="upper left", frameon=False)
    fig.tight_layout()
    return fig


ACTION_MARKERS = {"build_supply_depot": ("s", "Supply Depot"), "build_barracks": ("^", "Barracks"),
                  "build_refinery": ("D", "Refinery"), "train_marine": ("o", "Marine")}


def _mineral_costs(domain):
    """{action: minerals it costs}, read from the domain's (decrease (minerals) N) effects."""
    costs = {}
    for block in (REPO_ROOT / domain).read_text(encoding="utf-8").split("(:action")[1:]:
        cost = re.search(r"\(decrease \(minerals\) (\d+)\)", block)
        costs[block.split()[0]] = int(cost.group(1)) if cost else 0
    return costs


def model_vs_game(game):
    """
    The first plan of one game: above, the bank the plan expects (each wait adds mining-rate,
    each action pays its price) against the bank in the game; below, when each action other
    than a wait falls due in the model and when the game issued it.
    """
    first, *rest = game.plans
    end = rest[0]["game_time"] if rest else game.end.get("game_time")
    plan = ast.literal_eval(first["detail"].split("plan=", 1)[1])
    costs = _mineral_costs(game.config["domain"])
    rate = first["state"]["mining-rate"]
    clock, bank = 0, first["state"]["minerals"]
    model_t, model_bank, due = [0], [bank], []
    for action in plan:
        if action.startswith("wait_for"):
            clock += WAIT_SECONDS
            bank += rate
        else:
            bank -= costs[action]
            due.append((action, clock))
        model_t.append(clock)
        model_bank.append(bank)
    issued = [(e["detail"], e["game_time"]) for e in game.of_kind("plan_issued")
              if first["game_time"] <= e["game_time"] < end and not e["detail"].startswith("wait_for")]

    fig, (top, strip) = plt.subplots(2, 1, sharex=True, figsize=(5.5, 4.2),
                                     gridspec_kw={"height_ratios": [3, 1.2]})
    top.step(model_t, model_bank, where="post", color="tab:blue", label="banka v modelu (plán)")
    shots = [s for s in game.snapshots if s["game_time"] <= end]
    top.plot([s["game_time"] for s in shots], [s["minerals"] for s in shots], color="tab:orange",
             marker=".", label="banka ve hře")
    top.set_ylabel("Minerály v bance")
    top.set_ylim(bottom=0)
    _legend_above(top)

    # The k-th issue of an action answers its k-th occurrence in the plan.
    queues = {}
    for action, t in issued:
        queues.setdefault(action, []).append(t)
    shown = set()
    for action, t_model in due:
        t_game = queues.get(action, []).pop(0) if queues.get(action) else None
        marker, name = ACTION_MARKERS.get(action, ("x", action))
        strip.plot([t_model], [1], marker, color="tab:blue", markersize=5,
                   label=None if name in shown else name)
        shown.add(name)
        if t_game is not None:
            strip.plot([t_game], [0], marker, color="tab:orange", markersize=5)
            strip.plot([t_model, t_game], [1, 0], color="grey", linewidth=0.6, alpha=0.6)
    for i, e in enumerate(e for e in game.of_kind("reactive_override")
                          if first["game_time"] <= e["game_time"] < end):
        strip.plot([e["game_time"]], [0], "x", color="black", markersize=6,
                   label="nouzový depot (reaktivní vrstva)" if i == 0 else None)
    strip.set_yticks([0, 1], ["hra", "model"])
    strip.set_ylim(-0.5, 1.5)
    strip.spines["left"].set_visible(False)
    strip.tick_params(axis="y", length=0)
    strip.set_xlabel("Herní čas [s]")
    strip.set_xlim(0, end)
    strip.legend(loc="upper center", bbox_to_anchor=(0.5, -0.55), ncol=3, frameon=False,
                 markerscale=1, handlelength=1)
    top.tick_params(labelbottom=True)   # sharex hides them otherwise
    fig.tight_layout()
    return fig


def _legend_above(ax):
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False)


def save(fig, out, name):
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            if type(axis.get_major_formatter()) is ScalarFormatter:
                axis.set_major_formatter(DECIMAL_COMMA)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    return out / f"{name}.pdf"


def _approaches(spec):
    """{label: "runs/a,runs/b"} -> {label: games}."""
    return {label: load_games(paths.split(",")) for label, paths in spec.items()}


def make_figures(paths, compare=None, out=FIGURES, share=None, timeline=None, economy=None):
    with plt.rc_context(STYLE):
        games = load_games(paths)
        written = [
            save(win_rate_by_difficulty(games), out, "win_rate_by_difficulty"),
            save(solve_time_by_stage(games), out, "solve_time_by_stage"),
            save(army_value_over_time(games), out, "army_value_over_time"),
            save(plan_duration(games), out, "plan_duration"),
        ]
        if timeline:
            example = load_games([timeline])[0]
            written.append(save(game_timeline(example), out, "game_timeline"))
            written.append(save(model_vs_game(example), out, "model_vs_game"))
        if compare and len(compare) >= 2:
            written.append(save(compare_approaches(_approaches(compare)), out, "classical_vs_numeric"))
        else:
            print("[PLOTS] classical_vs_numeric skipped: pass two or more --compare LABEL=PATH")
        if share:
            written.append(save(unspent_share_over_time(_approaches(share)), out, "unspent_share_over_time"))
        if economy:
            written.append(save(economy_over_time(_approaches(economy)), out, "economy_over_time"))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description="Thesis figures from series of games.")
    parser.add_argument("paths", nargs="+", help="series folders or metrics files")
    parser.add_argument("--compare", nargs="+", metavar="LABEL=PATHS",
                        help="approaches to compare, e.g. numeric=runs/a classical=runs/b,runs/c")
    parser.add_argument("--share", nargs="+", metavar="LABEL=PATHS",
                        help="approaches for the unspent share U(t) over time")
    parser.add_argument("--timeline", help="one game's metrics file for the game timeline")
    parser.add_argument("--economy", nargs="+", metavar="LABEL=PATHS",
                        help="approaches for resources collected and Command Centers over time")
    parser.add_argument("--out", type=Path, default=FIGURES)
    args = parser.parse_args(argv)
    spec = lambda items: dict(item.split("=", 1) for item in items or [])
    for path in make_figures(args.paths, spec(args.compare), args.out, spec(args.share), args.timeline,
                             spec(args.economy)):
        print(f"[PLOTS] {path}")


if __name__ == "__main__":
    main()
