# Changelog

## 1.0.0 (prepared, not yet released)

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
