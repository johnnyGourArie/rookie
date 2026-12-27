"""The tests need no API key: the model is scripted (see rookie/standin.py).

And they see nothing of whoever runs them: no keys and settings, no trust levels, no rules that Rookie has learned, no
repaired mistakes, no voice. So they cost nothing, and they come out the same for everybody. That matters on GitHub too:
a repair may only be accepted while they are green.
"""
import os
import tempfile
from pathlib import Path

from rookie import config, home_voice, scenarios

from .helpers import trained

_FOLDER = tempfile.TemporaryDirectory(prefix="rookie-test-")
_OWN = Path(_FOLDER.name)
for _name in list(os.environ):
    if _name.startswith(("ROOKIE_", "ANTHROPIC_", "OPENAI_", "ELEVENLABS_", "GEMINI_")):
        del os.environ[_name]
os.environ["ROOKIE_STATE"] = str(_OWN / "state")
config.DOTENV = _OWN / ".env"
config.SKILLS_DIR = trained(_OWN / "skills")
scenarios.REGRESSIONS = _OWN / "regressions"
home_voice.FOLDER = _OWN / "voice"
