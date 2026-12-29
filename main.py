#!/usr/bin/env python3
"""Local backup add-on for LangPlayer (plugin type "backup").

LangPlayer sends one JSON request on stdin and reads one JSON reply on
stdout, then this program exits -- nothing stays running and no memory is
used while you watch:

    {"action": "setup"}
    {"action": "status", "settings": {"folder": "", "keep": "5"}}
    {"action": "backup", "archivePath": "/path/to/archive.tar",
     "name": "langplayer-backup-20261230T000000Z.tar",
     "settings": {"folder": "", "keep": "5"}}
    {"action": "list", "settings": {"folder": "", "keep": "5"}}
    {"action": "download", "id": "langplayer-backup-....tar",
     "archivePath": "/path/to/restore.tar", "settings": {...}}
    {"action": "delete", "id": "langplayer-backup-....tar",
     "settings": {...}}
    {"action": "export", "archivePath": "/path/to/archive.tar",
     "path": "/chosen/by/the/user.tar", "settings": {...}}
    {"action": "import", "path": "/chosen/by/the/user.tar",
     "archivePath": "/path/to/restore.tar", "settings": {...}}

LangPlayer builds and reads the backup archive itself; this add-on only
stores and retrieves it. Backups live in the folder from this add-on's
own settings (declared in plugin.json, shown by LangPlayer under
Settings -> Add-ons -> Local backup, and passed as request "settings").
An empty folder means "~/LangPlayer Backups". After each backup only
the latest few backups are kept (5 by default, the "keep" setting);
older ones are deleted. Only files named "langplayer-backup-*.tar" in
that folder are ever listed, downloaded, deleted or pruned -- anything
else in the folder is left alone. Export/import copy one archive to or
from a file the user chose; LangPlayer only offers them while this
add-on is installed.

Replies: {"ok": true, ...} or, on failure,
{"ok": false, "error": "<plain-language text>", "message": "<same>"}.
The "message" copy is what LangPlayer's plugin runner shows the user.
"""

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone

# Only LangPlayer's own backup names are ever touched. The name is a
# bare file name: no folders, no "..", nothing that could point outside
# the backup folder.
BACKUP_NAME = re.compile(r"^langplayer-backup-[A-Za-z0-9][A-Za-z0-9._-]*\.tar$")

DEFAULT_FOLDER = "~/LangPlayer Backups"
DEFAULT_KEEP = 5
# The list reply is capped as a safety net, however many files there are.
LIST_LIMIT = 200


class BackupError(Exception):
    """A failure whose text is plain language and safe to show the user."""


def _settings(request):
    settings = request.get("settings")
    return settings if isinstance(settings, dict) else {}


def backup_folder(settings):
    folder = settings.get("folder")
    folder = folder.strip() if isinstance(folder, str) else ""
    return os.path.expanduser(folder or DEFAULT_FOLDER)


def keep_count(settings):
    try:
        keep = int(str(settings.get("keep", "")).strip())
    except (TypeError, ValueError):
        return DEFAULT_KEEP
    return keep if keep > 0 else DEFAULT_KEEP


def _check_name(name):
    if not isinstance(name, str) or not BACKUP_NAME.match(name) or ".." in name:
        raise BackupError("That is not a LangPlayer backup name.")
    return name


def _backup_path(settings, name):
    """The path of backup `name` inside the backup folder.

    The name is validated as a bare file name first, then the joined
    path is checked to really sit inside the folder, so a crafted id
    can never reach a file outside it.
    """
    _check_name(name)
    folder = os.path.realpath(backup_folder(settings))
    path = os.path.realpath(os.path.join(folder, name))
    if os.path.dirname(path) != folder:
        raise BackupError("That is not a LangPlayer backup name.")
    return path


def _copy_file(source, destination):
    """Copy source to destination, replacing it only once complete."""
    parent = os.path.dirname(os.path.abspath(destination))
    os.makedirs(parent, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=parent, prefix=".langplayer-backup-")
    try:
        with os.fdopen(fd, "wb") as out, open(source, "rb") as inp:
            shutil.copyfileobj(inp, out)
        os.replace(temp, destination)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    return os.path.getsize(destination)


def _require_archive(path):
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        raise BackupError("The backup archive could not be found.")
    return path


def _entries(settings):
    """Matching backup files in the folder, newest first."""
    folder = backup_folder(settings)
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    except OSError:
        raise BackupError("The backup folder could not be read.")
    entries = []
    for name in names:
        if not BACKUP_NAME.match(name) or ".." in name:
            continue
        path = os.path.join(folder, name)
        # Never follow a link out of the folder, and never treat a
        # folder that happens to carry a backup name as a backup.
        if os.path.islink(path) or not os.path.isfile(path):
            continue
        try:
            stat = os.stat(path)
        except OSError:
            continue
        entries.append((stat.st_mtime, name, stat.st_size))
    entries.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    return entries


