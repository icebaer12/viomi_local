"""Lean miIO client (UDP 54321, AES-128-CBC), without python-miio.

Synchronous and thread-safe; Home Assistant calls it in the executor.
"""

from __future__ import annotations

import hashlib
import json
import random
import socket
import struct
import threading
import time

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PORT = 54321
MAGIC = 0x2131
HELLO = bytes.fromhex("21310020") + b"\xff" * 28


class MiioError(Exception):
    """Device not reachable or answer unusable."""


class MiioTimeout(MiioError):
    """No answer within the timeout."""


class MiioNoReply(MiioTimeout):
    """The robot answers hello (reachable) but not the encrypted request: wrong token or a hung robot."""


class MiioTokenError(MiioError):
    """The answer cannot be verified or decrypted with the token."""


class MiioDeviceError(MiioError):
    """The device answered with an error object."""

    def __init__(self, method: str, error) -> None:
        super().__init__(f"{method}: {error}")
        self.error = error


class MiioClient:
    def __init__(self, host: str, token: bytes, timeout: float = 4.0, retries: int = 2) -> None:
        self.host = host
        self.token = token
        self.timeout = timeout
        self.retries = retries
        self._key = hashlib.md5(token).digest()
        self._iv = hashlib.md5(self._key + token).digest()
        self.device_id = 0
        self.valid_replies = 0  # answers verified with the token (any of them proves that the token is right)
        self._ip: str | None = None  # resolved address; answers from other senders are ignored
        self._stamp = 0
        self._stamp_at = 0.0
        self._msg_id = random.randint(1000, 9000)
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None

    # -- Encryption ---------------------------------------------------
    def _encrypt(self, data: bytes) -> bytes:
        padder = padding.PKCS7(128).padder()
        data = padder.update(data) + padder.finalize()
        enc = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).encryptor()
        return enc.update(data) + enc.finalize()

    def _decrypt(self, data: bytes) -> bytes:
        dec = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).decryptor()
        plain = dec.update(data) + dec.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        try:
            return unpadder.update(plain) + unpadder.finalize()
        except ValueError as err:
            raise MiioTokenError("Decryption failed (wrong token?)") from err

    # -- Transport -----------------------------------------------------------
    def _socket(self) -> socket.socket:
        if self._sock is None:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.settimeout(self.timeout)
        return self._sock

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                self._sock.close()
                self._sock = None

    def _target(self) -> tuple[str, int]:
        """Address of the robot; a host name is resolved once."""
        if self._ip is None:
            try:
                self._ip = socket.gethostbyname(self.host)
            except OSError as err:
                raise MiioError(f"Network error: {err}") from err
        return self._ip, PORT

    def _hello(self) -> None:
        sock = self._socket()
        target = self._target()
        for _ in range(self.retries + 1):
            try:
                sock.sendto(HELLO, target)
                while True:
                    data, addr = sock.recvfrom(4096)
                    if addr[0] != target[0]:
                        continue  # not from the robot
                    if len(data) == 32:
                        break
                magic, _length, _unk, did, stamp = struct.unpack(">HHIII", data[:16])
                if magic != MAGIC:
                    continue
                self.device_id, self._stamp, self._stamp_at = did, stamp, time.monotonic()
                return
            except socket.timeout:
                continue
            except OSError as err:
                raise MiioError(f"Network error: {err}") from err
        raise MiioTimeout("No answer from the robot")

    def _packet(self, payload: bytes) -> bytes:
        enc = self._encrypt(payload)
        stamp = self._stamp + int(time.monotonic() - self._stamp_at) + 1
        head = struct.pack(">HHIII", MAGIC, 32 + len(enc), 0, self.device_id, stamp)
        return head + hashlib.md5(head + self.token + enc).digest() + enc

    def _parse(self, data: bytes) -> dict:
        if len(data) < 32:
            raise MiioError("Answer too short")
        magic, length = struct.unpack(">HH", data[:4])
        if magic != MAGIC or length != len(data):
            raise MiioError("Invalid packet header")
        enc = data[32:]
        if hashlib.md5(data[:16] + self.token + enc).digest() != data[16:32]:
            raise MiioTokenError("Checksum mismatch (wrong token?)")
        plain = self._decrypt(enc).rstrip(b"\x00")
        return json.loads(plain.decode("utf-8", errors="replace"))

    def send(self, method: str, params=None, timeout: float | None = None, retries: int | None = None):
        """Send a command and return 'result'.

        timeout/retries apply to this call only (control commands sometimes need > 6 s).
        """
        retries = self.retries if retries is None else retries
        with self._lock:
            if not self.device_id:
                self._hello()
            sock = self._socket()
            sock.settimeout(timeout or self.timeout)
            try:
                return self._send_locked(sock, method, params, retries)
            finally:
                sock.settimeout(self.timeout)

    def _send_locked(self, sock: socket.socket, method: str, params, retries: int):
        for attempt in range(retries + 1):
            self._msg_id = self._msg_id + 1 if self._msg_id < 2_000_000_000 else 1
            msg = {"id": self._msg_id, "method": method, "params": [] if params is None else params}
            try:
                target = self._target()
                sock.sendto(self._packet(json.dumps(msg, separators=(",", ":")).encode()), target)
                while True:
                    data, addr = sock.recvfrom(65535)
                    if addr[0] != target[0]:
                        continue  # not from the robot
                    if len(data) == 32:
                        continue  # late hello answer
                    resp = self._parse(data)
                    self.valid_replies += 1
                    if resp.get("id") == self._msg_id:
                        break
            except socket.timeout:
                self._hello()  # refresh the timestamp; raises MiioTimeout when offline
                continue
            except OSError as err:
                raise MiioError(f"Network error: {err}") from err
            err = resp.get("error")
            if err is not None:
                if isinstance(err, dict) and err.get("code") == -9999 and attempt < retries:
                    self._msg_id += 100  # ID conflict with another client
                    continue
                raise MiioDeviceError(method, err)
            return resp.get("result")
        # every timeout was followed by a successful hello: reachable, but the request is not answered
        raise MiioNoReply(f"No answer to {method}")

    def info(self) -> dict:
        result = self.send("miIO.info", [])
        if not isinstance(result, dict):
            raise MiioError("Unexpected answer to miIO.info")
        return result
