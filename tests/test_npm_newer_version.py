"""The npm launcher's notice that npm has a newer version of riktig-py."""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn

import pytest


class _ThreadingServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


REPOSITORY = Path(__file__).parent.parent
LAUNCHER = REPOSITORY / "npm" / "riktig-py.js"
NEWER_VERSION_MODULE = REPOSITORY / "npm" / "newer-version.js"
INSTALLED_VERSION = json.loads(
    (REPOSITORY / "package.json").read_text(encoding="utf-8")
)["version"]

# Runs the check the way the launcher does, but waits until the registry's answer is written to the cache,
# or the given time has passed, before telling, so the test does not race the registry.
CHECK_AND_WAIT_FOR_REGISTRY = """
const fs = require("node:fs");
const [modulePath, installedVersion, cacheFile, waitMilliseconds] = process.argv.slice(1);
const { startCheckingForNewerVersion } = require(modulePath);
const cacheWrittenAt = () => (fs.existsSync(cacheFile) ? fs.statSync(cacheFile).mtimeMs : 0);
const cacheWrittenBefore = cacheWrittenAt();
const tellAboutNewerVersion = startCheckingForNewerVersion("riktig-py", installedVersion);
const giveUpAt = Date.now() + Number(waitMilliseconds);
(function waitForTheRegistry() {
    if (cacheWrittenAt() !== cacheWrittenBefore || Date.now() > giveUpAt) tellAboutNewerVersion();
    else setTimeout(waitForTheRegistry, 10);
})();
"""


class FakeRegistry:
    def __init__(self) -> None:
        self.dist_tags = {}
        self.status = 200
        self.requested_paths = []
        registry = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                registry.requested_paths.append(self.path)
                body = json.dumps(registry.dist_tags).encode()
                self.send_response(registry.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *arguments):
                pass

        self.server = _ThreadingServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def registry():
    fake_registry = FakeRegistry()
    yield fake_registry
    fake_registry.server.shutdown()


def environment_for_check(registry, cache_directory, **settings):
    environment = {
        **os.environ,
        "XDG_CACHE_HOME": str(cache_directory),
        "npm_config_registry": registry.url,
    }
    for opt_out in [
        "CI",
        "NO_UPDATE_NOTIFIER",
        "RIKTIG_NO_UPDATE_CHECK",
        "VIRTUAL_ENV",
    ]:
        environment.pop(opt_out, None)
    return {**environment, **settings}


def cache_file(cache_directory):
    return cache_directory / "riktigrefactor" / "riktig-py-dist-tags.json"


