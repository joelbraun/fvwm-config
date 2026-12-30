"""Push to talk: record the microphone, transcribe on the Intel NPU, type the text.

Pressing the key starts this and releasing it runs "stop". A second start also
stops, in case a release was missed. The model loads while recording. Nothing leaves the machine and the audio is deleted afterwards.
"""
import array
import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time

DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "octant-dictate"
CACHE = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "octant-dictate"
MODEL = DATA / "models" / os.getenv("OCTANT_WHISPER", "whisper-large-v3-turbo-fp16-ov")
LIMIT = 300     # seconds
TAIL = 0.3      # keep recording briefly so the last word is not cut off
QUIET = 0.01    # peak level below which Whisper would only invent words


def notify(text, milliseconds=0):
    subprocess.run(["moocow", "notify", "-c", "-n", "OctantDictate", "-t", str(milliseconds), text],
                   stdout=subprocess.DEVNULL)


def load():
    import openvino_genai
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    return openvino_genai.WhisperPipeline(str(MODEL), "NPU", CACHE_DIR=str(CACHE))


def samples(raw):
    pcm = array.array("h", raw[:len(raw) // 2 * 2])
    return [value / 32768 for value in pcm]


def locked():
    return subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "gtklock|swaylock"],
                          stdout=subprocess.DEVNULL).returncode == 0


def deliver(text):
    """Type into the focused window, or copy when that is not possible."""
    if shutil.which("wtype") and not locked():
        if subprocess.run(["wtype", "-"], input=text + " ", text=True).returncode == 0:
            return "Typed"
    subprocess.run(["wl-copy"], input=text, text=True, check=True, timeout=5)
    return "Copied to clipboard"


def record(state, path):
    """Record to path until another call signals the process named in state."""
    child = subprocess.Popen(["timeout", str(LIMIT), "pw-record", "--raw", "--rate", "16000", "--channels", "1",
                              "--format", "s16", "--media-role", "Communication", str(path)])
    state.write(str(child.pid))
    state.flush()
    try:
        child.wait()
    finally:
        state.seek(0)
        state.truncate()


def stop(run):
    """End the recording. After a quick tap it may not have started yet."""
    for _ in range(20):
        try:
            pid = (run / "dictate.lock").read_text()
        except FileNotFoundError:
            pid = ""
        if pid:
            time.sleep(TAIL)
            if (run / "dictate.lock").read_text() == pid:
                os.kill(int(pid), signal.SIGTERM)
            return
        time.sleep(.05)


def start(run):
    state = open(run / "dictate.lock", "a+")
    try:
        fcntl.flock(state, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return stop(run)
    state.truncate(0)
    path = run / "dictate.raw"
    result = {}

    def prepare():
        try:
            result["model"] = load()
        except Exception as error:
            result["error"] = error

    loader = threading.Thread(target=prepare, daemon=True)
    try:
        loader.start()
        notify("Listening...\nRelease the Copilot key to finish")
        record(state, path)
        audio = samples(path.read_bytes()) if path.exists() else []
        if max(map(abs, audio), default=0) < QUIET:
            return notify("No speech heard\nCheck that the microphone is not muted", 2500)
        notify("Transcribing...")
        loader.join()
        if "error" in result:
            raise result["error"]
        text = " ".join(" ".join(result["model"].generate(audio).texts).split())
        if not text:
            return notify("No speech heard", 2500)
        notify(deliver(text), 1400)
    except Exception as error:
        print(f"Dictation failed: {error}", file=sys.stderr)
        notify("Dictation failed\nRun octant dictate check in a terminal", 5000)
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["check"]:
        print("Loading on the NPU. The first time takes a minute or two.", flush=True)
        load()
        print("Ready." if shutil.which("wtype") else "Ready. Install wtype to type text instead of copying it.")
    else:
        run = Path(os.environ["OCTANT_RUN"])
        stop(run) if sys.argv[1:] == ["stop"] else start(run)
