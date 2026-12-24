#!/usr/bin/env python3
"""Plays the finished Mac trial like a player, with real mouse clicks and keys, and keeps pictures and numbers.
  python3 mac_play.py <Vowkeepers.app> <output folder> [starts]
1. several first starts, each with an empty home folder  2. new game into the first area, quit with Cmd+Q  3. start again, Continue, quit with Cmd+Q"""
import ctypes, glob, os, pty, re, signal, subprocess, sys, threading, time

APP, OUT, STARTS = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 5
BIN = APP + "/Contents/MacOS/Vowkeepers"
HOMES = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "play")
REPORTS = os.path.expanduser("~/Library/Logs/DiagnosticReports")
os.makedirs(OUT, exist_ok=True)
cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")


class Pt(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


cg.CGEventCreateMouseEvent.restype = cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, Pt, ctypes.c_uint32]
cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]


def click(x, y):
    for kind in (5, 1, 2):                 # move, left down, left up
        cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, kind, Pt(x, y), 0))
        time.sleep(0.25)


def key(code, secs=0.1, flags=0):
    for down in (True, False):
        e = cg.CGEventCreateKeyboardEvent(None, code, down)
        cg.CGEventSetFlags(e, flags)
        cg.CGEventPost(0, e)
        if down:
            time.sleep(secs)


def note(t):
    print(t, flush=True)
    open(OUT + "/SUMMARY.txt", "a").write(t + "\n")


class Game:
    def __init__(self, name, home):
        self.dir = os.path.join(OUT, name)
        os.makedirs(self.dir, exist_ok=True)
        self.home = os.path.join(HOMES, home)
        os.makedirs(self.home + "/Library/Application Support", exist_ok=True)
        self.before, self.lines, self.name = set(glob.glob(REPORTS + "/*")), [], name
        master, slave = pty.openpty()      # a terminal, so every line comes at once
        self.t0 = time.time()
        self.p = subprocess.Popen([BIN, "--print-fps"], stdin=subprocess.DEVNULL, stdout=slave, stderr=slave, env=dict(os.environ, HOME=self.home), close_fds=True)
        os.close(slave)
        self.th = threading.Thread(target=self.read, args=(master,), daemon=True)
        self.th.start()

    def read(self, fd):
        buf = b""
        with open(self.dir + "/game.log", "w") as f:
            while True:
                try:
                    b = os.read(fd, 65536)
                except OSError:
                    return
                if not b:
                    return
                buf += b
                *full, buf = buf.split(b"\n")
                for l in full:
                    s = re.sub(r"\x1b\[[0-9;]*m", "", l.decode("utf-8", "replace")).rstrip()
                    self.lines.append((time.time() - self.t0, s))
                    f.write("%7.2f %s\n" % self.lines[-1])
                    f.flush()

    def wait(self, secs):
        end = time.time() + secs
        while time.time() < end and self.p.poll() is None:
            time.sleep(0.5)

    def wait_line(self, word, secs):
        end = time.time() + secs
        while time.time() < end and self.p.poll() is None:
            for t, l in self.lines:
                if word in l:
                    return t
            time.sleep(0.5)
        return None

    def shot(self, what):
        subprocess.run(["screencapture", "-x", "-t", "jpg", "%s/%s_%03d.jpg" % (self.dir, what, time.time() - self.t0)], timeout=30)

    def ms(self, since):
        v = sorted(float(m.group(1)) for t, l in list(self.lines) for m in [re.search(r"\(([\d.]+) mspf\)", l)] if m and t >= since)
        return "middle %.1f ms, slowest second %.1f ms, %d seconds" % (v[len(v) // 2], v[-1], len(v)) if v else "none"

    def finish(self, how, menu):
        early = self.p.poll() is not None
        if how == "cmd_q" and not early:
            key(12, 0.2, 1 << 20)          # Cmd+Q
        elif not early:
            self.p.send_signal(signal.SIGINT)
        try:
            code = self.p.wait(40)
        except subprocess.TimeoutExpired:
            code = "DID NOT CLOSE"
            self.shot("not_closing")
            self.p.send_signal(signal.SIGINT)
            try:
                code += ", then on a plain request code %s" % self.p.wait(25)
            except subprocess.TimeoutExpired:
                subprocess.run(["sample", str(self.p.pid), "3", "-mayDie", "-file", self.dir + "/stack.txt"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.p.kill()
                code += ", killed"
        time.sleep(4)
        crash = [f for f in set(glob.glob(REPORTS + "/*")) - self.before if "owkeepers" in f]
        for f in crash:
            subprocess.run(["cp", f, self.dir])
        err = sorted({l for _, l in self.lines if re.match(r"(SCRIPT ERROR|ERROR|USER ERROR|WARNING)", l)})
        note("== %s: menu %s, %s, closed (%s) with code %s, crash reports %d" % (self.name, "after %.1f s" % menu if menu else "NEVER", "ENDED BY ITSELF" if early else "still open", how, code, len(crash)))
        for e in err[:12]:
            note("     " + e[:200])


subprocess.run(["defaults", "write", "com.apple.CrashReporter", "DialogType", "none"])
note(subprocess.run("sw_vers -productVersion; sysctl -n machdep.cpu.brand_string hw.ncpu; codesign --verify --deep --strict '%s' && echo signature whole; lipo -archs '%s'" % (APP, BIN), shell=True, capture_output=True, text=True).stdout.replace("\n", " | "))
if os.uname().machine != "arm64":          # an Intel Mac: what does macOS say when a player opens it?
    subprocess.Popen(["osascript", "-e", 'tell application "Finder" to open (POSIX file "%s" as alias)' % APP])   # like a double click
    time.sleep(12)
    subprocess.run(["screencapture", "-x", "-t", "jpg", OUT + "/intel_double_click.jpg"], timeout=30)
    r = subprocess.Popen(["open", APP], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(8)
    subprocess.run(["screencapture", "-x", "-t", "jpg", OUT + "/intel_message.jpg"], timeout=30)
    r.kill()
    note("Intel, open says: " + (r.communicate()[0] or "nothing"))
    sys.exit(0)
for i in range(1, STARTS + 1):
    g = Game("first_start_%d" % i, "s%d" % i)
    m = g.wait_line("VK_BOOT main_menu_ready", 90)
    g.wait(18)
    g.shot("menu")
    note("   menu frames: " + g.ms((m or 0) + 10))
    g.finish("INT", m)
g = Game("new_game", "play")
m = g.wait_line("VK_BOOT main_menu_ready", 90)
g.wait(22)
g.shot("menu")
click(175, 245)                            # New Game
g.wait(14)
g.shot("hero")
click(240, 710)                            # Begin
for i in range(20):                        # loading, then the first area
    g.wait(10)
    g.shot("area")
walk = time.time() - g.t0
key(13, 3.0)                               # W: walk
g.shot("walked")
g.wait(25)
g.shot("end")
note("   frames in the first area: " + g.ms(walk))
g.finish("cmd_q", m)
note("   saved files: " + ", ".join(sorted(os.path.relpath(f, g.home) for f in glob.glob(g.home + "/Library/Application Support/Vowkeepers/saves/**/*", recursive=True) if os.path.isfile(f))[:12]))
g = Game("second_start_with_save", "play")
m = g.wait_line("VK_BOOT main_menu_ready", 90)
g.wait(22)
g.shot("menu")
click(279, 261)                            # Continue, on the card of the saved hero
for i in range(9):
    g.wait(10)
    g.shot("area")
note("   frames after Continue: " + g.ms(time.time() - g.t0 - 20))
g.finish("cmd_q", m)
