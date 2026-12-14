"""The dashboard page on a fake page (v2.1 spec 4, 5, 8, 16).

The page script runs under Node on a minimal fake document
(``page_harness.js``). What is pinned: it renders a snapshot without a
single error, no value from the wire ever becomes markup, it speaks in
whole words with the right endings, it takes a whole snapshot only when
something changed, it keeps the last known state when the server stops
answering, and the mode, theme and detail sheets do what they say.
"""
from __future__ import annotations

import html as html_module
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agent_teams import i18n, report, viewmodel

DASH = Path(__file__).resolve().parents[2] / \
    "plugins/agent-teams/skills/agent-teams/scripts/agent_teams/dashboard"
HARNESS = Path(__file__).with_name("page_harness.js")

pytestmark = pytest.mark.skipif(shutil.which("node") is None,
                                reason="node is not installed")

# Markup, quotes and a script URL in every field a reader can see.
EVIL = '<img src=x onerror=alert(1)><script>alert(2)</script>"\'&javascript:x'
# What esc() on the page must produce (it writes an apostrophe as &#39;).
EVIL_ESCAPED = html_module.escape(EVIL, quote=True).replace("&#x27;", "&#39;")


def task(task_id="a", **fields) -> dict:
    base = {"id": task_id, "title": "Собрать отчёт", "state": "В работе",
            "state_key": "in_progress",
            "state_hint": "исполнитель занимается задачей", "kind": "busy",
            "icon": "progress", "role": "AI-аналитик", "attempt": 1,
            "failed_checks": 0, "needs_attention": False, "active": True,
            "changed_files": [], "violations": [], "deps": [], "silent_s": None,
            "silent": False, "description": "", "expected": [], "criteria": [],
            "next_step": "Специалист работает",
            "checkpoints": {"started": True, "submitted": False, "accepted": False},
            "worked_s": 1500, "last_event": None}
    return {**base, **fields}


def agent(**fields) -> dict:
    base = {"name": "AI-аналитик",
            "does": "Собирает и сравнивает данные, делает выводы.",
            "state": "Работает", "state_hint": "выполняет задачу", "icon": "progress",
            "state_key": "working", "doing": "работает над: Собрать отчёт", "silent_s": 125,
            "worked_s": 1500, "completed": 0, "total": 1, "checks": None,
            "tasks": [{"id": "a", "title": "Собрать отчёт", "state": "В работе",
                       "kind": "busy"}]}
    return {**base, **fields}


def event(seq=1, **fields) -> dict:
    return {"seq": seq, "ts": "2026-11-25T12:00:00.000Z", "title": "Приступил к задаче",
            "type": "task_claimed", "kind": "busy", "icon": "progress", "by": 0,
            "specialist": "AI-аналитик", "task": "Собрать отчёт", **fields}


def snapshot(**fields) -> dict:
    base = {
        "team": "demo", "now": "2026-11-25T12:00:00.000Z", "elapsed_s": 3725,
        "finished": False,
        "project": {"name": "Исследование рынка",
                    "goal": "Сравнить конкурентов и подготовить рекомендации",
                    "started_at": "2026-11-25T09:00:00.000Z"},
        "run": {"state": "В работе", "hint": "команда выполняет задачи"},
        "progress": {"done": 0, "active": 1, "needs_attention": 0, "total": 1,
                     "percent": 0},
        "cost": {"tokens": 0, "usd": 0.0, "unknown_records": 0, "complete": True,
                 "quality": "unknown"},
        "tasks": [task()], "agents": [agent()], "attention": [], "events": [event()],
        "last_seq": 1, "level": "simple",
        "quality": {"handed_over": 0, "checks": 0, "passed": 0, "failed": 0,
                    "accepted_by_check": 0, "accepted_by_decision": 0, "first_time": 0,
                    "reworked": 0, "judged": 0, "machine": {"run": 0, "passed": 0, "failed": 0, "forced": 0},
                    "awaited": [], "problems": [],
                    "story": "Результаты ещё не передавались на проверку."},
        "budget": {"budget_usd": None, "per_task_usd": None, "warn_ratio": 0.8, "spent_usd": 0.0,
                   "remaining_usd": None, "spent_text": "не определена", "unknown_records": 0,
                   "complete": True, "state": "none", "share": None, "over_limit": [],
                   "by_task": {}, "by_role": {}, "usd_per_task": None, "usd_per_result": None,
                   "per_task_text": "не определена", "per_result_text": "не определена",
                   "series": [], "story": "Расходов пока нет. Бюджет не согласован: предел не установлен."},
        "recovery": {"total": 0, "by_kind": {}, "kinds": [], "repeated": {}, "open": 0,
                     "resolved": 0, "incidents": [], "story": "Проблем не было."},
        "integration": {"state": "collecting", "story": "Принято 0 из 1 результатов.",
                        "accepted": 0, "total": 1, "conflict": None,
                        "steps": [{"key": "accepted", "title": "Результаты приняты", "done": False, "text": "0 из 1"},
                                  {"key": "integrated", "title": "Результаты объединены", "done": False, "text": "ещё нет"},
                                  {"key": "applied", "title": "Изменения применены к проекту", "done": False, "text": "ещё нет"}]},
        "plan": {"nodes": [{"id": "a", "col": 0, "row": 0}], "edges": [],
                 "columns": 1, "rows": 1},
        "timeline": {"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T10:00:00.000Z",
                     "span_text": {"work": "работа", "done": "завершено"},
                     "rows": [{"id": "a", "title": "Собрать отчёт", "state": "В работе", "kind": "busy",
                               "spans": [{"from": "2026-11-25T09:05:00.000Z",
                                          "to": "2026-11-25T10:00:00.000Z", "kind": "work",
                                          "text": "работа"}],
                               "marks": [{"ts": "2026-11-25T09:05:00.000Z", "title": "Приступил к задаче",
                                          "kind": "busy", "icon": "progress", "detail": ""}]}]},
    }
    return {**base, **fields}


def acted(steps: list, snapshots: list[dict]) -> list[dict]:
    """Run scripted steps on the page; returns what it shows before the
    first one and after each one: ``steps[k]`` is after step ``k - 1``."""
    snapshots[0]["_actions"] = steps
    return run("actions", snapshots)["steps"]


def run(scenario: str, snapshots: list[dict], unchosen: bool = False, **setting: str) -> dict:
    """``unchosen``: the reader never chose a language (the tests choose
    one for every other run), so the page opens in its own. ``setting``:
    what else the reader's browser is like before the page opens
    (``AT_URL_LANG``: the language its address names)."""
    env = {**os.environ, **setting}
    if unchosen:
        env.pop("AT_LANG", None)
    proc = subprocess.run(["node", str(HARNESS), str(DASH), scenario],
                          input=json.dumps(snapshots), capture_output=True,
                          text=True, encoding="utf-8", timeout=60, env=env)
    assert proc.returncode in (0, 2), proc.stderr
    out = json.loads(proc.stdout)
    assert "crashed" not in out, out.get("crashed")
    return out


def markup(out: dict) -> str:
    """Everything the page wrote as markup (the only place escaping matters)."""
    return "\n".join(part["html"] for part in out["dom"].values())


def hostile_snapshot() -> dict:
    return snapshot(
        project={"name": EVIL, "goal": EVIL, "started_at": EVIL},
        run={"state": EVIL, "hint": EVIL},
        agents=[agent(name=EVIL, does=EVIL, doing=EVIL, state=EVIL, state_key=EVIL,
                      icon=EVIL), agent(name="AI-проверяющий", checks=EVIL,
                                        completed=EVIL, tasks=[], state=EVIL,
                                        kind=EVIL, icon=EVIL)],
        attention=[{"kind": EVIL, "task": "a", "title": EVIL, "icon": EVIL,
                    "what": EVIL, "why": EVIL, "tried": EVIL, "action": EVIL,
                    "remarks": EVIL, "if_nothing": EVIL, "since": None}],
        tasks=[task(title=EVIL, role=EVIL, failed_checks=2, changed_files=[EVIL],
                    violations=[EVIL], deps=[EVIL], kind=EVIL, icon=EVIL,
                    description=EVIL, expected=[EVIL], next_step=EVIL,
                    last_event={"title": EVIL, "detail": EVIL, "ts": EVIL},
                    criteria=[{"text": EVIL, "how": EVIL}]),
               task("b", state="На проверке", kind="attention", icon="search"),
               task("c", title="В очереди", state="В очереди", kind="idle", icon="circle",
                    active=False, attempt=3, silent_s=125, silent=True)],
        events=[event(title=EVIL, specialist=EVIL, task=EVIL, detail=EVIL, kind=EVIL,
                      tech={"x": EVIL})])


class TestThePageIsSafeWithAnyData:
    def test_no_value_from_the_wire_becomes_markup(self):
        out = run("render", [hostile_snapshot()])
        written = markup(out)
        assert EVIL not in written
        assert "<script" not in written and "<img" not in written
        assert "javascript:" not in written.replace(EVIL_ESCAPED, "")
        # Every field that carried the string is on the page, escaped.
        assert written.count(EVIL_ESCAPED) >= 30

    def test_every_place_that_writes_markup_escapes_the_same_way(self):
        out = run("render", [hostile_snapshot()])
        dom = out["dom"]
        assert EVIL_ESCAPED in dom["nowList"]["html"]        # title, role, last event
        assert EVIL_ESCAPED in dom["planList"]["html"]       # title, role, files, next step
        assert EVIL_ESCAPED in dom["attList"]["html"]        # title, remark, answers
        assert EVIL_ESCAPED in dom["feed"]["html"]           # title, who, task, detail
        assert EVIL_ESCAPED in dom["teamList"]["html"]       # role, responsibility, work
        # Plain text stays exactly what the server sent.
        assert dom["projectName"]["text"] == EVIL
        assert dom["projectGoal"]["text"] == EVIL
        assert dom["runStateText"]["text"] == EVIL

    def test_numbers_that_are_not_numbers_hurt_nothing(self):
        snapped = snapshot(progress={"done": EVIL, "active": EVIL, "needs_attention": EVIL,
                                     "total": EVIL, "percent": EVIL},
                           tasks=[task(failed_checks=EVIL, attempt=EVIL, silent_s=EVIL,
                                       worked_s=EVIL, silent=True)],
                           events=[event(kind=EVIL, icon=EVIL)],
                           agents=[agent(completed=EVIL, total=EVIL, worked_s=EVIL,
                                         silent_s=EVIL)])
        out = run("render", [snapped])
        written = markup(out)
        assert EVIL not in written and "<script" not in written
        assert out["dom"]["storyLine"]["text"] == "В плане пока нет задач."
        assert out["dom"]["teamList"]["html"].count(EVIL_ESCAPED) == 0

    def test_a_snapshot_without_optional_parts_still_renders(self):
        bare = snapshot(run=None, cost=None, tasks=[], events=[], attention=[],
                        agents=[], project={}, progress={"total": 0})
        out = run("render", [bare])
        dom = out["dom"]
        assert dom["storyLine"]["text"] == "В плане пока нет задач."
        assert "Событий пока нет" in dom["feed"]["html"]
        assert "План ещё не сформирован" in dom["planList"]["html"]
        assert "Специалистов пока нет" in dom["teamList"]["html"]
        assert dom["runStateText"]["text"] == "нет данных"
        assert dom["projectName"]["text"] == "AI-команда"


