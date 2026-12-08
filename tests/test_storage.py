from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from app.core.paths import AppPaths
from app.core.settings import Settings, SettingsStore
from app.database.workspace import DEFAULT_CATEGORIES, SCHEMA_VERSION, WorkspaceError, initialize_workspace


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.paths = AppPaths(Path(directory.name) / "测试目录")
        self.paths.prepare()

    def test_settings_defaults_and_persistence(self):
        store = SettingsStore(self.paths.settings)
        self.assertEqual(store.load(), Settings())
        replacement = Settings(
            theme="dark", startup_page="notes", close_to_tray=False,
            pet_visible=False, pet_style="seal", pet_size=143, pet_opacity=80, pet_position=(-240, 305),
        )
        store.save(replacement)
        self.assertEqual(SettingsStore(self.paths.settings).load(), replacement)
        self.assertEqual(list(self.paths.settings.parent.iterdir()), [self.paths.settings])

    def test_settings_recover_from_invalid_fields_and_invalid_json(self):
        self.paths.settings.write_text(json.dumps({
            "theme": [], "startup_page": "notes", "close_to_tray": "false",
            "pet_position": [False, 0], "pet_size": 201, "pet_opacity": 5, "pet_style": ["unknown"],
        }), encoding="utf-8")
        store = SettingsStore(self.paths.settings)
        self.assertEqual(store.load(), Settings(startup_page="notes"))
        self.paths.settings.write_text("{", encoding="utf-8")
        self.assertEqual(store.load(), Settings())
        self.assertEqual(self.paths.settings.read_text(encoding="utf-8"), "{")

    def test_database_reopen_preserves_user_changes(self):
        initialize_workspace(self.paths.workspace)
        with closing(sqlite3.connect(self.paths.workspace)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (SCHEMA_VERSION,))
            actual = set(db.execute("SELECT module, name FROM categories"))
            expected = {(module, name) for module, names in DEFAULT_CATEGORIES.items() for name in names}
            self.assertEqual(actual, expected)
            db.execute("UPDATE categories SET name = ? WHERE name = ?", ("用户分类", "工作事项"))
        initialize_workspace(self.paths.workspace)
        with closing(sqlite3.connect(self.paths.workspace)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(db.execute(
                "SELECT name FROM categories WHERE name = ?", ("用户分类",)
            ).fetchone(), ("用户分类",))
        self.assertFalse((self.paths.workspace.parent / "vault.db").exists())

    def test_newer_schema_is_preserved(self):
        with closing(sqlite3.connect(self.paths.workspace)) as db, db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaises(WorkspaceError):
            initialize_workspace(self.paths.workspace)
        with closing(sqlite3.connect(self.paths.workspace)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (99,))

    def test_corrupt_database_is_not_overwritten(self):
        damaged = b"invalid database file"
        self.paths.workspace.write_bytes(damaged)
        with self.assertRaises(sqlite3.Error):
            initialize_workspace(self.paths.workspace)
        self.assertEqual(self.paths.workspace.read_bytes(), damaged)
