from datetime import date
from pathlib import Path
from os import urandom
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from app.security.vault_records import VaultError, expired_unreported, new_record_id, strong_password
from app.security.vault_store import MAGIC, NONCE_SIZE, SALT_SIZE, VaultStore, _derive, _seal


OLD = "test-only guardian 21"
NEW = "another fake phrase 42"
FAKE_SECRET = "fake-credential-for-vault-tests"


def record(**updates):
    base = {
        "title": "虚构账号", "kind": "account",
        "fields": {"user": "example-user-only", "password": FAKE_SECRET, "url": "https://example.com"},
        "category": "样例分类", "tags": ["虚构标签"], "favorite": True, "pinned": True, "notified": "",
    }
    return {**base, **updates}


class VaultStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        data = root / "data"
        backups = root / "backups"
        data.mkdir()
        backups.mkdir()
        self.store = VaultStore(data / "vault.db", backups)

    def test_uninitialized_then_encrypted_save_and_unlock(self):
        with self.assertRaises(VaultError):
            self.store.initialize("short")
        self.assertFalse(self.store.available())
        session = self.store.initialize(OLD)
        initial = session.envelope
        identifier = new_record_id()
        self.store.save(session, {"types": {}, "records": {identifier: record()}})
        raw = self.store.path.read_bytes()
        for text in (OLD, FAKE_SECRET, "example-user-only", "虚构账号", "样例分类", "虚构标签", "https://example.com"):
            self.assertNotIn(text.encode("utf-8"), raw)
        offset = len(MAGIC) + SALT_SIZE
        self.assertNotEqual(initial[offset:offset + NONCE_SIZE], session.envelope[offset:offset + NONCE_SIZE])
        with self.assertRaises(VaultError):
            self.store.unlock("wrong master")
        self.assertEqual(self.store.unlock(OLD).data["records"][identifier], record())
        session.forget()
        self.assertEqual(session.key, b"")
        self.assertEqual(session.data, {})
        with self.assertRaisesRegex(VaultError, "先解锁"):
            self.store.save(session, {"types": {}, "records": {}})

    def test_rotation_conflict_and_verified_restore(self):
        first = self.store.initialize(OLD)
        identifier = new_record_id()
        self.store.save(first, {"types": {}, "records": {identifier: record()}})
        stale = self.store.unlock(OLD)
        backup = self.store.backups / "test.dfvault"
        self.store.export(first.envelope, backup)
        self.assertNotIn(FAKE_SECRET.encode(), backup.read_bytes())
        self.store.change_password(first.envelope, OLD, NEW)
        with self.assertRaises(VaultError):
            self.store.unlock(OLD)
        with self.assertRaisesRegex(VaultError, "其他窗口"):
            self.store.save(stale, {"types": {}, "records": {}})
        current = self.store.unlock(NEW).envelope
        corrupted = self.store.backups / "invalid.dfvault"
        data = bytearray(backup.read_bytes())
        data[-1] ^= 1
        corrupted.write_bytes(data)
        for path, password in ((corrupted, OLD), (backup, "wrong backup password")):
            with self.assertRaises(VaultError):
                self.store.restore(path, password)
            self.assertEqual(self.store.encrypted(), current)
        with patch("app.security.vault_store._atomic_write", side_effect=OSError):
            with self.assertRaises(OSError):
                self.store.restore(backup, OLD)
        self.assertEqual(self.store.encrypted(), current)
        recovery = self.store.restore(backup, OLD)
        self.assertEqual(recovery.read_bytes(), current)
        self.assertEqual(self.store.unlock(OLD).data["records"][identifier], record())
        self.store.restore(recovery, NEW)
        self.assertEqual(self.store.unlock(NEW).data["records"][identifier], record())

    def test_device_pin_requires_a_long_master_and_never_unlocks_export(self):
        pin = "0427"
        with self.assertRaises(VaultError):
            self.store.initialize(pin)
        session = self.store.initialize(OLD)
        identifier = new_record_id()
        self.store.save(session, {"types": {}, "records": {identifier: record()}})
        old_envelope = session.envelope
        with self.assertRaises(VaultError):
            self.store.set_local_pin(old_envelope, "wrong master", pin)
        with self.assertRaises(VaultError):
            self.store.set_local_pin(old_envelope, OLD, "0A27")
        self.assertEqual(self.store.encrypted(), old_envelope)
        self.store.set_local_pin(old_envelope, OLD, pin)
        self.assertEqual(self.store.unlock_local(pin).data["records"][identifier], record())
        self.assertEqual(self.store.encrypted(), old_envelope)
        with self.assertRaises(VaultError):
            self.store.unlock_local("9317")
        with self.assertRaises(VaultError):
            self.store.unlock(pin)
        backup = self.store.backups / "fallback.dfvault"
        self.store.export(old_envelope, backup)
        with self.assertRaises(VaultError):
            self.store.restore(backup, pin)
        self.store.restore(backup, OLD)
        self.assertFalse(self.store.has_local_pin())
        self.assertEqual(self.store.unlock(OLD).data["records"][identifier], record())

    def test_legacy_four_digit_master_can_still_unlock_then_migrate(self):
        pin = "0427"
        salt = urandom(SALT_SIZE)
        blob = _seal(_derive(pin, salt), salt, {"types": {}, "records": {}})
        self.store._replace(None, blob)
        self.assertEqual(self.store.unlock(pin).data["records"], {})
        with self.assertRaisesRegex(VaultError, "旧式四位"):
            self.store.set_local_pin(blob, pin, "6042")
        with self.assertRaises(VaultError):
            self.store.change_password(blob, pin, "6042")
        self.store.change_password(blob, pin, NEW)
        self.assertEqual(self.store.unlock(NEW).data["records"], {})

    def test_custom_types_expiry_and_strong_password(self):
        session = self.store.initialize(OLD)
        type_id, field_id, record_id, due = (new_record_id() for _ in range(4))
        payload = {
            "types": {type_id: {"title": "虚构类型", "fields": [{"key": field_id, "title": "第二口令", "style": "secret"}]}},
            "records": {
                record_id: record(kind=type_id, fields={field_id: FAKE_SECRET}),
                due: record(kind="subscription", fields={"expires": "2026-12-08", "remind": "yes"}),
            },
        }
        self.store.save(session, payload)
        loaded = self.store.unlock(OLD).data
        self.assertEqual(loaded, payload)
        self.assertEqual(expired_unreported(loaded, date(2026, 12, 8)), [(due, "2026-12-08")])
        loaded["records"][due]["notified"] = "2026-12-08"
        self.assertFalse(expired_unreported(loaded, date(2026, 12, 9)))
        password = strong_password()
        self.assertEqual(len(password), 24)
        for character_class in (str.islower, str.isupper, str.isdigit, lambda c: not c.isalnum()):
            self.assertTrue(any(character_class(char) for char in password))

    def test_export_cannot_overwrite_workspace(self):
        session = self.store.initialize(OLD)
        ordinary = self.store.path.parent / "workspace.dfvault"
        ordinary.write_bytes(b"local test data")
        with self.assertRaises(VaultError):
            self.store.export(session.envelope, ordinary)
        self.assertEqual(ordinary.read_bytes(), b"local test data")
