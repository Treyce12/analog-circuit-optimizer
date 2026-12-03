"""Four LangGraph roles with a bounded simulator budget and independent final replay."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import TypedDict
from langgraph.graph import END, START, StateGraph

from .providers import Choice, Note, Provider
from .spice import POLICY, ROOT, executable, simulate

RULES = {
    "gain":"Low-frequency loaded differential |Av| >= 25 V/V",
    "rin":"Minimum real input impedance across 100 Hz to 100 kHz >= 200000 ohm",
    "bandwidth":"Loaded open-loop upper half-power frequency > 200000 Hz",
    "harmonics":"Each resolved harmonic H2-H9 < -30 dBc, 0.5 V peak at 10 kHz, inverting loop",
    "swing":"Symmetric 2 V peak capability into 8 ohm, distortion-screened",
    "rail":"Shared rail <= 5 V, baseline 5 V", "load":"8 ohm fixed",
    "topology":"Hybrid CMOS/BJT two-stage with Miller compensation",
    "resistors":"All fixed stock values or documented standard-value combinations",
    "ratings":"Device identity, current, thermal limits and operating area verified",
    "matching":"Physical CMOS matching characterization table supplied",
    "lab":"Working hardware demonstration and required measurements"
}


def verify(m,p):
    def decision(ok):
        return "pass" if ok else "fail"
    return dict(gain=decision(m["gain_vv"]>=25),rin=decision(m["rin_ohm"]>=200000),
        bandwidth="unknown" if m["bandwidth_hz"] is None else decision(m["bandwidth_hz"]>200000),
        harmonics=decision(max(m["harmonic_dbc"]) < -30),swing=decision(m["swing_v"]>=2),
        rail=decision(0<p["vcc_v"]<=5),load="pass",topology="pass",resistors="unknown",
        ratings="unknown",matching="unknown",lab="unknown")


def rank(row):
    checks, m = row["checks"],row["metrics"]
    fails = list(checks.values()).count("fail")
    unknown = list(checks.values()).count("unknown")
    deficits = [max(0,1-m["gain_vv"]/25), max(0,1-m["rin_ohm"]/200000),
        max(0,1-(m["bandwidth_hz"] or 0)/200000),max(0,1-m["swing_v"]/2),
        max(0,(max(m["harmonic_dbc"])+30)/30)]
    return fails+unknown, fails, sum(deficits), m["internal_w"]


class State(TypedDict, total=False):
    stage: str
    p: dict
    rationale: str
    row: dict
    attempts: int
    calls: int


def run(folder, mode, budget, attempts, resume=False):
    if budget < 3 or budget > POLICY["max_calls"] or not 1 <= attempts <= POLICY["max_attempts"]:
        raise ValueError("Invalid experiment budget or attempt limit")
    exe = executable()
    folder.mkdir(parents=True,exist_ok=resume)
    config=dict(mode=mode, profile=POLICY, rules=RULES,
        objective="Minimize driven internal amplifier dissipation at the required excitation among feasible candidates",
        budget=budget,attempt_limit=attempts, simulator=str(exe))
    manifest=folder/"experiment.json"
    if resume:
        if json.loads(manifest.read_text()) != config or (folder/"result.json").exists():
            raise ValueError("Resume requires a matching, unfinished experiment")
    else:
        manifest.write_text(json.dumps(config,indent=2))
    worker = Provider("mock" if mode=="mock" else "local",folder)
    planner = Provider("claude",folder) if mode=="hybrid" else worker
    for agent,provider in [("critic",worker),("planner",planner)]:
        if provider.kind != "mock":
            provider.ask(agent,{"task":"Connectivity and schema check only.","menu":[{"id":0}]},Choice if agent=="planner" else Note)
    ledger=folder/"iterations.jsonl"
    history = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()] if resume and ledger.exists() else []
    best = min((r for r in history if "metrics" in r and r["stage"]!="final"),key=rank,default=None)

    def compact(record):
        m=record.get("metrics",{})
        return dict(stage=record["stage"],p=record["p"], bandwidth_hz=m.get("bandwidth_hz"),
            swing_v=m.get("swing_v"), internal_w=m.get("internal_w"), gain=m.get("gain_vv"),
            worst_dbc=max(m["harmonic_dbc"]) if m else None, checks=record.get("checks"),
            critic=record.get("critic"),reporter=record.get("reporter"), error=record.get("error"))

    def plan(state):
        if not history:
            return dict(stage="baseline",p=POLICY["baseline"],rationale="Reconstructed report hand design")
        seen = [r["p"] for r in history]
        menu=[]
        for anchor in [best["p"], POLICY["baseline"]]:
            for axis,values in POLICY["choices"].items():
                for value in values:
                    trial={**anchor,axis:value}
                    if trial not in seen and trial not in menu:
                        menu.append(trial)
        if not menu or state["calls"]>=budget-1 or state["attempts"]>=attempts:
            return dict(stage="final",p=best["p"],rationale=f"Repeat best evaluated design, call {best['call']}")
        options=[{"id":i,"parameters":p} for i,p in enumerate(menu)]
        context=dict(constraints=RULES,objective="Feasibility first, then minimize internal_w. Prefer smaller normalized deficits among infeasible trials.",
            menu=options,baseline=compact(history[0]),best=compact(best),recent=[compact(r) for r in history[-2:]])
        try:
            choice=planner.ask("planner",context,Choice)
        except RuntimeError as e:
            row=dict(stage="proposal",p={},error=str(e),decision="invalid")
            with (folder/"rejected-proposals.jsonl").open("a") as f:
                f.write(json.dumps(row)+"\n")
            return dict(stage="invalid",attempts=state["attempts"]+1)
        return dict(stage="candidate",p=menu[choice.candidate_id],rationale=choice.rationale,attempts=state["attempts"]+1)

    def simulation(state):
        call=state["calls"]+1
        row=dict(call=call,stage=state["stage"],p=state["p"],rationale=state["rationale"])
        (folder/"pending.json").write_text(json.dumps(row,indent=2))
        try:
            row["metrics"]=simulate(folder/f"call-{call:02d}",row["p"],exe)
        except Exception as e:
            row["error"]=f"{type(e).__name__}: {e}"
        return dict(row=row,calls=call)

    def note(role,row):
        try:
            return worker.ask(role,{"current":compact(row),"baseline":compact(history[0]) if history else None},Note).observation
        except RuntimeError as e:
            return "Provider error: "+str(e)

    def critic(state):
        row=state["row"].copy()
        row["simulation_note"]=note("simulation",row)
        if "metrics" in row:
            row["checks"]=verify(row["metrics"],row["p"])
            row["decision"]="accept" if set(row["checks"].values())=={"pass"} else "reject"
        else:
            row["decision"]="invalid"
        row["critic"]=note("critic",row)
        return dict(row=row)

    def report(state):
        nonlocal best
        row=state["row"].copy()
        row["reporter"]=note("reporter",row)
        history.append(row)
        with (folder/"iterations.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(row,allow_nan=False)+"\n")
        (folder/"pending.json").unlink(missing_ok=True)
        if "metrics" in row and row["stage"]!="final" and (best is None or rank(row)<rank(best)):
            best=row
        if row["stage"]=="baseline" and best is None:
            raise RuntimeError("Baseline simulation failed. See recorded evidence.")
        return dict(row=row)

    graph=StateGraph(State)
    for name,fn in [("planner",plan),("simulation",simulation),("critic",critic),("reporter",report)]:
        graph.add_node(name,fn)
    initial=dict(attempts=sum(r["stage"]=="candidate" for r in history),calls=len(history))
    if resume:
        bad_proposals=folder/"rejected-proposals.jsonl"
        if bad_proposals.exists():
            initial["attempts"]+=len(bad_proposals.read_text().splitlines())
        pending=folder/"pending.json"
        if pending.exists():
            row=json.loads(pending.read_text())
            if row["call"]==len(history)+1:
                measurements=folder/f"call-{row['call']:02d}"/"measurements.json"
                if measurements.exists():
                    row["metrics"]=json.loads(measurements.read_text())
                else:
                    row["error"]="Interrupted before complete measurements were persisted"
                initial.update(stage=row["stage"],row=row,calls=row["call"])
                initial["attempts"]+=int(row["stage"]=="candidate")
    graph.add_edge(START,"critic" if "row" in initial else "planner")
    graph.add_conditional_edges("planner",lambda s:"planner" if s["stage"]=="invalid" else "simulation")
    graph.add_edge("simulation","critic")
    graph.add_edge("critic","reporter")
    graph.add_conditional_edges("reporter",lambda s:END if s["stage"]=="final" else "planner")
    final=graph.compile().invoke(initial,config={"recursion_limit":8*(budget+attempts)})
    last=history[-1]
    replay_ok="metrics" in last and all(
        math.isclose(last["metrics"][k],best["metrics"][k],rel_tol=1e-5,abs_tol=1e-8)
        for k in ("gain_vv","internal_w","swing_v","thd_percent","rin_ohm")
    ) and last["metrics"]["bandwidth_hz"]==best["metrics"]["bandwidth_hz"] and last["checks"]==best["checks"]
    summary=dict(selected_call=best["call"],final_call=last["call"],replay_ok=replay_ok,
        feasible=best["decision"]=="accept" and replay_ok,attempts=final["attempts"],calls=final["calls"])
    (folder/"result.json").write_text(json.dumps(summary,indent=2))
    from .report import export
    export(folder)
    return summary


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["local-only","hybrid","mock"],default="hybrid")
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--calls",default=20,type=int)
    parser.add_argument("--attempts",default=30,type=int)
    parser.add_argument("--resume",action="store_true")
    args=parser.parse_args()
    print(json.dumps(run(args.out.resolve(),args.mode,args.calls,args.attempts,args.resume),indent=2))

if __name__=="__main__":
    main()