class TestItSpeaksInWholeWords:
    @pytest.mark.parametrize("progress, story", [
        ({"done": 6, "active": 0, "needs_attention": 0, "total": 6, "percent": 100},
         "Все задачи выполнены. Результат готов."),
        ({"done": 0, "active": 0, "needs_attention": 0, "total": 0, "percent": 0},
         "В плане пока нет задач."),
        ({"done": 1, "active": 2, "needs_attention": 3, "total": 6, "percent": 17},
         "Ещё 2 задачи в работе, 3 задачи ждут вашего решения."),
        ({"done": 1, "active": 1, "needs_attention": 1, "total": 3, "percent": 33},
         "Ещё 1 задача в работе, одна ждёт вашего решения."),
        ({"done": 0, "active": 0, "needs_attention": 1, "total": 4, "percent": 0},
         "Команда остановилась на задаче, которая требует вашего решения."),
        ({"done": 0, "active": 5, "needs_attention": 0, "total": 8, "percent": 0},
         "Команда работает. 5 задач в работе."),
        ({"done": 0, "active": 0, "needs_attention": 0, "total": 8, "percent": 0},
         "Задачи в очереди, исполнители скоро приступят."),
        # A stopped team is never "all done", whatever is left of its plan.
        ({"done": 1, "active": 0, "needs_attention": 0, "cancelled": 4, "stopped": True,
          "total": 5, "percent": 20},
         "Команда остановлена. Этапов принято: 1 из 5, снято: 4."),
        ({"done": 0, "active": 0, "needs_attention": 0, "cancelled": 3, "stopped": True,
          "total": 3, "percent": 0},
         "Команда остановлена. Этапов принято: 0 из 3, снято: 3."),
    ])
    def test_the_story_follows_the_situation(self, progress, story):
        out = run("render", [snapshot(progress=progress)])
        assert out["dom"]["storyLine"]["text"] == story

    def test_a_stopped_team_shows_what_was_cancelled_in_its_counters(self):
        stopped = {"done": 1, "active": 0, "needs_attention": 0, "cancelled": 4, "stopped": True,
                   "total": 5, "percent": 20}
        out = run("render", [snapshot(progress=stopped)])
        dom = out["dom"]
        assert dom["ringPct"]["text"] == "20%"
        assert 'Снято <b>4</b>' in dom["counters"]["html"]
        assert 'Завершено <b>1</b> из 5' in dom["counters"]["html"]
        # A stage cancelled one by one is not shown in the counters, as before.
        running = dict(stopped, stopped=False, cancelled=0, total=1, percent=100)
        plain = run("render", [snapshot(progress=running)])["dom"]
        assert "Снято" not in plain["counters"]["html"]
        assert plain["storyLine"]["text"] == "Все задачи выполнены. Результат готов."
        # With nothing left to decide, a stopped team is not said to cope on its own.
        halted = run("render", [snapshot(progress=stopped, run={
            "state": "Остановлена", "hint": "руководитель команды остановил её",
            "stopped": True})])["dom"]
        assert "Команда остановлена." in halted["attList"]["html"]
        assert "справляется" not in halted["attList"]["html"]

    def test_the_header_names_the_project_its_goal_and_when_it_began(self):
        dom = run("render", [snapshot()])["dom"]
        assert dom["projectName"]["text"] == "Исследование рынка"
        assert dom["projectGoal"]["text"] == "Сравнить конкурентов и подготовить рекомендации"
        # The clock itself depends on the reader's time zone; the date does not.
        assert re.fullmatch(r"старт 25 нояб\., \d\d:\d\d", dom["startedAt"]["text"])
        assert dom["elapsed"]["text"] == "в работе 1 ч 2 мин"

    def test_a_team_without_a_goal_shows_what_it_is_doing(self):
        dom = run("render", [snapshot(project={"name": "Проект", "goal": "",
                                               "started_at": None})])["dom"]
        assert dom["projectName"]["text"] == "Проект"
        assert dom["projectGoal"]["text"] == "команда выполняет задачи"
        assert dom["startedAt"]["text"] == "старт "

    @pytest.mark.parametrize("failed, words", [
        (1, "1 раз возвращена на доработку"), (2, "2 раза возвращена на доработку"),
        (5, "5 раз возвращена на доработку"), (0, "AI-аналитик"),
    ])
    def test_the_plan_counts_the_returns_with_the_right_ending(self, failed, words):
        out = run("render", [snapshot(tasks=[task(failed_checks=failed)])])
        assert words in out["dom"]["planList"]["html"]

    def test_a_stage_says_what_comes_next_and_what_result_is_expected(self):
        waiting = task("c", title="Итоговый отчёт", state="В очереди", kind="idle",
                       icon="circle", active=False, worked_s=None,
                       next_step="Ждёт завершения: Собрать отчёт",
                       deps=["Собрать отчёт"], expected=["out/report.md"],
                       checkpoints={"started": False, "submitted": False, "accepted": False})
        out = run("render", [snapshot(tasks=[task(expected=["out/a.md"]), waiting])])
        plan = out["dom"]["planList"]["html"]
        assert "дальше: Специалист работает" in plan
        assert "дальше: Ждёт завершения: Собрать отчёт" in plan
        assert '<span class="label">результат:</span><span class="file">out/a.md</span>' in plan
        assert '<span class="file">out/report.md</span>' in plan
        # Only the checkpoints the engine records: started, handed over, accepted.
        assert 'aria-label="Пройдено шагов: 1 из 3"' in plan
        assert 'aria-label="Пройдено шагов: 0 из 3"' in plan
        assert plan.count('<i class="point on"') == 1
        assert 'data-task="c"' in plan and 'role="button" tabindex="0"' in plan

    def test_dependencies_are_named_after_the_tasks_they_follow(self):
        out = run("render", [snapshot(tasks=[task(deps=["Собрать отчёт", "Проверить"])])])
        assert "после: Собрать отчёт, Проверить" in out["dom"]["planList"]["html"]

    def test_a_silent_executor_is_said_to_be_silent(self):
        silent = task(silent_s=125, silent=True, state="Не отвечает", kind="problem",
                      icon="alert", next_step="Специалист работает")
        out = run("render", [snapshot(tasks=[silent])])
        now = out["dom"]["nowList"]["html"]
        assert "ожидается ответ исполнителя" in now
        assert "последняя активность 2 мин назад" in now
        assert "в работе <span" in now and "25 мин" in now
        assert "Не отвечает" in now and "В работе" not in now

    def test_a_card_shows_the_latest_word_about_the_task(self):
        last = {"title": "Проверка не пройдена, результат отправлен на доработку",
                "detail": "Замечания проверяющего: нет оценок", "ts": "2026-11-25T12:00:00.000Z"}
        out = run("render", [snapshot(tasks=[task(last_event=last)])])
        now = out["dom"]["nowList"]["html"]
        assert "Последнее обновление: Проверка не пройдена" in now
        assert "Замечания проверяющего: нет оценок" in now

    def test_a_finished_team_says_how_long_the_work_took(self):
        out = run("render", [snapshot(finished=True, elapsed_s=3725)])
        assert out["dom"]["elapsed"]["text"] == "работа заняла 1 ч 2 мин"

    @pytest.mark.parametrize("cost, words", [
        ({"tokens": 0, "usd": 0.0, "complete": True}, "Затраты: <b>данных о расходах пока нет</b>"),
        ({"tokens": 9_000, "usd": 0.5, "complete": True}, "Затраты: <b>$0.50</b>"),
        ({"tokens": 9_000, "usd": 0.5, "complete": False}, "Затраты: <b>не менее $0.50</b>"),
        ({"tokens": 9_000, "usd": 0.0, "complete": False},
         "Затраты: <b>не определены</b> <span class=\"muted\">(данные о ценах недоступны)</span>"),
    ])
    def test_spend_is_neither_invented_nor_hidden(self, cost, words):
        out = run("render", [snapshot(cost=cost)])
        assert words in out["dom"]["nowList"]["html"]

    def test_an_empty_attention_card_says_so_and_drops_the_alert_look(self):
        out = run("render", [snapshot()])
        assert "Ничего не требует вашего решения" in out["dom"]["attList"]["html"]
        assert "attention" not in out["dom"]["attCard"]["cls"].split()
        out = run("render", [snapshot(attention=[
            {"kind": "blocked", "task": "a", "title": "t", "icon": "alert", "what": "w",
             "why": "y", "tried": "r", "action": "a", "remarks": "замечание",
             "if_nothing": "i", "since": None}])])
        assert "attention" in out["dom"]["attCard"]["cls"].split()
        assert "Замечания проверяющего" in out["dom"]["attList"]["html"]
        assert "замечание" in out["dom"]["attList"]["html"]


class TestSpecialists:
    def test_every_specialist_has_a_card_saying_who_they_are_and_what_they_do(self):
        checker = agent(name="AI-проверяющий", does="Проверяет результаты других специалистов.",
                        state="Проверяет", state_hint="проверяет результат другого специалиста",
                        icon="search", kind="verifying", doing="проверяет: Собрать отчёт",
                        silent_s=None, worked_s=None, completed=2, total=3, checks=3, tasks=[])
        out = run("render", [snapshot(agents=[agent(), checker])])
        team = out["dom"]["teamList"]["html"]
        assert team.count('role="button" tabindex="0"') == 2
        assert 'data-specialist="0"' in team and 'data-specialist="1"' in team
        worker = team.split('data-specialist="1"')[0]
        assert "AI-аналитик" in worker and "Собирает и сравнивает данные, делает выводы." in worker
        assert "работает над: Собрать отчёт" in worker
        assert "завершено 0 из 1" in worker and "в работе <span" in worker
        assert "последняя активность 2 мин назад</span>" in worker
        assert ">Работает</span>" in worker
        assert "AI-проверяющий" in team and "проверок: 3 · принято по проверке: 2" in team
        assert "проверяет: Собрать отчёт" in team and ">Проверяет</span>" in team

    def test_the_clock_of_a_card_follows_the_time_between_snapshots(self):
        out = run("timers", [snapshot()])
        kinds = dict(out["clock"])
        assert kinds["silent"] == "последняя активность 3 мин назад"
        assert kinds["worked"] == "26 мин"
        assert out["elapsed"] == "в работе 1 ч 3 мин"


class TestItRefreshesWithoutDisturbingTheReader:
    def test_it_asks_whether_anything_changed_and_takes_a_snapshot_only_then(self):
        same = snapshot()
        newer = snapshot(events=[event(1), event(2, title="Передал результат на проверку")],
                         last_seq=2)
        out = run("polls", [same, same, newer, newer])
        assert out["fetches"][0].startswith("/api/snapshot?")      # the first full picture
        assert out["writesAfterSame"] == out["writesAfterFirst"]
        assert out["snapshotFetchesAfterSame"] == 1                # two polls, no new snapshot
        assert out["writesAfterNew"] == out["writesAfterFirst"] + 1
        assert out["snapshotFetchesAfterNew"] == 2
        assert "Передал результат на проверку" in out["feedAfterNew"]

    def test_the_feed_keeps_the_place_of_its_reader(self):
        """The page asked where the reader of the feed was, but the
        function that draws the feed never answered: the place was read
        after the repaint. A reader at the newest line lost it on every
        refresh that added a line, and the feed opened on its oldest
        line of the window."""
        newer = snapshot(events=[event(1), event(2, title="Передал результат на проверку")],
                         last_seq=2)
        newer2 = snapshot(events=[event(1), event(2, title="Передал результат на проверку"),
                                  event(3, title="Проверка пройдена")], last_seq=3)
        out = run("stick", [snapshot(), newer, newer2])
        assert out["atNewest"]["height"] == 1100        # the box grew: a line arrived
        assert out["atNewest"]["onNewestLine"] is True
        assert out["wentUp"]["height"] == 1200          # another line arrived
        assert out["wentUp"]["top"] == 100              # the reader who went up stays there

    def test_a_refresh_rewrites_only_the_blocks_that_changed(self):
        # A new line in the journal: the feed and the progress figures.
        newer = snapshot(events=[event(1), event(2, title="Передал результат на проверку")], last_seq=2)
        # The spend moved: the money card joins, and the feed loses the
        # mark of the line that was new a moment ago.
        costlier = with_money(events=[event(1), event(2, title="Передал результат на проверку")],
                              last_seq=3, spent_usd=2.5, spent_text="$2.50", remaining_usd=7.5, share=0.25)
        out = run("redraw", [snapshot(), newer, costlier])

        def moved(before, after):
            return {key for key in after if after[key] != before.get(key)}

        assert moved(out["start"], out["afterEvent"]) == {"feed", "counters"}
        assert moved(out["afterEvent"], out["afterMoney"]) == {"feed", "counters", "moneyBody"}
        # What did not change was written once, with the first picture, and
        # never again: the graph, the lists and the cards that read the same.
        for block in ("graph", "planList", "teamList", "timeline", "attList", "qualityBody",
                      "problemBody", "buildBody", "nowList"):
            assert out["afterMoney"][block] == out["start"][block] == 1, block

    def test_only_the_new_line_is_marked_as_new(self):
        newer = snapshot(events=[event(1), event(2)], last_seq=2)
        newer2 = snapshot(events=[event(1), event(2), event(3)], last_seq=3)
        out = run("polls", [snapshot(), newer, newer2, newer2])
        assert out["markedAfterNext"] == 1

    def test_the_server_going_away_is_announced_and_the_last_state_stays(self):
        blocked = {"kind": "blocked", "task": "a", "title": "Оценить риски", "icon": "alert",
                   "what": "w", "why": "y", "tried": "r", "action": "a", "remarks": "",
                   "if_nothing": "i", "since": None}
        out = run("outage", [snapshot(attention=[blocked])])
        assert out["afterFiveSeconds"] == [
            "conn show stale", "Обновление задерживается, показано последнее известное состояние"]
        assert out["afterALongTime"][0] == "conn show lost"
        assert out["afterALongTime"][1].startswith("Соединение потеряно. Показано состояние на ")
        assert out["storyAfter"] == out["storyBefore"]
        assert "Оценить риски" in out["keptContent"]

    def test_a_wrong_request_is_not_reported_as_a_lost_connection(self):
        out = run("badrequest", [snapshot()])
        assert out["banner"][0] == "conn show lost"
        assert "Не удалось открыть состояние этой команды" in out["banner"][1]
        assert "team.py ui" in out["banner"][1]
        assert out["console"] == ["dashboard: no team state at /x/state.db"]

    def test_a_fault_of_the_page_is_not_blamed_on_the_server(self):
        out = run("badrender", [snapshot(), snapshot(last_seq=7)])
        assert out["banner"][0] == "conn show lost"
        assert "доска не смогла их показать" in out["banner"][1]
        assert "Не удалось открыть состояние" not in out["banner"][1]
        assert any(line.startswith("dashboard: could not render the snapshot") for line in out["console"])
        assert out["storyAfter"] == out["storyBefore"]

    def test_without_a_team_it_asks_for_the_command_and_polls_nobody(self):
        out = run("noteam", [snapshot()])
        assert "team.py ui" in out["banner"][1]
        assert out["fetches"] == [] and out["intervals"] == 0


