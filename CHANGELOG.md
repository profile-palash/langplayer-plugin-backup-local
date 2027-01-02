# Changelog

## 1.0.2 - 2027-01-02

- Plain wording: the add-on name, settings labels and messages now use
  simple everyday words. No behaviour change.

## 1.0.1 - 2027-01-01

- Manifest-only update for LangPlayer's pluggable add-on core: this
  add-on now declares its category, capabilities, languages/hosts,
  sign-in needs, setup and settings schema version 2 in `plugin.json`.
  No behaviour change; it still works with LangPlayer 0.1.16.

## 1.0.0 - 2026-12-30

- First release: Local backup add-on for LangPlayer (plugin type
  `backup`). Stores LangPlayer backup archives in a folder on this
  computer (`~/LangPlayer Backups` unless changed in the add-on's
  settings), lists/restores/deletes them, and keeps only the latest
  few after each backup (Keep latest, 5 by default; 1/3/5/10/20).
- Export to file / Import from file, offered by LangPlayer only while
  this add-on is installed.
- Only `langplayer-backup-*.tar` files in the backup folder are ever
  touched; crafted names that would point outside the folder are
  refused.
