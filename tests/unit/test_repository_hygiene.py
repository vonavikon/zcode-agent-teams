"""What a public repository must not carry, checked where it lives.

Each guard comes from a finding of the cleanup before 2.1.0a9: a home
path with a user name inside an example script, pointers from the files
a reader receives with the plugin to files that stay in the repository,
a help text that named a program and a version that no longer existed,
and a license that was not installed with the plugin.
"""
from __future__ import annotations

import json
import pathlib
import re

from agent_teams import cli, version

REPO = pathlib.Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugins" / "agent-teams"
SKIPPED = {".git", "__pycache__", ".pytest_cache", ".agent-teams", "node_modules"}
TEXT = {".py", ".js", ".css", ".html", ".md", ".json", ".jsonl", ".yml", ".yaml",
        ".txt", ".ini"}
# A path into the home folder of a user, on a POSIX system or on Windows,
# whole or cut after the name of the user.
HOME_PATH = re.compile(
    r"/(?:Users|home)/[A-Za-z0-9._-]+(?=[/\s\"'`)\]|]|$)"
    r"|[A-Za-z]:(?:\\|/)(?:Users|home)(?:\\|/)[A-Za-z0-9._-]+")
# A pointer to a file that stays in the repository: by its folder, from
# the root or through any number of levels up, or by the name of one of
# the documents of the root.
STAYS_IN_REPOSITORY = re.compile(
    r"(?<![A-Za-z0-9_-])(?:docs|schemas|examples|tests)/[A-Za-z0-9_./-]*"
    r"|(?<![A-Za-z0-9_-])(?:PRODUCT|SPEC|BACKLOG|DESIGN|README)(?:\.[a-z]{2})?\.md")
READMES = ["README.md", "README.ru.md", "README.zh.md", "README.es.md", "README.fr.md"]
# The sections of the README, one row for one section, in the order of
# the page, in the five languages of READMES. A section added, renamed,
# moved or dropped in one language alone is a difference between the
# five readers get.
SECTIONS = [
    ("# agent-teams: agent teams for ZCode",
     "# agent-teams: команды агентов для ZCode",
     "# agent-teams：ZCode 的智能体团队",
     "# agent-teams: equipos de agentes para ZCode",
     "# agent-teams : équipes d'agents pour ZCode"),
    ("## What it does for you", "## Что он делает для вас", "## 它能为您做什么",
     "## Qué hace por usted", "## Ce qu'il fait pour vous"),
    ("## Why it is useful", "## Чем он полезен", "## 为什么有用",
     "## Por qué es útil", "## Pourquoi il est utile"),
    ("## What is proven, and what is not", "## Что доказано и что ещё нет",
     "## 已证明的和尚未证明的", "## Qué está demostrado y qué no",
     "## Ce qui est prouvé, et ce qui ne l'est pas"),
    ("## What is inside", "## Что внутри", "## 包含什么", "## Qué incluye",
     "## Ce que contient le plugin"),
    ("## Installation", "## Установка", "## 安装", "## Instalación", "## Installation"),
    ("## How it works", "## Схема работы", "## 工作方式", "## Cómo funciona",
     "## Fonctionnement"),
    ("## Recipes", "## Рецепты", "## 用法示例", "## Recetas", "## Recettes"),
    ("## When a team is not needed", "## Когда команда не нужна", "## 什么时候不需要团队",
     "## Cuándo no hace falta un equipo", "## Quand une équipe n'est pas nécessaire"),
    ("## Structure", "## Структура", "## 目录结构", "## Estructura", "## Structure"),
    ("## Compatibility", "## Совместимость", "## 兼容性", "## Compatibilidad",
     "## Compatibilité"),
    ("## License", "## Лицензия", "## 许可证", "## Licencia", "## Licence"),
]


def text_files(folder: pathlib.Path):
    """Every text file of the tree, caches and the metadata of git aside."""
    for path in sorted(folder.rglob("*")):
        parts = path.relative_to(folder).parts
        if any(part in SKIPPED or part.startswith(".tmp-") for part in parts[:-1]):
            continue
        if path.is_file() and path.suffix in TEXT:
            yield path


