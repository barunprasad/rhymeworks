"""The ACE-Step song server must never be left running (~20 GB), and nothing else may be stopped (stages/song.py)."""
import subprocess

import pytest

from kidzone.stages import song


def test_only_ace_processes_this_studio_owns_or_orphans_are_picked(monkeypatch, tmp_path):
    monkeypatch.setattr(song, "ACE_PIDFILE", tmp_path / "ace_server.pid")
    (tmp_path / "ace_server.pid").write_text("100")
    procs = {   # pid: (command, ppid)
        100: ("uv run acestep-api --port 8001", "55"), 101: ("python .../acestep-api --port 8001", "100"),   # ours
        200: ("uv run acestep-api --port 8001", "1"), 201: ("python .../acestep-api", "200"),                 # orphan
        300: ("uv run acestep-api --port 8001", "77"), 301: ("python .../acestep-api", "300"),               # another studio's live job
        400: ("node server.js --port 8001", "1"),                                                             # not ACE
    }
    monkeypatch.setattr(song, "_ps", lambda pid, f: procs.get(pid, ("", ""))[0 if f == "command" else 1])
    monkeypatch.setattr(song.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "101\n201\n301\n400\n", ""))
    assert song._ace_pids() == {100, 101, 200, 201}


def test_a_server_that_fails_while_loading_is_stopped(monkeypatch, tmp_path):
    monkeypatch.setattr(song, "ACE_PIDFILE", tmp_path / "ace_server.pid")
    monkeypatch.setattr(song, "ACE_DIR", tmp_path)
    monkeypatch.setattr(song, "wait_ollama_unloaded", lambda: None)
    stopped = []
    monkeypatch.setattr(song, "stop_stale_server", lambda: stopped.append(1) or False)
    killed = []
    monkeypatch.setattr(song.os, "killpg", lambda pid, sig: killed.append((pid, sig)))

    class Proc:
        pid = 4242
        def poll(self):
            return 1   # exited while loading
        def wait(self, t=None):
            return 1
    monkeypatch.setattr(song.subprocess, "Popen", lambda *a, **k: Proc())
    monkeypatch.setattr(song.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
    with pytest.raises(RuntimeError):
        with song.AceServer():
            pass
    assert killed and killed[0][0] == 4242   # its process group was stopped although __exit__ is never called for it
    assert len(stopped) == 2                 # once before starting, once in the cleanup
