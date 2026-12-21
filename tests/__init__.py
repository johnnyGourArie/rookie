"""Tests run with no API key: the model is scripted (see rookie/standin.py)."""
import os
import tempfile

# Never touch the real state folder (levels, answers, traces) from a test.
_STATE = tempfile.TemporaryDirectory(prefix="rookie-test-")
os.environ["ROOKIE_STATE"] = _STATE.name