class TestTheDetailSheet:
    def detailed(self) -> dict:
        checked = task(description="Собрать данные по трём конкурентам",
                       expected=["out/a.md"], role="AI-аналитик", worked_s=1500,
                       changed_files=["out/a.md", "README.md"], violations=["README.md"],
                       next_step="Идёт проверка качества", state="На проверке",
                       kind="attention", icon="search",
                       criteria=[{"text": "отчёт существует", "how": "решение человека"},
                                 {"text": "нет пустых разделов", "how": "оценка содержания проверяющим"}],
                       checkpoints={"started": True, "submitted": True, "accepted": False},
                       checks=[{"n": 1, "passed": False, "manual": False, "feedback": "нет оценок"},
                               {"n": 2, "passed": True, "manual": True, "feedback": ""}])
        checker = agent(name="AI-проверяющий", does="Проверяет результаты других специалистов.",
                        state="Свободен", state_hint="готов к следующей задаче", icon="circle",
                        kind="free", doing="ждёт результатов для проверки", silent_s=None,
                        worked_s=None, completed=2, total=3, checks=3, tasks=[])
        events = [event(1, by=0), event(2, title="Передал результат на проверку", by=0,
                                        kind="busy", icon="search"),
                  event(3, title="Проверка не пройдена, результат отправлен на доработку",
                        by=1, kind="problem", icon="alert")]
        return snapshot(tasks=[checked], agents=[agent(), checker], events=events,
                        task_events={"a": events[:2]})

    def test_a_specialist_card_opens_its_own_history(self):
        out = run("sheet", [self.detailed(), self.detailed()])
        spec = out["specialist"]
        assert spec["open"] is True and spec["title"] == "AI-проверяющий"
        assert "Проверяет результаты других специалистов." in spec["body"]
        assert "Проверок выполнено: 3, принято по проверке: 2" in spec["body"]
        assert "История работы" in spec["body"]
        # Only this specialist's lines, the newest first: the checker wrote event 3.
        assert "Проверка не пройдена" in spec["body"]
        assert "Приступил к задаче" not in spec["body"]

    def test_a_stage_opens_its_details_from_click_and_keyboard(self):
        out = run("sheet", [self.detailed(), self.detailed()])
        got = out["task"]
        assert got["prevented"] is True and got["open"] is True
        assert got["title"] == "Собрать отчёт"
        body = got["body"]
        for part in ("Что нужно сделать", "Кто выполняет", "Что уже сделано",
                     "Проверка результата", "История этапа"):
            assert f"<h3>{part}</h3>" in body, part
        assert "Собрать данные по трём конкурентам" in body
        assert "Ожидаемый результат: out/a.md" in body
        assert "Дальше: Идёт проверка качества" in body
        assert "отчёт существует <span class=\"muted\">(решение человека)</span>" in body
        assert "(оценка содержания проверяющим)" in body
        assert "AI-аналитик, Работает, в работе 25 мин" in body
        assert "<p>Изменённые файлы: out/a.md, README.md <span class='bad-text'>(вне разрешённой зоны: README.md)</span></p>" in body
        assert "Проверка не пройдена" in body and "нет оценок" in body
        assert "Принято вручную, без проверки" in body and "Проверка пройдена" not in body
        # The history of the task is asked for separately, by its id.
        assert got["lastFetch"].endswith("/api/tasks/a?team=demo&lang=ru&level=simple")
        assert "Передал результат на проверку" in body
        assert "Проверка не пройдена, результат отправлен на доработку" not in body

    def test_an_open_sheet_survives_a_refresh_and_follows_the_new_data(self):
        refreshed = self.detailed()
        refreshed["tasks"][0]["title"] = "Собрать отчёт (обновлено)"
        refreshed["events"] = refreshed["events"] + [event(9, title="Этап завершён", by=0,
                                                           kind="done", icon="check")]
        refreshed["last_seq"] = 9
        out = run("sheet", [self.detailed(), refreshed])
        assert out["afterRefresh"]["open"] is True
        assert out["afterRefresh"]["title"] == "Собрать отчёт (обновлено)"

    def test_the_sheet_closes_by_its_button_and_by_the_backdrop(self):
        out = run("sheet", [self.detailed(), self.detailed()])
        assert out["closed"] is False and out["afterBackdropClick"] is False


class TestSwitches:
    def test_the_technical_mode_asks_for_it_and_shows_the_fields(self):
        snapped = snapshot(tasks=[task(tech={"task_id": "a", "branch": "x/y"})],
                           events=[event(tech={"hash": "h" * 64})])
        out = run("modes", [snapped, snapped, snapped, snapped])
        assert out["fetches"][0].endswith("level=simple")
        assert out["advancedFetch"].endswith("level=advanced")
        # A quiet team (same last event) is still redrawn for the new level.
        assert out["advancedWrites"] == 2
        assert out["advancedTechShown"] >= 2
        # The key and the value of a field are two colours.
        assert '<span class="k">task_id:</span> a\n<span class="k">branch:</span> x/y' in out["advancedPlan"]
        css = (DASH / "app.css").read_text(encoding="utf-8")
        assert re.search(r"\.tech \{[^}]*color: var\(--text-2\)", css)
        assert re.search(r"\.tech \.k \{ color: var\(--text\); \}", css)
        assert out["simpleAgainFetch"].endswith("level=simple")
        assert "hash" not in out["simpleFeed"]

    def test_the_models_table_is_for_the_technical_reader(self):
        models = [{"provider": "bothub", "model": EVIL + "-flash", "records": 2, "input_tokens": 2000,
                   "output_tokens": 1000, "cache_read_tokens": 400, "cache_write_tokens": 100,
                   "usd": 0.0006, "unknown": 1, "quality": ["estimated"],
                   "price_per_1m": {"input": 0.1, "output": 0.4, "cache_read": 0.02}},
                  {"provider": None, "model": "mystery-9", "records": 1, "input_tokens": 0, "output_tokens": 0,
                   "cache_read_tokens": 0, "cache_write_tokens": 0, "usd": 0.0, "unknown": 1,
                   "quality": [], "price_per_1m": None}]
        snapped = snapshot(cost={"tokens": 3000, "usd": 0.0006, "unknown_records": 1, "complete": False,
                                 "models": models})
        out = run("modes", [snapped, snapped, snapped, snapped])
        assert "По моделям" not in out["simpleMoney"]
        table = out["advancedMoney"]
        assert "<h3>По моделям</h3>" in table and EVIL_ESCAPED in table and EVIL not in table
        assert "<dt>Токены: вход / выход</dt><dd>2 000 / 1 000</dd>" in table
        assert "<dt>Кеш: чтение / запись</dt><dd>400 / 100</dd>" in table
        assert "<dt>Цена за 1 млн: вход / выход / кеш</dt><dd>$0.10 / $0.40 / $0.02</dd>" in table
        assert "<dt>Расход</dt><dd>$0.000600 <span class=\"muted\">(1 запись без цены)</span>" in table
        assert "оценка по таблице цен" in table and "модели нет в таблице цен" in table
        assert "<dt>Расход</dt><dd>не определена <span class=\"muted\">(1 запись без цены)</span>" in table
        assert "неизвестно" in table and "<table" not in table      # fits any width, no scroll of its own
        assert out["prefs"]["at.mode"] == "simple"

    def test_the_theme_is_remembered(self):
        out = run("modes", [snapshot(), snapshot(), snapshot(), snapshot()])
        assert out["themeAfterClick"] == {"data-theme": "dark", "lang": "ru"}
        assert out["themeAfterSecondClick"] == {"data-theme": "light", "lang": "ru"}

    def test_the_cards_follow_the_width_of_the_window(self):
        out = run("resize", [snapshot()])
        assert out["columnsNarrow"] == [["actCard", "attCard", "nowCard", "teamCard", "planCard", "timeCard",
                                   "feedCard", "qualityCard", "moneyCard", "problemCard", "buildCard"], []]
        assert out["columnsWide"][0] and out["columnsWide"][1]
        assert out["allCardsPlaced"]


def graphed() -> dict:
    """A plan of four stages: one done, one in work that needs it, one in
    trouble, and one waiting for two of them."""
    done = task("a", title="Собрать информацию", state="Принято", kind="done", icon="check",
                active=False, next_step="Готово, результат принят")
    work = task("b", title="Сравнить предложения", deps=["Собрать информацию"])
    trouble = task("c", title="Оценить риски", state="Нужно ваше внимание", kind="problem",
                   icon="alert", active=False, next_step="Ждёт вашего решения")
    waiting = task("d", title="Итоговый отчёт", state="В очереди", kind="idle", icon="circle",
                   active=False, worked_s=None, deps=["Сравнить предложения", "Оценить риски"],
                   next_step="Ждёт завершения: Сравнить предложения, Оценить риски")
    engineer = agent(name="AI-инженер", doing="перестал отвечать", state="Проблема",
                     state_hint="не может продолжать", icon="alert", kind="problem",
                     tasks=[{"id": "c", "title": "Оценить риски", "state": "Нужно ваше внимание",
                             "kind": "problem"}])
    return snapshot(tasks=[done, work, trouble, waiting], agents=[agent(), engineer],
                    events=[event(1),
                            event(2, title="Проверка не пройдена", kind="problem", icon="alert",
                                   by=1, specialist="AI-инженер", task="Оценить риски"),
                            event(3, title="Работа команды завершена", kind="done", icon="check",
                                  by=None, specialist="Руководитель команды", task="")],
                    last_seq=3,
                    plan={"nodes": [{"id": "a", "col": 0, "row": 0}, {"id": "c", "col": 0, "row": 1},
                                    {"id": "b", "col": 1, "row": 0}, {"id": "d", "col": 2, "row": 0}],
                          "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "d"},
                                    {"from": "c", "to": "d"}],
                          "columns": 3, "rows": 2})


def dimmed(step: dict) -> list[str]:
    return sorted(re.findall(r'class="node [a-z]+ dim" data-task="(\w)"', step["graph"]))


def place(step: dict) -> tuple[float, float, float]:
    x, y, k = re.fullmatch(r"translate\(([-\d.e]+) ([-\d.e]+)\) scale\(([\d.e]+)\)",
                           step["transform"]).groups()
    return float(x), float(y), float(k)