def _prune(settings):
    """Keep only the latest few backups; touch nothing else."""
    keep = keep_count(settings)
    folder = backup_folder(settings)
    for _mtime, name, _size in _entries(settings)[keep:]:
        try:
            os.unlink(os.path.join(folder, name))
        except OSError:
            # A backup that cannot be deleted is left for next time;
            # the new backup is already safely stored.
            pass


def do_backup(request):
    settings = _settings(request)
    archive = _require_archive(request.get("archivePath"))
    name = _check_name(request.get("name"))
    folder = backup_folder(settings)
    try:
        os.makedirs(folder, exist_ok=True)
        destination = _backup_path(settings, name)
        size = _copy_file(archive, destination)
        # The copy is the newest backup, whatever the archive's own
        # timestamp says, so pruning and listing order stay right.
        os.utime(destination, None)
    except BackupError:
        raise
    except OSError:
        raise BackupError(
            "The backup could not be saved in the backup folder. "
            "Check the folder in Settings -> Add-ons -> Local backup."
        )
    _prune(settings)
    return {"ok": True, "id": name, "name": name, "size": size}


def do_list(request):
    settings = _settings(request)
    backups = [
        {
            "id": name,
            "name": name,
            "size": size,
            "when": datetime.fromtimestamp(mtime, timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for mtime, name, size in _entries(settings)[:LIST_LIMIT]
    ]
    return {"ok": True, "backups": backups}


def do_download(request):
    settings = _settings(request)
    source = _backup_path(settings, request.get("id"))
    archive = request.get("archivePath")
    if not isinstance(archive, str) or not archive:
        raise BackupError("The backup could not be downloaded.")
    if os.path.islink(source) or not os.path.isfile(source):
        raise BackupError("That backup could not be found.")
    try:
        _copy_file(source, archive)
    except OSError:
        raise BackupError("The backup could not be downloaded.")
    return {"ok": True}


def do_delete(request):
    settings = _settings(request)
    path = _backup_path(settings, request.get("id"))
    if os.path.islink(path) or not os.path.isfile(path):
        raise BackupError("That backup could not be found.")
    try:
        os.unlink(path)
    except OSError:
        raise BackupError("That backup could not be deleted.")
    return {"ok": True}


def do_export(request):
    archive = _require_archive(request.get("archivePath"))
    path = request.get("path")
    if not isinstance(path, str) or not path.strip():
        raise BackupError("Choose a file to export to.")
    path = os.path.expanduser(path.strip())
    if not path.endswith(".tar"):
        path += ".tar"
    try:
        size = _copy_file(archive, path)
    except OSError:
        raise BackupError("The backup could not be exported to that file.")
    return {"ok": True, "path": path, "size": size}


def do_import(request):
    source = request.get("path")
    if not isinstance(source, str) or not source.strip():
        raise BackupError("Choose a backup file to import.")
    source = os.path.expanduser(source.strip())
    if not os.path.isfile(source):
        raise BackupError("That backup file could not be found.")
    archive = request.get("archivePath")
    if not isinstance(archive, str) or not archive:
        raise BackupError("The backup could not be imported.")
    try:
        size = _copy_file(source, archive)
    except OSError:
        raise BackupError("The backup could not be imported.")
    return {"ok": True, "size": size}


def do_status(request):
    return {"ok": True, "label": backup_folder(_settings(request))}


ACTIONS = {
    "backup": do_backup,
    "list": do_list,
    "download": do_download,
    "delete": do_delete,
    "export": do_export,
    "import": do_import,
    "status": do_status,
}


def handle(request):
    if not isinstance(request, dict):
        raise BackupError("The Local backup add-on could not read that request.")
    action = request.get("action")
    if action == "setup":
        # Nothing to download or prepare; the folder is made on the
        # first backup.
        return {"ok": True}
    handler = ACTIONS.get(action)
    if handler is None:
        raise BackupError("The Local backup add-on could not do that.")
    return handler(request)


def _reply(payload):
    print(json.dumps(payload, ensure_ascii=False))


def _fail(message):
    # "error" is the contract field; "message" is the same plain text for
    # LangPlayer's plugin runner, which shows that field to the user.
    _reply({"ok": False, "error": message, "message": message})


def main():
    try:
        request = json.load(sys.stdin)
    except Exception:
        _fail("The Local backup add-on could not read that request.")
        return
    try:
        _reply(handle(request))
    except BackupError as exc:
        _fail(str(exc))
    except Exception:
        _fail("The Local backup add-on could not do that right now. Try again.")


if __name__ == "__main__":
    main()
