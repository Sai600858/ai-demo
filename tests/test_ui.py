from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_dashboard():
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=30).run()
    assert not app.exception
    assert "service operations" in app.title[0].value.lower()
    assert len(app.metric) == 6

    # Run default confirmation scenario.
    next(b for b in app.button if b.label == "Run call").click().run()
    assert not app.exception
    assert app.session_state["result"]["status"] == "confirmed"

    # Run the eight mandatory test scenarios tab.
    next(b for b in app.button if b.label == "Execute test suite").click().run()
    assert not app.exception
    assert len(app.session_state["test_output"]) == 8
    assert all(row["Pass"] for row in app.session_state["test_output"])
