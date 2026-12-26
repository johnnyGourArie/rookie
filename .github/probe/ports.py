import sys, urllib.request, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from rookie.screen import pages
first = pages.make_tour(0); port = first.server_port
threading.Thread(target=first.serve_forever, daemon=True).start()
print(len(urllib.request.urlopen(f"http://127.0.0.1:{port}/").read()), "bytes from the first", flush=True)
try: pages.make_tour(port); print("a second server on the same port: allowed", flush=True)
except Exception as error: print("a second server on the same port: refused:", error, flush=True)
first.shutdown(); first.server_close()
again = pages.make_tour(port); print("after it stopped, the port can be used again at once", flush=True); again.server_close()
