"""Synthetic tests for scripts/harness/bridge.py (the S2SBridge pipe client): framing, results, parsing."""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "harness"))
import bridge as B  # noqa: E402


class FakePipe(io.RawIOBase):
    """A duplex byte stream: reads from `replies`, records writes."""

    def __init__(self, replies: bytes):
        self.inp = io.BytesIO(replies)
        self.sent = b""

    def readable(self):
        return True

    def writable(self):
        return True

    def read(self, n=-1):
        return self.inp.read(n)

    def write(self, b):
        self.sent += bytes(b)
        return len(b)


class Framing(unittest.TestCase):
    def test_read_reply_stops_at_end(self):
        s = io.BytesIO(b"GetPos: X >> 1.50\r\n<<ok>>\n<<end>>\nnext\n<<end>>\n")
        self.assertEqual(B.read_reply(s), ["GetPos: X >> 1.50", "<<ok>>"])
        self.assertEqual(B.read_reply(s), ["next"])

    def test_closed_pipe_raises(self):
        with self.assertRaises(B.BridgeError):
            B.read_reply(io.BytesIO(b"half a reply\n"))

    def test_console_result(self):
        self.assertEqual(B.console_result(["God Mode enabled.", "<<ok>>"]), ["God Mode enabled."])
        self.assertEqual(B.console_result(["<<ok>>"]), [])
        with self.assertRaises(B.BridgeError):
            B.console_result(["<<timeout>>"])
        with self.assertRaises(B.BridgeError):
            B.console_result(["<<unknown request>>"])


class Client(unittest.TestCase):
    def test_console_request_and_getpos(self):
        replies = b"".join(b"GetPos: %s >> %s\n<<ok>>\n<<end>>\n" % (a, v)
                           for a, v in ((b"X", b"2668.31"), (b"Y", b"-1374.74"), (b"Z", b"182.99")))
        pipe = FakePipe(replies)
        with B.Bridge(stream=pipe) as b:
            self.assertEqual(b.getpos(), {"x": 2668.31, "y": -1374.74, "z": 182.99})
        self.assertEqual(pipe.sent, b"console player.getpos x\nconsole player.getpos y\nconsole player.getpos z\n")

    def test_ping_and_one_line_rule(self):
        b = B.Bridge(stream=FakePipe(b"pong S2SBridge v1\n<<end>>\n"))
        self.assertEqual(b.ping(), "pong S2SBridge v1")
        with self.assertRaises(ValueError):
            b.request("tgm\ncoc X")

    def test_parse_getpos_ignores_other_lines(self):
        self.assertEqual(B.parse_getpos(["player.getpos x", "GetPos: X >> -3", "junk"]), {"x": -3.0})

    def test_instance_pipes_differ(self):
        a, b = B.instance_pipe(r"D:\S2S Test"), B.instance_pipe(r"D:\S2S Test 2")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith(B.DEFAULT_PIPE + "_"))
        self.assertEqual(a, B.instance_pipe(r"d:\s2s test"))


if __name__ == "__main__":
    unittest.main()
