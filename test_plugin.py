#!/usr/bin/env python3
"""Unit tests for the Local backup add-on. Temp folders only."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import main as plugin

HERE = os.path.dirname(os.path.abspath(__file__))


def backup_name(index):
    return "langplayer-backup-20260101T%06dZ.tar" % index


class LocalBackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = os.path.join(self.tmp.name, "backups")
        self.archive = os.path.join(self.tmp.name, "archive.tar")
        with open(self.archive, "wb") as fh:
            fh.write(b"archive-bytes")

    def settings(self, **extra):
        settings = {"folder": self.folder, "keep": "5"}
        settings.update(extra)
        return settings

    def write_backup(self, index, mtime, content=b"x"):
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, backup_name(index))
        with open(path, "wb") as fh:
            fh.write(content)
        os.utime(path, (mtime, mtime))
        return path

    def test_roundtrip_backup_list_download_delete(self):
        reply = plugin.handle(
            {
                "action": "backup",
                "archivePath": self.archive,
                "name": backup_name(1),
                "settings": self.settings(),
            }
        )
        self.assertEqual(
            reply,
            {
                "ok": True,
                "id": backup_name(1),
                "name": backup_name(1),
                "size": len(b"archive-bytes"),
            },
        )
        listing = plugin.handle({"action": "list", "settings": self.settings()})
        self.assertTrue(listing["ok"])
        self.assertEqual(len(listing["backups"]), 1)
        entry = listing["backups"][0]
        self.assertEqual(entry["id"], backup_name(1))
        self.assertEqual(entry["name"], backup_name(1))
        self.assertEqual(entry["size"], len(b"archive-bytes"))
        self.assertTrue(entry["when"].endswith("Z"))

        restored = os.path.join(self.tmp.name, "restore.tar")
        reply = plugin.handle(
            {
                "action": "download",
                "id": backup_name(1),
                "archivePath": restored,
                "settings": self.settings(),
            }
        )
        self.assertEqual(reply, {"ok": True})
        with open(restored, "rb") as fh:
            self.assertEqual(fh.read(), b"archive-bytes")

        reply = plugin.handle(
            {"action": "delete", "id": backup_name(1), "settings": self.settings()}
        )
        self.assertEqual(reply, {"ok": True})
        listing = plugin.handle({"action": "list", "settings": self.settings()})
        self.assertEqual(listing["backups"], [])

    def test_status_and_setup(self):
        self.assertEqual(plugin.handle({"action": "setup"}), {"ok": True})
        reply = plugin.handle({"action": "status", "settings": self.settings()})
        self.assertEqual(reply, {"ok": True, "label": self.folder})

    def test_default_folder_is_home_langplayer_backups(self):
        with mock.patch.dict(os.environ, {"HOME": self.tmp.name}):
            self.assertEqual(
                plugin.backup_folder({}),
                os.path.join(self.tmp.name, "LangPlayer Backups"),
            )
            self.assertEqual(
                plugin.backup_folder({"folder": "~/elsewhere"}),
                os.path.join(self.tmp.name, "elsewhere"),
            )

    def test_prune_keeps_latest_five_by_default(self):
        # Eight older backups, then a new one: only the latest five
        # stay, and files that are not LangPlayer backups are untouched.
        for index in range(8):
            self.write_backup(index, 1000 + index)
        keep_me = os.path.join(self.folder, "notes.txt")
        with open(keep_me, "w") as fh:
            fh.write("mine")
        other_tar = os.path.join(self.folder, "holiday.tar")
        with open(other_tar, "wb") as fh:
            fh.write(b"mine")
        os.makedirs(os.path.join(self.folder, backup_name(99)))

        reply = plugin.handle(
            {
                "action": "backup",
                "archivePath": self.archive,
                "name": backup_name(100),
                "settings": {"folder": self.folder},
            }
        )
        self.assertTrue(reply["ok"])
        names = sorted(os.listdir(self.folder))
        backups = [n for n in names if n.startswith("langplayer-backup-")]
        # Five backup files plus the folder that carries a backup name.
        self.assertEqual(len(backups), 6)
        for index in (0, 1, 2, 3):
            self.assertNotIn(backup_name(index), names)
        for index in (4, 5, 6, 7, 100):
            self.assertIn(backup_name(index), names)
        self.assertIn("notes.txt", names)
        self.assertIn("holiday.tar", names)

    def test_prune_honours_keep_setting(self):
        for index in range(4):
            self.write_backup(index, 1000 + index)
        plugin.handle(
            {
                "action": "backup",
                "archivePath": self.archive,
                "name": backup_name(100),
                "settings": self.settings(keep="3"),
            }
        )
        names = os.listdir(self.folder)
        self.assertEqual(len(names), 3)
        self.assertIn(backup_name(100), names)

    def test_list_caps_at_200_newest_first(self):
        for index in range(205):
            self.write_backup(index, 1000 + index)
        listing = plugin.handle({"action": "list", "settings": self.settings()})
        self.assertEqual(len(listing["backups"]), 200)
        self.assertEqual(listing["backups"][0]["id"], backup_name(204))
        self.assertEqual(listing["backups"][-1]["id"], backup_name(5))

    def test_export_and_import(self):
        target = os.path.join(self.tmp.name, "chosen", "my-backup")
        reply = plugin.handle(
            {
                "action": "export",
                "archivePath": self.archive,
                "path": target,
                "settings": self.settings(),
            }
        )
        # ".tar" is added when the chosen name has none, as before.
        self.assertEqual(reply["path"], target + ".tar")
        self.assertEqual(reply["size"], len(b"archive-bytes"))

        restored = os.path.join(self.tmp.name, "imported.tar")
        reply = plugin.handle(
            {
                "action": "import",
                "path": target + ".tar",
                "archivePath": restored,
                "settings": self.settings(),
            }
        )
        self.assertEqual(reply, {"ok": True, "size": len(b"archive-bytes")})
        with open(restored, "rb") as fh:
            self.assertEqual(fh.read(), b"archive-bytes")

    def test_traversal_and_foreign_names_rejected(self):
        outside = os.path.join(self.tmp.name, "outside.tar")
        with open(outside, "wb") as fh:
            fh.write(b"secret")
        bad_ids = [
            "../outside.tar",
            "langplayer-backup-../../outside.tar",
            "/etc/passwd",
            "outside.tar",
            "langplayer-backup-x.txt",
            "",
            None,
        ]
        for bad in bad_ids:
            with self.assertRaises(plugin.BackupError, msg=repr(bad)):
                plugin.handle(
                    {
                        "action": "download",
                        "id": bad,
                        "archivePath": os.path.join(self.tmp.name, "r.tar"),
                        "settings": self.settings(),
                    }
                )
            with self.assertRaises(plugin.BackupError, msg=repr(bad)):
                plugin.handle(
                    {"action": "delete", "id": bad, "settings": self.settings()}
                )
        with self.assertRaises(plugin.BackupError):
            plugin.handle(
                {
                    "action": "backup",
                    "archivePath": self.archive,
                    "name": "../langplayer-backup-1.tar",
                    "settings": self.settings(),
                }
            )
        with open(outside, "rb") as fh:
            self.assertEqual(fh.read(), b"secret")

    def test_symlink_backup_is_not_followed(self):
        os.makedirs(self.folder)
        outside = os.path.join(self.tmp.name, "outside.tar")
        with open(outside, "wb") as fh:
            fh.write(b"secret")
        os.symlink(outside, os.path.join(self.folder, backup_name(1)))
        listing = plugin.handle({"action": "list", "settings": self.settings()})
        self.assertEqual(listing["backups"], [])
        with self.assertRaises(plugin.BackupError):
            plugin.handle(
                {
                    "action": "download",
                    "id": backup_name(1),
                    "archivePath": os.path.join(self.tmp.name, "r.tar"),
                    "settings": self.settings(),
                }
            )

    def test_missing_things_fail_plainly(self):
        with self.assertRaises(plugin.BackupError):
            plugin.handle(
                {
                    "action": "backup",
                    "archivePath": os.path.join(self.tmp.name, "nope.tar"),
                    "name": backup_name(1),
                    "settings": self.settings(),
                }
            )
        # Listing a folder that does not exist yet is simply empty.
        listing = plugin.handle({"action": "list", "settings": self.settings()})
        self.assertEqual(listing, {"ok": True, "backups": []})

    def test_stdin_stdout_contract(self):
        request = {
            "action": "backup",
            "archivePath": self.archive,
            "name": backup_name(7),
            "settings": self.settings(),
        }
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "main.py")],
            input=json.dumps(request),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        reply = json.loads(proc.stdout)
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["id"], backup_name(7))

        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "main.py")],
            input=json.dumps({"action": "delete", "id": "../x.tar",
                              "settings": self.settings()}),
            capture_output=True,
            text=True,
            timeout=30,
        )
        reply = json.loads(proc.stdout)
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["error"], reply["message"])


class ManifestTest(unittest.TestCase):
    def test_manifest(self):
        with open(os.path.join(HERE, "plugin.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["id"], "org.langplayer.backup.local")
        self.assertEqual(manifest["name"], "Local backup")
        self.assertEqual(manifest["type"], "backup")
        self.assertEqual(manifest["hosts"], [])
        self.assertEqual(manifest["permissions"], [])
        self.assertIs(manifest["fileExport"], True)
        settings = {field["key"]: field for field in manifest["settings"]}
        self.assertEqual(settings["folder"]["type"], "text")
        self.assertEqual(settings["folder"]["default"], "")
        self.assertEqual(settings["keep"]["type"], "choice")
        self.assertEqual(settings["keep"]["label"], "Keep latest")
        self.assertEqual(settings["keep"]["default"], "5")
        self.assertEqual(
            [option["value"] for option in settings["keep"]["options"]],
            ["1", "3", "5", "10", "20"],
        )


if __name__ == "__main__":
    unittest.main()
