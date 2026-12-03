"""V2 bounded planner, simulation, verification and reporting loop."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import sys

from .circuit import BASE, CFG, ROOT, make_deck, validate
from .library import INVENTORY, model_cards
from .measure import evaluate, simulate
from .planning import Agents, Note, Proposal, SpendingLimit, append, apply_changes, compact, frontier, read_lines, score

RULES={"gain_vv":">=25","bandwidth_hz":">200000 differential open loop","rin_ohm":">=200000 real, 100 Hz to 100 kHz",
    "distortion":"H2-H9 each < -30 dBc at 500 mV peak, inverting, 10 kHz","swing":">=2 V peak at actual 8 ohm load",
    "supplies":"positive rails <=5 V","stability":CFG["stability"],"architecture":CFG["hybrid_exception"],
    "power":CFG["objective"],"physical":"Fixed component construction, ratings, physical matching and working hardware require evidence."}


@contextmanager
def run_lock(folder):
    # Windows byte-range lock is automatically released after process termination.
    import msvcrt
    with (folder/".lock").open("a+b") as f:
        if not f.tell(): f.write(b"0");f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try: yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def atomic(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(path)


def equal_measurements(a,b):
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(equal_measurements(v,b[k]) for k,v in a.items())
    if isinstance(a,list):
        return len(a)==len(b) and all(equal_measurements(x,y) for x,y in zip(a,b))
    if isinstance(a,(float,int)):
        return isinstance(b,(float,int)) and math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-8)
    return a==b


def experiment(folder,mode,calls,attempts,ceiling,resume=False):
    if not 3<=calls<=30 or not 1<=attempts<=45 or not math.isfinite(ceiling) or ceiling<0:
        raise ValueError("Invalid budget")
    if mode in ("hybrid","api-only") and not ceiling>0: raise ValueError("Explicit positive --max-usd required to enable paid planning")
    folder.mkdir(parents=True,exist_ok=resume)
    with run_lock(folder):
        return execute(folder,mode,calls,attempts,ceiling,resume)


def execute(folder,mode,calls,attempts,ceiling,resume):
    manifest=dict(mode=mode,calls=calls,attempts=attempts,estimated_spend_ceiling_usd=ceiling,
        config=CFG,rules=RULES,model_sha256=hashlib.sha256(model_cards().encode()).hexdigest(),
        code_digest=hashlib.sha256(b"".join(x.read_bytes() for x in sorted(Path(__file__).parent.glob("*.py")))).hexdigest())
    path=folder/"experiment.json"
    if resume:
        if json.loads(path.read_text())!=manifest: raise ValueError("Run configuration differs")
        if (folder/"result.json").exists():return json.loads((folder/"result.json").read_text())
    else:atomic(path,manifest)
    ledger=folder/"iterations.jsonl"
    progress=folder/"proposals.jsonl"
    rows=read_lines(ledger)
    pending=folder/"pending.json"
    agents=Agents(folder,mode,ceiling)
    def annotation(role,row):
        try:return agents.request(role,compact(row),Note).observation
        except RuntimeError as exc:return str(exc)
    while not rows or rows[-1]["stage"]!="final":
        valid=[r for r in rows if "metrics" in r]
        best=min(valid,key=score,default=None)
        if pending.exists():
            row=json.loads(pending.read_text())
            if row["call"]<=len(rows):
                pending.unlink()
                continue
            saved=folder/f"call-{row['call']:02d}"/"measurements.json"
            if saved.exists():row["metrics"]=json.loads(saved.read_text())
            else:row["error"]="Interrupted call; incomplete evidence"
        else:
            if rows and best is None:raise RuntimeError("Baseline failed; inspect the preserved ngspice log")
            history=read_lines(progress)
            if not rows:stage,p,reason="baseline",BASE,"Unchanged reconstructed hand topology and model parameters"
            elif len(rows)>=calls-1 or len(history)>=attempts or (folder/"stop.json").exists():
                stage,p,reason="final",best["p"],f"Independent replay of call {best['call']}"
            else:
                stage="candidate"
                unseen=[{**BASE,**s} for s in CFG["seeds"] if not any(r["p"]=={**BASE,**s} for r in rows)]
                try:
                    if mode=="mock":
                        if not unseen:
                            atomic(folder/"stop.json",{"reason":"Deterministic proposal list exhausted"})
                            continue
                        p,reason=unseen[0],"Coordinated engineering seed from the V2 policy"
                    else:
                        context=dict(active_netlist=make_deck(best["p"]).split(".control")[0],incumbent=compact(best),
                            baseline=compact(rows[0]),frontier=[compact(r) for r in frontier(rows)[-3:]],
                            recent=[compact(r) for r in rows[-2:]],rejected=history[-2:],
                            options=CFG["choices"],quantity_policy=CFG["quantity_policy"],inventory=[(i["value"],i["quantity"]) for i in INVENTORY["parts"]],
                            prior_evidence="Separate V1 search reached only 3980 Hz. Earlier V2 deterministic run measured >200 kHz using CM=10 pF, RB=10 kΩ, local_rf=68 kΩ and shared 4.75 V. Its required-test output was 1.74 V peak. Check a larger feedback resistance and a lower rail to target about 2 V at 0.5 V input. Verify each trial independently.",
                            candidate_seeds=[dict(seed_id=i,parameters=p) for i,p in enumerate(unseen[:4])],specifications=RULES,
                            components="M1/M2 input pair; M3/M4 PMOS mirror; M5/M6 tail mirror biased by RB. CM and optional local_rf connect X to OUT. R2 pulls Y up; R3 biases drive; R1 and Rsense set the sink. Rg/Rf set inverting gain. Push-pull uses a common-emitter driver, two diode-connected transistors and complementary ballasted followers.")
                        proposal=agents.request("planner",context,Proposal)
                        if proposal.seed_id==-1:
                            p=apply_changes(best["p"],proposal)
                        elif 0<=proposal.seed_id<len(unseen[:4]) and not proposal.changes:
                            p=unseen[proposal.seed_id]
                        else:
                            raise ValueError("Invalid seed or mixed seed and custom proposal")
                        reason=proposal.rationale
                    validate(p)
                    if any(r["p"]==p for r in rows):raise ValueError("Duplicate candidate")
                except SpendingLimit as exc:
                    atomic(folder/"stop.json",{"reason":str(exc)})
                    continue
                except (ValueError,RuntimeError) as exc:
                    append(progress,dict(attempt=len(history)+1,error=str(exc)))
                    continue
                append(progress,dict(attempt=len(history)+1,p=p,reason=reason))
            row=dict(call=len(rows)+1,stage=stage,p=p,rationale=reason)
            atomic(pending,row)
            print(f"Call {row['call']}/{calls} {stage}: {p}",flush=True)
            try: row["metrics"]=simulate(folder/f"call-{row['call']:02d}",p)
            except Exception as exc:row["error"]=f"{type(exc).__name__}: {exc}"
        if "metrics" in row:row["checks"]=evaluate(row["metrics"])
        row["simulation"]=annotation("simulation",row)
        row["critic"]=annotation("critic",row)
        row["reporter"]=annotation("reporter",row)
        append(ledger,row)
        rows.append(row)
        pending.unlink(missing_ok=True)
    best=min((r for r in rows[:-1] if "metrics" in r),key=score)
    last=rows[-1]
    replay="metrics" in last and equal_measurements(best["metrics"],last["metrics"]) and last["checks"]==best["checks"]
    result=dict(mode=mode,calls=len(rows),attempts=len(read_lines(progress)),selected_call=best["call"],
        final_call=last["call"],replay_ok=replay,electrically_feasible=replay and best["checks"]["electrically_feasible"],
        component_thermal=best["checks"]["component_thermal"],full_compliance=False,
        frontier_calls=[r["call"] for r in frontier(rows)],invalid_calls=[r["call"] for r in rows if "error" in r])
    from .reporting import deliver
    deliver(folder,rows,result)
    atomic(folder/"result.json",result)
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--mode",choices=["mock","local-only","hybrid","api-only"],default="mock")
    ap.add_argument("--calls",type=int,default=12)
    ap.add_argument("--attempts",type=int,default=18)
    ap.add_argument("--max-usd",type=float,default=0)
    ap.add_argument("--resume",action="store_true")
    args=ap.parse_args()
    print(json.dumps(experiment(args.out.resolve(),args.mode,args.calls,args.attempts,args.max_usd,args.resume),indent=2))

if __name__=="__main__":main()