class TestTheLanguage:
    def test_the_reader_switches_the_language_and_the_page_follows(self):
        # The page starts in the language the reader chose before (here the
        # one of the tests); the switch is remembered, every request that
        # follows names the new language, and the words of the page follow.
        out = run("language", [snapshot()])
        assert out["before"]["lang"] == "ru" and out["before"]["select"] == "ru"
        assert "Завершено" in out["before"]["counters"]
        assert out["after"]["lang"] == "en" and out["after"]["select"] == "en"
        assert out["englishFetch"].endswith("/api/snapshot?team=demo&lang=en&level=simple")
        assert out["report"] == "/api/report?team=demo&lang=en"
        assert out["prefs"]["at.lang"] == "en"
        # The page's own words are English now. The words of the data are
        # the server's: here the fake server answers with the same fixture.
        assert "Done" in out["after"]["counters"] and "In progress" in out["after"]["counters"]
        # The list of specialists is data; its first option is the page's word.
        assert out["after"]["who"].startswith('<option value="">All specialists</option>')

    def test_the_page_holds_no_word_of_the_product_outside_its_dictionary(self):
        """Every text of the markup names its message, every message the
        script asks for exists, every message of the page's dictionary is
        used, and neither the markup nor the script holds a word of its
        own. The two exceptions in the markup are the sentence for a reader
        without JavaScript, which the page cannot translate, and the name
        a language gives itself."""
        page = (DASH / "index.html").read_text(encoding="utf-8")
        source = (DASH / "app.js").read_text(encoding="utf-8")
        dictionary = json.loads((DASH.parent / "messages" / "page.json").read_text(encoding="utf-8"))
        marked = set(re.findall(r'data-i18n(?:-aria-label|-placeholder)?="([^"]+)"', page))
        # Every string of the script that names a message, however it is asked for.
        asked = set(re.findall(r'"(page\.[a-z0-9_.]+)"', source))
        families = {name for name in asked if name.endswith(".")}
        plain = asked - families
        assert marked <= set(dictionary), sorted(marked - set(dictionary))
        assert plain <= set(dictionary), sorted(plain - set(dictionary))
        used = marked | plain | {key for key in dictionary
                                 if any(key.startswith(family) for family in families)}
        assert set(dictionary) <= used, sorted(set(dictionary) - used)
        # No word of the product in the script, and none in the markup
        # beyond its two exceptions.
        assert not re.search("[\u0400-\u04ff]", source)
        exceptions = ("Для работы доски нужен включённый JavaScript.", "Русский")
        rest = page
        for word in exceptions:
            assert word in rest, word
            rest = rest.replace(word, "")
        assert not re.search("[\u0400-\u04ff]", rest)

    def test_a_reader_who_chose_nothing_gets_english(self):
        # English is the language of the product; the page opens in it
        # before anything is chosen, names it in every request and in the
        # document, and its own words are English (the data is the
        # server's, here the fixture of the tests).
        out = run("render", [snapshot()], unchosen=True)
        assert out["theme"]["lang"] == "en" and out["select"] == "en"
        assert out["fetches"] and all("lang=en" in url for url in out["fetches"])
        counters = out["dom"]["counters"]["html"]
        assert "Done <b>0</b> of 1" in counters and "In progress <b>1</b>" in counters
        waiting = run("render", [snapshot(progress={**snapshot()["progress"], "needs_attention": 1})],
                      unchosen=True)
        assert "Needs attention <b>1</b>" in waiting["dom"]["counters"]["html"]
        assert waiting["dom"]["storyLine"]["text"] == "Still in work: 1 stage, and it waits for your decision."
        assert "Nothing needs your decision. The team is managing on its own." in out["dom"]["attList"]["html"]
        assert out["dom"]["feedWho"]["html"].startswith('<option value="">All specialists</option>')
        assert out["dom"]["feedTask"]["html"].startswith('<option value="">All stages</option>')
        assert not out["console"], out["console"]

    def test_the_language_of_the_address_wins_and_the_switch_writes_it_there(self):
        # A link carries its language: the page opens in the language of its
        # address, whatever was remembered before (here English); and the
        # switch writes the new language into the address, so a reload and
        # a link shared on keep it.
        out = run("language", [snapshot()], AT_LANG="en", AT_URL_LANG="ru")
        assert out["before"]["lang"] == "ru" and out["before"]["select"] == "ru"
        assert out["after"]["lang"] == "en" and out["address"] == "/?team=demo&lang=en"
        assert out["prefs"]["at.lang"] == "en"
        # Without a language in the address the remembered one stands.
        kept = run("render", [snapshot()], AT_LANG="ru")
        assert kept["theme"]["lang"] == "ru" and kept["select"] == "ru"
        # A language the page does not speak is not one.
        strange = run("render", [snapshot()], AT_LANG="en", AT_URL_LANG="fr")
        assert strange["theme"]["lang"] == "en"

    def test_the_switch_fits_the_header_on_every_window(self):
        """The switch came into a header that was already full. On a desktop
        window the header stays one row (the goal of the project gives way
        with an ellipsis, a control never drops to a second row); on a
        phone the switch stands beside the name, and the second row keeps
        the state, the level and the theme."""
        css = (DASH / "app.css").read_text(encoding="utf-8")
        assert re.search(r"@media \(min-width: 901px\) \{\s*\.topbar \{ flex-wrap: nowrap; \}\s*"
                         r"\.topbar > \*:not\(\.title\) \{ flex-shrink: 0; \}\s*\}", css)
        # The goal of the project is never cut on a desktop window: it takes a
        # second line, two at most; and an anchor lands under the header of
        # one or two lines.
        assert re.search(r"\.topbar \.title span \{[^}]*-webkit-line-clamp: 2;", css)
        assert ".card { scroll-margin-top: 100px; }" in css
        phone = re.search(r"@media \(max-width: 640px\) \{(.*?)\n\}", css, re.S).group(1)
        assert re.search(r"\.topbar \.title \{ flex: 1 1 220px; order: -2; \}", phone)
        assert re.search(r"\.topbar select\.lang \{ order: -1; flex: 0 0 auto;", phone)

    def test_the_english_words_of_the_markup_are_the_ones_of_the_dictionary(self):
        """The markup carries the English text of every message it names:
        the first paint, and a reader without JavaScript, see the same
        words the script writes once it runs."""
        page = (DASH / "index.html").read_text(encoding="utf-8")
        dictionary = json.loads((DASH.parent / "messages" / "page.json").read_text(encoding="utf-8"))
        assert '<html lang="en"' in page and '<title>My AI team</title>' in page
        named = 0
        for tag in re.findall(r"<[^>]+>", page):
            attributes = dict(re.findall(r'([a-z0-9-]+)="([^"]*)"', tag))
            for kind, attribute in (("data-i18n-aria-label", "aria-label"),
                                    ("data-i18n-placeholder", "placeholder")):
                if kind in attributes:
                    assert attributes[attribute] == dictionary[attributes[kind]]["en"], tag
                    named += 1
        for key, text in re.findall(r'data-i18n="([^"]+)"[^>]*>([^<]*)<', page):
            assert text == dictionary[key]["en"], key
            named += 1
        # Every place that names a message was looked at.
        assert named == len(re.findall(r"data-i18n(?:-aria-label|-placeholder)?=", page))


class TestThePlanGraph:
    def test_every_stage_is_a_node_and_every_dependency_a_line(self):
        dom = run("render", [graphed()])["dom"]
        graph = dom["graph"]["html"]
        assert graph.count('class="node ') == 4
        assert graph.count('<path class="link ') == 3
        assert sorted(re.findall(r'data-task="(\w)"', graph)) == ["a", "b", "c", "d"]
        assert 'class="node done"' in graph and 'class="node problem"' in graph
        # A line says, in words, which result it carries to which stage.
        assert "Результат этапа «Собрать информацию» нужен для этапа «Сравнить предложения»" in graph
        assert 'aria-label="Оценить риски, Нужно ваше внимание"' in graph
        # The first column and the second one, each in its own row.
        assert 'transform="translate(36 22)"' in graph
        assert 'transform="translate(268 22)"' in graph

    def test_zoom_buttons_and_the_whole_plan_again(self):
        steps = acted([["click", "graphZoomIn"], ["click", "graphZoomOut"], ["click", "graphReset"]],
                      [graphed(), graphed()])
        # Three columns of 196 and four gaps of 36 make 732, shown in 596:
        # the whole plan across the width, a little smaller than life.
        whole = 596 / 732
        assert place(steps[2])[2] == pytest.approx(whole, rel=1e-6)
        assert place(steps[1])[2] == pytest.approx(whole * 1.25, rel=1e-6)
        assert place(steps[3]) == pytest.approx((0, 0, whole), rel=1e-6)

    def test_dragging_moves_the_plan_and_a_refresh_keeps_it_where_it_was_left(self):
        steps = acted([["pan", 40, -15], ["poll"]], [graphed(), graphed()])
        moved = place(steps[1])
        assert (moved[0], moved[1]) == (40, -15)
        assert place(steps[2]) == moved           # not reset by the refresh
        assert steps[2]["nodes"] == 4

    def test_the_plan_is_drawn_at_its_own_scale_and_never_fitted_a_second_time(self):
        # With a viewBox the browser fitted the drawing to its box a second
        # time, and a plan of a hundred stages came out with its words at a
        # third of their size. Now a unit is a pixel and the box is the room.
        graph = run("render", [graphed()])["dom"]["graph"]
        assert "viewBox" not in graph["attrs"]
        assert graph["attrs"]["width"] == "596"                 # the room the wrap gives
        # Two rows of 64 and three gaps of 22 (194) at the whole-plan scale.
        assert graph["attrs"]["height"] == "158"

    def test_a_plan_narrower_than_the_room_stands_in_the_middle_at_full_size(self):
        narrow = snapshot(tasks=[task("a"), task("b", title="Сравнить предложения")],
                          plan={"nodes": [{"id": "a", "col": 0, "row": 0}, {"id": "b", "col": 1, "row": 0}],
                                "edges": [{"from": "a", "to": "b"}], "columns": 2, "rows": 1})
        graph = run("render", [narrow])["dom"]["graph"]
        # One row of 64 and two gaps of 22 is 108: the box keeps 120 as its least height.
        assert graph["attrs"] == {"width": "596", "height": "120"}
        assert place(acted([], [narrow])[0]) == (48, 0, 1)           # (596 - 500) / 2 from the left

    def test_a_wide_plan_is_never_drawn_under_three_quarters(self):
        # Ten columns of 196 and eleven gaps of 36 make 2356: far wider than
        # the room. The reader pans; the words keep three quarters of size.
        wide = snapshot(tasks=[task(f"t{n}") for n in range(10)],
                        plan={"nodes": [{"id": f"t{n}", "col": n, "row": 0} for n in range(10)],
                              "edges": [], "columns": 10, "rows": 1})
        graph = run("render", [wide])["dom"]["graph"]
        assert place(acted([], [wide])[0]) == (0, 0, 0.75)
        assert graph["attrs"]["height"] == "120"                # never less than the least height of the box


    def test_the_search_hides_what_does_not_match_and_keeps_the_shape(self):
        steps = acted([["set", "graphSearch", "риски"], ["input", "graphSearch"], ["poll"]],
                      [graphed(), graphed()])
        assert steps[2]["nodes"] == 4 and dimmed(steps[2]) == ["a", "b", "d"]
        assert dimmed(steps[3]) == ["a", "b", "d"]           # the search survives a refresh

    @pytest.mark.parametrize("chip, dimmed_nodes", [("open", ["a"]), ("problem", ["a", "b", "d"])])
    def test_the_filters(self, chip, dimmed_nodes):
        steps = acted([["chip", "data-plan-filter", chip]], [graphed(), graphed()])
        assert dimmed(steps[0]) == []                       # nothing hidden before
        assert steps[1]["nodes"] == 4                       # hidden, not removed
        assert dimmed(steps[1]) == dimmed_nodes

    def test_a_node_opens_its_stage(self):
        steps = acted([["node", "c"]], [graphed(), graphed()])
        assert steps[1]["sheetTitle"] == "Оценить риски"
        assert "Что нужно сделать" in steps[1]["sheet"] and "Ждёт вашего решения" in steps[1]["sheet"]



