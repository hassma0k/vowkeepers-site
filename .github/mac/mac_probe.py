#!/usr/bin/env python3
"""Finds out why the game does not open on a Mac: starts it in several ways and keeps what it says, pictures, call stacks and crash reports.
  python3 mac_probe.py <Vowkeepers.app> <output folder> <seconds of the first start> [name ...]"""
import glob, os, pty, re, signal, subprocess, sys, threading, time

APP, OUT, LONG = sys.argv[1], os.path.abspath(sys.argv[2]), int(sys.argv[3])
ONLY = sys.argv[4:]
BIN = os.path.join(os.path.abspath(APP), "Contents/MacOS/Vowkeepers")
HOMES = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "homes")
REPORTS = os.path.expanduser("~/Library/Logs/DiagnosticReports")
SMALL = ["--windowed", "--resolution", "640x360"]     # plus a settings file: see "small" in run()
RUNS = [  # name, home folder, seconds, arguments, extra environment
    ("1_first_start", "a", LONG, [], {}),
    ("2_second_start", "a", 60, [], {}),
    ("3_small_window", "b", 90, SMALL, {}),
    ("4_gl_compatibility", "c", 90, ["--rendering-method", "gl_compatibility"], {}),
    ("5_gl_small", "d", 240, SMALL + ["--rendering-method", "gl_compatibility"], {}),
    ("6_driver_vulkan", "e", 45, ["--rendering-driver", "vulkan"], {}),
    ("w1_walk", "w1", 420, [], {"VK_DIAG_WALK": "1"}),     # test builds only: makes a hero and walks into the first area
    ("w2_walk_gl", "w2", 300, ["--rendering-method", "gl_compatibility"], {"VK_DIAG_WALK": "1"}),
    ("m1_first_start", "m1", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m2_first_start", "m2", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m3_first_start", "m3", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m4_first_start", "m4", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m5_first_start", "m5", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m6_first_start", "m6", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m7_first_start", "m7", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("m8_first_start", "m8", 60, [], {}),   # the same first start again: the stop was a matter of luck
    ("7_vulkan_no_argbuf", "f", 90, SMALL + ["--verbose", "--rendering-driver", "vulkan"], {"MVK_CONFIG_USE_METAL_ARGUMENT_BUFFERS": "0"}),
]


def run(name, home, secs, args, more):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    h = os.path.join(HOMES, home)
    os.makedirs(os.path.join(h, "Library", "Application Support"), exist_ok=True)
    if "--windowed" in args:               # the same choices a player can make in Settings: small window, lowest graphics
        cfg = os.path.join(h, "Library", "Application Support", "Vowkeepers", "settings.cfg")
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
        with open(cfg, "w") as f:
            f.write('[video]\n\nwindow_mode="windowed"\nwindow_size="640x360"\nquality="low"\nquality_auto=false\n')
    before = set(glob.glob(REPORTS + "/*"))
    master, slave = pty.openpty()          # a terminal, so every line comes at once and not only when the game closes
    t0 = time.time()
    p = subprocess.Popen([BIN, "--print-fps"] + args, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave, env=dict(os.environ, HOME=h, **more), close_fds=True)
    os.close(slave)
    lines = []

    def read():
        with open(os.path.join(d, "game.log"), "w") as f:
            buf = b""
            while True:
                try:
                    b = os.read(master, 65536)
                except OSError:
                    b = b""
                if not b:
                    return
                buf += b
                *full, buf = buf.split(b"\n")
                for l in full:
                    s = "%7.2f %s" % (time.time() - t0, l.decode("utf-8", "replace").rstrip())
                    lines.append(s)
                    f.write(s + "\n")
                    f.flush()

    th = threading.Thread(target=read, daemon=True)
    th.start()
    shot, samples = 0, [4, 8, 15, 30, 60, 120, 200]
    while p.poll() is None and time.time() - t0 < secs:
        t = time.time() - t0
        if t >= shot * 10 + 5:
            subprocess.run(["screencapture", "-x", "-t", "jpg", "%s/screen_%03d.jpg" % (d, int(t))], timeout=30)
            shot += 1
        if samples and t >= samples[0]:
            subprocess.run(["sample", str(p.pid), "3", "-mayDie", "-file", "%s/stack_%03d.txt" % (d, samples.pop(0))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        time.sleep(0.5)
    ended = p.poll()
    if ended is None:
        p.send_signal(signal.SIGINT)
        try:
            ended = "closed by us, code %s" % p.wait(25)
        except subprocess.TimeoutExpired:
            subprocess.run(["sample", str(p.pid), "3", "-mayDie", "-file", d + "/stack_not_closing.txt"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            p.kill()
            p.wait()
            ended = "DID NOT CLOSE, killed"
    else:
        ended = "ENDED BY ITSELF, code %s, after %.1f s" % (ended, time.time() - t0)
        for _ in range(20):                # macOS writes the crash report a little later
            if set(glob.glob(REPORTS + "/*")) - before:
                break
            time.sleep(1)
    time.sleep(1)
    for f in set(glob.glob(REPORTS + "/*")) - before:
        if os.path.isfile(f):
            subprocess.run(["cp", f, d])
    ms = sorted(float(x) for l in lines for x in re.findall(r"\(([\d.]+) mspf\)", l))
    first = lambda w: next((l for l in lines if w in l), "none")
    err = sorted({l[8:] for l in lines if re.search(r"^\s*[\d.]+ (SCRIPT ERROR|ERROR|USER ERROR|WARNING)", l)})
    txt = "\n".join(["== %s %s" % (name, " ".join(args)), "end:     " + ended, "device:  " + first("Using Device") + " | " + first("OpenGL API"), "menu:    " + first("VK_BOOT main_menu_ready"),
                     "frames:  " + ("%d seconds, middle %.1f ms, worst %.1f ms" % (len(ms), ms[len(ms) // 2], ms[-1]) if ms else "none"), "errors:"] + ["  " + e for e in err[:25]]) + "\n"
    print(txt, flush=True)
    open(os.path.join(OUT, "SUMMARY.txt"), "a").write(txt + "\n")


os.makedirs(OUT, exist_ok=True)
subprocess.run(["defaults", "write", "com.apple.CrashReporter", "DialogType", "none"])   # no "quit unexpectedly" box over the pictures
for r in RUNS:
    if r[0] in ONLY or (not ONLY and r[0][0].isdigit()):
        run(*r)