def check(
    registry, cache_directory, installed_version, wait_for_the_registry=True, **settings
):
    wait_milliseconds = "200"
    if wait_for_the_registry:
        wait_milliseconds = "5000"
    node = shutil.which("node")
    assert node, "the npm launcher tests need Node.js on PATH"
    result = subprocess.run(
        [
            node,
            "-e",
            CHECK_AND_WAIT_FOR_REGISTRY,
            str(NEWER_VERSION_MODULE),
            installed_version,
            str(cache_file(cache_directory)),
            wait_milliseconds,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment_for_check(registry, cache_directory, **settings),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    return result.stderr


def write_cache(cache_directory, dist_tags, checked_hours_ago):
    checked_at = (time.time() - checked_hours_ago * 60 * 60) * 1000
    cache_file(cache_directory).parent.mkdir(parents=True)
    cache_file(cache_directory).write_text(
        json.dumps({"checkedAt": checked_at, "distTags": dist_tags})
    )


def test_it_names_a_newer_release(registry, tmp_path):
    registry.dist_tags = {"latest": "0.2.0", "next": "0.2.1-ci.5"}

    notice = check(registry, tmp_path, "0.1.1")

    assert notice == (
        "riktig-py 0.2.0 is available; this is 0.1.1. Update with: npm install --global riktig-py@latest\n"
    )
    assert registry.requested_paths == ["/-/package/riktig-py/dist-tags"]


def test_a_prerelease_hears_of_a_newer_prerelease(registry, tmp_path):
    registry.dist_tags = {"latest": "0.1.1", "next": "0.1.2-ci.7"}

    notice = check(registry, tmp_path, "0.1.2-ci.5")

    assert notice == (
        "riktig-py 0.1.2-ci.7 is available; this is 0.1.2-ci.5. "
        "Update with: npm install --global riktig-py@next\n"
    )


def test_a_prerelease_hears_of_its_release(registry, tmp_path):
    registry.dist_tags = {"latest": "0.1.2", "next": "0.1.2-ci.7"}

    notice = check(registry, tmp_path, "0.1.2-ci.7")

    assert notice == (
        "riktig-py 0.1.2 is available; this is 0.1.2-ci.7. Update with: npm install --global riktig-py@latest\n"
    )


def test_a_prerelease_in_the_old_form_is_ignored(registry, tmp_path):
    registry.dist_tags = {"latest": "0.1.1", "next": "0.2.1-main.224"}

    notice = check(registry, tmp_path, "0.2.0-ci.1")

    assert notice == ""


def test_it_says_nothing_when_this_is_the_newest(registry, tmp_path):
    registry.dist_tags = {"latest": "0.1.1", "next": "0.1.2-ci.7"}

    notice = check(registry, tmp_path, "0.1.1")

    assert notice == ""
    assert (
        json.loads(cache_file(tmp_path).read_text())["distTags"] == registry.dist_tags
    )


def test_a_cached_answer_from_today_saves_asking(registry, tmp_path):
    write_cache(tmp_path, {"latest": "0.2.0"}, checked_hours_ago=23)

    notice = check(registry, tmp_path, "0.1.1", wait_for_the_registry=False)

    assert notice.startswith("riktig-py 0.2.0 is available")
    assert registry.requested_paths == []


def test_a_cached_answer_from_yesterday_is_asked_again(registry, tmp_path):
    write_cache(tmp_path, {"latest": "0.1.1"}, checked_hours_ago=25)
    registry.dist_tags = {"latest": "0.2.0"}

    notice = check(registry, tmp_path, "0.1.1")

    assert notice.startswith("riktig-py 0.2.0 is available")
    assert registry.requested_paths == ["/-/package/riktig-py/dist-tags"]


def test_a_registry_error_is_silent(registry, tmp_path):
    registry.status = 500

    notice = check(registry, tmp_path, "0.1.1", wait_for_the_registry=False)

    assert notice == ""


@pytest.mark.parametrize(
    "opt_out", ["CI", "NO_UPDATE_NOTIFIER", "RIKTIG_NO_UPDATE_CHECK"]
)
def test_it_does_not_ask_when_turned_off(registry, tmp_path, opt_out):
    registry.dist_tags = {"latest": "0.2.0"}

    notice = check(
        registry, tmp_path, "0.1.1", wait_for_the_registry=False, **{opt_out: "1"}
    )

    assert notice == ""
    assert registry.requested_paths == []


def test_a_build_from_source_does_not_ask(registry, tmp_path):
    registry.dist_tags = {"latest": "0.2.0"}

    notice = check(registry, tmp_path, "0.0.0", wait_for_the_registry=False)

    assert notice == ""
    assert registry.requested_paths == []


def test_the_launcher_tells_after_the_tool_without_changing_its_output(
    registry, tmp_path
):
    write_cache(tmp_path, {"latest": "99.0.0"}, checked_hours_ago=0)
    environment = environment_for_check(
        registry, tmp_path, RIKTIG_PYTHON=sys.executable
    )

    result = subprocess.run(
        [shutil.which("node"), str(LAUNCHER), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
    )

    assert result.returncode == 0, result.stderr
    assert "riktig-py" in result.stdout
    assert "99.0.0" not in result.stdout
    assert result.stderr.endswith(
        f"riktig-py 99.0.0 is available; this is {INSTALLED_VERSION}. "
        "Update with: npm install --global riktig-py@latest\n"
    )
