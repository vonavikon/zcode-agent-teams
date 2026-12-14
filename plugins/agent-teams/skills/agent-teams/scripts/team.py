#!/usr/bin/env python3
"""agent-teams engine CLI: thin launcher over the agent_teams package.

The v0.2 single-file engine is kept as team_v02.py for old teams created
before v0.3 (JSON files without state.db). New teams use the SQLite
engine with the state machine, lead/execution tokens, workspace
isolation, the machine quality gate and the integration gate.

Usage: python team.py <command> --team <id> ... --project-root <root>
"""
import os
import sys

# The package sits beside this launcher. Python puts the folder of the
# script first on the path by itself, unless it is started isolated
# (python -I, python -P, PYTHONSAFEPATH): the launcher does it then.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from agent_teams.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
