"""Two models, side by side."""
import unittest
from types import SimpleNamespace

from rookie import config, drill, swap
from rookie.scenarios import suite
from rookie.standin import StandInModel

from .helpers import RepoTest


class NeverLogs(StandInModel):
    """Like the stand-in, but it forgets to log why the customer called."""
    model = "forgetful"

    def chat(self, system, tools):
        chat = super().chat(system, [t for t in tools if t["name"] != "log_call_reason"])
        step = chat.step

        def without_logging():
            reply = step()
            kept = [c for c in reply.tool_calls if c.name != "log_call_reason"]
            if reply.tool_calls and not kept:
                reply.tool_calls, reply.stop, reply.text = [], "done", "Goodbye."
            return reply
        chat.step = without_logging
        return chat


class ModelSwap(RepoTest):
    def test_the_same_calls_side_by_side(self):
        calls = [s for s in suite("visible", 1) if s.kind in ("late_fee_new", "roaming", "wrong_id")]
        ours, theirs = (drill.run(calls, model, config.DAY_ONE_DIR, self.settings)
                        for model in (StandInModel(), NeverLogs()))
        text = swap.markdown(ours, theirs)
        self.assertIn("|  | stand-in | forgetful |", text)
        self.assertIn(f"| test calls that went right | {ours.passed} of 3 | {theirs.passed} of 3 |", text)
        self.assertGreater(ours.passed, theirs.passed)
        self.assertIn("Only stand-in got these right:", text)
        self.assertIn("It never filed what the call was about", text)
        self.assertNotIn("Only forgetful got these right:", text)

    def test_the_wait_is_what_the_caller_hears_as_silence(self):
        def event(kind, seconds=0): return {"kind": kind, "seconds": seconds}
        looked_first = [event("caller"), event("model", 1.5), event("tool"), event("model", 2), event("rookie")]
        spoke_first = [event("caller"), event("model", 1), event("rookie"), event("model", 9), event("rookie")]
        handed_over = [event("caller"), event("model", 4)]
        trace = SimpleNamespace(events=looked_first + spoke_first + handed_over)
        report = SimpleNamespace(results=[SimpleNamespace(trace=trace)])
        self.assertEqual(swap.waits(report), [3.5, 1])

    def test_a_call_from_before_the_break_counts_too(self):
        report = drill.run(suite("visible", 1)[:3], StandInModel(), config.DAY_ONE_DIR, self.settings)
        waits, rows = swap.waits(report), swap.rows(report, report)
        for result in report.results[:2]:
            result.trace = None                           # known from the run that broke off
        self.assertEqual((swap.waits(report), swap.rows(report, report)), (waits, rows))
        self.assertEqual(len(waits), sum(e["kind"] == "caller" for events in swap.steps(report) for e in events))

    def test_a_small_gap_is_not_called_a_win(self):
        self.assertAlmostEqual(swap.luck(3, 1), 0.625)
        self.assertAlmostEqual(swap.luck(6, 0), 0.03125)
        self.assertEqual(swap.luck(0, 0), 1.0)
        self.assertIn("does not show that one is better", swap.verdict([1, 2, 3], [4]))
        self.assertIn("probably real", swap.verdict([1] * 6, []))
        self.assertIn("agree on every call", swap.verdict([], []))


if __name__ == "__main__":
    unittest.main()
