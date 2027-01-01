# Local backup — LangPlayer add-on

Back up your saved words in
[LangPlayer](https://github.com/profile-palash/langplayer-desktop) to a
folder on this computer, and export or import a backup file. LangPlayer
makes and reads the backup archive itself; this add-on only stores and
retrieves it, so backup storage can be fixed or changed by updating
this add-on alone, without waiting for a LangPlayer update.

Install it in LangPlayer under **Settings → Add-ons**. Backup buttons,
and **Export to file / Import from file**, appear only while this
add-on is installed. Its own settings appear under its Add-ons row:
the backup folder (empty means `~/LangPlayer Backups`) and **Keep
latest** — after a new backup, older local backups beyond that number
are deleted (5 by default; choose 1, 3, 5, 10 or 20).

**In plain words:** backups stay on this computer, in the folder you
chose. Nothing is sent online. Only files named
`langplayer-backup-*.tar` in that folder are ever listed, restored,
deleted or cleaned up — anything else you keep in the folder is left
alone.

## How LangPlayer talks to it

One JSON request on stdin, one JSON reply on stdout, then the add-on
exits — nothing stays running and no memory is used while you watch.

```json
{"action": "setup"}
{"action": "status", "settings": {"folder": "", "keep": "5"}}
{"action": "backup", "archivePath": "/path/to/archive.tar",
 "name": "langplayer-backup-20261230T000000Z.tar",
 "settings": {"folder": "", "keep": "5"}}
{"action": "list", "settings": {"folder": "", "keep": "5"}}
{"action": "download", "id": "langplayer-backup-....tar",
 "archivePath": "/path/to/restore.tar", "settings": {...}}
{"action": "delete", "id": "langplayer-backup-....tar", "settings": {...}}
{"action": "export", "archivePath": "/path/to/archive.tar",
 "path": "/chosen/by/the/user.tar", "settings": {...}}
{"action": "import", "path": "/chosen/by/the/user.tar",
 "archivePath": "/path/to/restore.tar", "settings": {...}}
```

`settings` holds this add-on's own settings, declared in `plugin.json`,
shown and stored by LangPlayer on your computer, and passed only to
this add-on. A backup's `id` is its file name. `list` answers newest
first, at most 200 entries: `{"ok": true, "backups": [{"id", "name",
"size", "when"}]}`. `backup` answers `{"ok": true, "id", "name",
"size"}` after storing the archive and deleting older backups beyond
the Keep latest number. `export` adds `.tar` when the chosen file name
has none, and answers `{"ok": true, "path", "size"}`; `import` answers
`{"ok": true, "size"}`. `status` answers `{"ok": true, "label"}` with
the backup folder. Setup downloads nothing and creates nothing:
`{"action": "setup"}` simply replies `{"ok": true}`; the folder is made
on the first backup.

On failure it replies `{"ok": false, "error": "<plain-language text>",
"message": "<same text>"}` and LangPlayer shows that plain text. A
backup id that is not a plain `langplayer-backup-*.tar` file name —
including anything with folders or `..` in it — is refused, so this
add-on can never reach a file outside the backup folder.

## Development

```sh
python3 -m unittest test_plugin -v   # temp folders only
echo '{"action":"status","settings":{"folder":"","keep":"5"}}' | python3 main.py
python3 make_release.py              # release zip + latest.json
```

## Licence

MIT — see `LICENSE`.

## Add-on contract

`plugin.json` declares this add-on's category, capabilities,
languages/hosts, sign-in needs, setup and settings schema version 2
for LangPlayer's pluggable add-on core. The older fields stay, so
LangPlayer 0.1.16 keeps working with it.
