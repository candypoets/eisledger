"""Runner/session privilege separation inside the agent container.

runtime.py starts the container as root with only CAP_SETUID and CAP_SETGID (no
DAC override, no-new-privileges). enter_runner() runs first: it checks that each
mounted secret is private, reads a root-owned Jev key while it still can, then
becomes the runner (uid/gid 10001) but keeps saved uid 0. Its effective
capability set is then empty; the permitted set survives only so that a forked
child can switch to the session user right before exec (become_session). A
session ends with every uid and gid = 10003, no supplementary groups and no
capabilities. Any other program the runner execs drops to plain 10001, because
exec copies the effective uid into the saved uid.

The secrets (odoo.json: owner 10001, mode 0400; the Jev key: a runner-only
copy, mode 0600) are therefore unreadable by a session. The session writes only
in folders the runner shares with the session group (results/, attachments/,
sessions/<round>/, the private CODEX_HOME); those folders are setgid + sticky,
so a session cannot remove or replace a runner-owned file (prd.json,
progress.json and run.json are in the unshared job folder; locked results are
runner-owned copies, results/.locked/ is not group-writable).

Outside such a container (tests, local runs) nothing changes: active() is False
and sessions run as the caller, unless EISLEDGER_SESSION_ISOLATION=required.
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable, MutableMapping

ROOT_UID = 0
RUNNER_UID = RUNNER_GID = 10001
# Not 10002: on the host that is the vault user and the vault reader group,
# which reads published tenant archives. Session files must not belong to it.
SESSION_UID = SESSION_GID = 10003
RUNNER_HOME = '/home/eisledger'
ISOLATION_ENV = 'EISLEDGER_SESSION_ISOLATION'
JEV_KEY_ENV = 'EISLEDGER_JEV_KEY_FILE'
SECRET_ENVS = ('EISLEDGER_ODOO_SECRET', JEV_KEY_ENV)
SHARED_DIR_MODE = 0o3775     # setgid + sticky; group (session) may add files
PRIVATE_HOME_MODE = 0o2770   # CODEX_HOME: runner and session only, no sticky
SESSION_UMASK = 0o007        # session files stay readable by the runner's group

_active = False


def active() -> bool:
    """True once enter_runner() has separated the runner from the sessions."""
    return _active


def _require_private(name: str, path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return   # its consumer reports the missing file
    if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
            or info.st_uid not in (ROOT_UID, RUNNER_UID)):
        raise RuntimeError(f'{name} must be a private regular file (mode 0400 or 0600) owned by '
                           'root or the runner; a session could otherwise read it')


def _read_root_key(path: Path) -> bytes | None:
    """Read a root-owned key while still root (no DAC override: only the owner can)."""
    try:
        info = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != ROOT_UID:
        return None
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        return stream.read()


def enter_runner(environ: MutableMapping[str, str] | None = None) -> bool:
    """Become the runner; returns True when sessions will run as the session user."""
    global _active
    environ = os.environ if environ is None else environ
    if os.geteuid() != 0:
        if environ.get(ISOLATION_ENV) == 'required':
            raise RuntimeError('Session isolation is required but the agent did not start as root '
                               'with CAP_SETUID and CAP_SETGID')
        return False
    for name in SECRET_ENVS:
        value = environ.get(name, '').strip()
        if value:
            _require_private(name, Path(value))
    key_path = environ.get(JEV_KEY_ENV, '').strip()
    key = _read_root_key(Path(key_path)) if key_path else None
    os.setgroups([SESSION_GID])          # lets the runner hand folders to the session group
    os.setresgid(RUNNER_GID, RUNNER_GID, RUNNER_GID)
    os.setresuid(RUNNER_UID, RUNNER_UID, 0)
    os.umask(0o022)
    environ['HOME'] = RUNNER_HOME
    if key is not None:
        folder = tempfile.mkdtemp(prefix='eisledger-runner-')   # 0700, runner only
        copy = os.path.join(folder, 'jev.key')
        descriptor = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(key)
        environ[JEV_KEY_ENV] = copy
    _active = True
    return True


def become_session() -> None:
    """preexec_fn: in the forked child, drop for good to the session user."""
    os.seteuid(0)                      # allowed: saved uid 0; restores CAP_SETUID/SETGID
    os.setgroups([])
    os.setresgid(SESSION_GID, SESSION_GID, SESSION_GID)
    os.setresuid(SESSION_UID, SESSION_UID, SESSION_UID)   # clears every capability
    os.umask(SESSION_UMASK)


def session_preexec():
    return become_session if _active else None


def share_dir(path: Path, mode: int = SHARED_DIR_MODE) -> None:
    """Hand a runner-owned folder to the session group (no-op without isolation)."""
    if not _active:
        return
    os.chown(path, -1, SESSION_GID)
    os.chmod(path, mode)


_AFTER = r'''
import os, signal, stat, sys
try:
    os.kill(-1, signal.SIGKILL)   # every other session process; never the runner
except ProcessLookupError:
    pass
me = os.getuid()
def share(path):
    try:
        info = os.lstat(path)
    except OSError:
        return
    if info.st_uid == me and not stat.S_ISLNK(info.st_mode):
        extra = 0o050 if stat.S_ISDIR(info.st_mode) else 0o040
        try:
            os.chmod(path, stat.S_IMODE(info.st_mode) | extra)
        except OSError:
            pass
for root in sys.argv[1:]:
    for folder, dirs, files in os.walk(root):
        for name in dirs + files:
            share(os.path.join(folder, name))
'''

_REMOVE = r'''
import os, shutil, sys
for root in sys.argv[1:]:
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.unlink(path)
            except OSError:
                pass
'''


def _as_session(code: str, paths: Iterable[Path]) -> None:
    subprocess.run([sys.executable, '-I', '-c', code, *[str(p) for p in paths]],
                   preexec_fn=become_session, env={'PATH': os.environ.get('PATH', '/usr/bin:/bin')},
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)


def end_session(paths: Iterable[Path]) -> None:
    """After a session: kill whatever it left running, make its files group-readable."""
    if _active:
        _as_session(_AFTER, [p for p in paths if Path(p).is_dir()])


def empty_as_session(path: Path) -> None:
    """Remove a shared folder's contents, including session-owned private subfolders."""
    if _active and Path(path).is_dir():
        _as_session(_REMOVE, [path])


def sanitize(folder: Path) -> list[str]:
    """Remove links, hard links and special files a session left in a folder the
    runner reads (it would otherwise follow them with the runner's rights)."""
    removed = []
    folder = Path(folder)
    if not folder.is_dir():
        return removed
    with os.scandir(folder) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                continue
            if stat.S_ISREG(info.st_mode) and (info.st_nlink == 1 or info.st_uid == os.geteuid()):
                continue
            os.unlink(entry.path)
            removed.append(entry.name)
    return removed


def write_owned(path: Path, data: bytes, mode: int) -> None:
    """Atomically put a runner-owned file at path, replacing whatever a session left."""
    path = Path(path)
    descriptor, name = tempfile.mkstemp(prefix=f'.{path.name}-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
