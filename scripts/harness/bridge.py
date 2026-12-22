"""Client for S2SBridge (native/combat/sfse/bridge): console commands over a named pipe, with their console output.

    python -I scripts/harness/bridge.py ping
    python -I scripts/harness/bridge.py console "player.getpos x" "coc CityNewAtlantisLodgeInt"
    python -I scripts/harness/bridge.py --pipe "\\\\.\\pipe\\s2s_bridge_test" console tgm

Protocol: one request per line ("ping", "console <command>"); every reply ends with "<<end>>"; a console reply's
last line before it is "<<ok>>" or "<<timeout>>". The test instance gives its game the pipe `instance_pipe(root)`.
"""
import argparse
import hashlib
import io
import os
import re
import sys
import time

DEFAULT_PIPE = r"\\.\pipe\s2s_bridge"
END, OK, TIMEOUT = "<<end>>", "<<ok>>", "<<timeout>>"


class BridgeError(RuntimeError):
    pass


def instance_pipe(root: str) -> str:
    """The pipe name a test instance's game serves: one per instance folder, so instances never share one."""
    tag = hashlib.sha1(os.path.abspath(root).lower().encode("utf-8")).hexdigest()[:8]
    return DEFAULT_PIPE + "_" + tag


def read_reply(stream) -> list:
    """Lines of one reply from a binary stream, up to (not including) the END line."""
    lines, buf = [], b""
    while True:
        chunk = stream.read(1)
        if not chunk:
            raise BridgeError("pipe closed before %s (got %r)" % (END, lines))
        if chunk != b"\n":
            buf += chunk
            continue
        line = buf.decode("utf-8", "replace").rstrip("\r")
        buf = b""
        if line == END:
            return lines
        lines.append(line)


def console_result(lines: list) -> list:
    """The console output of a console reply; raises BridgeError on a timeout or a malformed reply."""
    if lines and lines[-1] == OK:
        return lines[:-1]
    if lines and lines[-1] == TIMEOUT:
        raise BridgeError("the game did not run the command in time (loading screen or hang)")
    raise BridgeError("unexpected reply %r" % (lines,))


_GETPOS = re.compile(r"GetPos:\s*([XYZ])\s*>>\s*(-?\d+(?:\.\d+)?)", re.I)


def parse_getpos(lines: list) -> dict:
    """{'x': 1.0, ...} from the console's "GetPos: X >> 1.00" lines."""
    return {m.group(1).lower(): float(m.group(2)) for m in (_GETPOS.search(l) for l in lines) if m}


class Bridge:
    """One connection to a running game's S2SBridge pipe."""

    def __init__(self, pipe: str = DEFAULT_PIPE, connect_timeout: float = 30.0, stream=None):
        self.pipe = pipe
        self._stream = stream
        deadline = time.time() + connect_timeout
        while self._stream is None:
            try:
                self._stream = io.open(pipe, "r+b", buffering=0)
            except OSError as err:
                if time.time() > deadline:
                    raise BridgeError("no S2SBridge pipe %s (%s): game not running, or plugin not loaded" % (pipe, err))
                time.sleep(0.5)

    def request(self, line: str) -> list:
        if "\n" in line or "\r" in line:
            raise ValueError("one request per line")
        self._stream.write((line + "\n").encode("utf-8"))
        return read_reply(self._stream)

    def ping(self) -> str:
        return " ".join(self.request("ping"))

    def console(self, command: str) -> list:
        return console_result(self.request("console " + command))

    def getpos(self, ref: str = "player") -> dict:
        out = []
        for axis in "xyz":
            out += self.console("%s.getpos %s" % (ref, axis))
        return parse_getpos(out)

    def close(self):
        if self._stream:
            self._stream.close()
            self._stream = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pipe", default=DEFAULT_PIPE)
    ap.add_argument("--connect-timeout", type=float, default=30.0)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ping")
    c = sub.add_parser("console")
    c.add_argument("commands", nargs="+")
    args = ap.parse_args(argv)
    with Bridge(args.pipe, args.connect_timeout) as b:
        if args.cmd == "ping":
            print(b.ping())
            return 0
        for command in args.commands:
            print("> " + command)
            for line in b.console(command):
                print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
