"""
Thesis figures (T2.7): every figure is written as PDF, has both axes labelled
and no visible text below 9 pt; the comparison needs two approaches.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.text import Text

from experiments import plots
from experiments.aggregate import Game, load_games

RUNS = Path(__file__).resolve().parent.parent / "runs"
SERIES = [RUNS / "T2.5_check", RUNS / "2026-11-01_d207897"]


@pytest.fixture
def games():
    return load_games(SERIES)


def check(fig):
    fig.canvas.draw()
    [ax] = fig.axes
    assert ax.get_xlabel() and ax.get_ylabel()
    texts = [t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
    assert min(t.get_fontsize() for t in texts) >= 9
    plt.close(fig)


@pytest.mark.parametrize("figure", [
    plots.win_rate_by_difficulty, plots.solve_time_by_stage, plots.army_value_over_time,
])
def test_figure_is_labelled_and_readable(figure, games):
    with plt.rc_context(plots.STYLE):
        check(figure(games))


def test_comparison_of_two_approaches(games):
    with plt.rc_context(plots.STYLE):
        fig = plots.compare_approaches({"numeric": games, "classical": games[:2]})
        assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] == ["numeric", "classical"]
        check(fig)


def _economy(end, share):
    """A game whose bank holds `share` of what it collected, snapshot every 10 s."""
    snapshots = [{"game_time": t, "minerals": share * 10 * t, "gas": 0, "collected": 10 * t}
                 for t in range(0, end + 1, 10)]
    return Game(Path("g.json"), {
        "events": [{"kind": "game_end", "detail": "Result.Victory", "game_time": float(end)}],
        "snapshots": snapshots,
    })


def test_unspent_share_is_cut_when_few_games_run():
    games = [_economy(600, 0.2) for _ in range(5)] + [_economy(900, 0.2)]
    with plt.rc_context(plots.STYLE):
        fig = plots.unspent_share_over_time({"numeric": games})
        [line] = fig.axes[0].get_lines()
        assert max(line.get_xdata()) == 10   # minutes: only one game runs past 600 s
        assert min(line.get_xdata()) == plots.SHARE_FROM / 60
        assert list(line.get_ydata()) == pytest.approx([20] * len(line.get_ydata()))
        check(fig)


def _planned_game():
    """Plans of 4 and 2 waits (20 and 10 model seconds) that took 30 and 15 game seconds, then a forced replan."""
    events = [
        {"kind": "plan_generated", "detail": "", "game_time": 0.0, "stage": 0, "attempt": 0, "n_waits": 4},
        {"kind": "plan_generated", "detail": "", "game_time": 30.0, "stage": 1, "attempt": 0, "n_waits": 2},
        {"kind": "plan_generated", "detail": "", "game_time": 45.0, "stage": 2, "attempt": 0, "n_waits": 3},
        {"kind": "plan_generated", "detail": "", "game_time": 60.0, "stage": 2, "attempt": 1, "n_waits": 1},
        {"kind": "plan_issued", "detail": "attack", "game_time": 70.0},
        {"kind": "game_end", "detail": "Result.Victory", "game_time": 90.0},
    ]
    snapshots = [{"game_time": t, "minerals": t, "gas": 0, "army_value": t // 10, "supply_used": 12 + t // 10}
                 for t in range(0, 91, 10)]
    return Game(Path("g.json"), {"events": events, "snapshots": snapshots})


def test_plan_duration_pairs_model_and_game_seconds():
    with plt.rc_context(plots.STYLE):
        fig = plots.plan_duration([_planned_game()])
        points = sorted(tuple(p) for c in fig.axes[0].collections for p in c.get_offsets())
        assert points == [(10.0, 15.0), (20.0, 30.0)]   # the stage-2 plan was cut by a forced replan
        check(fig)


def test_game_timeline_marks_stages_and_attacks():
    with plt.rc_context(plots.STYLE):
        fig = plots.game_timeline(_planned_game())
        bank, army = fig.axes
        assert army.get_xlabel() and bank.get_ylabel() and army.get_ylabel()
        assert [t.get_text() for t in bank.texts] == ["etapa 0", "etapa 1", "etapa 2"]
        plt.close(fig)


def test_pdfs_are_written_and_comparison_only_on_request(tmp_path):
    written = plots.make_figures(SERIES, out=tmp_path)
    assert sorted(p.name for p in written) == [
        "army_value_over_time.pdf", "plan_duration.pdf", "solve_time_by_stage.pdf",
        "win_rate_by_difficulty.pdf",
    ]

    written = plots.make_figures(
        SERIES, compare={"numeric": str(SERIES[0]), "classical": str(SERIES[1])}, out=tmp_path)
    assert (tmp_path / "classical_vs_numeric.pdf") in written
    assert all(p.stat().st_size > 1000 and p.read_bytes()[:4] == b"%PDF" for p in written)

    both = f"{SERIES[0]},{SERIES[1]}"   # an approach over two series folders
    written = plots.make_figures(SERIES, out=tmp_path, share={"numeric": both})
    assert (tmp_path / "unspent_share_over_time.pdf") in written
