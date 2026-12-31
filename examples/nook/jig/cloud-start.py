import contextlib
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time

cwd, prompt, log = sys.argv[1:4]
name = sys.argv[4:5]  # the title of the session
text = open(prompt).read()
pid, fd = pty.fork()
if pid == 0:
    os.chdir(cwd)
    for k in list(os.environ):
        if k.startswith("CLAUDE") and k != "CLAUDE_CONFIG_DIR":
            os.environ.pop(k)  # the account stays
    os.environ["TERM"] = "xterm-256color"
    os.execvp("claude", ["claude", "--cloud", text, "--model", "haiku", *(["--name", name[0]] if name else [])])
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
out = b""
end = time.time() + 75
while time.time() < end:
    r, _, _ = select.select([fd], [], [], 1)
    if r:
        try:
            d = os.read(fd, 65536)
        except OSError:
            break
        if not d:
            break
        out += d
    if b"Upload" in out and b"cancel" in out:
        break
    if re.search(rb"session_[A-Za-z0-9]{10,}", out) and time.time() < end - 8:
        end = time.time() + 8
open(log, "wb").write(out)
s = re.sub(rb"\x1b\[[0-9;?>]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[=>78()][B0]?", b" ", out).decode(errors="replace")
print(s[-2500:])
print(sorted(set(re.findall(r"session_[A-Za-z0-9]{10,}", out.decode(errors="replace")))))
with contextlib.suppress(ProcessLookupError):
    os.kill(pid, signal.SIGTERM)
