"""miIO client (miio.py) against a simulated robot; no network and no Home Assistant needed."""

from __future__ import annotations

import hashlib
import json
import socket
import struct
from collections import deque

import pytest

from custom_components.viomi_local import miio

TOKEN = bytes(range(16))
ROBOT_IP = "192.0.2.10"
DID = 1234567


class Robot:
    """Answers like the robot: hello always, requests only when they can be decrypted with its token."""

    def __init__(self, token: bytes = TOKEN) -> None:
        self.crypto = miio.MiioClient(ROBOT_IP, token)  # only used for encryption
        self.token = token
        self.handlers: dict = {"miIO.info": lambda p: {"model": "viomi.vacuum.v8"}}
        self.extra: deque = deque()  # packets sent before the real answer: (data, addr)
        self.silent = False  # offline: not even hello
        self.drop_requests = 0  # ignore this many requests (lost packets)
        self.raw_answer: bytes | None = None  # answer with these bytes instead
        self.calls: list = []

    def packet(self, payload: dict, token: bytes | None = None) -> bytes:
        crypto = self.crypto if token is None else miio.MiioClient(ROBOT_IP, token)
        enc = crypto._encrypt(json.dumps(payload).encode())
        head = struct.pack(">HHIII", miio.MAGIC, 32 + len(enc), 0, DID, 200)
        return head + hashlib.md5(head + (token or self.token) + enc).digest() + enc

    def receive(self, data: bytes) -> list[bytes]:
        if self.silent:
            return []
        if data == miio.HELLO:
            return [struct.pack(">HHIII", miio.MAGIC, 32, 0, DID, 100) + b"\xff" * 16]
        try:
            msg = json.loads(self.crypto._decrypt(data[32:]).rstrip(b"\x00"))
        except miio.MiioError:
            return []  # wrong token: the robot stays silent
        self.calls.append(msg["method"])
        if self.drop_requests:
            self.drop_requests -= 1
            return []
        if self.raw_answer is not None:
            return [self.raw_answer]
        result = self.handlers.get(msg["method"], lambda p: ["ok"])(msg["params"])
        if isinstance(result, dict) and "error" in result:
            return [self.packet({"id": msg["id"], **result})]
        return [self.packet({"id": msg["id"], "result": result})]


class FakeSocket:
    def __init__(self, robot: Robot) -> None:
        self.robot = robot
        self.inbox: deque = deque()
        self.timeout = None
        self.closed = False
        self.fail_send = False

    def settimeout(self, value) -> None:
        self.timeout = value

    def sendto(self, data: bytes, addr) -> None:
        if self.fail_send:
            raise OSError("network unreachable")
        assert addr == (ROBOT_IP, miio.PORT)
        while self.robot.extra:
            self.inbox.append(self.robot.extra.popleft())
        for answer in self.robot.receive(data):
            self.inbox.append((answer, (ROBOT_IP, miio.PORT)))

    def recvfrom(self, _size: int):
        if not self.inbox:
            raise socket.timeout
        return self.inbox.popleft()

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def robot(monkeypatch: pytest.MonkeyPatch) -> Robot:
    r = Robot()
    sockets: list[FakeSocket] = []

    def factory(*_a):
        s = FakeSocket(r)
        sockets.append(s)
        return s

    monkeypatch.setattr(miio.socket, "socket", factory)
    monkeypatch.setattr(miio.socket, "gethostbyname", lambda host: ROBOT_IP if host != "bad.invalid" else
                        (_ for _ in ()).throw(socket.gaierror("not found")))
    r.sockets = sockets
    return r


def client(token: bytes = TOKEN, host: str = ROBOT_IP) -> miio.MiioClient:
    return miio.MiioClient(host, token, timeout=0.01, retries=1)


def test_info_and_send(robot: Robot) -> None:
    c = client()
    assert c.info() == {"model": "viomi.vacuum.v8"}
    assert c.device_id == DID
    assert c.send("get_prop", ["run_state"]) == ["ok"]
    c.close()
    assert robot.sockets[0].closed
    c.close()  # second close is fine


