# The playing demo

A team that can be watched working. [`play.py`](play.py) builds a small
project and a team in a new folder, starts the board with the right to
act, and plays a story through the engine step by step, with a pause
after every step, so that the board moves while it is being watched.

    python3 examples/playing-demo/play.py /tmp/playing-demo
    python3 examples/playing-demo/play.py /tmp/playing-demo --story stop
    python3 examples/playing-demo/play.py /tmp/playing-demo --lang ru --pause 2

Open the address the script prints. The board stays up until Ctrl-C.
The terminal names the specialists as the plan does (`analyst-1`,
`writer-1`); the board names them by role, as it always does.
The language of the team's own words follows `--lang` (`en`, `ru`); the
words of the board itself follow the switch in its header.

| Option | What it does |
|---|---|
| `--story full` (default) | two analysts start, a result is sent back by the check and reworked, a specialist stops answering and the lead gives the stage to another one, the lead cancels a stage, and four accepted results are assembled into the project |
| `--story stop` | the lead stops the team in the middle of the work; the one result accepted before the stop is assembled all the same |
| `--pause N` | seconds between two steps (4 by default; the board refreshes every few seconds) |
| `--lang en` / `--lang ru` | the language of the project's words: titles, results, the finding of the check, the reasons of the lead |
| `--port N` | the port of the board (8799 by default) |
| `--no-board` | play without the board |
| `--fast` | no pauses, and leave when the story is over (what the tests do) |

## What is real here, and what is not

Real: the engine. Every step is a call of the engine, the same calls a
lead and its subagents make. The tokens, the worktrees, the machine
check of every result, the checker's report with its evidence, the
recovery of a lost stage (its token dies, its folder goes to
quarantine), the cancellation, the stop, the merge of the accepted
commits in the order of the plan with a final check, the apply into the
project branch, the journal with its chain of hashes, the board and the
report of twelve sections are the engine's own.

Not real: the specialists. There is no model and no network. The
specialists, the checker and the lead are the script speaking through
the engine; the results are a few lines of text, and the finding of
the check is written in advance. The script is a stage set for
watching, not a run.

The lead's token stays in the memory of the process and reaches the
board alone: nothing is written to a file, and nothing is printed.

## What the story showed

Watching the board through the story found two faults of the board,
fixed in 2.1.0a8:

- The specialist who took the stage of the one who stopped answering
  had no card of their own, and the lost one read "ready for the next
  stage" with the stage "in work" on their card. A stage is now on the
  card of the specialist who holds it, and the lost one is read as a
  loss of the team.
- At the end of the story, under "the final version is ready", the
  checker still read "waiting for results to check" and a specialist
  "ready for the next stage". In a finished team they now say that the
  team has finished its work.

The tests of the demo are `tests/integration/test_playing_demo.py`: both
stories in both languages through the engine, the journal they leave,
the terminal they print, and one test that reads the board over HTTP
while the story plays.