class TestTheTimeline:
    def timed(self) -> dict:
        spans = [("09:05", "09:15", "work"), ("09:15", "09:18", "check"), ("09:18", "09:27", "fix"),
                 ("09:27", "09:35", "check"), ("09:35", "10:00", "done")]
        rows = [{
            "id": "a", "title": "Собрать отчёт", "state": "Принято", "kind": "done",
            "spans": [{"from": f"2026-11-25T{a}:00.000Z", "to": f"2026-11-25T{b}:00.000Z",
                       "kind": k, "text": t} for (a, b, k), t in zip(spans, "abcde")],
            "marks": [{"ts": "2026-11-25T09:18:00.000Z", "title": "Проверка не пройдена", "kind": "problem",
                       "icon": "alert", "detail": "нет оценок"},
                      {"ts": "2026-11-25T09:35:00.000Z", "title": "Проверка пройдена", "kind": "done",
                       "icon": "check", "detail": ""}],
        }, {"id": "b", "title": "В очереди", "state": "В очереди", "kind": "idle", "spans": [], "marks": []}]
        text = {"work": "работа", "check": "проверка качества", "fix": "доработка",
                "wait": "ожидание", "done": "завершено"}
        return snapshot(timeline={"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T10:00:00.000Z",
                                  "rows": rows, "span_text": text})

    def test_a_row_per_task_with_spans_marks_and_a_legend(self):
        dom = run("render", [self.timed()])["dom"]
        tl, legend = dom["timeline"]["html"], dom["timeLegend"]["html"]
        assert sorted(re.findall(r'class="trow" data-task="(\w)"', tl)) == ["a", "b"]
        assert [k for k in re.findall(r'<rect class="span (\w+)"', tl)] == ["work", "check", "fix", "check", "done"]
        assert tl.count('<circle class="tmark problem"') == 1 and tl.count('<circle class="tmark done"') == 1
        assert tl.count('<text class="tick"') == 5
        # What a span and a mark say when asked: the zone of the clock is
        # the reader's, so the words are checked without the hour.
        assert "доработка: с " in tl and "· Проверка не пройдена: нет оценок" in tl
        # The whole row is one target: a plate the size of the row answers
        # the pointer between its letters and its bars.
        assert len(re.findall(r'<rect class="hit" x="0" y="\d+" width="\d+" height="46"/>', tl)) == 2
        for word in ("работа", "проверка качества", "доработка", "завершено", "событие"):
            assert word in legend, word
        assert "ожидание" not in legend                  # only what really happened

    def test_nothing_recorded_is_nothing_drawn(self):
        snap = snapshot(timeline={"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T09:30:00.000Z",
                                  "rows": [], "span_text": {}})
        dom = run("render", [snap])["dom"]
        assert dom["timeline"]["html"] == "" and dom["timeLegend"]["html"] == ""

    def test_a_row_opens_its_stage(self):
        steps = acted([["trow", "a"]], [self.timed(), self.timed()])
        assert steps[1]["sheetTitle"] == "Собрать отчёт" and "История этапа" in steps[1]["sheet"]

    def test_what_a_row_does_not_draw_is_counted_under_its_bars(self):
        # The bars of the first row end at 34 + 12 + 18 = 64; the count of the
        # events it does not draw stands lower, where no bar covers the words.
        rows = [{"id": "a", "title": "Собрать отчёт", "state": "Принято", "kind": "done",
                 "spans": [{"from": "2026-11-25T09:05:00.000Z", "to": "2026-11-25T10:00:00.000Z",
                            "kind": "work", "text": "работа"}], "marks": [], "marks_more": 5}]
        snap = snapshot(timeline={"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T10:00:00.000Z",
                                  "rows": rows, "span_text": {}})
        tl = run("render", [snap])["dom"]["timeline"]["html"]
        assert re.search(r'<rect class="span work" x="[\d.]+" y="46" width="[\d.]+" height="18"', tl)
        assert re.search(r'<text class="row-more" x="\d+" y="77" text-anchor="end">ещё 5</text>', tl)

    def test_the_name_of_a_row_is_fitted_to_the_width_of_its_column(self):
        """The column of names takes what the card can give (172 to 256px),
        and a name is cut by the width of its letters, not by a number of
        them: a Russian name and an English one each keep what fits, to
        the letter where the room ends; where only a letter or two of the
        next word would stay, the name ends at the word before it. The
        whole name stays in the hint of the row. In a browser the name is
        measured again in the real font (the fake page here keeps the
        estimate). The owner's decision of 2 December."""
        titles = ["Собрать данные за квартал и сравнить с прошлым",       # 47 letters
                  "Collect the data of the quarter and compare it with the last one",
                  "Собрать все данные за квартал и сравнить с прошлым",  # one letter of the next word would stay
                  "Collect the data of the quarter, then compare it",
                  "Собрать отчёт"]                                      # fits whole
        rows = [{"id": chr(97 + i), "title": title, "state": "В работе", "kind": "busy",
                 "spans": [], "marks": []} for i, title in enumerate(titles)]
        snap = snapshot(timeline={"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T10:00:00.000Z",
                                  "rows": rows, "span_text": {}})
        tl = run("render", [snap])["dom"]["timeline"]["html"]
        names = re.findall(r'<text class="row-title" x="12" y="\d+"><title>[^<]*</title>([^<]*)</text>', tl)
        assert names == ["Собрать данные за квартал и сра…",
                         "Collect the data of the quarter and…",
                         "Собрать все данные за квартал…",
                         "Collect the data of the quarter, then…",
                         "Собрать отчёт"]
        # A Russian name keeps more than the 25 letters every name was cut
        # at before, and an English one uses the room it has.
        assert len(names[0]) > 26 and len(names[1]) > 30
        # Without a card to measure (the fake page) the column is its widest.
        assert 'x1="256"' in tl
        for title in titles:
            assert "<title>" + title + "</title>" in tl


class TestLongLists:
    """A list longer than twenty rows shows its first twenty rows and a
    button with the number of the rest; one click opens the rest, and it
    stays open through a refresh (the owner's decision of 2 December)."""

    def crowded(self) -> dict:
        tasks = [task(chr(97 + i), title=f"Этап {i + 1}") for i in range(25)]
        agents = [agent(name=f"AI-работник {i + 1}") for i in range(23)]
        attention = [{"kind": "blocked", "task": "a", "title": f"Этап {i + 1} ждёт решения",
                      "icon": "alert", "what": "что", "why": "почему", "tried": "пробовано",
                      "action": "сделайте", "if_nothing": "иначе"} for i in range(21)]
        rows = [{"id": chr(97 + i), "title": f"Этап {i + 1}", "state": "В работе", "kind": "busy",
                 "spans": [], "marks": []} for i in range(27)]
        return snapshot(tasks=tasks, agents=agents, attention=attention,
                        timeline={"start": "2026-11-25T09:00:00.000Z", "end": "2026-11-25T10:00:00.000Z",
                                  "rows": rows, "span_text": {}})

    def test_a_short_list_has_no_button(self):
        assert "data-more" not in markup(run("render", [snapshot()]))

    def test_twenty_rows_and_a_button_with_the_number_of_the_rest(self):
        out = run("fold", [self.crowded(), self.crowded()])
        before = out["before"]
        assert (before["now"], before["team"], before["plan"], before["attention"], before["timeline"]) \
            == (20, 20, 20, 20, 20)
        assert sorted(before["buttons"]) == [["attList", "Показать ещё 1"], ["nowList", "Показать ещё 5"],
                                             ["planList", "Показать ещё 5"], ["teamList", "Показать ещё 3"]]
        assert before["timeMore"] == [False, "Показать ещё 7"]
        assert before["attCount"] == "21"          # the count is of everything, not of what is shown
        after = out["afterPlan"]
        assert after["plan"] == 25 and [b for b in after["buttons"] if b[0] == "planList"] == []
        assert after["now"] == 20 and after["timeline"] == 20 and after["timeMore"] == before["timeMore"]
        assert out["afterPoll"]["plan"] == 25      # a refresh does not fold it back
        assert out["afterPoll"]["now"] == 20       # and opens nothing else
        everything = out["afterAll"]
        assert (everything["now"], everything["team"], everything["plan"],
                everything["attention"], everything["timeline"]) == (25, 23, 25, 21, 27)
        assert everything["buttons"] == [] and everything["timeMore"][0] is True


class TestWhatNeedsTheOwner:
    def test_the_line_to_act_on_is_the_one_that_stands_out(self):
        item = {"kind": "attention", "task": "a", "title": "Ожидается проверка", "icon": "search",
                "what": "Результат передан на проверку.", "why": "Без проверки результат не принять.",
                "tried": "Проверяющий получил результат.", "action": "Подождите ответа проверяющего.",
                "remarks": "", "if_nothing": "Этап останется на проверке.", "since": None}
        html = run("render", [snapshot(attention=[item])])["dom"]["attList"]["html"]
        assert '<dt>Что нужно от вас</dt><dd class="ask">Подождите ответа проверяющего.</dd>' in html
        assert html.count('class="ask"') == 1                 # one line of the five, not all of them


def fed(more: bool = False) -> dict:
    events = [event(1, title="Приступил к задаче", by=0),
              event(2, title="Проверка не пройдена", kind="problem", icon="alert", by=1,
                    specialist="AI-инженер", task="Оценить риски"),
              event(3, title="Результат принят вручную", kind="manual", icon="refresh", by=None,
                    specialist="Руководитель команды", task="Собрать отчёт"),
              event(4, title="Этап завершён", kind="done", icon="check", by=None,
                    specialist="Руководитель команды", task="Собрать отчёт")]
    if more:
        events.append(event(5, title="Передал результат на проверку", by=1, specialist="AI-инженер",
                            task="Оценить риски"))
    return snapshot(agents=[agent(), agent(name="AI-инженер")], events=events, last_seq=events[-1]["seq"])


def fed_titles(step: dict) -> list[str]:
    return re.findall(r'<div class="tt">([^<]+)</div>', step["feed"])


class TestTheFeedTools:
    def test_search_keeps_only_what_matches(self):
        steps = acted([["set", "feedSearch", "проверк"], ["input", "feedSearch"]], [fed(), fed()])
        assert fed_titles(steps[1]) == fed_titles(steps[0])      # typing alone changes nothing
        assert fed_titles(steps[2]) == ["Проверка не пройдена"]
        assert steps[2]["pause"] == "Пауза"

    def test_by_kind(self):
        steps = acted([["chip", "data-feed-kind", "problem"], ["chip", "data-feed-kind", "manual"],
                       ["chip", "data-feed-kind", "all"]], [fed(), fed(), fed(), fed()])
        assert len(fed_titles(steps[0])) == 4
        assert fed_titles(steps[1]) == ["Проверка не пройдена"]
        assert fed_titles(steps[2]) == ["Результат принят вручную"]
        assert len(fed_titles(steps[3])) == 4

    def test_by_specialist_including_the_one_who_is_not_a_card(self):
        snap = fed()
        options = run("render", [snap])["dom"]["feedWho"]["html"]
        assert '<option value="1">AI-инженер</option>' in options
        assert '<option value="Руководитель команды">Руководитель команды</option>' in options
        steps = acted([["set", "feedWho", "1"], ["change", "feedWho"],
                       ["set", "feedWho", "Руководитель команды"], ["change", "feedWho"]],
                      [fed(), fed(), fed(), fed(), fed()])
        assert fed_titles(steps[2]) == ["Проверка не пройдена"]
        assert fed_titles(steps[4]) == ["Результат принят вручную", "Этап завершён"]


    def test_pause_holds_the_list_and_counts_what_came_since(self):
        steps = acted([["click", "feedPause"], ["poll"], ["click", "feedPause"]],
                      [fed(), fed(more=True), fed(more=True), fed(more=True)])
        assert steps[1]["pause"] == "Продолжить" and len(fed_titles(steps[1])) == 4
        assert fed_titles(steps[2]) == fed_titles(steps[1])     # held where the reader paused
        assert steps[2]["pause"] == "Продолжить (1 новая)"
        assert fed_titles(steps[3])[-1] == "Передал результат на проверку"
        assert steps[3]["pause"] == "Пауза"

    def test_filters_stay_across_a_refresh(self):
        steps = acted([["chip", "data-feed-kind", "problem"], ["poll"]], [fed(), fed(more=True), fed(more=True)])
        assert fed_titles(steps[2]) == ["Проверка не пройдена"]


    def test_nothing_matched_is_said_so(self):
        steps = acted([["set", "feedSearch", "ничего похожего"], ["input", "feedSearch"]], [fed(), fed()])
        assert "По этим условиям событий нет." in steps[2]["feed"]

    def test_by_stage_and_by_time(self):
        # The fake clock of the harness stands close to the epoch: "long ago"
        # has to be earlier still.
        old = [dict(event(n, title=f"Старое {n}"), ts="1969-12-30T00:00:00.000Z") for n in (1, 2)]
        snap = snapshot(agents=[agent(), agent(name="AI-инженер")],
                        tasks=[task(), task("c", title="Оценить риски", state="В работе")],
                        events=old + [event(3, title="Проверка не пройдена", kind="problem",
                                            icon="alert", by=1, specialist="AI-инженер", task="Оценить риски")],
                        last_seq=3)
        assert '<option value="Оценить риски">Оценить риски</option>' in run("render", [snap])["dom"]["feedTask"]["html"]
        steps = acted([["set", "feedTask", "Оценить риски"], ["change", "feedTask"],
                       ["set", "feedTask", ""], ["change", "feedTask"], ["click", "feedHour"]],
                      [snap] * 6)
        assert fed_titles(steps[2]) == ["Проверка не пройдена"]
        assert len(fed_titles(steps[4])) == 3
        assert fed_titles(steps[5]) == ["Проверка не пройдена"]     # the old lines are left out

    def test_a_line_about_a_stage_opens_it(self):
        steps = acted([["feedrow", "a"]], [fed(), fed()])
        assert steps[1]["sheetTitle"] == "Собрать отчёт"
        assert 'data-task="a" role="button" tabindex="0"' in steps[0]["feed"]

    def test_reading_further_back(self):
        old = [event(n, title=f"Раньше {n}") for n in (2, 3, 4)]
        snap = snapshot(events=[event(9, title="Свежее")], last_seq=9, older_events=old)
        steps = acted([["older"], ["older"]], [snap, snap, snap, snap])
        assert steps[0]["olderHidden"] is False and "Раньше" not in steps[0]["feed"]
        assert steps[1]["fetches"][-1].endswith("&before=9&limit=100")
        assert fed_titles(steps[1]) == ["Раньше 2", "Раньше 3", "Раньше 4", "Свежее"]
        assert steps[1]["olderHidden"] is False                 # seq 1 may still be out there
        assert steps[2]["olderHidden"] is False                 # nothing came: nothing changed


