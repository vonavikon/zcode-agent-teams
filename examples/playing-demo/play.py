#!/usr/bin/env python3
"""Play a team on its board, so that the board can be watched alive.

    python3 examples/playing-demo/play.py /tmp/playing-demo
    python3 examples/playing-demo/play.py /tmp/playing-demo --story stop
    python3 examples/playing-demo/play.py /tmp/playing-demo --lang ru --pause 2

A small project and a team are built in the folder, the board is started
by this very process with the right to act, and a story is played
through the engine step by step, with a pause after every step. Two
stories:

- ``full``: specialists take stages, one result passes the check and
  another is sent back and reworked, a specialist stops answering and
  is replaced, the lead cancels a stage, and the accepted results are
  assembled into the project;
- ``stop``: the lead stops the team in the middle of the work, and what
  was accepted before the stop is assembled all the same.

It takes no model and no network. The specialists are this script
speaking through the engine: tokens, worktrees, checks, recovery,
cancellation and assembly are the real ones, and the results are a few
lines of text. The lead's token stays in the memory of this process and
reaches the board alone.

The board stays up until Ctrl-C. ``--fast`` plays without pauses and
leaves when the story is over, which is what the tests do.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / \
    "plugins/agent-teams/skills/agent-teams/scripts"
sys.path.insert(0, str(SCRIPTS))

from agent_teams import engine  # noqa: E402
from agent_teams.storage import open_store  # noqa: E402
from agent_teams.verification import EVIDENCE_REQUIRED_TYPES  # noqa: E402

TEAM = "demo"
VERIFIER = "verifier-1"
DEFAULT_PORT = 8799

# The plan: the stage, the specialist it is given to, the lens the work
# is read with, the file the result is written to, and the stages it
# waits for.
STAGES = [
    ("research", "analyst-1", "behavior", "out/research.md", ()),
    ("risks", "analyst-2", "robustness", "out/risks.md", ()),
    ("brand", "writer-1", "docs", "out/brand.md", ()),
    ("plan", "writer-1", "docs", "out/plan.md", ("research", "risks")),
    ("site", "engineer-1", "correctness", "site/index.html", ("brand",)),
]
STAGE_OF = {stage[0]: {"specialist": stage[1], "lens": stage[2], "file": stage[3],
                       "deps": stage[4]} for stage in STAGES}

WORDS = {
    "en": {
        "title": "Launching a product: research and plan",
        "goal": "Learn the market, weigh the risks and prepare the launch",
        "stages": {
            "research": {"title": "Collect market data",
                         "description": "Five competitors, their offers and prices",
                         "file": "the file with the market data exists",
                         "content": "five competitors, each with a price"},
            "risks": {"title": "Weigh the risks",
                      "description": "What can go wrong, and how likely it is",
                      "file": "the file with the risks exists",
                      "content": "every risk has a probability"},
            "brand": {"title": "Propose a name",
                      "description": "At least five options, with a line on each",
                      "file": "the file with the names exists",
                      "content": "five names, each with a line on it"},
            "plan": {"title": "Prepare the launch plan",
                     "description": "Dates and the first steps",
                     "file": "the file with the plan exists",
                     "content": "the plan has dates and first steps"},
            "site": {"title": "Build the landing page",
                     "description": "One page that opens in a browser",
                     "file": "the page exists",
                     "content": "the page opens in a browser"},
        },
        "work": {
            "research": [
                ["# Market data", "",
                 "| Competitor | Offer |", "| --- | --- |",
                 "| Aurora | Notes app |", "| Borealis | Notes app with sync |",
                 "| Cascade | Team wiki |", "| Drift | To-do lists |",
                 "| Ember | Calendar |"],
                ["# Market data", "",
                 "| Competitor | Offer | Price a month |", "| --- | --- | --- |",
                 "| Aurora | Notes app | 5 USD |", "| Borealis | Notes app with sync | 7 USD |",
                 "| Cascade | Team wiki | 12 USD |", "| Drift | To-do lists | 4 USD |",
                 "| Ember | Calendar | 6 USD |"],
            ],
            "risks": [
                ["# Risks", "",
                 "| Risk | Probability |", "| --- | --- |",
                 "| A competitor drops its prices | possible |",
                 "| Users do not see the difference | likely |",
                 "| The launch slips by a month | unlikely |"],
            ],
            "brand": [
                ["# Names", "",
                 "1. Lumen: short, and easy to say in any language",
                 "2. Quill: the tool of a writer",
                 "3. Ledger: what one keeps",
                 "4. Harbor: where the work is safe",
                 "5. Compass: where to go next"],
            ],
            "plan": [
                ["# Launch plan", "",
                 "1. Week 1: a page and a waiting list",
                 "2. Week 2: one hundred invitations",
                 "3. Week 3: the first release",
                 "4. Week 4: read every answer"],
            ],
        },
        "findings": {
            "research": "There is no price for any competitor in the table.",
        },
        "say": {
            "built": "The team is built: five stages, four specialists, nothing started yet.",
            "took": "{who} took \"{stage}\".",
            "handed_in": "{who} handed in \"{stage}\": the result is on check.",
            "sent_back": "The check sent \"{stage}\" back: {finding}",
            "silent": "{who} stopped answering.",
            "replaced": "The lead set the silent specialist free and gave the stage back to the queue; {new} took it.",
            "accepted": "\"{stage}\" passed the check: the result is accepted.",
            "cancelled": "The lead cancelled \"{stage}\": {reason}",
            "assembled_one": "The accepted result is assembled into the project, and it passes the final check.",
            "assembled_many": "{n} accepted results are assembled into the project, and the whole passes the final check.",
            "stopped": "The lead stopped the team: {reason}",
            "report": "The report of the team is written: {path}",
        },
        "cancel": {"site": "the landing page is not needed for the first launch."},
        "stop": "enough for today; what is accepted will be assembled.",
        "readme": "A small project for watching a team work.\n",
        "commit": "the plan of the team",
    },
    "ru": {
        "title": "Запуск продукта: исследование и план",
        "goal": "Изучить рынок, оценить риски и подготовить запуск",
        "stages": {
            "research": {"title": "Собрать данные о рынке",
                         "description": "Пять конкурентов, их предложения и цены",
                         "file": "файл с данными о рынке существует",
                         "content": "пять конкурентов, у каждого есть цена"},
            "risks": {"title": "Оценить риски",
                      "description": "Что может пойти не так и насколько это вероятно",
                      "file": "файл с рисками существует",
                      "content": "у каждого риска есть оценка вероятности"},
            "brand": {"title": "Предложить название",
                      "description": "Не меньше пяти вариантов с пояснением",
                      "file": "файл с названиями существует",
                      "content": "пять названий, у каждого есть пояснение"},
            "plan": {"title": "Подготовить план запуска",
                     "description": "Сроки и первые шаги",
                     "file": "файл с планом существует",
                     "content": "в плане есть сроки и первые шаги"},
            "site": {"title": "Собрать посадочную страницу",
                     "description": "Одна страница, которая открывается в браузере",
                     "file": "страница существует",
                     "content": "страница открывается в браузере"},
        },
        "work": {
            "research": [
                ["# Данные о рынке", "",
                 "| Конкурент | Продукт |", "| --- | --- |",
                 "| Аврора | Заметки |", "| Борей | Заметки с синхронизацией |",
                 "| Каскад | Вики команды |", "| Дрейф | Списки дел |",
                 "| Тление | Календарь |"],
                ["# Данные о рынке", "",
                 "| Конкурент | Продукт | Цена в месяц |", "| --- | --- | --- |",
                 "| Аврора | Заметки | 5 долларов |",
                 "| Борей | Заметки с синхронизацией | 7 долларов |",
                 "| Каскад | Вики команды | 12 долларов |",
                 "| Дрейф | Списки дел | 4 доллара |",
                 "| Тление | Календарь | 6 долларов |"],
            ],
            "risks": [
                ["# Риски", "",
                 "| Риск | Вероятность |", "| --- | --- |",
                 "| Конкурент снижает цены | возможна |",
                 "| Пользователи не видят отличия | вероятна |",
                 "| Запуск сдвигается на месяц | маловероятна |"],
            ],
            "brand": [
                ["# Названия", "",
                 "1. Люмен: коротко и легко в любом языке",
                 "2. Перо: инструмент пишущего",
                 "3. Гроссбух: то, что ведут",
                 "4. Гавань: где работе спокойно",
                 "5. Компас: куда идти дальше"],
            ],
            "plan": [
                ["# План запуска", "",
                 "1. Неделя 1: страница и лист ожидания",
                 "2. Неделя 2: сто приглашений",
                 "3. Неделя 3: первый выпуск",
                 "4. Неделя 4: прочитать каждый ответ"],
            ],
        },
        "findings": {
            "research": "В таблице нет ни одной цены.",
        },
        "say": {
            "built": "Команда собрана: пять этапов, четыре специалиста, ещё ничего не начато.",
            "took": "{who} взял этап «{stage}».",
            "handed_in": "{who} сдал этап «{stage}»: результат на проверке.",
            "sent_back": "Проверка вернула этап «{stage}» на доработку: {finding}",
            "silent": "{who} перестал отвечать.",
            "replaced": "Лид освободил молчащего специалиста и вернул этап в очередь; этап взял {new}.",
            "accepted": "Этап «{stage}» прошёл проверку: результат принят.",
            "cancelled": "Лид отменил этап «{stage}»: {reason}",
            "assembled_one": "Принятый результат собран в проект, итоговая проверка пройдена.",
            "assembled_many": "{n} принятых результата собраны в проект, итоговая проверка пройдена.",
            "stopped": "Лид остановил команду: {reason}",
            "report": "Отчёт команды записан: {path}",
        },
        "cancel": {"site": "посадочная страница для первого запуска не нужна."},
        "stop": "на сегодня достаточно, принятое будет собрано.",
        "readme": "Маленький проект, чтобы посмотреть, как работает команда.\n",
        "commit": "план команды",
    },
}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                   timeout=60)


def exists(*paths: str) -> str:
    """A command that ends well when every file is there. It is written
    so that one shell reads it on every system the engine runs on."""
    body = ("import pathlib, sys; "
            "sys.exit(0 if all(pathlib.Path(p).is_file() for p in sys.argv[1:]) else 1)")
    return f'"{sys.executable}" -c "{body}" ' + " ".join(paths)


def build(root: Path, lang: str) -> dict:
    """The project and the team. Returns what the play needs, the lead's
    token among it."""
    words = WORDS[lang]
    (root / "out").mkdir(parents=True)
    (root / "site").mkdir()
    (root / ".gitignore").write_text(".agent-teams/\nspec.json\nreport.html\n",
                                     encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "demo@example.invalid")
    git(root, "config", "user.name", "playing demo")
    (root / "out" / ".gitkeep").write_text("", encoding="utf-8")
    (root / "README.md").write_text(words["readme"], encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")

    tasks = []
    for task_id, specialist, lens, file, deps in STAGES:
        stage = words["stages"][task_id]
        tasks.append({"id": task_id, "title": stage["title"], "assignee": specialist,
                      "lens": lens, "description": stage["description"],
                      "files_write": [file], "deps": list(deps),
                      "acceptance": [
                          {"id": "AC-1", "description": stage["file"],
                           "type": "file_check", "verification": exists(file)},
                          {"id": "AC-2", "description": stage["content"],
                           "type": "code_review"}]})
    spec = {"title": words["title"], "goal": words["goal"], "tasks": tasks}
    path = root / "spec.json"
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    lead = engine.op_init(root, TEAM, path)["lead_token"]
    return {"root": root, "lead": lead, "words": words, "lang": lang}


class Player:
    """This script in turn as the specialists, the verifier and the lead.
    Every step is one call of the engine and one line to the terminal,
    so that the board shows each move before the next one comes."""

    def __init__(self, play: dict, pause: float, out):
        self.root, self.lead, self.words = play["root"], play["lead"], play["words"]
        self.lang = play["lang"]
        self.pause, self.out, self.number = pause, out, 0
        self.holds: dict[str, dict] = {}

    def say(self, key: str, **fields) -> None:
        self.number += 1
        print(f"{self.number}. {self.words['say'][key].format(**fields)}",
              file=self.out, flush=True)
        if self.pause:
            time.sleep(self.pause)

    def _title(self, task_id: str) -> str:
        return self.words["stages"][task_id]["title"]

    def take(self, task_id: str, specialist: str | None = None) -> None:
        who = specialist or STAGE_OF[task_id]["specialist"]
        self.holds[task_id] = engine.op_claim(self.root, TEAM, task_id, who)
        self.say("took", who=who, stage=self._title(task_id))

    def hand_in(self, task_id: str, version: int = 0) -> None:
        hold = self.holds[task_id]
        who = hold["owner"]
        workspace = Path(hold.get("workspace") or self.root)
        target = workspace / STAGE_OF[task_id]["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = self.words["work"][task_id][version]
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if workspace != self.root:
            git(workspace, "add", "-A")
            git(workspace, "commit", "-qm", f"{task_id}: version {version + 1}")
        engine.op_submit(self.root, TEAM, task_id, who, hold["execution_token"])
        self.say("handed_in", who=who, stage=self._title(task_id))

    def check(self, task_id: str, finding: bool = False) -> None:
        """The verifier reads the latest result and writes the report. With
        ``finding`` the criterion about the content fails, and the work
        goes back to its specialist."""
        with open_store(engine.team_dir_for(self.root, TEAM)) as store:
            task = store.get_task(TEAM, task_id)
            submission = store.latest_submission(TEAM, task_id)
        verdict = "fail" if finding else "pass"
        feedback = self.words["findings"][task_id] if finding else ""
        criteria = []
        for item in task["acceptance"]:
            # The criterion about the content is the one the check found
            # fault with; the others stand.
            passed = not (finding and item["id"] == "AC-2")
            said = item["description"] if passed else feedback
            entry = {"criterion_id": item["id"], "status": "pass" if passed else "fail"}
            if item["type"] in EVIDENCE_REQUIRED_TYPES:
                entry["evidence"] = [{"path": STAGE_OF[task_id]["file"], "line_start": 1,
                                      "claim": said}]
            entry["reason"] = said
            criteria.append(entry)
        report = {"schema_version": "1.0", "team_id": TEAM, "task_id": task_id,
                  "submission_id": submission["id"],
                  "commit_sha": submission["commit_sha"],
                  "verifier": {"id": VERIFIER, "mode": "subagent"},
                  "criteria": criteria, "verdict": verdict}
        engine.op_verify(self.root, TEAM, task_id, verdict, feedback, self.lead,
                         by=VERIFIER, report=report)
        if finding:
            self.say("sent_back", stage=self._title(task_id), finding=feedback)
        else:
            self.say("accepted", stage=self._title(task_id))

    def goes_silent(self, task_id: str) -> None:
        """The last word of the specialist is older than the engine waits."""
        with open_store(engine.team_dir_for(self.root, TEAM)) as store, store.transaction():
            store.update_task(TEAM, task_id, heartbeat_at="2000-01-01T00:00:00.000Z")
        self.say("silent", who=self.holds[task_id]["owner"])

    def replace(self, task_id: str, specialist: str) -> None:
        engine.op_recover(self.root, TEAM, self.lead)
        self.holds[task_id] = engine.op_claim(self.root, TEAM, task_id, specialist)
        self.say("replaced", new=specialist)

    def cancel(self, task_id: str) -> None:
        reason = self.words["cancel"][task_id]
        engine.op_cancel(self.root, TEAM, task_id, self.lead, reason=reason)
        self.say("cancelled", stage=self._title(task_id), reason=reason)

    def stop(self) -> None:
        reason = self.words["stop"]
        engine.op_abort(self.root, TEAM, self.lead, reason=reason)
        self.say("stopped", reason=reason)

    def assemble(self, files: list[str]) -> None:
        engine.op_integrate(self.root, TEAM, self.lead, exists(*files), apply=True)
        self.say("assembled_one" if len(files) == 1 else "assembled_many", n=len(files))

    def report(self) -> None:
        path = self.root / "report.html"
        engine.op_report(self.root, TEAM, path, lang=self.lang)
        self.say("report", path=path)


def story_full(player: Player) -> None:
    player.take("research")
    player.take("risks")
    player.hand_in("research")
    player.check("research", finding=True)
    player.take("brand")
    player.goes_silent("risks")
    player.replace("risks", "analyst-3")
    player.hand_in("research", version=1)
    player.check("research")
    player.hand_in("brand")
    player.check("brand")
    player.cancel("site")
    player.hand_in("risks")
    player.check("risks")
    player.take("plan")
    player.hand_in("plan")
    player.check("plan")
    player.assemble(["out/research.md", "out/risks.md", "out/brand.md", "out/plan.md"])


def story_stop(player: Player) -> None:
    player.take("research")
    player.take("risks")
    player.take("brand")
    player.hand_in("brand")
    player.check("brand")
    player.hand_in("research")
    player.stop()
    player.assemble(["out/brand.md"])


STORIES = {"full": story_full, "stop": story_stop}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Play a team on its board, step by step.",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("folder", help="a new folder: the project of the team")
    parser.add_argument("--story", choices=sorted(STORIES), default="full")
    parser.add_argument("--lang", choices=sorted(WORDS), default="en",
                        help="the language of the team's own words")
    parser.add_argument("--pause", type=float, default=4.0,
                        help="seconds between two steps (default: 4)")
    parser.add_argument("--fast", action="store_true",
                        help="no pauses, and leave when the story is over")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"the port of the board (default: {DEFAULT_PORT})")
    parser.add_argument("--no-board", action="store_true",
                        help="play without the board")
    args = parser.parse_args(argv)

    root = Path(args.folder).resolve()
    if root.exists() and any(root.iterdir()):
        print("that folder is not empty: give a new one", file=sys.stderr)
        return 2
    play = build(root, args.lang)
    pause = 0.0 if args.fast else args.pause
    player = Player(play, pause, sys.stdout)

    server = None
    if not args.no_board:
        from agent_teams.dashboard_server import serve

        server = serve(root, TEAM, port=args.port, lead_token=play["lead"])
        if server is None:
            print(f"port {args.port} is already in use: give another with --port",
                  file=sys.stderr)
            return 2
        url = f"http://127.0.0.1:{server.server_address[1]}/?team={TEAM}&lang={args.lang}"
        print(f"the board: {url}", file=sys.stdout, flush=True)
    ended = False
    try:
        player.say("built")
        STORIES[args.story](player)
        player.report()
        ended = True
    except KeyboardInterrupt:
        print("\nstopped by hand", file=sys.stderr)
        return 130
    finally:
        if server is not None and ended and not args.fast and sys.stdin.isatty():
            print("Enter or Ctrl-C ends it", file=sys.stderr, flush=True)
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
        if server is not None:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