def test_no_home_path_anywhere_in_the_tree():
    found = [str(path.relative_to(REPO)) for path in text_files(REPO)
             if HOME_PATH.search(path.read_text(encoding="utf-8", errors="replace"))]
    assert found == [], f"a home path with a user name: {found}"


def test_the_plugin_points_only_to_what_is_installed_with_it():
    """The playbook, the prompts and the agent profiles are what a user
    receives with the plugin: a pointer from them to a file of the
    repository dangles after the installation."""
    read_by_agents = sorted((PLUGIN / "skills").rglob("*.md")) + \
        sorted((PLUGIN / "agents").glob("*.md"))
    assert len(read_by_agents) >= 4
    for path in read_by_agents:
        dangling = STAYS_IN_REPOSITORY.findall(path.read_text(encoding="utf-8"))
        assert not dangling, f"{path.relative_to(REPO)} points outside the plugin: {dangling}"


def test_the_license_is_installed_with_the_plugin():
    assert (PLUGIN / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()


def test_the_versions_agree_where_they_are_written():
    """The version is written in five places: the engine, the manifest of
    the plugin, the marketplace, the table of SPEC.md and PRODUCT.md."""
    manifest = json.loads((PLUGIN / ".zcode-plugin" / "plugin.json").read_text(encoding="utf-8"))
    for key in ("skills", "agents"):
        assert (PLUGIN / manifest[key]).resolve().is_dir(), f"plugin.json {key}: {manifest[key]}"
    market = json.loads((REPO / "marketplace.json").read_text(encoding="utf-8"))
    for entry in market["plugins"]:
        assert (REPO / entry["source"] / ".zcode-plugin" / "plugin.json").is_file()
        assert entry["version"] == version.ENGINE_VERSION
    assert manifest["version"] == version.ENGINE_VERSION
    table = (REPO / "SPEC.md").read_text(encoding="utf-8").split("## Versioning", 1)[1]
    table = table.split("\n## ", 1)[0]
    named = [line for line in table.splitlines()
             if line.startswith("| Plugin |") or line.startswith("| Engine |")]
    assert len(named) == 2, named
    for line in named:
        assert line.rstrip().endswith(f"| {version.ENGINE_VERSION} |"), line
    product = (REPO / "PRODUCT.md").read_text(encoding="utf-8")
    assert re.search(rf"to {re.escape(version.ENGINE_VERSION)}\.", product), "PRODUCT.md names the last version"


def test_the_help_names_the_real_program_and_the_real_version():
    parser = cli.build_parser()
    assert parser.prog == "team.py"
    assert version.ENGINE_VERSION in parser.description


def headings(name: str) -> list[str]:
    text = (REPO / name).read_text(encoding="utf-8")
    return [line.rstrip() for line in text.splitlines() if re.match(r"#{1,6} ", line)]


def link_targets(name: str) -> list[str]:
    """Where the links of a README lead, in the order of the page. A link
    to another README counts as that: the five differ in which one is
    their own."""
    text = (REPO / name).read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)\s]+)", text)
    return ["README" if re.fullmatch(r"README(\.[a-z]{2})?\.md", target) else target
            for target in targets]


def test_the_five_readmes_have_the_same_sections_in_the_same_order():
    for index, name in enumerate(READMES):
        expected = [row[index] for row in SECTIONS]
        assert headings(name) == expected, f"{name}: its sections differ from SECTIONS"


def test_the_five_readmes_lead_to_the_same_places():
    english = link_targets("README.md")
    assert len(english) >= 8
    for name in READMES[1:]:
        assert link_targets(name) == english, f"{name}: its links differ from README.md"


def test_every_readme_links_the_other_four():
    for name in READMES:
        text = (REPO / name).read_text(encoding="utf-8")
        for other in READMES:
            if other != name:
                assert f"]({other})" in text, f"{name} does not link {other}"