class TestTheResultOfATask:
    def with_result(self, ready: bool = True) -> dict:
        return snapshot(tasks=[task(result={"files": ["out/report.md", "out/chart.png", EVIL],
                                            "ready": ready})],
                        results={"a": {"out/report.md": "# Отчёт\n" + EVIL, "out/chart.png": {"image": True},
                                       EVIL: {"tooLarge": True}}})

    def test_the_files_are_listed_and_a_text_opens_as_text(self):
        steps = acted([["sheet", "a"], ["file", "out/report.md"]], [self.with_result(), self.with_result()])
        assert "Готовый результат" in steps[1]["sheet"]
        assert "Принятая версия результата. Файлы:" in steps[1]["sheet"]
        assert steps[1]["sheet"].count('class="file-btn') == 3
        assert EVIL_ESCAPED in steps[1]["sheet"] and EVIL not in steps[1]["sheet"]
        assert steps[2]["fetches"][-1] == "/api/results/a/out/report.md?team=demo&lang=ru"
        assert "# Отчёт" in steps[2]["result"] and EVIL_ESCAPED in steps[2]["result"]
        assert 'class="file-btn on" data-result-file="out/report.md"' in steps[2]["sheet"]

    def test_a_picture_opens_as_a_picture(self):
        steps = acted([["sheet", "a"], ["file", "out/chart.png"]],
                      [self.with_result(), self.with_result(), self.with_result()])
        assert '<img class="result-img" src="/api/results/a/out/chart.png?team=demo&amp;lang=ru"' in steps[2]["result"]


    def test_pressing_again_closes_and_a_file_that_cannot_be_shown_is_said_so(self):
        steps = acted([["sheet", "a"], ["file", "out/report.md"], ["file", "out/report.md"],
                       ["file", "nothing.txt"]],
                      [self.with_result()] * 5)
        assert "# Отчёт" in steps[2]["result"]
        assert "Принятая версия" in steps[3]["sheet"] and steps[3]["result"] == ""
        assert "Не удалось открыть файл" in steps[4]["result"]

    def test_the_open_file_stays_open_across_a_refresh(self):
        steps = acted([["sheet", "a"], ["file", "out/report.md"], ["poll"]],
                      [self.with_result(), self.with_result(), self.with_result()])
        assert "# Отчёт" in steps[2]["result"] and "# Отчёт" in steps[3]["result"]

    def test_a_result_not_yet_accepted_is_called_intermediate(self):
        steps = acted([["sheet", "a"]], [self.with_result(ready=False), self.with_result(ready=False)])
        assert "Промежуточный результат, ещё не принят." in steps[1]["sheet"]

    def test_how_many_times_the_result_was_handed_over(self):
        twice = snapshot(tasks=[task(result={"files": ["out/a.md"], "ready": False,
                                              "handed_over_count": 2})])
        assert "Результат передавался 2 раза, показана последняя версия." in acted([["sheet", "a"]], [twice, twice])[1]["sheet"]
        once = snapshot(tasks=[task(result={"files": ["out/a.md"], "ready": True, "handed_over_count": 1})])
        assert "Результат передавался " not in acted([["sheet", "a"]], [once, once])[1]["sheet"]

    def test_an_empty_result_is_said_to_be_empty(self):
        empty = snapshot(tasks=[task(result={"files": [], "ready": True, "handed_over": True})])
        assert "ничего не подготовил" in acted([["sheet", "a"]], [empty, empty])[1]["sheet"]
        never = snapshot(tasks=[task(result={"files": [], "ready": False, "handed_over": False})])
        assert "ещё не передавался" in acted([["sheet", "a"]], [never, never])[1]["sheet"]



def with_money(**budget) -> dict:
    full = {"budget_usd": 10.0, "per_task_usd": 2.5, "warn_ratio": 0.8, "spent_usd": 7.5,
            "remaining_usd": 2.5, "spent_text": "$7.50", "unknown_records": 0, "complete": True,
            "state": "ok", "share": 0.75, "over_limit": [],
            "by_task": {"Собрать отчёт": 5.0, "Проверить": 2.5}, "by_role": {"AI-аналитик": 7.5},
            "usd_per_task": 3.75, "usd_per_result": 7.5, "per_task_text": "$3.75",
            "per_result_text": "$7.50",
            "series": [{"ts": "2026-11-25T09:05:00Z", "usd": 2.0}, {"ts": "2026-11-25T09:20:00Z", "usd": 7.5}],
            "story": "На проект выделено $10.00. Потрачено $7.50. Осталось $2.50."}
    full.update(budget)
    return snapshot(budget=full)


class TestTheQualityCard:
    def test_it_tells_a_machine_check_a_judgement_and_a_decision_apart(self):
        quality = {"handed_over": 4, "checks": 3, "passed": 2, "failed": 1, "accepted_by_check": 2,
                   "accepted_by_decision": 1, "first_time": 1, "reworked": 1, "judged": 2,
                   "machine": {"run": 3, "passed": 2, "failed": 1, "forced": 1},
                   "awaited": ["Задача D"], "problems": [{"task": "Задача B", "remark": EVIL,
                                                          "when": "x", "attempt": 1}],
                   "story": "1 из 2 результатов прошли проверку с первого раза. Ещё 1 потребовалась доработка."}
        dom = run("render", [snapshot(quality=quality)])["dom"]
        body = dom["qualityBody"]["html"]
        assert "Что проверила машина" in body and "Что оценил проверяющий" in body
        assert "<b>3</b><span>проверки</span><small>команды и файлы" in body    # the machine
        assert "<b>3</b><span>проверки</span><small>оценка содержания" in body  # the checker
        assert "<b>1</b><span>принято решением" in body and "<b>1</b><span>прошёл с первого раза" in body
        assert "<b>1</b><span>доработка</span>" in body
        assert "Найденные недостатки" in body and EVIL_ESCAPED in body and EVIL not in body
        assert "Ещё ждут проверки" in body and "Задача D" in body

    def test_it_says_when_there_was_nothing_to_check(self):
        body = run("render", [snapshot()])["dom"]["qualityBody"]["html"]
        assert "Машинных проверок не было" in body and "Проверок ещё не было" in body
        assert "Результаты ещё не передавались на проверку." in body
        assert 'class="dist"' not in body and 'class="strip"' not in body

    def test_the_distribution_of_results_and_the_order_of_the_checks(self):
        quality = {"handed_over": 4, "checks": 3, "passed": 1, "failed": 2, "accepted_by_check": 1,
                   "accepted_by_decision": 1, "first_time": 1, "reworked": 1, "judged": 2,
                   "machine": {"run": 0, "passed": 0, "failed": 0, "forced": 0},
                   "split": {"first": 1, "reworked": 1, "decision": 1, "awaiting": 1},
                   "timeline": [{"ts": "2026-11-25T09:01:00.000Z", "verdict": "pass", "task": "Обзор", "attempt": 1},
                                {"ts": "2026-11-25T09:02:00.000Z", "verdict": "fail", "task": EVIL, "attempt": 1},
                                {"ts": "2026-11-25T09:03:00.000Z", "verdict": "fail", "task": EVIL, "attempt": 2}],
                   "awaited": [], "problems": [{"task": EVIL, "remark": "нет оценок", "when": "x", "attempt": 1},
                                               {"task": EVIL, "remark": "всё ещё нет", "when": "x", "attempt": 2}],
                   "story": "s"}
        body = run("render", [snapshot(quality=quality)])["dom"]["qualityBody"]["html"]
        # One share per result, each named in the legend.
        assert '<i class="first" data-w="25.00"' in body and '<i class="reworked" data-w="25.00"' in body
        assert '<i class="decision" data-w="25.00"' in body and '<i class="awaiting" data-w="25.00"' in body
        assert "С первого раза" in body and "После доработки" in body
        assert "Решением руководителя" in body and "Ещё на проверке" in body
        # The checks in their order: a result sent back twice is seen, and said.
        assert body.count('<i class="ok"') == 1 and body.count('<i class="bad"') == 2
        assert "1 результат возвращался на доработку больше одного раза." in body
        assert "Найденные недостатки <span class='count'>2</span>" in body
        assert EVIL_ESCAPED in body and EVIL not in body
        assert "без единого файла" not in body
        quality["empty"] = [EVIL]
        body = run("render", [snapshot(quality=quality)])["dom"]["qualityBody"]["html"]
        assert "<p class='bad-text'>Принято без единого файла: " + EVIL_ESCAPED + \
            ". Исполнитель ничего не подготовил.</p>" in body


class TestTheMoneyCard:
    def test_the_budget_story_with_figures_and_bars(self):
        body = run("render", [with_money()])["dom"]["moneyBody"]["html"]
        assert "На проект выделено $10.00. Потрачено $7.50. Осталось $2.50." in body
        assert "<b>$7.50</b><span>потрачено</span><small>Все расходы известны." in body
        assert "<b>$3.75</b><span>в среднем на задачу" in body and "<b>$7.50</b><span>цена принятого результата" in body
        assert body.count('<div class="stat">') == 6 and "<b>$2.50</b><span>лимит одной задачи" in body
        assert 'class="gauge" role="img" aria-label="Израсходовано 75% бюджета"><i data-w="75"></i><em data-x="80"' in body
        assert "По этапам" in body and "По специалистам" in body
        assert '<span class="name">Собрать отчёт</span><span class="value">$5.00</span><span class="bar"><i data-w="100"></i></span>' in body
        assert '<polyline points="0.0,28.4 200.0,2.0"/>' in body       # how the spend grew

    def test_the_limit_the_warning_and_the_unknown(self):
        limit = run("render", [with_money(state="limit", spent_usd=10.0, remaining_usd=0.0, share=1.0)])["dom"]["moneyBody"]["html"]
        assert 'class="gauge limit"' in limit and "Предел достигнут: новые задачи не запускаются." in limit
        warning = run("render", [with_money(state="warning")])["dom"]["moneyBody"]["html"]
        assert 'class="gauge warning"' in warning and "Приближается предел бюджета." in warning
        assert "До предупреждения ещё" not in warning
        ok = run("render", [with_money(share=0.5)])["dom"]["moneyBody"]["html"]
        assert "До предупреждения ещё 30% бюджета." in ok      # 50% spent, the warning comes at 80%
        unknown = run("render", [with_money(unknown_records=2, complete=False)])["dom"]["moneyBody"]["html"]
        assert "Цена 2 записей неизвестна: они не учтены." in unknown
        one = run("render", [with_money(unknown_records=1)])["dom"]["moneyBody"]["html"]
        assert "Цена 1 записи неизвестна: она не учтена." in one
        over = run("render", [with_money(over_limit=[EVIL])])["dom"]["moneyBody"]["html"]
        assert "Лимит одной задачи ($2.50) исчерпан:" in over and EVIL_ESCAPED in over

    def test_no_budget_no_bar(self):
        body = run("render", [snapshot()])["dom"]["moneyBody"]["html"]
        assert "gauge" not in body and "не согласован" in body and "<b>не определена</b>" in body

    def test_every_sum_says_what_it_leaves_out(self):
        body = run("render", [with_money(
            unknown_by_task={"Проверить": 2, "Ничего не оценено": 1},
            unknown_by_role={"AI-аналитик": 1})])["dom"]["moneyBody"]["html"]
        assert '<span class="name">Собрать отчёт</span><span class="value">$5.00</span><span class="bar"><i data-w="100"></i></span></li>' in body
        assert '<span class="note">и ещё цена 2 записей неизвестна</span>' in body
        # A stage with no priced record at all is "not defined", never a zero.
        assert '<span class="name">Ничего не оценено</span><span class="value">не определена</span><span class="bar"><i data-w="0"></i></span>' in body
        assert '<span class="name">AI-аналитик</span><span class="value">$7.50</span><span class="bar"><i data-w="100"></i></span>' + \
            '<span class="note">и ещё цена 1 записи неизвестна</span>' in body
        assert "По моделям" not in body          # the simple level carries no tariffs


