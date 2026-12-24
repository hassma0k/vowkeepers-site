#!/usr/bin/env python3
"""Plays the finished Mac trial like a player, with real mouse clicks and keys, and keeps pictures and numbers.
  python3 mac_play.py <Vowkeepers.app> <output folder> [starts] [more loads] [busy]
1. several first starts, each with an empty home folder  2. new game into the first area, quit with Cmd+Q  3. start again, Continue, quit with Cmd+Q"""
import ctypes, glob, os, pty, re, shutil, signal, subprocess, sys, threading, time

APP, OUT, STARTS = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 5
MORE, BUSY = int(sys.argv[4] or 0) if len(sys.argv) > 4 else 0, "busy" in sys.argv[5:]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mac_picture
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


def area_check(g):
    """No ground collision = the hero falls through the world. Slow reads from the graphics chip are the cause and are repeated by the game."""
    bad = [l for _, l in g.lines if "Failed to build Jolt" in l or "VK_GROUND MISSING" in l or "VK_GPU_READ never good" in l or "VK_UPLOAD DAMAGED" in l]
    ok = [l for _, l in g.lines if "VK_GROUND ok" in l]
    if not ok:
        bad.append("no VK_GROUND ok line: the area was never entered")
    for l in ok + bad:
        note("     " + l[:200])
    up = [l for _, l in g.lines if "VK_UPLOAD checked" in l]
    for l in up:
        note("     " + l)
    for f in sorted(glob.glob(g.dir + "/*.jpg")):      # the picture itself: is there ground in it, or does the sky show through?
        if os.path.basename(f).split("_")[0] in ("area", "walked", "fight", "end"):
            s = mac_picture.bare_share(f)
            if s > mac_picture.LIMIT:
                bad.append("NO GROUND IN THE PICTURE %s (%.2f)" % (os.path.basename(f), s))
                note("     " + bad[-1])
    slow = [l for _, l in g.lines if "VK_GPU_" in l or "VK_GROUND_RAYS" in l]
    note("   ground: " + ("BAD" if bad else "there") + ", slow reads repeated: %d" % len(slow))
    for l in slow[:14]:
        note("     " + l)
    if bad:
        FAILS.append(g.name + ": the area is not whole")


def check_end(g, m):
    if not m:
        FAILS.append(g.name + " never reached the menu")


FAILS = []
if BUSY:
    subprocess.run(["swiftc", "-O", os.path.join(os.path.dirname(os.path.abspath(__file__)), "busy.swift"), "-o", "/tmp/busy"], check=True)
for i in range(1, STARTS + 1):
    g = Game("first_start_%d" % i, "s%d" % i)
    m = g.wait_line("VK_BOOT main_menu_ready", 90)
    g.wait(35 if i == 1 else 22)           # the very first start on a machine fades in slowly
    g.shot("menu")
    note("   menu frames: " + g.ms((m or 0) + 10))
    g.finish("INT", m)
    check_end(g, m)


def in_area(g, m, swings):
    """Waits for the area, takes pictures, walks, fights, looks around, quits with Cmd+Q."""
    t = g.wait_line("VK_GROUND ", 150)
    g.wait(9)
    g.shot("area")
    walk = time.time() - g.t0
    key(13, 2.6)                           # W: walk north
    g.shot("walked")
    for i in range(swings):                # swing the sword
        click(512, 400)
        if i % 8 == 7:
            g.shot("fight")
    g.wait(8)
    g.shot("end")
    note("   area after %s s, frames there: %s" % ("%.0f" % t if t else "NEVER", g.ms(walk)))
    area_check(g)
    g.finish("cmd_q", m)
    check_end(g, m)


g = Game("new_game", "play")
m = g.wait_line("VK_BOOT main_menu_ready", 90)
g.wait(22)
g.shot("menu")
click(175, 245)                            # New Game
g.wait(14)
g.shot("hero")
click(240, 710)                            # Begin
in_area(g, m, 8)
note("   saved files: %d" % len([f for f in glob.glob(g.home + "/Library/Application Support/Vowkeepers/saves/**/*", recursive=True) if os.path.isfile(f)]))
# Continue: twice the game just saved, then three test heroes further into the trial (woods with two friends, and both bosses)
SAVES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saves")
if BUSY:
    hog = subprocess.Popen(["/tmp/busy", "1.3", "0.4"], stdout=open(OUT + "/busy.txt", "w"), stderr=subprocess.STDOUT)
    note("The graphics chip is kept busy from now on")
for name in ["continue_1", "continue_2", "woods", "wolf_boss", "root_boss"] + ["continue_%d" % (i + 3) for i in range(MORE)]:
    home = "play" if name.startswith("continue") else name
    if home != "play":
        d = os.path.join(HOMES, home, "Library/Application Support/Vowkeepers/saves")
        os.makedirs(d)
        shutil.copytree(os.path.join(SAVES, name), d + "/slot_0")
    g = Game(name, home)
    m = g.wait_line("VK_BOOT main_menu_ready", 90)
    g.wait(20)
    if home != "play":                     # an older save: the game first shows what changed since then
        g.shot("news")
        key(53)                            # Esc
        g.wait(3)
    g.shot("menu")
    click(279, 261)                        # Continue, on the card of the saved hero
    in_area(g, m, 24 if name.endswith("boss") else 8)
if BUSY:
    hog.kill()
note("RESULT: " + ("; ".join(FAILS) if FAILS else "all good"))
sys.exit(1 if FAILS else 0)                # a bad area makes the whole run red