def test_other_senders_and_late_hello_are_ignored(robot: Robot) -> None:
    c = client()
    c._hello()
    robot.extra.append((b"x" * 40, ("192.0.2.99", miio.PORT)))  # foreign sender
    robot.extra.append((struct.pack(">HHIII", miio.MAGIC, 32, 0, DID, 1) + b"\0" * 16, (ROBOT_IP, miio.PORT)))
    assert c.send("get_prop", []) == ["ok"]


def test_hello_ignores_foreign_and_bad_magic(robot: Robot) -> None:
    c = client()
    robot.extra.append((b"y" * 32, ("192.0.2.99", miio.PORT)))
    robot.extra.append((b"\x00" * 32, (ROBOT_IP, miio.PORT)))  # wrong magic -> next attempt
    c._hello()
    assert c.device_id == DID


def test_wrong_token_is_no_reply(robot: Robot) -> None:
    c = client(token=bytes(range(100, 116)))
    with pytest.raises(miio.MiioNoReply):
        c.send("get_prop", [])
    assert robot.calls == []  # the robot could not decrypt anything
    assert c.valid_replies == 0


def test_offline_is_timeout_not_no_reply(robot: Robot) -> None:
    robot.silent = True
    c = client()
    with pytest.raises(miio.MiioTimeout) as err:
        c.send("get_prop", [])
    assert not isinstance(err.value, miio.MiioNoReply)


def test_lost_packet_is_retried(robot: Robot) -> None:
    c = client()
    robot.drop_requests = 1
    assert c.send("get_prop", []) == ["ok"]
    assert robot.calls == ["get_prop", "get_prop"]
    assert c.valid_replies == 1


def test_device_errors(robot: Robot) -> None:
    c = client()
    robot.handlers["busy"] = lambda p: {"error": {"code": -9999, "message": "id conflict"}}
    with pytest.raises(miio.MiioDeviceError):
        c.send("busy", [])
    assert robot.calls.count("busy") == 2  # retried once with a new ID
    robot.handlers["bad"] = lambda p: {"error": {"code": -32601, "message": "Method not found."}}
    with pytest.raises(miio.MiioDeviceError):
        c.send("bad", [], timeout=0.02, retries=0)
    assert c.valid_replies == 3  # error objects are verified with the token, too


@pytest.mark.parametrize(
    ("raw", "exc"),
    [
        (b"short", miio.MiioError),
        (b"\x00" * 40, miio.MiioError),  # invalid header
    ],
)
def test_broken_answers(robot: Robot, raw: bytes, exc) -> None:
    c = client()
    robot.raw_answer = raw
    with pytest.raises(exc):
        c.send("get_prop", [])


def test_checksum_and_decryption_errors(robot: Robot) -> None:
    c = client()
    good = robot.packet({"id": 1, "result": 1})
    robot.raw_answer = good[:16] + b"\0" * 16 + good[32:]  # checksum does not match the token
    with pytest.raises(miio.MiioTokenError):
        c.send("get_prop", [])
    # valid checksum, but the content was encrypted with another key
    other = miio.MiioClient(ROBOT_IP, bytes(range(50, 66)))
    enc = other._encrypt(b'{"id": 1, "result": 1}')
    head = struct.pack(">HHIII", miio.MAGIC, 32 + len(enc), 0, DID, 300)
    robot.raw_answer = head + hashlib.md5(head + TOKEN + enc).digest() + enc
    with pytest.raises(miio.MiioTokenError):
        c.send("get_prop", [])


def test_info_unexpected(robot: Robot) -> None:
    robot.handlers["miIO.info"] = lambda p: ["not", "a", "dict"]
    with pytest.raises(miio.MiioError):
        client().info()


def test_network_errors(robot: Robot) -> None:
    with pytest.raises(miio.MiioError):
        client(host="bad.invalid").send("get_prop", [])
    c = client()
    c._hello()
    robot.sockets[-1].fail_send = True
    with pytest.raises(miio.MiioError):
        c.send("get_prop", [])
    c2 = client()
    c2._socket().fail_send = True
    with pytest.raises(miio.MiioError):
        c2._hello()


def test_message_id_wraps(robot: Robot) -> None:
    c = client()
    c._msg_id = 2_000_000_000
    assert c.send("get_prop", []) == ["ok"]
    assert c._msg_id == 1
