import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from rookie.screen import pages
first = pages.make_tour(0)
try: pages.make_tour(first.server_port); print("a second server on the same port: allowed", flush=True)
except Exception as error: print("a second server on the same port: refused:", error, flush=True)
