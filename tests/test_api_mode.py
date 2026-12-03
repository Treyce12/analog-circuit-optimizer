import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from analog_optimizer.providers import Note
from analog_optimizer.v2.planning import Agents, Proposal
from analog_optimizer.v2.run import experiment


class ApiModeTests(unittest.TestCase):
    def test_dispatch_and_budget_all_roles(self):
        with tempfile.TemporaryDirectory() as tmp, patch("analog_optimizer.v2.planning.Provider") as factory:
            folder=Path(tmp)
            api=factory.return_value
            api.model="claude-opus-5-5"
            api.kind="claude"
            a=Agents(folder,"api-only",1)
            factory.assert_called_once_with("claude",folder)
            for role in ("planner","simulation","critic","reporter"):
                schema=Proposal if role=="planner" else Note
                value={"seed_id":0,"changes":[],"rationale":"test"} if role=="planner" else {"observation":"test"}
                api.http.return_value={"content":[{"type":"text","text":json.dumps(value)}],"usage":{"input_tokens":25,"output_tokens":10}}
                self.assertIsInstance(a.request(role,{},schema),schema)
            self.assertEqual(api.http.call_count,4)
            with self.assertRaises(ValueError):
                experiment(folder/"new","api-only",3,1,0)
