"""The local dashboard server (v2.1 spec 16.3).

What is pinned: the server is read-only by construction (GET only, the
state files are not touched), the browser can name a team but never a
path, a Host header from another machine is refused, the page cannot
load anything from another origin, and every bad value is a clear 400.
"""
from __future__ import annotations

import hashlib
import html as html_module
import http.client
import io
import json
import re
import subprocess
from pathlib import Path

import pytest

from agent_teams import dashboard_server, engine, i18n
from agent_teams.dashboard_server import DEFAULT_HOST, DEFAULT_PORT, _host_name, op_ui, serve
from agent_teams.errors import UsageError

PAGE = Path(dashboard_server.STATIC_DIR)
HOSTILE_TITLE = 'Отчёт <script>alert(1)</script> "кавычки" & <img src=x onerror=alert(1)>'


def spec_file(root: Path, title: str = HOSTILE_TITLE, task_id: str = "a") -> Path:
    (root / "out").mkdir(exist_ok=True)
    path = root / "spec.json"
    path.write_text(json.dumps({"tasks": [
        {"id": task_id, "title": title, "assignee": "w1", "files_write": ["out/a.md"],
         "acceptance": ["готово"], "deps": []}]}, ensure_ascii=False), encoding="utf-8")
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"


@pytest.fixture
def board(tmp_path):
    engine.op_init(tmp_path, "t", spec_file(tmp_path))
    server = serve(tmp_path, "t", port=0)
    assert server is not None
    yield {"root": tmp_path, "port": server.server_address[1],
           "db": tmp_path / ".agent-teams" / "t" / "state.db"}
    server.shutdown()
    server.server_close()


