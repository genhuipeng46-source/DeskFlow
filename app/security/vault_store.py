from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3

import pywintypes
import win32crypt
from tempfile import NamedTemporaryFile
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from app.security.vault_records import VaultError, empty_vault, validate_state


# This format version fixes the KDF parameters and identifies the authenticated header.
MAGIC = b"DeskFlowVault\x00\x01"
SALT_SIZE = 16
NONCE_SIZE = 12
MAX_DATA = 8 * 1024 * 1024
MAX_BLOB = MAX_DATA + len(MAGIC) + SALT_SIZE + NONCE_SIZE + 16
PIN_MAGIC = b"DeskFlowDevicePin\x00\x01"
DPAPI_NO_PROMPTS = 0x1


@dataclass(repr=False)
class OpenVault:
    key: bytes = field(repr=False)
    envelope: bytes = field(repr=False)
    data: dict = field(repr=False)

    def forget(self):
        self.key = b""
        self.data.clear()


def require_password(password):
    if not 12 <= len(password) <= 256:
        raise VaultError("主密码长度需要为 12–256 个字符。")


def require_pin(pin):
    if len(pin) != 4 or not pin.isascii() or not pin.isdigit():
        raise VaultError("本机 PIN 需要为四位数字。")


def _derive(password, salt):
    if not 1 <= len(password) <= 256:
        raise VaultError("请输入有效的主密码。")
    return Argon2id(salt=salt, length=32, iterations=3, lanes=4, memory_cost=65_536).derive(password.encode("utf-8"))


def _parse(blob):
    limit = len(MAGIC) + SALT_SIZE + NONCE_SIZE
    if not isinstance(blob, bytes) or not limit + 16 <= len(blob) <= MAX_BLOB or not blob.startswith(MAGIC):
        raise VaultError("保险库格式无效或版本不受支持。")
    aad = blob[:len(MAGIC) + SALT_SIZE]
    salt = aad[len(MAGIC):]
    nonce = blob[len(aad):limit]
    return aad, salt, nonce, blob[limit:]


