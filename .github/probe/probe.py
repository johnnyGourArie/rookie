import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from tests.helpers import git
def say(*a): print(*a, flush=True)
say("Python", sys.version)
base = Path(tempfile.mkdtemp())
home, state = base / "rookie", base / "state"
for name in ("rookie", "world"):
    shutil.copytree(ROOT / name, home / name, ignore=shutil.ignore_patterns("__pycache__"))
from rookie import config
shutil.copytree(config.DAY_ONE_DIR, home / "skills")
shutil.copy(ROOT / ".gitignore", home)
(home / "tests" / "regressions").mkdir(parents=True); (home / "tests" / "regressions" / ".gitkeep").touch()
git(base, "init", "-q", "-b", "main", str(home)); git(home, "add", "-A"); git(home, "commit", "-q", "-m", "day one")
env = {**os.environ, "ROOKIE_PROVIDER": "standin", "ROOKIE_STATE": str(state)}
def rookie(*argv, limit=60):
    dump, shown = base / "dump.txt", base / "shown.txt"
    begin = time.monotonic()
    with shown.open("w") as file:
        p = subprocess.Popen([sys.executable, str(HERE / "inside.py"), str(dump), "30", "rookie", *argv], cwd=home,
                             stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, env=env)
        try: code = p.wait(limit)
        except subprocess.TimeoutExpired: code = "HANGS"
    say(f"{time.monotonic() - begin:6.1f} s  rookie {' '.join(argv)}  -> {code}")
    if code == "HANGS":
        say(dump.read_text(errors="replace")[:6000])
        say(shown.read_text(encoding="utf-8", errors="replace")[-600:])
        say(subprocess.run(["powershell", "-Command", "Get-CimInstance Win32_Process | Where-Object {$_.Name -match 'python|git|gh|ssh|sh'} | Select-Object ProcessId,ParentProcessId,Name,CommandLine | Format-List"], capture_output=True, text=True).stdout[-5000:])
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        return None
    return code
steps = [("levels", "set", "all", "ask_first"), ("drill",), ("fix",), ("fix",), ("reject", "--why", "Say it more kindly"), ("fix",), ("approve",), ("reset",)]
for step in steps:
    if rookie(*step) is None: break
