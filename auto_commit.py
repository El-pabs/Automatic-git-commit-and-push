"""Run one scheduled Git cycle. No repository access without an explicit mode."""
from __future__ import annotations

import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import msvcrt
from contextlib import contextmanager
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from notifications import atomic, send
from engine import Backup, Result, Stop

CONFIG = ROOT / "config.json"
STATE = ROOT / "state"


@contextmanager
def exclusive(directory):
    directory.mkdir(exist_ok=True)
    with (directory / "execution.lock").open("a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def record(directory, event):
    writer = RotatingFileHandler(directory / "journal.jsonl", maxBytes=512_000,
                                 backupCount=4, encoding="utf-8")
    try:
        log = logging.Logger("auto_commit")
        log.addHandler(writer)
        log.info(json.dumps(event, ensure_ascii=False))
    finally:
        writer.close()


def run(worker, *, dry=True, directory=STATE, notify=None, clock=time.time):
    with exclusive(directory) as acquired:
        if not acquired:
            return 3, "already_running"
        now = int(clock())
        event = {"date": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)),
                 "dry_run": dry}
        failed = False
        try:
            outcome = worker.execute(dry=dry)
        except Stop as e:
            failed = True
            outcome = Result(str(e))
        except Exception:
            failed = True
            outcome = Result("local_error")
        event.update(result=outcome.code, changes=outcome.changes,
                     commits=outcome.pending, notification="none")
        if not dry:
            path = directory / "status.json"
            state = json.loads(path.read_bytes()) if path.exists() else {}
            count = state.get("failures", 0) + 1 if failed else 0
            last = state.get("alert", 0) if failed else 0
            if notify is not None and count >= 2 and (not last or now - last >= 86400):
                try:
                    notify(outcome.code, count)
                except Exception:
                    event["notification"] = "unavailable"
                else:
                    event["notification"] = "sent"
                    last = now
            state = {"failures": count, "alert": last, "last_result": outcome.code,
                     "last_success": state.get("last_success") if failed else event["date"]}
            atomic(path, json.dumps(state).encode())
            event["failures"] = count
        record(directory, event)
        return int(failed), outcome.code


def load_config(active):
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    required = {"repository", "github", "branch", "mode", "exclude", "discord"}
    if not isinstance(config, dict) or set(config) != required:
        raise ValueError("Check config keys against config.example.json")
    if config["mode"] not in ("dry_run", "active") or active and config["mode"] != "active":
        raise ValueError("Use dry_run or enable active mode explicitly")
    if not all(isinstance(config[key], str) and config[key].strip()
               for key in ("repository", "github", "branch")):
        raise ValueError("Missing repository, github or branch")
    if config["github"] == "owner/repository":
        raise ValueError("Replace the example GitHub destination")
    if type(config["discord"]) is not bool:
        raise ValueError("Expected a boolean for discord")
    if not isinstance(config["exclude"], list) or not all(
        isinstance(p, str) and p.strip() and "\\" not in p and not p.startswith("/")
        and all(part not in ("", ".", "..") for part in p.split("/"))
        for p in config["exclude"]
    ):
        raise ValueError("Expected a list of relative exclusion patterns")
    path = Path(config["repository"])
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Expected an absolute repository path")
    resolved = path.resolve()
    if resolved.is_relative_to(ROOT) or ROOT.is_relative_to(resolved):
        raise ValueError("Keep the tool and the target repository in separate folders")
    return config


def main(args=None):
    cli = argparse.ArgumentParser(description="Automatic Git Commit and Push")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Check locally without pushing")
    mode.add_argument("--run", action="store_true", help="Commit and push once in active mode")
    opts = cli.parse_args(args)
    if not (opts.dry_run or opts.run):
        cli.print_help()
        return 0
    try:
        config = load_config(opts.run)
        worker = Backup(config["repository"], config["github"], branch=config["branch"],
                        exclude=config["exclude"])
    except (OSError, ValueError, Stop):
        if sys.stderr:
            print("Check config.json, mode and Git for Windows. See config.example.json.",
                  file=sys.stderr)
        return 2
    outcome, code = run(worker, dry=opts.dry_run, notify=send if config["discord"] else None)
    if sys.stdout:
        print(code)
    return outcome


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        if sys.stderr:
            print("Startup failed. Check the configuration and state directory.", file=sys.stderr)
        sys.exit(4)