class TestTheProblemsCard:
    def incidents(self) -> dict:
        return {"total": 3, "by_kind": {"check": 2, "blocked": 1},
                "kinds": [{"kind": "check", "title": "Результат не прошёл проверку", "count": 2},
                          {"kind": "blocked", "title": "Задача остановлена", "count": 1}],
                "repeated": {"Оценить риски": 3}, "open": 1, "resolved": 2,
                "incidents": [
                    {"task": "Оценить риски", "kind": "blocked", "title": "Задача остановлена",
                     "when": "2026-11-25T09:18:00.000Z", "detail": EVIL, "affected": "x",
                     "did": ["остановила задачу и сохранила всю сделанную работу"],
                     "risk_of_loss": True, "human_needed": True, "action": "Разрешите ещё одну попытку",
                     "outcome": "нужна помощь: задача остановлена"},
                    {"task": "Оценить риски", "kind": "check", "title": "Результат не прошёл проверку",
                     "when": "2026-11-25T09:10:00.000Z", "detail": "", "affected": "x",
                     "did": ["передала замечания проверяющего исполнителю"],
                     "risk_of_loss": False, "human_needed": False, "action": "",
                     "outcome": "исполнитель доработал результат и передал его снова"}],
                "story": "Было проблем: 3. Сейчас нужна ваша помощь по 1 задаче."}

    def test_each_incident_says_what_happened_what_the_system_did_and_how_it_ended(self):
        body = run("render", [snapshot(recovery=self.incidents())])["dom"]["problemBody"]["html"]
        assert "Было проблем: 3. Сейчас нужна ваша помощь по 1 задаче." in body
        # The kinds are labels and never look like a switch that is pressed on.
        assert '<span class="tag">Результат не прошёл проверку · 2</span>' in body
        assert 'class="chip on">Результат' not in body
        assert '<li class="open">' in body and '<li class="closed">' in body
        assert "Система остановила задачу и сохранила всю сделанную работу." in body
        assert "Итог: нужна помощь: задача остановлена. Есть риск потери результата." in body
        assert "Итог: исполнитель доработал результат и передал его снова." in body
        assert "<b>Разрешите ещё одну попытку</b>" in body
        assert EVIL_ESCAPED in body and EVIL not in body
        assert "Повторялись: Оценить риски (3 раза)." in body

    def test_no_problems(self):
        body = run("render", [snapshot()])["dom"]["problemBody"]["html"]
        assert "Проблем не было." in body and "incidents" not in body

    def test_when_it_happened_and_what_cannot_be_lost(self):
        data = self.incidents()
        data["incidents"][0]["saved"] = "вся сделанная работа сохранена"
        data["incidents"].append({"task": None, "kind": "budget", "title": "Бюджет исчерпан", "when": None,
                                  "detail": "Новые задачи не запускаются.", "affected": "запуск новых задач",
                                  "did": ["остановила запуск новых задач"],
                                  "saved": "все сделанные результаты сохранены",
                                  "risk_of_loss": False, "human_needed": True,
                                  "action": "Увеличьте бюджет", "outcome": "нужна помощь"})
        body = run("render", [snapshot(recovery=data)])["dom"]["problemBody"]["html"]
        assert "<time class='muted small'>" in body                 # when it happened
        assert "Сохранено: вся сделанная работа сохранена." in body
        # The spent budget names no stage and carries no time.
        assert "Бюджет исчерпан</div>" in body and "<b>Увеличьте бюджет</b>" in body
        assert "Сохранено: все сделанные результаты сохранены." in body


class TestTheBuildCard:
    def test_three_states_and_what_blocks(self):
        view = {"state": "conflict", "story": "Не удалось объединить результаты.",
                "accepted": 2, "total": 3, "conflict": {"title": EVIL, "detail": "Исходные версии сохранены.",
                                                        "when": "x"},
                "steps": [{"key": "accepted", "title": "Результаты приняты", "done": False, "text": "2 из 3"},
                          {"key": "integrated", "title": "Результаты объединены", "done": False, "text": "ещё нет"},
                          {"key": "applied", "title": "Изменения применены к проекту", "done": True, "text": "да"}]}
        body = run("render", [snapshot(integration=view)])["dom"]["buildBody"]["html"]
        assert "Не удалось объединить результаты." in body
        assert '<li class="on">' in body and "<b>Изменения применены к проекту</b><small>да</small>" in body
        assert "Что помешало" in body and EVIL_ESCAPED in body
        assert [s["title"] for s in view["steps"]] == ["Результаты приняты", "Результаты объединены",
                                                       "Изменения применены к проекту"]


class TestTheMarkupOfThePage:
    def test_no_generated_markup_carries_a_style_attribute_or_an_event_handler(self):
        # The page's policy allows no inline style and no inline script: a
        # style attribute in generated markup would be silently refused.
        snap = with_money(over_limit=["x"])
        snap["recovery"] = TestTheProblemsCard().incidents()
        snap["quality"] = {"handed_over": 4, "checks": 3, "passed": 2, "failed": 1, "accepted_by_check": 2,
                           "accepted_by_decision": 1, "first_time": 1, "reworked": 1, "judged": 2,
                           "machine": {"run": 3, "passed": 2, "failed": 1, "forced": 1},
                           "awaited": ["D"], "problems": [], "story": "s"}
        snap["cost"] = {"tokens": 9_000, "usd": 7.5, "unknown_records": 0, "complete": True}
        out = run("render", [snap])
        written = markup(out)
        assert "style=" not in written
        assert not re.search(r"<\w+[^>]*\son[a-z]+\s*=", written)
        assert "<script" not in written

    def test_the_zoom_buttons_wear_drawn_icons_and_no_sign_of_the_font(self):
        page = (DASH / "index.html").read_text(encoding="utf-8")
        for button in ("graphZoomOut", "graphZoomIn", "graphReset"):
            tag = re.search(r'<button[^>]*id="' + button + r'"[^>]*>(.*?)</button>', page, re.S).group(1)
            assert '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="' in tag
            assert re.sub(r"<[^>]+>", "", tag).strip() == ""

    def test_the_loading_bars_make_room_for_the_first_picture(self):
        page = (DASH / "index.html").read_text(encoding="utf-8")
        assert page.count('<div class="skeleton" aria-hidden="true">') == 9
        assert "skeleton" not in markup(run("render", [snapshot()]))

    def test_the_ring_draws_nothing_until_the_first_answer(self):
        # Before the first answer the page says 0%: a full green circle
        # beside it would be a lie.
        css = (DASH / "app.css").read_text(encoding="utf-8")
        assert re.search(r"\.ring \.bar \{[^}]*opacity: 0;", css)
        assert run("render", [snapshot()])["dom"]["ringBar"]["style"]["opacity"] == "1"

    def test_every_part_that_can_be_disabled_shares_one_look(self):
        css = (DASH / "app.css").read_text(encoding="utf-8")
        shared = re.search(r":is\(\.action, \.iconbtn, \.chip, \.seg button, \.older\):disabled \{([^}]*)\}", css)
        assert shared and "opacity: 0.55" in shared.group(1) and "cursor: default" in shared.group(1)
        assert len(re.findall(r":disabled \{", css)) == 1          # one rule, not one per control


class TestTheComparisonCard:
    def benchmark(self, **over) -> dict:
        view = {"name": "billing", "statement": None,
                "note": "Сопоставимых измерений пока нет: нужно, чтобы завершились не меньше двух команд.",
                "rows": [{"team": "solo", "executors": 1, "finished": True, "duration_s": 4000,
                          "spent_usd": 10.0, "cost_complete": True, "accepted": 4, "total": 4,
                          "first_time": 3, "judged": 4},
                         {"team": EVIL, "executors": 3, "finished": False, "duration_s": None,
                          "spent_usd": 0.0, "cost_complete": False, "accepted": 1, "total": 4,
                          "first_time": 0, "judged": 0}]}
        view.update(over)
        return view

    def test_it_exists_only_for_a_team_that_declared_a_benchmark(self):
        plain = run("render", [snapshot()])["dom"]["benchCard"]
        assert plain["html"] == "" and "hidden" in plain["cls"].split()
        dom = run("render", [snapshot(benchmark=self.benchmark())])["dom"]
        assert "hidden" not in dom["benchCard"]["cls"].split()
        assert "Сопоставимых измерений пока нет" in dom["benchBody"]["html"]

    def test_without_two_finished_teams_it_says_so_and_shows_the_rows(self):
        body = run("render", [snapshot(benchmark=self.benchmark())])["dom"]["benchBody"]["html"]
        assert "Сопоставимых измерений пока нет" in body and "<b>" not in body.split("</p>")[0]
        # One block per team, every measure in words at any width.
        assert '<div class="record finished"><div class="tt">solo <span class="muted">· 1 специалист</span> ' \
            '<span class="state done">завершена</span></div><dl><dt>Время</dt><dd>1 ч 6 мин</dd>' \
            '<dt>Затраты</dt><dd>$10.00</dd><dt>С первого раза</dt><dd>3 из 4</dd>' in body
        assert '<div class="record unfinished"><div class="tt">' + EVIL_ESCAPED + \
            ' <span class="muted">· 3 специалиста</span> <span class="state idle">не завершена</span></div>' in body
        assert "<table" not in body
        # Attempts, problems and clashes (spec 19); an engine that sends
        # none of them is not read as zero.
        assert "<dt>Цена принятого результата</dt><dd>не определена</dd>" in body
        assert "<dt>Проверок</dt><dd>нет данных</dd><dt>Проблем</dt><dd>нет данных</dd>" \
            "<dt>Конфликтов объединения</dt><dd>нет данных</dd>" in body
        view = self.benchmark()
        view["rows"][0].update(attempts=5, problems=2, conflicts=1, usd_per_result=2.5)
        view["rows"][1]["executors"] = None
        body = run("render", [snapshot(benchmark=view)])["dom"]["benchBody"]["html"]
        assert "<dt>Цена принятого результата</dt><dd>$2.50</dd>" in body
        assert "<dt>Проверок</dt><dd>5</dd><dt>Проблем</dt><dd>2</dd><dt>Конфликтов объединения</dt><dd>1</dd>" in body
        assert "· специалистов: ?</span>" in body
        assert "не завершена" in body and "не определены" in body and "нет проверок" in body
        assert EVIL_ESCAPED in body and EVIL not in body

    def test_the_sentence_comes_from_the_engine_as_it_is(self):
        statement = "Команда из 3 исполнителей выполнила набор задач на 25% быстрее, чем команда из 1 исполнителя."
        body = run("render", [snapshot(benchmark=self.benchmark(statement=statement))])["dom"]["benchBody"]["html"]
        assert "<p class=\"story-text\"><b>" + statement + "</b></p>" in body


    def test_a_single_check_is_called_so(self):
        quality = {"handed_over": 1, "checks": 1, "passed": 0, "failed": 1, "accepted_by_check": 0,
                   "accepted_by_decision": 0, "first_time": 0, "reworked": 1, "judged": 1,
                   "machine": {"run": 1, "passed": 0, "failed": 1, "forced": 0}, "awaited": [],
                   "problems": [], "story": "s"}
        body = run("render", [snapshot(quality=quality)])["dom"]["qualityBody"]["html"]
        assert "<b>1</b><span>проверка</span>" in body and "<b>1</b><span>доработка</span>" in body
        assert "<b>0</b><span>прошли с первого раза" in body


