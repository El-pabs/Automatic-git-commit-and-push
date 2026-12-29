"""Optional Discord failure alerts with user-scoped Windows DPAPI storage."""
import ctypes as ct
from ctypes import wintypes as wt
import http.client
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parent
SECRET = ROOT / "state" / "discord.dpapi"
URL = re.compile(r"https://discord\.com(/api/webhooks/[0-9]{15,24}/[a-zA-Z0-9._-]{30,200})")
LABELS = {
    "excluded_commit": "A pending commit includes an excluded path",
    "connection": "Cannot reach origin",
    "push_failed": "Push failed",
    "verification": "Remote commit not confirmed",
    "timeout": "Operation timed out",
    "diverged": "Check remote history",
    "operation": "Git operation in progress",
    "index_busy": "Review staged changes",
    "secret": "Potential credential detected",
    "sensitive": "Potentially sensitive filename",
    "tracked_ignored": "A tracked file matches an ignore rule",
    "size": "File too large",
    "branch": "Unexpected branch",
    "remote_branch": "Remote branch not found",
    "destination": "Check origin",
    "commit": "Commit failed",
    "conflict": "Resolve Git conflicts",
    "changed": "Files changed during checks",
    "type": "Unsupported file type",
    "history": "Review pending commits",
    "link": "Check links and junctions",
}


class Blob(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("data", ct.POINTER(ct.c_ubyte))]


def dpapi(data, *, decrypt=False):
    """Use the current Windows account to protect the webhook."""
    buf = (ct.c_ubyte * len(data)).from_buffer_copy(data)
    source = Blob(len(data), buf)
    output = Blob()
    lib = ct.WinDLL("crypt32", use_last_error=True)
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    fn.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p,
                   ct.c_void_p, wt.DWORD, ct.POINTER(Blob)]
    fn.restype = wt.BOOL
    try:
        if not fn(ct.byref(source), None, None, None, None, 1, ct.byref(output)):
            raise OSError("DPAPI")
        try:
            return ct.string_at(output.data, output.length)
        finally:
            ct.memset(output.data, 0, output.length)
            free = ct.windll.kernel32.LocalFree
            free.argtypes = [ct.c_void_p]
            free.restype = ct.c_void_p
            free(output.data)
    finally:
        ct.memset(buf, 0, len(buf))


def atomic(path, data):
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, path)
    except OSError:
        Path(f.name).unlink(missing_ok=True)
        raise


def configure(url, path=SECRET):
    if not URL.fullmatch(url):
        raise ValueError("Format")
    raw = url.encode("ascii")
    protected = dpapi(raw)
    if dpapi(protected, decrypt=True) != raw:
        raise OSError("DPAPI verification")
    atomic(path, protected)


def send(code, count, path=SECRET):
    endpoint = dpapi(path.read_bytes(), decrypt=True).decode("ascii")
    match = URL.fullmatch(endpoint)
    if not match:
        raise ValueError("Destination")
    label = LABELS.get(code, "Check the local status")
    body = json.dumps({
        "content": f"Auto Commit · {count} consecutive failures. {label}. "
                   "Check the local log.",
        "allowed_mentions": {"parse": []},
    }).encode("utf-8")
    conn = http.client.HTTPSConnection("discord.com", timeout=10)
    try:
        conn.request("POST", match[1] + "?wait=true", body=body,
                     headers={"Content-Type": "application/json",
                              "User-Agent": "Automatic-Git-Commit/2.0"})
        if conn.getresponse().status not in (200, 204):
            raise OSError("Notification failed")
    finally:
        conn.close()


def dialog():
    import tkinter as tk
    from tkinter import messagebox, simpledialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        url = simpledialog.askstring("Auto Commit · Discord alerts",
                                     "Enter your Discord webhook URL.\n"
                                     "Windows protects it locally. No message will be sent.",
                                     show="*", parent=root)
        if not url:
            return
        try:
            configure(url.strip())
        except Exception:
            messagebox.showerror("Auto Commit", "Check the URL and local permissions.",
                                 parent=root)
        else:
            messagebox.showinfo("Auto Commit", "Webhook saved for this Windows account.",
                                parent=root)
    finally:
        root.destroy()


if __name__ == "__main__":
    dialog()
