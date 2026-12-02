"""App smoke tests: run the whole Streamlit page headlessly (streamlit.testing AppTest) and check
that it shows the right numbers without errors. They run wherever Streamlit is installed (your
laptop, a Codespace, GitHub Actions) and are skipped elsewhere.

Reference for the displayed value: the sample file itself, read here with the csv module (not with
chain.py): one 7,680 call bought at the mid-quote is worth (bid + ask) / 2 x 100.
"""
import csv
from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
pytest.importorskip("plotly")

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "spx_pseudo_0dte_quotes_2026-11-05.csv"


def sample_call_mid(strike: str = "7680") -> float:
    with SAMPLE.open() as f:
        rows = list(csv.reader(f))
    for row in rows[3:]:
        if row[0] == "Thu Nov 05 2026" and row[11] == strike:
            return (float(row[4]) + float(row[5])) / 2      # call Bid, Ask columns
    raise LookupError(strike)


@pytest.fixture
def app():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    return at.run()


def metric(at, label):
    return next(m for m in at.metric if m.label == label)


def test_app_runs_with_the_sample_and_shows_the_quote_value(app):
    assert not app.exception
    assert not app.error
    expected = sample_call_mid() * 100
    assert metric(app, "Position value").value == f"${expected:,.0f}"


@pytest.mark.parametrize("strategy", ["Vertical spread", "Straddle", "Strangle", "Iron condor",
                                      "Butterfly"])
def test_every_strategy_runs(app, strategy):
    app.selectbox[0].set_value(strategy).run()
    assert not app.exception
    assert not app.error
    assert len(app.metric) == 11


def test_a_short_position_colors_its_gains_the_same_on_both_cards(app):
    # Critic finding (Dec 2): position value is already signed (a short is a liability), so a rise
    # in it is a gain for long and short alike. After a 50-point drop a short call gains on both
    # cards, and both must use the same color rule.
    app.radio[0].set_value("short").run()
    next(s for s in app.slider if s.label.startswith("Index move")).set_value(-50).run()
    value, pnl = metric(app, "Position value"), metric(app, "Profit or loss")
    assert value.delta == pnl.delta and value.delta.startswith("+")
    assert value.proto.color == pnl.proto.color
