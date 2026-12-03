import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

from analog_optimizer.v2.bom import inventory_sheet
from analog_optimizer.v2.circuit import BASE, make_deck, validate
from analog_optimizer.v2.library import PARTS
from analog_optimizer.v2.measure import evaluate, margins, measures
from analog_optimizer.v2.planning import Agents, Change, Proposal, apply_changes, Note, SpendingLimit
from analog_optimizer.v2.run import ROOT, equal_measurements, experiment


class V2Tests(unittest.TestCase):
    def test_model_pins_and_qualification(self):
        qual=json.loads((ROOT/"runs/v2-qualification/models.json").read_text())
        self.assertEqual(set(PARTS),set(qual))
        self.assertTrue(all(part["pass"] for part in qual.values()))
        self.assertEqual(len(qual),9)
        self.assertIn("X1 md1 mg1 tail 2N7000/ON",make_deck(dict(BASE,pair="2N7000")))

    def test_multiple_changes_and_guards(self):
        prop=Proposal(seed_id=-1,changes=[Change(name="rb",value="10000"),Change(name="cm_pf",value="10")],rationale="test")
        p=apply_changes(BASE,prop)
        self.assertEqual((p["rb"],p["cm_pf"]),(10000,10))
        for changes in (dict(load=10),dict(pair="ideal"),dict(rail=7),dict(front=5,rail=4.5),dict(cm_pf=True)):
            with self.assertRaises(ValueError):validate(dict(BASE,**changes))

    def test_inventory_realizations(self):
        b={x["part"]:x for x in inventory_sheet(dict(BASE,pair="2N7000",rf=1080000))}
        self.assertEqual(b["2N7000"]["additional"],0)
        self.assertEqual(b["CD4007"]["required"],2)
        self.assertEqual(b["270000 ohm fixed"]["required"],4)
        self.assertEqual(b["BD136"]["additional"],2)

    def test_counts_are_unrestricted_by_kit(self):
        p=dict(BASE,stage="push_pull",parallel=19)
        self.assertIn("m=18",make_deck(p))
        stock={x["part"]:x["required"] for x in inventory_sheet(p)}
        self.assertEqual(stock["BD135"],19)
        self.assertEqual(stock["BD136"],19)
        self.assertEqual(stock["0.22 ohm fixed"],38)
        with self.assertRaises(ValueError): validate(dict(p,parallel=2.5))

    def test_return_ratio_and_margins(self):
        f=np.geomspace(1,1e8,1000)
        transfer=100/(1+1j*f/1000)
        ratio=0.003
        tv=transfer+ratio
        ti=(1+transfer)/ratio
        result=margins(f,(tv*ti-1)/(tv+ti+2))
        self.assertAlmostEqual(result["unity_hz"][0],100000/(1+ratio),delta=20)
        self.assertTrue(90<result["phase_margin_deg"]<91)
        self.assertIsNone(result["gain_margin_db"])

    def test_replay_boundary_and_unknowns(self):
        run=ROOT/"runs/v2-unrestricted-count"
        result=json.loads((run/"result.json").read_text())
        p=json.loads((run/"experiment.json").read_text())["config"]["baseline"]
        m=measures(run/"call-01",p)
        self.assertFalse(evaluate(m)["full_compliance"])
        self.assertIn("bandwidth_hz",evaluate(dict(m,bandwidth_hz=200000))["failed"])
        self.assertIn("harmonics",evaluate(dict(m,harmonic_dbc=[-30.]))["failed"])
        read=lambda k:json.loads((run/f"call-{k:02d}"/"measurements.json").read_text())
        self.assertTrue(equal_measurements(read(result["selected_call"]),read(result["final_call"])))

    def test_paid_guard_and_reservations(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            with self.assertRaises(ValueError):experiment(path/"unused","hybrid",3,1,0)
            with patch("analog_optimizer.v2.planning.Provider") as cls:
                provider=cls.return_value
                provider.kind="claude"
                provider.model="claude-opus-5-5"
                a=Agents(path,"hybrid",.001)
                with self.assertRaises(SpendingLimit):a.request("planner",{},Note)
                provider.http.assert_not_called()
                a.ceiling=1
                provider.http.return_value={"content":[{"type":"text","text":'{"observation":"ok"}'}],
                    "usage":{"input_tokens":100,"output_tokens":20}}
                a.request("planner",{},Note)
                events=[json.loads(x) for x in (path/"usage.jsonl").read_text().splitlines()]
                self.assertAlmostEqual(sum(x["change_usd"] for x in events),.0008)
