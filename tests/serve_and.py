"""python3 serve_and.py REPO COMMAND... : runs the page with the scripted model on a private copy, and the command with PORT in place of {}"""
import subprocess, sys, tempfile, threading
from pathlib import Path
repo = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(repo))
import tests                                               # noqa: its own state folder, no keys
from rookie.screen import server                           # noqa
page = server.make_server("standin", None, 0, Path(tempfile.mkdtemp()))
threading.Thread(target=page.serve_forever, daemon=True).start()
subprocess.run([part.replace("{}", str(page.server_port)) for part in sys.argv[2:]])
page.shutdown()