def call(port: int, method: str, path: str, *, host: str | None = None,
         body: bytes | None = None) -> tuple[int, dict, bytes]:
    """One raw HTTP request, so the Host header is exactly what we send."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    conn.putheader("Host", host if host is not None else f"127.0.0.1:{port}")
    if body is not None:
        conn.putheader("Content-Length", str(len(body)))
    conn.endheaders(body)
    response = conn.getresponse()
    data = response.read()
    headers = {key.lower(): value for key, value in response.getheaders()}
    status = response.status
    conn.close()
    return status, headers, data


def get_json(port: int, path: str, lang: str = "ru", **kw) -> dict:
    """A GET whose answer is read as JSON, in the language of the tests
    (Russian, the reference words) unless the path names one."""
    if "lang=" not in path:
        path += ("&" if "?" in path else "?") + "lang=" + lang
    status, _headers, data = call(port, "GET", path, **kw)
    assert status == 200, (status, data)
    return json.loads(data)


SNAPSHOT = "/api/snapshot?team=t"


class TestThePageCannotReachAnotherOrigin:
    def test_the_policy_forbids_everything_inline_and_remote(self, board):
        _status, headers, _data = call(board["port"], "GET", "/")
        policy = headers["content-security-policy"]
        for directive in ("default-src 'self'", "script-src 'self'", "style-src 'self'",
                          "connect-src 'self'", "object-src 'none'", "frame-ancestors 'none'",
                          "base-uri 'none'"):
            assert directive in policy, directive
        for forbidden in ("unsafe-inline", "unsafe-eval", "http:", "https:", "*"):
            assert forbidden not in policy, forbidden
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["cache-control"] == "no-store"
        assert headers["cross-origin-resource-policy"] == "same-origin"

    def test_every_answer_carries_the_policy_even_errors(self, board):
        for path in ("/nope", "/static/nope.js", SNAPSHOT + "&limit=0",
                     "/api/snapshot?team=..%2Fx"):
            _status, headers, _data = call(board["port"], "GET", path)
            assert "content-security-policy" in headers, path
            assert headers["x-content-type-options"] == "nosniff", path

    def test_the_page_has_no_inline_script_style_or_handler(self):
        html = (PAGE / "index.html").read_text(encoding="utf-8")
        # The words of the page (its dictionary), then the page itself.
        scripts = re.findall(r"<script\b[^>]*>", html)
        assert scripts == ['<script src="/static/i18n.js">', '<script src="/static/app.js">']
        assert not re.search(r"\sstyle\s*=", html)
        assert not re.search(r"\son[a-z]+\s*=", html)
        # The only http:// left is the XML namespace inside the favicon.
        external = [url for url in re.findall(r"https?://[^\"'\s>]+", html)
                    if "w3.org/2000/svg" not in url]
        assert external == []
        assert '@import' not in (PAGE / "app.css").read_text(encoding="utf-8")
        for name in ("app.js", "app.css"):
            source = (PAGE / name).read_text(encoding="utf-8")
            assert not re.search(r"https?://(?!www\.w3\.org)", source), name
            assert "eval(" not in source and "new Function(" not in source

    def test_every_asset_the_page_asks_for_is_served(self, board):
        html = (PAGE / "index.html").read_text(encoding="utf-8")
        for asset in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
            status, headers, data = call(board["port"], "GET", asset)
            assert status == 200 and data, asset
            expected = "text/css; charset=utf-8" if asset.endswith(".css") \
                else "text/javascript; charset=utf-8"
            assert headers["content-type"] == expected, asset

    def test_the_stylesheet_is_whole(self):
        # An unclosed block in a stylesheet takes everything after it down.
        css = (PAGE / "app.css").read_text(encoding="utf-8")
        assert css.count("{") == css.count("}")
        assert css.count("/*") == css.count("*/")
        assert "640px" in css and "@container" in css

    def test_no_long_dash_in_what_the_reader_sees(self):
        for name in ("index.html", "app.js"):
            source = (PAGE / name).read_text(encoding="utf-8")
            assert "\u2014" not in source and "\u2013" not in source, name


class TestReadOnlyByConstruction:
    @pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
    def test_nothing_but_get_and_head(self, board, method):
        before = sha(board["db"])
        status, _headers, data = call(board["port"], method, SNAPSHOT, body=b"x=1")
        assert status == 405
        assert json.loads(data)["error"] == "read-only: the dashboard serves GET only"
        assert sha(board["db"]) == before

    def test_a_burst_of_requests_leaves_the_database_as_it_was(self, board):
        wal = Path(str(board["db"]) + "-wal")
        had_wal = wal.exists()
        before = (sha(board["db"]), sha(wal))
        for _ in range(20):
            for path in ("/", "/static/app.js", "/static/app.css", SNAPSHOT,
                         "/api/status?team=t", "/api/events?team=t", "/api/health"):
                assert call(board["port"], "GET", path)[0] == 200, path
        assert sha(board["db"]) == before[0]
        # The database is never written. SQLite may create its own empty
        # journal sidecar to read a WAL database; a journal that existed
        # keeps its bytes, one that appears is empty.
        if had_wal:
            assert sha(wal) == before[1]
        else:
            assert wal.stat().st_size == 0 if wal.exists() else True

    def test_head_answers_like_get_without_a_body(self, board):
        status, headers, data = call(board["port"], "HEAD", SNAPSHOT)
        assert status == 200 and data == b""
        assert int(headers["content-length"]) > 100


class TestTheBrowserNamesATeamNeverAPath:
    def test_the_project_root_comes_from_the_command_not_from_the_request(self, board, tmp_path):
        other = tmp_path / "elsewhere"
        other.mkdir()
        engine.op_init(other, "t", spec_file(other, title="Чужая команда"))
        served = get_json(board["port"], SNAPSHOT + "&project_root=" + str(other))
        assert served["tasks"][0]["title"] == HOSTILE_TITLE
        # Without the parameter it is the same team, as it should be.
        assert get_json(board["port"], SNAPSHOT)["tasks"][0]["title"] == HOSTILE_TITLE

    def test_another_team_of_the_same_project_can_be_named(self, board):
        engine.op_init(board["root"], "second", spec_file(board["root"], title="Вторая"))
        assert get_json(board["port"], "/api/snapshot?team=second")["team"] == "second"
        assert get_json(board["port"], SNAPSHOT)["team"] == "t"

    @pytest.mark.parametrize("team, status", [
        ("", 400), ("..%2F..%2Fetc", 400), ("a/b", 400), ("x" * 65, 400),
        ("nobody", 404),
    ])
    def test_a_bad_or_unknown_team_is_a_clear_answer(self, board, team, status):
        got, _headers, _data = call(board["port"], "GET", f"/api/snapshot?team={team}")
        assert got == status, team

    @pytest.mark.parametrize("query, status", [
        ("limit=0", 400), ("limit=1001", 400), ("limit=abc", 400),
        ("after=-1", 400), ("after=abc", 400), ("", 200), ("limit=1000", 200),
    ])
    def test_the_window_of_events_has_bounds(self, board, query, status):
        got, _headers, data = call(board["port"], "GET", f"/api/events?team=t&{query}")
        assert got == status, query
        if status == 400:
            assert json.loads(data)["ok"] is False

    def test_an_unknown_level_is_the_simple_one(self, board):
        assert get_json(board["port"], SNAPSHOT + "&level=nonsense")["level"] == "simple"
        assert "tech" not in get_json(board["port"], SNAPSHOT + "&level=nonsense")
        assert "tech" in get_json(board["port"], SNAPSHOT + "&level=advanced")


class TestAnotherMachineIsRefused:
    @pytest.mark.parametrize("host", [
        "evil.example", "evil.example:8765", "127.0.0.1.evil.example",
        "localhost.evil.example", "127.0.0.1@evil.example", "[::1].evil.example",
    ])
    def test_a_host_that_names_another_machine_gets_nothing(self, board, host):
        for path in ("/", SNAPSHOT, "/api/health"):
            status, _headers, data = call(board["port"], "GET", path, host=host)
            assert status == 403, (path, host)
            assert json.loads(data) == {"error": "unknown Host"}

    @pytest.mark.parametrize("host", ["localhost", "localhost:8765", "LOCALHOST:1", "127.0.0.1"])
    def test_a_loopback_name_is_served(self, board, host):
        assert call(board["port"], "GET", "/api/health", host=host)[0] == 200

    def test_a_server_meant_for_the_network_is_reached_by_name(self, tmp_path):
        engine.op_init(tmp_path, "t", spec_file(tmp_path))
        # Bound to a real address on purpose: named hosts are the point.
        server = serve(tmp_path, "t", host="0.0.0.0", port=0)
        assert server is not None
        try:
            port = server.server_address[1]
            assert call(port, "GET", "/api/health", host="my-laptop.local:4321")[0] == 200
        finally:
            server.shutdown()
            server.server_close()

    @pytest.mark.parametrize("header, name", [
        ("127.0.0.1:8765", "127.0.0.1"), ("localhost", "localhost"),
        ("[::1]:8765", "::1"), ("[::1]", "::1"), ("127.0.0.1", "127.0.0.1"),
        ("example.com:abc", "example.com:abc"),
    ])
    def test_the_name_is_read_from_any_host_form(self, header, name):
        assert _host_name(header) == name


class TestTheAnswers:
    def test_health_needs_no_team(self, board):
        assert get_json(board["port"], "/api/health") == {"ok": True, "service": "agent-teams-ui"}

    def test_the_snapshot_is_the_whole_board(self, board):
        snap = get_json(board["port"], SNAPSHOT)
        assert snap["ok"] is True and snap["team"] == "t"
        assert {"run", "progress", "tasks", "agents", "attention", "events", "last_seq",
                "cost", "elapsed_s", "now", "level", "finished"} <= set(snap)

    def test_status_and_events_are_the_light_answers(self, board):
        status = get_json(board["port"], "/api/status?team=t")
        assert set(status) == {"ok", "now", "run", "progress", "last_seq", "attention", "cost",
                               "control",       # whether the owner can act from this board
                               "lang"}          # the language of every word of the answer
        assert status["control"] is False
        events = get_json(board["port"], "/api/events?team=t")
        assert set(events) == {"ok", "events", "last_seq", "now"}
        newest = events["last_seq"]
        assert get_json(board["port"], f"/api/events?team=t&after={newest}")["events"] == []

    def test_the_language_of_the_answer_is_the_one_asked_for(self, board):
        # English is the language of the product; Russian is asked for by name.
        assert get_json(board["port"], "/api/status?team=t&lang=en")["lang"] == "en"
        assert get_json(board["port"], SNAPSHOT + "&lang=en")["lang"] == "en"
        assert get_json(board["port"], "/api/status?team=t")["lang"] == "ru"      # what the tests read
        assert get_json(board["port"], SNAPSHOT + "&lang=ru")["lang"] == "ru"
        # Without a language a server thread speaks English.
        _status, _headers, data = call(board["port"], "GET", SNAPSHOT)
        assert json.loads(data)["lang"] == "en"

    def test_a_language_the_product_does_not_speak_is_a_clear_400(self, board):
        for path in (SNAPSHOT + "&lang=fr", "/api/status?team=t&lang=RU",
                     "/api/report?team=t&lang=ru-RU"):
            status, _headers, data = call(board["port"], "GET", path)
            assert status == 400, (path, status)
            assert "unknown language" in json.loads(data)["error"], path
        # An empty value is no value: the language of the product.
        _status, _headers, data = call(board["port"], "GET", "/api/status?team=t&lang=")
        assert json.loads(data)["lang"] == "en"

    def test_the_words_of_the_page_come_out_of_the_one_dictionary(self, board):
        status, headers, data = call(board["port"], "GET", "/static/i18n.js")
        assert status == 200 and headers["content-type"] == "text/javascript; charset=utf-8"
        assert "default-src 'self'" in headers["content-security-policy"]
        text = data.decode("utf-8")
        assert text.startswith("window.AT_I18N = ") and text.rstrip().endswith(";")
        words = json.loads(text[len("window.AT_I18N = "):].rstrip().rstrip(";"))
        assert words["langs"] == ["en", "ru"] and words["default"] == "en"
        # Only the messages of the page travel to the page, and they are the ones of the dictionary.
        assert set(words["messages"]) == set(i18n.catalog("page"))
        assert all(key.startswith("page.") for key in words["messages"])

    def test_the_report_is_served_as_a_file_to_keep(self, board):
        status, headers, data = call(board["port"], "GET", "/api/report?team=t")
        assert status == 200 and headers["content-type"].startswith("text/html")
        assert headers["content-disposition"] == 'attachment; filename="report-t.html"'
        assert "sandbox" in headers["content-security-policy"]
        text = data.decode("utf-8")
        # The twelve sections in their order; the hostile title escaped; and
        # nothing technical before the collapsible section.
        assert re.findall(r'id="(sec-[a-z-]+)"', text) == [
            "sec-goal", "sec-result", "sec-done", "sec-not-done", "sec-problems", "sec-how-solved",
            "sec-quality", "sec-cost", "sec-time", "sec-team", "sec-history", "sec-tech"]
        assert html_module.escape(HOSTILE_TITLE) in text and HOSTILE_TITLE not in text
        assert "agent-teams" not in text.split('id="sec-tech"')[0]
        assert "<script" not in text and "<link" not in text
        # A name that is not a team is refused as everywhere else.
        status, _headers, _data = call(board["port"], "GET", "/api/report?team=nobody")
        assert status == 404

    def test_markup_in_a_title_travels_as_text_and_back_unchanged(self, board):
        snap = get_json(board["port"], SNAPSHOT)
        assert snap["tasks"][0]["title"] == HOSTILE_TITLE
        _status, headers, _data = call(board["port"], "GET", SNAPSHOT)
        assert headers["content-type"] == "application/json; charset=utf-8"

    def test_an_unknown_endpoint_is_not_found(self, board):
        assert call(board["port"], "GET", "/api/nothing?team=t")[0] == 404
        assert call(board["port"], "GET", "/api/nothing")[0] == 404

    @pytest.mark.parametrize("path", [
        "/static/../viewmodel.py", "/static/%2e%2e/viewmodel.py",
        "/static/..%2f..%2f..%2fcli.py", "/static/..%5c..%5ccli.py",
        "/static/%2e%2e%2f%2e%2e%2fcli.py", "/static/./../../cli.py",
        "/viewmodel.py", "/.agent-teams/t/state.db",
    ])
    def test_nothing_outside_the_page_directory_is_served(self, board, path):
        status, _headers, data = call(board["port"], "GET", path)
        assert status in (403, 404), (path, status)
        assert b"def " not in data and b"SQLite format" not in data

    def test_the_server_does_not_say_what_it_runs_on(self, board):
        _status, headers, _data = call(board["port"], "GET", "/")
        assert headers["server"] == "agent-teams-ui"
        assert "Python" not in headers["server"]


class TestOneResourcePerAddress:
    """The board's addresses of v2.1 spec 16.3 that its data is ready for."""

    def test_tasks_agents_and_cost_are_served_apart(self, board):
        tasks = get_json(board["port"], "/api/tasks?team=t")
        assert tasks["ok"] is True and tasks["level"] == "simple"
        assert [t["title"] for t in tasks["tasks"]] == [HOSTILE_TITLE]
        agents = get_json(board["port"], "/api/agents?team=t")
        assert [a["name"] for a in agents["agents"]] == ["AI-специалист"]
        cost = get_json(board["port"], "/api/cost?team=t")
        assert set(cost) == {"ok", "cost", "budget", "level", "now"} and cost["cost"]["usd"] == 0.0

    def test_one_task_comes_with_its_own_history(self, board):
        engine.op_claim(board["root"], "t", "a", "w1")
        got = get_json(board["port"], "/api/tasks/a?team=t")
        assert got["task"]["id"] == "a" and got["task"]["title"] == HOSTILE_TITLE
        assert [e["title"] for e in got["events"]] == ["Приступил к задаче"]
        assert got["task"]["next_step"] == "Специалист работает"
        advanced = get_json(board["port"], "/api/tasks/a?team=t&level=advanced")
        assert [e["title"] for e in advanced["events"]] == [
            "Задача добавлена в план", "Приступил к задаче", "Специалист приступил к работе"]
        assert advanced["task"]["tech"]["assignee"] == "w1"

    def test_an_unknown_task_is_not_found_and_a_bad_id_is_a_bad_request(self, board):
        status, _headers, data = call(board["port"], "GET", "/api/tasks/nope?team=t")
        assert status == 404 and json.loads(data) == {"ok": False, "error": "task 'nope' not found"}
        for bad in ("a%2Fb", "x" * 65, "%20"):
            assert call(board["port"], "GET", f"/api/tasks/{bad}?team=t")[0] == 400, bad
        assert call(board["port"], "GET", "/api/tasks/?team=t")[0] == 200   # the list itself
        # A path that climbs out of the address is simply no task address.
        assert call(board["port"], "GET", "/api/tasks/..%2Fstate.db?team=t")[0] == 404

    def test_they_are_read_only_and_behind_the_same_host_rule(self, board):
        before = sha(board["db"])
        for path in ("/api/tasks?team=t", "/api/tasks/a?team=t", "/api/agents?team=t",
                     "/api/cost?team=t"):
            assert call(board["port"], "POST", path, body=b"")[0] == 405, path
            assert call(board["port"], "GET", path, host="evil.example")[0] == 403, path
        assert sha(board["db"]) == before


PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
       b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\x00\x01"
       b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


@pytest.fixture
def delivered(tmp_path):
    """A git project where one task handed a result in and it was accepted.

    The result is two text files, a picture and a binary, all pinned in
    the accepted commit; the project folder itself holds something else.
    """
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / ".gitkeep").write_text("", encoding="utf-8")   # git keeps no empty folder
    (tmp_path / ".gitignore").write_text(".agent-teams/\n", encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@e.i")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("base\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"title": "Отчёт", "tasks": [
        {"id": "a", "title": "Собрать отчёт", "assignee": "w1",
         "files_write": ["out/report.md", "out/notes.html", "out/chart.png", "out/data.bin",
                         "out/big.txt"],
         "acceptance": ["готово"], "deps": []}]}), encoding="utf-8")
    lead = engine.op_init(tmp_path, "t", spec)["lead_token"]
    claim = engine.op_claim(tmp_path, "t", "a", "w1")
    workspace = Path(claim["workspace"])
    (workspace / "out" / "report.md").write_bytes("# Отчёт\nПервая версия\n".encode("utf-8"))
    (workspace / "out" / "notes.html").write_text("<script>alert(1)</script>примечания",
                                                  encoding="utf-8")
    (workspace / "out" / "chart.png").write_bytes(PNG)
    (workspace / "out" / "data.bin").write_bytes(b"\x00\x01\xff")
    (workspace / "out" / "big.txt").write_text("x" * 300_000, encoding="utf-8")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-qm", "work")
    engine.op_submit(tmp_path, "t", "a", "w1", claim["execution_token"])
    engine.op_verify(tmp_path, "t", "a", "pass", "", lead, by="verifier",
                     override_reason="demo")
    # The folder moves on after the result was accepted.
    (tmp_path / "out" / "report.md").write_text("# Отчёт\nИЗМЕНЕНО ПОЗЖЕ\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("SECRET base\n", encoding="utf-8")
    server = serve(tmp_path, "t", port=0)
    yield {"root": tmp_path, "port": server.server_address[1]}
    server.shutdown()
    server.server_close()


class TestTheResultOfATask:
    def test_the_accepted_version_is_shown_not_what_the_folder_holds_now(self, delivered):
        status, headers, data = call(delivered["port"], "GET", "/api/results/a/out/report.md?team=t")
        assert status == 200
        assert data.decode("utf-8") == "# Отчёт\nПервая версия\n"
        assert headers["content-type"] == "text/plain; charset=utf-8"
        assert headers["content-security-policy"] == dashboard_server.RESULT_CSP
        assert headers["x-content-type-options"] == "nosniff"

    def test_a_page_of_the_result_is_text_and_can_never_act_as_the_board(self, delivered):
        status, headers, data = call(delivered["port"], "GET", "/api/results/a/out/notes.html?team=t")
        assert status == 200 and b"<script>" in data
        assert headers["content-type"] == "text/plain; charset=utf-8"
        assert "sandbox" in headers["content-security-policy"]
        assert "unsafe-inline" not in headers["content-security-policy"].split("style-src")[0]

    def test_a_picture_and_a_download(self, delivered):
        _s, headers, data = call(delivered["port"], "GET", "/api/results/a/out/chart.png?team=t")
        assert headers["content-type"] == "image/png" and data == PNG
        _s, headers, data = call(delivered["port"], "GET", "/api/results/a/out/data.bin?team=t")
        assert headers["content-type"] == "application/octet-stream"
        assert headers["content-disposition"] == "attachment"

    def test_only_the_files_the_result_consists_of(self, delivered):
        for path in ("/api/results/a/README.md?team=t", "/api/results/a/out/../README.md?team=t",
                     "/api/results/a/out/%2e%2e/README.md?team=t", "/api/results/a/.git/config?team=t",
                     "/api/results/a/out/report.md/../../README.md?team=t",
                     "/api/results/nope/out/report.md?team=t", "/api/results/a/out/nothing.md?team=t",
                     "/api/results/a/out?team=t"):
            status, _h, data = call(delivered["port"], "GET", path)
            assert status in (400, 404), path
            assert b"SECRET" not in data and "Первая версия".encode("utf-8") not in data, path

    def test_a_file_too_large_to_show_is_said_so(self, delivered):
        status, _h, data = call(delivered["port"], "GET", "/api/results/a/out/big.txt?team=t")
        assert status == 413 and b"too large" in data

    def test_the_same_rules_as_the_rest_of_the_board(self, delivered):
        for method in ("POST", "PUT", "DELETE"):
            assert call(delivered["port"], method, "/api/results/a/out/report.md?team=t",
                        body=b"")[0] == 405
        assert call(delivered["port"], "GET", "/api/results/a/out/report.md?team=t",
                    host="evil.example")[0] == 403
        assert call(delivered["port"], "GET", "/api/results/t/out/report.md?team=nobody")[0] == 404
        assert call(delivered["port"], "GET", "/api/results/a/?team=t")[0] == 400

    def test_the_project_folder_is_not_touched(self, delivered):
        before = sha(delivered["root"] / "out" / "report.md")
        call(delivered["port"], "GET", "/api/results/a/out/report.md?team=t")
        call(delivered["port"], "GET", "/api/results/a/README.md?team=t")
        assert sha(delivered["root"] / "out" / "report.md") == before


class TestTheResultWithoutGit:
    def test_a_shared_team_shows_its_files_from_the_project_folder(self, tmp_path):
        spec = tmp_path / "spec.json"
        spec.write_text(json.dumps({"tasks": [
            {"id": "a", "title": "Заметки", "assignee": "w1", "files_write": ["out/notes.md"],
             "acceptance": ["готово"], "deps": []}]}), encoding="utf-8")
        lead = engine.op_init(tmp_path, "t", spec)["lead_token"]
        claim = engine.op_claim(tmp_path, "t", "a", "w1")
        (tmp_path / "out").mkdir(exist_ok=True)
        # Written as bytes: in text mode Windows would store CRLF, and the
        # board shows a file exactly as the engine has it.
        (tmp_path / "out" / "notes.md").write_bytes("заметки\n".encode("utf-8"))
        (tmp_path / "secret.txt").write_bytes(b"SECRET")
        engine.op_submit(tmp_path, "t", "a", "w1", claim["execution_token"])
        engine.op_verify(tmp_path, "t", "a", "pass", "", lead)
        server = serve(tmp_path, "t", port=0)
        try:
            port = server.server_address[1]
            status, headers, data = call(port, "GET", "/api/results/a/out/notes.md?team=t")
            assert (status, data) == (200, "заметки\n".encode("utf-8"))
            assert call(port, "GET", "/api/results/a/secret.txt?team=t")[0] == 404
        finally:
            server.shutdown()
            server.server_close()


class TestReadingFurtherBack:
    def test_before_gives_the_events_older_than_a_cursor(self, board):
        engine.op_claim(board["root"], "t", "a", "w1")
        whole = get_json(board["port"], "/api/events?team=t&level=advanced")["events"]
        oldest = whole[0]["seq"]
        recent = whole[-2:]
        page = get_json(board["port"], f"/api/events?team=t&level=advanced&before={recent[0]['seq']}")
        assert [e["seq"] for e in page["events"]] == [e["seq"] for e in whole if e["seq"] < recent[0]["seq"]]
        assert page["last_seq"] == whole[-1]["seq"]        # the cursor stays on the journal
        assert get_json(board["port"], f"/api/events?team=t&before={oldest}")["events"] == []
        assert call(board["port"], "GET", "/api/events?team=t&before=-1")[0] == 400
        assert call(board["port"], "GET", "/api/events?team=t&before=abc")[0] == 400


class TestTheAnalyticsAddresses:
    def test_metrics_recovery_integration_and_artifacts(self, board):
        engine.op_claim(board["root"], "t", "a", "w1")
        metrics = get_json(board["port"], "/api/metrics?team=t")
        assert {"quality", "recovery", "integration", "budget", "cost", "progress"} <= set(metrics)
        assert metrics["integration"]["steps"][0]["text"] == "0 из 1"
        recovery = get_json(board["port"], "/api/recovery?team=t")
        assert set(recovery) == {"ok", "recovery", "attention", "level", "now"}
        integration = get_json(board["port"], "/api/integration?team=t")
        assert set(integration) == {"ok", "integration", "run", "level", "now"}
        artifacts = get_json(board["port"], "/api/artifacts?team=t")
        assert artifacts["artifacts"] == [{"task": "a", "title": HOSTILE_TITLE, "ready": False,
                                           "handed_over": False, "files": []}]
        assert "budget" in get_json(board["port"], "/api/cost?team=t")

    def test_they_refuse_writes_and_other_hosts_like_the_rest(self, board):
        before = sha(board["db"])
        for path in ("/api/metrics?team=t", "/api/recovery?team=t", "/api/integration?team=t",
                     "/api/artifacts?team=t"):
            assert call(board["port"], "DELETE", path)[0] == 405, path
            assert call(board["port"], "GET", path, host="evil.example")[0] == 403, path
        assert sha(board["db"]) == before


class TestStarting:
    def test_a_taken_port_is_reported_not_crashed(self, board):
        assert serve(board["root"], "t", port=board["port"]) is None

    def test_the_team_must_exist(self, tmp_path):
        with pytest.raises(UsageError, match="has no state"):
            serve(tmp_path, "nobody", port=0)
        with pytest.raises(UsageError, match="invalid team name"):
            serve(tmp_path, "bad/name", port=0)

    def test_the_defaults_are_this_machine_only(self):
        assert (DEFAULT_HOST, DEFAULT_PORT) == ("127.0.0.1", 8765)

    def test_ui_announces_its_address_and_stops_cleanly(self, tmp_path, monkeypatch):
        engine.op_init(tmp_path, "t", spec_file(tmp_path))
        interrupted = {"count": 0}

        def serve_until_interrupted(self, **_options):
            interrupted["count"] += 1
            raise KeyboardInterrupt

        monkeypatch.setattr(dashboard_server.DashboardServer, "serve_forever",
                            serve_until_interrupted)
        out = io.StringIO()
        result = op_ui(tmp_path, "t", port=0, out=out)
        assert result["stopped"] is True
        assert result["url"].startswith("http://127.0.0.1:")
        assert out.getvalue() == f"dashboard: {result['url']}\nread-only; stops with Ctrl-C\n"
        assert interrupted["count"] == 1

    def test_ui_in_json_mode_prints_one_json_line(self, tmp_path, monkeypatch):
        engine.op_init(tmp_path, "t", spec_file(tmp_path))
        monkeypatch.setattr(dashboard_server.DashboardServer, "serve_forever",
                            lambda self, **_options: (_ for _ in ()).throw(KeyboardInterrupt))
        out = io.StringIO()
        result = op_ui(tmp_path, "t", port=0, json_mode=True, out=out)
        assert json.loads(out.getvalue()) == {"url": result["url"], "read_only": True,
                                              "control": False}

    def test_the_lead_authority_is_announced_and_never_printed(self, tmp_path, monkeypatch):
        lead = engine.op_init(tmp_path, "t", spec_file(tmp_path))["lead_token"]
        monkeypatch.setattr(dashboard_server.DashboardServer, "serve_forever",
                            lambda self, **_options: (_ for _ in ()).throw(KeyboardInterrupt))
        out = io.StringIO()
        op_ui(tmp_path, "t", port=0, json_mode=True, out=out, lead_token=lead)
        announced = json.loads(out.getvalue())
        assert announced["read_only"] is False and announced["control"] is True
        assert lead not in out.getvalue()
        out = io.StringIO()
        op_ui(tmp_path, "t", port=0, out=out, lead_token=lead)
        assert out.getvalue().split("\n")[1] == "the owner can act from it; stops with Ctrl-C"
        assert lead not in out.getvalue()
        # A file instead of the command line, where other processes may
        # read the arguments of a command.
        from argparse import Namespace

        from agent_teams import cli
        token_file = tmp_path / "token.txt"
        token_file.write_text(lead + "\n", encoding="utf-8")
        seen: dict = {}
        monkeypatch.setattr(cli.dashboard_server, "op_ui",
                            lambda root, team, **options: seen.update(options) or {})
        args = Namespace(project_root=str(tmp_path), team="t", host=DEFAULT_HOST, port=0,
                         open=False, json=True, lead_token="", lead_token_file=str(token_file))
        cli._cmd_ui(args)
        assert seen["lead_token"] == lead                  # read from the file, stripped
        with pytest.raises(UsageError, match="cannot read --lead-token-file"):
            cli._cmd_ui(Namespace(**{**vars(args), "lead_token_file": str(tmp_path / "no.txt")}))
        with pytest.raises(UsageError, match="give the lead token once"):
            cli._cmd_ui(Namespace(**{**vars(args), "lead_token": lead}))

    def test_ui_on_the_network_warns_first(self, tmp_path, monkeypatch):
        engine.op_init(tmp_path, "t", spec_file(tmp_path))
        monkeypatch.setattr(dashboard_server.DashboardServer, "serve_forever",
                            lambda self, **_options: (_ for _ in ()).throw(KeyboardInterrupt))
        out = io.StringIO()
        op_ui(tmp_path, "t", host="0.0.0.0", port=0, out=out)
        assert out.getvalue().startswith("warning: bound to 0.0.0.0")

    def test_a_taken_port_is_a_usage_error_for_ui(self, board):
        with pytest.raises(UsageError, match="already in use"):
            op_ui(board["root"], "t", port=board["port"], out=io.StringIO())
