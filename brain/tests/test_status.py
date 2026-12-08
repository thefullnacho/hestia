"""The status tool's contract: it must NEVER raise (a probe failing IS the signal, and the
agent loop expects a string back), it must advertise a well-formed schema, and `snapshot()`
must always return the dict shape the future /status web endpoint relies on — even fully
offline, where every service simply reports down. Network is not stubbed: the assertions
hold whether the stack is up or unreachable."""
from __future__ import annotations

import tools
from tools import status


def test_status_registered_and_advertised():
    assert "status" in [s["function"]["name"] for s in tools.SCHEMAS]


def test_status_dispatch_returns_string():
    out = tools.dispatch("status", {})
    assert isinstance(out, str) and out.startswith("Hestia status:")


def test_status_unknown_section_is_a_string_not_a_raise():
    assert tools.dispatch("status", {"section": "bogus"}).startswith("Error: bad arguments for status")


def test_snapshot_shape():
    snap = status.snapshot()
    assert set(snap) >= {"services", "brain", "gpus", "system", "downloads"}
    assert isinstance(snap["services"], list)
    assert {"ollama_up", "model", "resident"} <= set(snap["brain"])
    # swap_pct is always present — it's the meltdown early-warning signal we never omit.
    assert "swap_pct" in snap["system"]


# ----- VRAM attribution ------------------------------------------------------
# Totals alone hide orphans: "4060 Ti: 5.2/16 GB" looked healthy for the eleven days two
# stray benchmark containers sat on the cards (2026-07-23 -> 2026-08-03). These pin the
# attribution that makes such a holder visible.

def test_snapshot_carries_gpu_processes():
    assert "gpu_processes" in status.snapshot()


def test_expected_holders_are_recognised_by_cmdline_not_exe(monkeypatch):
    """The voice services run as `.../.venv/bin/python`, so matching nvidia-smi's `name`
    would mark Chatterbox unexpected. Identification must come from /proc cmdline."""
    monkeypatch.setattr(status, "_proc_cmdline",
                        lambda pid: "/home/alex/.../.venv/bin/python -m wyoming_chatterbox --device cuda")
    monkeypatch.setattr(status, "_in_container", lambda pid: False)
    monkeypatch.setattr(status.subprocess, "run", _fake_smi(
        "2255, 3638, GPU-aaa, /home/alex/.venv/bin/python"))
    procs = status._gpu_processes({"GPU-aaa": 1})
    assert len(procs) == 1
    assert procs[0]["expected"] is True
    assert procs[0]["label"] == "wyoming_chatterbox"
    assert procs[0]["gpu"] == 1


def test_orphaned_container_is_flagged(monkeypatch):
    """The real 2026-07-23 signature: a containerised uvicorn nobody asked for."""
    monkeypatch.setattr(status, "_proc_cmdline",
                        lambda pid: "/app/.venv/bin/python3 -m uvicorn api.src.main:app --port 8880")
    monkeypatch.setattr(status, "_in_container", lambda pid: True)
    monkeypatch.setattr(status.subprocess, "run", _fake_smi(
        "1576200, 848, GPU-bbb, /app/.venv/bin/python3"))
    p = status._gpu_processes({"GPU-bbb": 1})[0]
    assert p["expected"] is False
    assert p["container"] is True
    assert p["mem_mb"] == 848
    assert status._unexpected_vram([p]) == [p]


def test_unexpected_holder_reaches_the_gpu_readout():
    stray = {"pid": 1, "gpu": 1, "mem_mb": 848, "label": "uvicorn",
             "expected": False, "container": True, "cmd": "x"}
    gpus = [{"index": 1, "name": "RTX 4060 Ti", "mem_used_gb": 5.2,
             "mem_total_gb": 16.0, "util_pct": 0, "temp_c": 36}]
    out = status._fmt_gpu(gpus, [stray])
    assert "unexpected container on GPU1" in out and "uvicorn" in out and "848 MB" in out


def test_gpu_readout_stays_quiet_when_everything_is_expected():
    gpus = [{"index": 0, "name": "RTX 5080", "mem_used_gb": 9.5,
             "mem_total_gb": 16.0, "util_pct": 0, "temp_c": 34}]
    ok = {"pid": 1, "gpu": 0, "mem_mb": 9520, "label": "llama-server",
          "expected": True, "container": False, "cmd": "x"}
    assert "unexpected" not in status._fmt_gpu(gpus, [ok])


