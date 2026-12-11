from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture()
def app() -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=60)
    app.run()
    assert not app.exception
    app.toggle(key="enable_deepseek").set_value(False).run()
    assert not app.exception
    return app


def test_sidebar_shows_history_without_scene_selector(app: AppTest) -> None:
    assert not app.selectbox
    assert app.button(key="new_conversation").label.startswith("＋")
    history = [button for button in app.button if button.key.startswith("open_")]
    assert [button.label for button in history] == ["新对话"]
    assert len(app.session_state["conversations"]) == 1
    assert app.session_state["conversations"][0]["turns"] == []


def test_quick_question_fills_composer_and_scene(app: AppTest) -> None:
    app.button(key="quick_1").click().run()
    assert not app.exception
    assert "厨房地柜" in app.chat_input(key="query_text").value
    record = app.session_state["conversations"][0]
    assert record["scene_id"] == "kitchen"
    assert len(record["turns"]) == 0


def test_sending_question_updates_history_title(app: AppTest) -> None:
    question = "主卧衣柜 3000×2400×600 mm，5 扇门，2 个抽屉，帮我报价"
    app.chat_input(key="query_text").set_value(question).run()
    assert not app.exception
    records = app.session_state["conversations"]
    assert len(records) == 1
    assert records[0]["title"].startswith("主卧衣柜 3000")
    assert len(records[0]["turns"]) == 1
    assert records[0]["turns"][0].question == question
    assert records[0]["result"] is not None
    assert records[0]["result"]["quote"] is not None


def test_new_conversation_keeps_and_restores_previous_history(app: AppTest) -> None:
    app.chat_input(key="query_text").set_value("主卧衣柜 3000×2400×600 mm，5 扇门，2 个抽屉，帮我报价").run()
    first_id = app.session_state["active_conversation_id"]
    app.button(key="new_conversation").click().run()
    assert not app.exception
    records = app.session_state["conversations"]
    assert len(records) == 2
    assert app.session_state["active_conversation_id"] != first_id
    assert records[0]["turns"] == []

    app.button(key="quick_1").click().run()
    app.chat_input(key="query_text").set_value("厨房地柜展开面积报价").run()
    assert not app.exception
    records = app.session_state["conversations"]
    assert len(records) == 2
    assert len(records[0]["turns"]) == 1
    assert records[0]["title"].startswith("厨房地柜")

    app.button(key=f"open_{first_id}").click().run()
    assert not app.exception
    assert app.session_state["active_conversation_id"] == first_id
    restored = next(record for record in records if record["id"] == first_id)
    assert len(restored["turns"]) == 1
    assert restored["turns"][0].question.startswith("主卧衣柜")