class TestTheActionsCard:
    """What the owner can do from the board (v2.1 spec 17)."""
    ACTIONS = [{"key": "pause", "task": None, "label": "Поставить на паузу",
                "confirm": "Новые задачи не будут начинаться."},
               {"key": "cancel", "task": "a", "label": "Отменить этап: Собрать отчёт",
                "confirm": "Этап закроют."},
               {"key": "request_check", "task": "b", "label": "Попросить проверить: Проверить отчёт",
                "confirm": ""},
               {"key": "integrate", "task": None, "label": "Объединить результаты", "confirm": "Соберутся."},
               {"key": "budget", "task": None, "label": "Увеличить бюджет", "confirm": "",
                "ask": "Новый бюджет команды, в долларах"}]

    def run_control(self, steps, actions=None) -> dict:
        """What the page showed at the start and after each press of a
        button (the other steps only set the answers up)."""
        snap = snapshot(actions=self.ACTIONS if actions is None else actions, control=True,
                        run={"state": "Пауза", "hint": "новые задачи не запускаются", "kind": "attention"})
        snap["_control"] = steps
        out = run("control", [snap])["steps"]
        return {"start": out[0], "presses": [step for step in out[1:] if step["name"].startswith("press")]}

    def test_the_buttons_exist_only_where_the_owner_can_act(self):
        # A read-only board still offers the report: it needs no authority.
        plain = run("control", [snapshot(actions=self.ACTIONS)])["steps"][0]
        assert plain["hidden"] is False and plain["buttons"] == ""
        assert plain["report"] == "/api/report?team=demo&lang=ru"
        controlled = self.run_control([])["start"]
        assert controlled["hidden"] is False and controlled["buttons"].count("<button") == 5
        # Red where there is something to agree to first; plain otherwise.
        assert 'class="action danger" data-action="pause"' in controlled["buttons"]
        assert 'class="action" data-action="request_check" data-task="b"' in controlled["buttons"]
        assert 'data-confirm="Этап закроют."' in controlled["buttons"]
        assert 'data-ask="Новый бюджет команды, в долларах"' in controlled["buttons"]
        quiet = run("control", [snapshot(actions=[], control=True)])["steps"][0]
        assert quiet["hidden"] is False and "Сейчас от вас ничего не нужно." in quiet["buttons"]

    def test_the_right_to_act_is_known_with_the_first_picture_and_when_it_changes(self):
        # The server says it with the snapshot: no poll is needed to see the card.
        snap = snapshot(actions=self.ACTIONS, control=True)
        first = run("control", [snap])["steps"][0]
        assert first["hidden"] is False and first["buttons"].count("<button") == 5
        # A board restarted with the right to act, on a team where nothing
        # else moved: the light poll says so and the picture follows.
        quiet = snapshot(actions=self.ACTIONS)
        awoken = snapshot(actions=self.ACTIONS, control=True)
        out = run("control", [dict(quiet, _control=[["poll"]]), awoken])
        assert out["steps"][0]["buttons"] == "" and out["steps"][1]["buttons"].count("<button") == 5

    def test_nothing_from_the_wire_becomes_markup(self):
        written = self.run_control([], actions=[{"key": EVIL, "task": EVIL, "label": EVIL,
                                                  "confirm": EVIL, "ask": EVIL}])["start"]["buttons"]
        assert EVIL not in written and EVIL_ESCAPED in written and "<script" not in written

    def test_an_action_with_consequences_needs_a_yes(self):
        ran = self.run_control([["confirm", False], ["press", "pause"],
                                ["confirm", True], ["press", "pause"]])
        no, yes = ran["presses"]
        assert no["posts"] == [] and no["result"] == ""          # the owner thought better of it
        assert yes["posts"] == [{"action": "pause", "confirm": True}]
        assert yes["result"] == "Пауза поставлена: новые задачи не начинаются."
        assert yes["snapshots"] == ran["start"]["snapshots"] + 1   # the state is read again at once
        assert yes["header"] == "Пауза" and "attention" in yes["dot"]

    def test_stopping_the_team_asks_first_and_is_said_in_so_many_words(self):
        actions = [{"key": "abort", "task": None, "label": "Остановить команду",
                    "confirm": "Все незавершённые этапы будут отменены."}]
        no, yes = self.run_control([["confirm", False], ["press", "abort"],
                                    ["confirm", True], ["press", "abort"]], actions=actions)["presses"]
        buttons = self.run_control([], actions=actions)["start"]["buttons"]
        assert 'class="action danger" data-action="abort" data-task=""' in buttons
        assert 'data-confirm="Все незавершённые этапы будут отменены."' in buttons
        assert no["posts"] == []
        assert yes["posts"] == [{"action": "abort", "confirm": True}]
        assert yes["result"] == "Команда остановлена: все незавершённые этапы отменены."
        assert "bad" not in yes["resultCls"]

    def test_a_number_is_asked_for_and_checked(self):
        nothing, typed, wrong = self.run_control(
            [["prompt", ""], ["press", "budget"],
             ["answer", {"body": {"ok": True, "action": "budget", "budget_usd": 12}}], ["prompt", "12"],
             ["press", "budget"], ["prompt", "abc"], ["press", "budget"]])["presses"]
        assert nothing["posts"] == []
        assert typed["posts"] == [{"action": "budget", "confirm": True, "usd": 12}]
        assert typed["result"] == "Бюджет изменён: $12.00."
        assert wrong["posts"] == typed["posts"] and wrong["resultCls"] == "action-result bad"
        assert wrong["result"] == "Нужно число больше нуля, в долларах."

    def test_what_the_server_answers_is_worded_for_the_owner(self):
        moved, conflict, joined, lost = self.run_control([
            ["answer", {"status": 409, "body": {"ok": False, "kind": "state", "error": "task b: x"}}],
            ["press", "request_check"],
            ["answer", {"body": {"ok": False, "action": "integrate", "applied": False,
                                 "conflicts": ["c"]}}],
            ["press", "integrate"],
            ["answer", {"body": {"ok": True, "action": "cancel", "status": "cancelled"}}],
            ["press", "cancel"],
            ["answer", {"status": 503, "body": {"ok": False}}], ["press", "cancel"]])["presses"]
        assert moved["result"].startswith("Сейчас так нельзя: состояние команды изменилось.")
        assert "task b: x" not in moved["result"]            # the engine's text stays out of the simple level
        assert moved["resultCls"] == "action-result bad"
        assert conflict["result"] == "Объединить не удалось: найдено противоречие. Исходные версии на месте."
        assert joined["result"] == "Этап отменён."
        assert lost["result"].startswith("Действие не выполнено: доска не связалась с сервером.")

    def test_the_engine_text_is_shown_to_the_technical_reader(self):
        refused = self.run_control([
            ["mode", "advanced"],
            ["answer", {"status": 409, "body": {"ok": False, "kind": "state", "error": "task b: x"}}],
            ["press", "request_check"]])["presses"][0]
        assert refused["result"].startswith("Сейчас так нельзя: состояние команды изменилось.")
        assert refused["result"].endswith("(task b: x)")


class TestTheKeyboard:
    """What the mouse opens, the keyboard opens too (v2.1 spec 22.3)."""
    PLACES = [("teamList", "data-specialist", "0"), ("planList", "data-task", "a"),
              ("feed", "data-task", "a"), ("graph", "data-task", "a"), ("timeline", "data-task", "a")]

    def pressed(self, place, key):
        out = run("actions", [snapshot(_actions=[["key", *place, key]])])
        return out["steps"][1]

    @pytest.mark.parametrize("place", PLACES, ids=[p[0] for p in PLACES])
    def test_enter_opens_the_sheet(self, place):
        step = self.pressed(place, "Enter")
        assert step["sheet"] != "" and step["prevented"] == 1

    def test_space_opens_too_and_other_keys_do_nothing(self):
        assert self.pressed(self.PLACES[1], " ")["sheet"] != ""
        for key in ("ArrowDown", "a", "Escape", "Tab"):
            step = self.pressed(self.PLACES[1], key)
            assert step["sheet"] == "" and step["prevented"] == 0, key

    def test_every_openable_row_says_it_is_a_button_and_can_be_reached(self):
        out = run("render", [snapshot()])
        for block, attribute in (("teamList", "data-specialist"), ("planList", "data-task"),
                                 ("feed", "data-task"), ("graph", "data-task")):
            markup = out["dom"][block]["html"]
            assert 'role="button" tabindex="0"' in markup and attribute + '="' in markup, block
        timeline = out["dom"]["timeline"]["html"]
        assert 'role="button" tabindex="0"' in timeline and 'data-task=' in timeline


class TestEveryStateAndTheEmptyStates:
    """All the states a reader can meet, each with its word and its mark,
    and what the board says when there is nothing yet (v2.1 spec 22.3)."""
    MARK = '<svg class="i"'

    def test_every_state_of_a_stage_has_its_word_and_its_mark(self):
        for number, (key, view) in enumerate(viewmodel.TASK_STATE.items()):
            label = i18n.t(f"viewmodel.task_state.{key}.label")
            stage = task(title=f"Этап {number}", state=label,
                         state_hint=i18n.t(f"viewmodel.task_state.{key}.hint"),
                         kind=view["kind"], icon=view["icon"], active=view["kind"] == "busy")
            specialist = agent(tasks=[{"id": "a", "title": stage["title"], "state": label,
                                       "kind": view["kind"], "icon": view["icon"]}])
            snap = snapshot(tasks=[stage], agents=[specialist])
            dom = run("render", [snap])["dom"]
            row = dom["planList"]["html"]
            assert f'class="stage {view["kind"]}"' in row, label
            assert i18n.t(f"viewmodel.task_state.{key}.hint") in row and self.MARK in row, label
            node = dom["graph"]["html"]
            assert f'class="node {view["kind"]}"' in node and label in node, label
            # The specialist's sheet says the same about the same stage.
            sheet = run("actions", [dict(snap, _actions=[["person", "0"]])])["steps"][1]["sheet"]
            assert label in sheet and stage["title"] in sheet, label

    def test_every_state_of_a_specialist_has_its_word_and_its_mark(self):
        for key, view in viewmodel.AGENT_STATE.items():
            label, hint = i18n.t(f"viewmodel.agent_state.{key}.label"), \
                i18n.t(f"viewmodel.agent_state.{key}.hint")
            dom = run("render", [snapshot(agents=[agent(state=label, state_hint=hint,
                                                         state_key=key, icon=view["icon"],
                                                         doing="дело специалиста")])])["dom"]
            card = dom["teamList"]["html"]
            # The key of the state comes from the server; the class is
            # the tone the stylesheet knows for it, the one the report uses.
            tone = report._AGENT_TONE[key]
            assert f'class="person {tone}"' in card, key
            assert f'class="state {tone}">' in card and label in card, key
            # The card says what the specialist is doing; the hint is in its sheet.
            assert "дело специалиста" in card and self.MARK in card, key
            opened = run("actions", [snapshot(agents=[agent(state=label, state_hint=hint,
                                                                state_key=key, icon=view["icon"])],
                                              _actions=[["person", "0"]])])["steps"][1]["sheet"]
            assert label in opened and hint in opened, key

    def test_every_state_of_the_whole_team_has_its_word(self):
        for key in viewmodel.RUN_STATE:
            label, hint = i18n.t(f"viewmodel.run_state.{key}.label"), \
                i18n.t(f"viewmodel.run_state.{key}.hint")
            dom = run("render", [snapshot(run={"state": label, "hint": hint})])["dom"]
            assert dom["runStateText"]["text"] == label, key

    def test_a_team_with_nothing_yet_says_so_in_words(self):
        nothing = snapshot(tasks=[], agents=[], events=[], attention=[],
                           plan={"nodes": [], "edges": [], "columns": 0, "rows": 0},
                           timeline={"start": "2026-11-25T09:00:00.000Z",
                                     "end": "2026-11-25T10:00:00.000Z", "span_text": {}, "rows": []})
        out = run("render", [nothing])
        dom = out["dom"]
        assert "План ещё не сформирован." in dom["planList"]["html"]
        assert "Специалистов пока нет" in dom["teamList"]["html"]
        assert "Событий пока нет." in dom["feed"]["html"]
        assert "Ничего не требует вашего решения" in dom["attList"]["html"]
        assert out["console"] == []


class TestThePhoneScreen:
    """What a live team showed on a phone (390px): the page scrolled
    sideways, because a filter of the activity feed was as wide as the
    longest name of a stage."""

    def test_the_filters_of_the_feed_cannot_push_the_page_sideways(self):
        css = (DASH / "app.css").read_text(encoding="utf-8")
        # A select is as wide as its longest option: it needs a ceiling,
        # and its row needs leave to be narrower than what it holds.
        assert re.search(r"\.feed-tools \{ flex: 1 1 100%; min-width: 0; \}", css)
        assert re.search(r"\.feed-tools select \{ max-width: 100%; min-width: 0; \}", css)
        phone = css[css.index("@media (max-width: 640px)"):]
        assert ".feed-tools select { flex: 1 1 100%; width: 100%; }" in phone
