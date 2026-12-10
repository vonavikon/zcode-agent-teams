"""The playing demo (`examples/playing-demo/play.py`) plays what it says
it plays: through the real engine, on a real board, without a model."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from agent_teams import dashboard_data, engine, events
from agent_teams.storage import open_store
from conftest import wait_until

ROOT = Path(__file__).resolve().parents[2]
TEAM = "demo"
# What each story gets accepted; nothing else reaches the project.
RESULTS = {"full": ["out/research.md", "out/risks.md", "out/brand.md", "out/plan.md"],
           "stop": ["out/brand.md"]}
EVERY_RESULT = [name for names in RESULTS.values() for name in names]


@pytest.fixture(scope="module")
def demo():
    spec = importlib.util.spec_from_file_location(
        "playing_demo", ROOT / "examples/playing-demo/play.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def play(demo, monkeypatch, folder: Path, *extra: str) -> dict:
    """One story, fast and without the board. Returns what the team came
    to, what the journal keeps, and what the terminal said. The lead's
    token is caught on its way out of the engine, to look for it."""
    made = {}
    real_init = engine.op_init

    def init(*args, **kwargs):
        created = real_init(*args, **kwargs)
        made["lead"] = created["lead_token"]
        return created

    said = io.StringIO()
    monkeypatch.setattr(engine, "op_init", init)
    monkeypatch.setattr(sys, "stdout", said)
    assert demo.main([str(folder), "--fast", "--no-board", *extra]) == 0, said.getvalue()
    with open_store(engine.team_dir_for(folder, TEAM)) as store:
        tasks = {task["id"]: task for task in store.list_tasks(TEAM)}
        kinds = [row["event_type"] for row in store.all(
            "SELECT event_type FROM events WHERE team_id = ? ORDER BY seq", (TEAM,))]
        chain = events.verify_chain(store.conn, TEAM)
    return {"tasks": tasks, "kinds": kinds, "chain": chain, "lead": made["lead"],
            "said": said.getvalue(),
            "snapshot": dashboard_data.snapshot(folder, TEAM, lang="ru")}


@pytest.mark.parametrize("lang", ["en", "ru"])
@pytest.mark.parametrize("story", sorted(RESULTS))
def test_a_story_ends_with_the_accepted_results_in_the_project(demo, monkeypatch, tmp_path, story, lang):
    played = play(demo, monkeypatch, tmp_path, "--story", story, "--lang", lang)
    for name in RESULTS[story]:
        assert (tmp_path / name).is_file(), name
    for name in EVERY_RESULT:
        assert (tmp_path / name).exists() == (name in RESULTS[story]), name
    assert played["chain"].ok and played["chain"].events_checked == len(played["kinds"])
    assert played["lead"] not in played["said"]        # the token reaches the board alone

    statuses = {task_id: task["status"] for task_id, task in played["tasks"].items()}
    accepted = {name.split("/")[1][:-3] for name in RESULTS[story]}
    assert {task_id for task_id, status in statuses.items() if status == "completed"} == accepted
    progress, run = played["snapshot"]["progress"], played["snapshot"]["run"]
    assert run["kind"] == "done" and played["snapshot"]["attention"] == []
    if story == "full":
        assert statuses["site"] == "cancelled"
        assert (progress["done"], progress["cancelled"], progress["stopped"]) == (4, 0, False)
        assert played["tasks"]["research"]["attempt"] == 1     # sent back, reworked in the same attempt
    else:
        assert (progress["done"], progress["cancelled"], progress["stopped"]) == (1, 4, True)
    assert "workspace_integrated" in played["kinds"] and played["kinds"].count("team_completed") == 1


def test_the_full_story_leaves_every_move_in_the_journal(demo, monkeypatch, tmp_path):
    kinds = play(demo, monkeypatch, tmp_path)["kinds"]
    assert kinds.count("verification_failed") == 1     # the market data, sent back once
    assert kinds.count("task_submitted") == 5          # four stages, one of them twice
    assert kinds.count("verification_passed") == 4
    assert kinds.count("task_cancelled") == 1          # the landing page
    assert kinds.count("agent_timeout") == 2           # the loss, and the note about the archive
    assert kinds.count("task_released") == 1           # the stage back in the queue


def test_the_specialist_who_took_a_lost_stage_has_a_card_of_their_own(demo, monkeypatch, tmp_path):
    played = play(demo, monkeypatch, tmp_path, "--lang", "ru")
    assert played["tasks"]["risks"]["owner"] == "analyst-3"
    cards = {card["name"]: card for card in played["snapshot"]["agents"]}
    lost, taker = cards["AI-инженер 1"], cards["AI-инженер 2"]
    assert (lost["state"], lost["doing"], lost["tasks"]) == (
        "Проблема", "перестал отвечать; работу ведут дальше без него", [])
    assert (taker["state"], [task["id"] for task in taker["tasks"]]) == ("Завершил", ["risks"])
    # Nothing waits for the owner any more once the story is over.
    assert played["snapshot"]["recovery"]["open"] == 0


def test_the_terminal_tells_the_story_in_numbered_lines(demo, monkeypatch, tmp_path):
    played = play(demo, monkeypatch, tmp_path, "--lang", "ru")
    lines = played["said"].splitlines()
    assert [int(line.split(".")[0]) for line in lines] == list(range(1, len(lines) + 1))
    assert len(lines) == 20
    assert lines[0].endswith("ещё ничего не начато.")
    assert lines[6].endswith("analyst-2 перестал отвечать.")
    assert "Лид отменил этап «Собрать посадочную страницу»" in lines[12]
    assert lines[-1].endswith("report.html")
    # The lead's reasons and the checker's finding are the team's own words.
    assert "В таблице нет ни одной цены." in played["said"]
    assert "посадочная страница для первого запуска не нужна." in played["said"]


def test_in_a_finished_team_nobody_waits_or_is_ready_for_the_next_stage(demo, monkeypatch, tmp_path):
    """Seen on the playing demo (2026-12-10): under "the final version is
    ready" the checker read "waiting for results to check" and a
    specialist "ready for the next stage"."""
    snapshot = play(demo, monkeypatch, tmp_path, "--lang", "ru")["snapshot"]
    said = list(strings(snapshot))
    over = "команда завершила работу, следующей задачи не будет"
    cards = {card["name"]: card for card in snapshot["agents"]}
    assert (cards["AI-проверяющий"]["doing"], cards["AI-разработчик"]["doing"]) == (over, over)
    assert over in said
    assert not [text for text in said if "следующую задачу" in text and text != over], said
    assert not [text for text in said if "ждёт результатов для проверки" in text]


def strings(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from strings(value)
    elif isinstance(node, str):
        yield node


def test_a_folder_that_is_not_empty_is_refused(demo, tmp_path, capsys):
    (tmp_path / "README.md").write_text("something is here", encoding="utf-8")
    assert demo.main([str(tmp_path), "--fast", "--no-board"]) == 2
    assert "not empty" in capsys.readouterr().err


class Terminal(io.TextIOBase):
    """The terminal of the demo, kept where another thread can read it."""

    def __init__(self):
        self.lines: list[str] = []
        self.rest = ""

    def write(self, text: str) -> int:
        self.rest += text
        while "\n" in self.rest:
            line, self.rest = self.rest.split("\n", 1)
            self.lines.append(line)
        return len(text)


def read(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def test_the_board_is_up_while_the_story_plays(demo, tmp_path):
    # The demo prints to the terminal it finds when it runs, so the test
    # keeps its own there for as long as the story lasts.
    said = Terminal()
    real_stdout, sys.stdout = sys.stdout, said
    try:
        runner = threading.Thread(
            target=demo.main, args=([str(tmp_path), "--port", "0", "--pause", "0.5"],))
        runner.start()
        assert wait_until(lambda: any(line.startswith("the board: ") for line in said.lines)), \
            "the board never said where it is"
        base = next(line for line in said.lines if line.startswith("the board: ")) \
            .split("the board: ", 1)[1].split("/?")[0]
        # A reader who watches the board sees the team move: every picture
        # is different from the one before it.
        pictures = []
        while runner.is_alive():
            try:
                progress = read(f"{base}/api/snapshot?team={TEAM}")["progress"]
            except OSError:
                # The story ended between the look and the read, and took
                # the board with it (seen once in the matrix).
                break
            picture = (progress["done"], progress["active"], progress["cancelled"])
            if not pictures or pictures[-1] != picture:
                pictures.append(picture)
            time.sleep(0.05)
        runner.join(timeout=60)
    finally:
        sys.stdout = real_stdout
    assert not runner.is_alive()
    assert len(pictures) >= 8, pictures
    assert pictures[0] == (0, 0, 0) and pictures[-1] == (4, 0, 0)
    # Without a terminal the script leaves when the story is over, and
    # takes the board with it.
    with pytest.raises(OSError):
        read(f"{base}/api/snapshot?team={TEAM}")


def test_the_report_is_written_in_the_language_asked(demo, monkeypatch, tmp_path):
    play(demo, monkeypatch, tmp_path, "--lang", "ru")
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert '<html lang="ru">' in page and "Запуск продукта" in page
    assert "Собрать посадочную страницу" in page      # the cancelled stage is told too
