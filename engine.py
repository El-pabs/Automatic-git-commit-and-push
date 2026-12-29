"""One checked commit and push cycle for an existing GitHub branch."""
from __future__ import annotations

from fnmatch import fnmatchcase
import hashlib
import shutil
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

GIT = shutil.which("git.exe", path=os.environ.get("PATH", ""))
MAX_FILE = 95 * 1024 * 1024
MAX_COMMITS = 250


def excluded(raw, patterns):
    """Match names at any depth, or relative paths when a pattern includes '/'."""
    parts = raw.decode("utf-8").casefold().rstrip("/").split("/")
    for pattern in patterns:
        if "/" in pattern:
            candidates = ("/".join(parts[:i]) for i in range(1, len(parts) + 1))
        else:
            candidates = parts
        if any(fnmatchcase(name, pattern) for name in candidates):
            return True
    return False


MARKERS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD",
           "rebase-apply", "rebase-merge", "sequencer", "BISECT_LOG", "index.lock")


class Stop(Exception):
    """Only expose a fixed result code. Never forward raw Git output."""


def need(condition, code):
    if not condition:
        raise Stop(code)


PRIVATE = re.compile(
    rb"(?i)(?:-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|"
    rb"(?:discord(?:app)?\.com/api/(?:v\d+/)?webhooks/)\d+/|"
    rb"gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}|"
    rb"AKIA[A-Z0-9]{16}|xox[baprs]-[a-z0-9-]{15,}|"
    rb"https?://[^/\s:]{1,120}:[^/\s]{4,}@|"
    rb"(?:token|password|passwd|mot_de_passe|secret|api[_-]?key|access[_-]?key|"
    rb"authorization|private[_-]?key)[\"']?\s*[:=]\s*[\"']?[^\s\"'<>]{6,})"
)


def scan(data):
    need(len(data) <= MAX_FILE, "size")
    need(not PRIVATE.search(data), "secret")
    if b"\x00" in data[:1024]:
        need(not PRIVATE.search(data.replace(b"\x00", b"")), "secret")


def safe_name(raw):
    name = raw.decode("utf8", "strict")
    parts = name.lower().split("/")
    need(all(p not in ("", ".", "..", ".git") and "\\" not in p and ":" not in p
             for p in parts), "path")
    for p in parts:
        need(not (p.startswith(".env") or p in {
            ".ssh", ".aws", ".gnupg", ".npmrc", ".netrc", ".pypirc", ".git-credentials",
            "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "credentials", "secrets",
            ".gitmodules", ".lfsconfig", "workspace-config.json", "kubeconfig",
        } or p.endswith((".key", ".pem", ".pfx", ".p12", ".jks", ".kdbx", ".dpapi"))
          or re.search(r"(?:^|[_.-])(secrets?|tokens?|credentials?|passwords?|"
                       r"service[-_]?account|private[-_]?key)(?:[_.-]|$)", p)), "sensitive")
    return name


def plain(path):
    item = path.lstat()
    need(not getattr(item, "st_file_attributes", 0) & 1024 and
         not stat.S_ISLNK(item.st_mode), "link")
    return item


def file_content(root, raw):
    name = safe_name(raw)
    target = root
    for part in name.split("/"):
        target = target / part
        st = plain(target)
    need(stat.S_ISREG(st.st_mode), "type")
    need(st.st_size <= MAX_FILE, "size")
    with target.open("rb") as f:
        data = f.read(MAX_FILE + 1)
    scan(data)
    return hashlib.sha256(data).digest()


@dataclass(frozen=True)
class Result:
    code: str
    changes: int = 0
    pending: int = 0