def _seal(key, salt, records, previous_nonce=None):
    try:
        plaintext = json.dumps(validate_state(records), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (ValueError, UnicodeError, TypeError, RecursionError) as error:
        raise VaultError("保险库包含无法保存的文本。") from error
    if len(plaintext) > MAX_DATA:
        raise VaultError("保险库已达到 8 MiB 的内容上限。")
    aad = MAGIC + salt
    nonce = os.urandom(NONCE_SIZE)
    while nonce == previous_nonce:
        nonce = os.urandom(NONCE_SIZE)
    return aad + nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def _unlock(blob, password):
    _, salt, _, _ = _parse(blob)
    return _open_with_key(blob, _derive(password, salt))


def _open_with_key(blob, key):
    aad, _, nonce, ciphertext = _parse(blob)
    try:
        plain = AESGCM(key).decrypt(nonce, ciphertext, aad)
        records = validate_state(json.loads(plain))
    except InvalidTag as error:
        raise VaultError("主密码不正确，或保险库内容已损坏。") from error
    except (ValueError, UnicodeError, TypeError, RecursionError, OverflowError) as error:
        raise VaultError("保险库内容已损坏。") from error
    return OpenVault(key, blob, records)


def _fresh(password, state):
    require_password(password)
    salt = os.urandom(SALT_SIZE)
    key = _derive(password, salt)
    return OpenVault(key, _seal(key, salt, state), state)


@contextmanager
def _connect(path, *, readonly=False):
    resource = path.resolve().as_uri() + ("?mode=ro" if readonly else "?mode=rwc")
    connection = sqlite3.connect(resource, uri=True, timeout=0.35)
    try:
        connection.execute("PRAGMA trusted_schema=OFF")
        with connection:
            yield connection
    finally:
        connection.close()


def _current(db):
    if db.execute("PRAGMA user_version").fetchone() != (1,):
        raise VaultError("保险库数据库版本不受支持。")
    row = db.execute("SELECT envelope FROM vault_payload WHERE id=1").fetchone()
    if row is None:
        raise VaultError("无法读取保险库数据。")
    return row[0]


def _atomic_write(path, payload):
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class VaultStore:
    def __init__(self, path: Path, backups: Path):
        self.path = path
        self.backups = backups
        self.pin_file = path.with_suffix(".device-pin")

    def available(self):
        try:
            return self.path.stat().st_size > 0
        except FileNotFoundError:
            return False
        except OSError:
            return True

    def encrypted(self):
        if not self.available():
            return None
        with _connect(self.path, readonly=True) as db:
            return _current(db)

    def _replace(self, expected, replacement, *, recover=False):
        with _connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if expected is None and version == 0:
                db.execute(
                    "CREATE TABLE vault_payload (id INTEGER PRIMARY KEY CHECK(id=1), envelope BLOB NOT NULL)"
                )
                db.execute("INSERT INTO vault_payload(id,envelope) VALUES (1,?)", (replacement,))
                db.execute("PRAGMA user_version=1")
                return None
            actual = _current(db)
            if actual != expected:
                raise VaultError("保险库已被其他窗口修改，请重新解锁后再操作。")
            saved = None
            if recover:
                name = f"保险库恢复点-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.dfvault"
                saved = self.backups / name
                _parse(actual)
                _atomic_write(saved, actual)
            db.execute("UPDATE vault_payload SET envelope=? WHERE id=1", (replacement,))
            return saved

    def initialize(self, password):
        if self.available():
            raise VaultError("保险库已存在，请解锁。")
        session = _fresh(password, empty_vault())
        self._replace(None, session.envelope)
        return session

    def unlock(self, password):
        blob = self.encrypted()
        if blob is None:
            raise VaultError("请先初始化保险库。")
        return _unlock(blob, password)

    def save(self, session, data):
        if not session.key:
            raise VaultError("请先解锁保险库。")
        _, salt, nonce, _ = _parse(session.envelope)
        replacement = _seal(session.key, salt, data, nonce)
        self._replace(session.envelope, replacement)
        session.envelope = replacement
        session.data = data

    def change_password(self, expected, old, new):
        if self.encrypted() != expected:
            raise VaultError("保险库已被其他窗口修改，请重新解锁后再操作。")
        state = _unlock(expected, old)
        try:
            replacement = _fresh(new, state.data)
            try:
                self._replace(expected, replacement.envelope)
                self._remove_pin_after_change()
            finally:
                replacement.forget()
        finally:
            state.forget()

    def has_local_pin(self):
        return self.pin_file.is_file()

    def set_local_pin(self, expected, master, pin):
        require_pin(pin)
        if self.encrypted() != expected:
            raise VaultError("保险库已变化，请重新解锁。")
        session = _unlock(expected, master)
        try:
            if len(master) < 12:
                raise VaultError("请先把旧式四位主密码改为至少 12 个字符，再设置本机 PIN。")
            _, vault_salt, _, _ = _parse(expected)
            salt = os.urandom(SALT_SIZE)
            entropy = _derive(pin, salt)
            protected = win32crypt.CryptProtectData(
                session.key, "DeskFlow device unlock", entropy, None, None, DPAPI_NO_PROMPTS,
            )
            if self.encrypted() != expected:
                raise VaultError("保险库已变化，请重新解锁。")
            _atomic_write(self.pin_file, PIN_MAGIC + vault_salt + salt + protected)
        except pywintypes.error as error:
            raise VaultError("Windows 无法保护此设备的解锁信息。") from error
        finally:
            session.forget()

    def unlock_local(self, pin):
        require_pin(pin)
        if not self.has_local_pin():
            raise VaultError("此设备还未设置本机 PIN。")
        blob = self.encrypted()
        if blob is None:
            raise VaultError("请先初始化保险库。")
        with self.pin_file.open("rb") as stream:
            binding = stream.read(4097)
        header = len(PIN_MAGIC)
        offset = header + SALT_SIZE * 2
        _, vault_salt, _, _ = _parse(blob)
        if not (
            offset < len(binding) <= 4096 and binding.startswith(PIN_MAGIC)
            and binding[header:header + SALT_SIZE] == vault_salt
        ):
            raise VaultError("本机 PIN 已失效，请用主密码解锁后重新设置。")
        entropy = _derive(pin, binding[header + SALT_SIZE:offset])
        try:
            _, key = win32crypt.CryptUnprotectData(binding[offset:], entropy, None, None, DPAPI_NO_PROMPTS)
        except pywintypes.error:
            raise VaultError("PIN 不正确，或当前 Windows 账户无法解锁。") from None
        if len(key) != 32:
            raise VaultError("本机解锁信息无效，请使用主密码。")
        return _open_with_key(blob, key)

    def remove_local_pin(self):
        self.pin_file.unlink(missing_ok=True)

    def _remove_pin_after_change(self):
        try:
            self.remove_local_pin()
        except OSError:
            # A new vault salt also makes a stale pairing unusable after a password change.
            pass

    def _transfer_path(self, path):
        path = path.resolve()
        root = self.path.resolve().parent.parent
        if path.is_relative_to(root) and not path.is_relative_to(self.backups.resolve()):
            raise VaultError("请选择备份目录，或应用数据目录之外的位置。")
        if path.suffix.casefold() != ".dfvault":
            raise VaultError("保险库备份需要使用 .dfvault 文件。")
        return path

    def export(self, expected, destination):
        if self.encrypted() != expected:
            raise VaultError("保险库已被其他窗口修改，请重新解锁后再操作。")
        _parse(expected)
        _atomic_write(self._transfer_path(destination), expected)

    def restore(self, source, password):
        with self._transfer_path(source).open("rb") as stream:
            replacement = stream.read(MAX_BLOB + 1)
        current = self.encrypted()
        verified = _unlock(replacement, password)
        try:
            # Restoration starts a fresh key generation, so an older device pairing cannot revive.
            salt = os.urandom(SALT_SIZE)
            refreshed = _seal(_derive(password, salt), salt, verified.data)
            saved = self._replace(current, refreshed, recover=current is not None)
            self._remove_pin_after_change()
            return saved
        finally:
            verified.forget()
