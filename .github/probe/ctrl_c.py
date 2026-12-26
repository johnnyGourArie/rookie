"""In a console of its own: Ctrl+C after two seconds, while every worker is busy for fifteen."""
import ctypes, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from rookie import drill
out = open(sys.argv[1], "w")
def press():
    time.sleep(2)
    ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0)
threading.Thread(target=press, daemon=True).start()
begin = time.monotonic()
try:
    for _ in drill.side_by_side(lambda n: time.sleep(15), list(range(16)), 4): pass
    out.write("never heard")
except KeyboardInterrupt:
    out.write(f"heard after {time.monotonic() - begin:.1f} s")
out.close()