class Backup:
    def __init__(self, path, expected, *, branch, exclude=(), local_test=False):
        need(GIT and os.path.isabs(GIT), "git")
        need(isinstance(branch, str) and branch and not branch.startswith("-")
             and branch != "HEAD" and "\0" not in branch, "branch")
        self.branch = branch
        self.ref = "refs/heads/" + branch
        self.tracking_ref = "refs/remotes/origin/" + branch
        self.patterns = tuple(p.casefold() for p in exclude)
        self.root = Path(path)
        self.expected = expected
        self.local = local_test
        # Do not inherit repository, index, trace or transport overrides.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.upper().startswith(("GIT_", "GCM_", "SSH_"))}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0",
                        GCM_INTERACTIVE="Never", GIT_NO_LAZY_FETCH="1",
                        GIT_ALLOW_PROTOCOL="file" if local_test else "https:ssh",
                        GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes",
                        GIT_LFS_SKIP_SMUDGE="1")
        if local_test:
            self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(self, *args, data=None, code="git", timeout=120, allowed=(0,)):
        cmd = [GIT, "--no-pager", "--no-optional-locks",
               "-c", "core.fsmonitor=false", "-c", "credential.interactive=false",
               "-c", "submodule.recurse=false", "-c", "push.followTags=false",
               "-c", "http.followRedirects=false",
               "-c", "http.sslBackend=schannel", "-c", "http.sslVerify=true",
               "-c", "http.version=HTTP/1.1", "-c", "lfs.allowincompletepush=false", *args]
        try:
            p = subprocess.run(cmd, input=data if data is not None else b"",
                               cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=timeout,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise Stop("timeout") from None
        need(p.returncode in allowed, code)
        return p.stdout

    def head(self):
        need(self.git("symbolic-ref", "-q", "HEAD", code="branch").strip() ==
             self.ref.encode(), "branch")
        return self.git("rev-parse", "--verify", "HEAD", code="initialization").strip().decode()

    def validate(self):
        need(self.root.is_absolute(), "path")
        for p in [*reversed(self.root.parents), self.root, self.root / ".git"]:
            need(stat.S_ISDIR(plain(p).st_mode), "root")
        self.git("check-ref-format", self.ref, code="branch")
        actual = self.git("rev-parse", "--show-toplevel").strip().decode()
        need(Path(actual).samefile(self.root), "root")
        for marker in MARKERS:
            need(not os.path.lexists(self.root / ".git" / marker), "operation")
        need(not self.git("ls-files", "-u", "-z"), "conflict")
        self.git("diff", "--cached", "--quiet", "--no-ext-diff", "HEAD", "--",
                 code="index_busy")
        tracked = self.git("ls-files", "-ci", "--exclude-standard", "-z")
        need(all(excluded(p, self.patterns) for p in tracked.split(b"\0") if p),
             "tracked_ignored")
        for opts in ([], ["--push"]):
            url = self.git("remote", "get-url", *opts, "--all", "origin",
                           code="destination").decode().splitlines()
            need(len(url) == 1, "destination")
            if self.local:
                need(url[0] == self.expected and Path(url[0]).is_absolute(), "destination")
            else:
                need(bool(re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", self.expected))
                     and self.expected.split("/")[1] not in {".", ".."}, "destination")
                need(url[0] in {f"{prefix}{self.expected}{suffix}"
                                for prefix in ("https://github.com/", "git@github.com:",
                                               "ssh://git@github.com/")
                                for suffix in ("", ".git")}, "destination")
        need(self.git("config", "--bool", "--get", "remote.origin.mirror",
                      allowed=(0, 1)).strip() != b"true", "destination")
        return self.head()

    def changes(self):
        raw = self.git("status", "--porcelain=v1", "--no-renames", "-z",
                       "--untracked-files=all", "--ignore-submodules=none",
                       "--", ".")
        result = {}
        for line in raw.split(b"\0"):
            if not line:
                continue
            status, path = line[:2], line[3:]
            if excluded(path, self.patterns):
                continue
            need(status in (b"??", b" M", b" D"), "index_busy")
            result[path] = None if status == b" D" else file_content(self.root, path)
        return result

    def remote(self):
        fields = self.git("ls-remote", "--refs", "origin", self.ref,
                          timeout=60, code="connection").split()
        need(len(fields) == 2 and fields[1] == self.ref.encode()
             and re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", fields[0]),
             "remote_branch")
        return fields[0].decode()

    def check_remote(self, upstream, head):
        self.git("merge-base", "--is-ancestor", upstream, head, code="diverged")

    def inspect_patch(self, *args):
        # Inspect staged blobs and objects in pending commits.
        entries = self.git(*args, "--no-ext-diff", "--no-renames", "--raw",
                           "--no-abbrev", "-z").split(b"\0")
        need(len(entries) % 2 == 1, "format")
        for meta, path in zip(entries[::2], entries[1::2]):
            _, mode, _, oid, status = meta.split()
            # Keep manual commits intact. Block the push for review.
            need(not excluded(path, self.patterns), "excluded_commit")
            if status == b"D":
                continue
            safe_name(path)
            need(mode in (b"100644", b"100755"), "type")
            obj = oid.decode("ascii")
            need(int(self.git("cat-file", "-s", obj)) <= MAX_FILE, "size")
            scan(self.git("cat-file", "blob", obj))

    def inspect_history(self, base, head):
        if base == head:
            return 0
        self.check_remote(base, head)
        commits = self.git("rev-list", "--max-count=251", base + ".." + head).splitlines()
        need(0 < len(commits) <= MAX_COMMITS, "history")
        for oid in commits:
            commit = oid.decode("ascii")
            scan(self.git("show", "-s", "--format=%B", commit))
            self.inspect_patch("diff-tree", "--root", "-m", "-r", "--no-commit-id", commit)
        return len(commits)

    def execute(self, *, dry=True):
        head = self.validate()
        changes = self.changes()
        count = len(changes)
        if dry:
            ref = self.git("rev-parse", "--verify", self.tracking_ref,
                           code="local_ref").strip().decode()
            return Result("dry_run", count, self.inspect_history(ref, head))
        try:
            upstream = self.remote()
        except Stop as exc:
            if str(exc) not in ("connection", "timeout"):
                raise
            upstream = None
        base = upstream or self.git("rev-parse", "--verify", self.tracking_ref,
                                    code="local_ref").strip().decode()
        pending = self.inspect_history(base, head)
        if count:
            need(self.head() == head and self.changes() == changes, "changed")
            paths = b"\0".join(changes) + b"\0"
            self.git("--literal-pathspecs", "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
                     data=paths, code="stage_failed")
            staged = set(self.git("diff", "--cached", "--name-only", "--no-renames",
                                  "-z").split(b"\0")) - {b""}
            need(staged == set(changes), "index_busy")
            self.inspect_patch("diff", "--cached")
            need(self.head() == head, "branch")
            self.git("commit", "-m", "Auto commit " +
                     datetime.now().astimezone().isoformat(timespec="seconds"), code="commit")
            head = self.head()
            pending = self.inspect_history(base, head)
        if upstream is None:
            raise Stop("connection")
        if not pending:
            return Result("up_to_date", count)
        need(self.validate() == head, "changed")
        self.git("push", "--no-force", "--recurse-submodules=no", "origin",
                 head + ":" + self.ref, code="push_failed", timeout=300)
        need(self.remote() == head, "verification")
        return Result("pushed", count, pending)
