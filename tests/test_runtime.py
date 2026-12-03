import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analog_optimizer.flow import run
from analog_optimizer.providers import Note, Provider


class RuntimeTests(unittest.TestCase):
    def test_provider_retries_json_then_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider=Provider("mock",Path(tmp))
            provider.kind="local"
            def response(content):
                return {"choices":[{"message":{"content":content}}]}
            with patch.object(provider,"http",side_effect=[ConnectionResetError("reset"),
                    response("{}"),response('{"observation":"Recovered"}')]):
                answer=provider.ask("critic",{"example":True},Note)
            self.assertEqual(answer.observation,"Recovered")
            calls=[json.loads(x) for x in (Path(tmp)/"provider.jsonl").read_text().splitlines()]
            self.assertEqual([bool(x["error"]) for x in calls],[True,True,False])

    def test_budget_and_final_repeat(self):
        measurements=dict(gain_vv=100.,rin_ohm=210000.,bandwidth_hz=10000.,harmonic_dbc=[-50.],
            thd_percent=0.1,swing_v=2.01,internal_w=0.5)
        with tempfile.TemporaryDirectory() as tmp, patch("analog_optimizer.flow.executable",return_value=Path("unused")), patch(
                "analog_optimizer.flow.simulate",return_value=measurements) as sim, patch("analog_optimizer.report.export"):
            out=Path(tmp)/"run"
            result=run(out,"mock",3,2)
            rows=[json.loads(x) for x in (out/"iterations.jsonl").read_text().splitlines()]
            self.assertEqual(sim.call_count,3)
            self.assertEqual([r["stage"] for r in rows],["baseline","candidate","final"])
            self.assertTrue(result["replay_ok"])
            self.assertFalse(result["feasible"])
            self.assertEqual(rows[-1]["p"],rows[result["selected_call"]-1]["p"])