def test_no_nvidia_smi_degrades_to_empty_not_a_raise(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("nvidia-smi")
    monkeypatch.setattr(status.subprocess, "run", boom)
    assert status._gpu_info() == {"gpus": [], "processes": []}


def test_na_fields_degrade_to_unknown_not_a_raise(monkeypatch):
    """nvidia-smi emits [N/A] for util/temp on some cards. One odd column must not cost
    us the services, brain and system sections too."""
    monkeypatch.setattr(status, "_gpu_processes", lambda by_uuid: [])
    monkeypatch.setattr(status.subprocess, "run", _fake_smi(
        "0, RTX 5080, 9520, 16384, [N/A], [N/A], GPU-aaa\n"))
    info = status._gpu_info()
    assert len(info["gpus"]) == 1
    g = info["gpus"][0]
    assert g["util_pct"] is None and g["temp_c"] is None
    assert g["mem_used_gb"] == 9.3          # the readable fields still come through
    assert g["index"] == 0 and g["name"] == "RTX 5080"


def test_fmt_gpu_renders_unknown_fields():
    gpus = [{"index": 0, "name": "RTX 5080", "mem_used_gb": 9.3,
             "mem_total_gb": 16.0, "util_pct": None, "temp_c": None}]
    out = status._fmt_gpu(gpus, [])
    assert "RTX 5080" in out and "?" in out and "None" not in out


def test_gpu_row_without_a_usable_index_is_skipped(monkeypatch):
    """index is the join key for process attribution, so a row without one is unusable."""
    monkeypatch.setattr(status, "_gpu_processes", lambda by_uuid: [])
    monkeypatch.setattr(status.subprocess, "run", _fake_smi(
        "[N/A], RTX 5080, 9520, 16384, 0, 34, GPU-aaa\n"
        "1, RTX 4060 Ti, 2048, 16384, 12, 40, GPU-bbb\n"))
    info = status._gpu_info()
    assert [g["index"] for g in info["gpus"]] == [1]


def _fake_smi(stdout: str):
    class R:
        pass
    def run(*a, **k):
        r = R()
        r.stdout = stdout
        return r
    return run


def test_label_prefers_a_real_binary_over_its_arguments():
    """llama-server is passed the model blob path; scanning args first labelled it `sha256-...`."""
    cmd = "/usr/local/lib/ollama/llama-server --model /home/alex/.ollama/models/blobs/sha256-a8cc13"
    assert status._vram_label(cmd, "/usr/local/lib/ollama/llama-server") == "llama-server"


def test_label_falls_through_to_the_script_for_interpreters():
    # no -m, so the first path-like argument is the useful name (the speaches signature)
    cmd = "/home/ubuntu/speaches/.venv/bin/python /home/ubuntu/speaches/.venv/bin/uvicorn --factory"
    assert status._vram_label(cmd, "/home/ubuntu/speaches/.venv/bin/python") == "uvicorn"


def test_label_survives_an_unreadable_cmdline():
    assert status._vram_label("", "/usr/local/lib/ollama/llama-server") == "llama-server"


# ---------- a pilot box's nightly backup (deploy/pilot/backup.sh) ----------

def _backup_status(tmp_path, monkeypatch, **st):
    import json

    import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    if st:
        (tmp_path / "backup-status.json").write_text(json.dumps(st))


def test_no_backup_file_means_no_backup_section(tmp_path, monkeypatch):
    _backup_status(tmp_path, monkeypatch)
    assert status._backup() is None and status._fmt_backup(None) == ""


def test_a_recent_good_backup_reads_ok(tmp_path, monkeypatch):
    import datetime as dt
    _backup_status(tmp_path, monkeypatch, at=dt.datetime.now().astimezone().isoformat(),
                   result="ok", detail="2026-11-05, 1.2G on the drive")
    b = status._backup()
    assert b["result"] == "ok" and not b["stale"]
    assert status._fmt_backup(b) == "Backup: ok (2026-11-05, 1.2G on the drive)."


def test_a_failed_or_stale_backup_is_a_problem_in_the_headline(tmp_path, monkeypatch):
    import datetime as dt
    old = (dt.datetime.now().astimezone() - dt.timedelta(days=3)).isoformat()
    _backup_status(tmp_path, monkeypatch, at=old, result="ok", detail="2026-11-02")
    assert status._backup()["stale"] and "PROBLEM" in status._fmt_backup(status._backup())
    _backup_status(tmp_path, monkeypatch, at=dt.datetime.now().astimezone().isoformat(),
                   result="failed", detail="no backup drive mounted")
    monkeypatch.setattr(status, "snapshot", lambda: {
        "services": [], "brain": {"ollama_up": True}, "gpus": [], "gpu_processes": [],
        "system": {}, "downloads": {}, "backup": status._backup()})
    for fmt in ("_fmt_brain", "_fmt_gpu", "_fmt_system", "_fmt_downloads", "_fmt_services"):
        monkeypatch.setattr(status, fmt, lambda *a: "")
    out = status.execute()
    assert "the nightly backup down" in out.splitlines()[0]
    assert "Backup: PROBLEM, the last backup failed: no backup drive mounted." in out


def test_an_unreadable_status_file_is_a_problem_not_a_crash(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    (tmp_path / "backup-status.json").write_text("{not json")
    b = status._backup()
    assert b["result"] == "unreadable" and b["stale"]


def test_phone_mode_reports_the_phone_not_a_gemma_cold_start(monkeypatch):
    """Jon's first install: "what can you do?" reached status, which said Gemma would cold-start
    on a box where Gemma never runs."""
    import backend
    import push
    monkeypatch.setattr(backend, "BACKEND", "phone")
    monkeypatch.setenv("HESTIA_PHONE_MODEL", "/home/h/models/lfm3/LFM3-1.7B-QAD-Q4_0.gguf")
    monkeypatch.setattr(status.httpx, "get", lambda *a, **kw: (_ for _ in ()).throw(status.httpx.ConnectError("x")))
    monkeypatch.setattr(push, "devices", lambda: [{"device": "jon", "connected": False}])
    b = status._brain()
    text = status._fmt_brain(b)
    assert "phone mode" in text and "LFM3-1.7B-QAD-Q4_0" in text and "no phone is connected" in text
    assert "cold-start" not in text and "gemma" not in text.lower()
    monkeypatch.setattr(push, "devices", lambda: [{"device": "jon", "connected": True}])
    assert "a phone is connected now" in status._fmt_brain(status._brain())
