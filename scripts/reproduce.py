"""Replay archived circuits or regenerate reports in a fresh output directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from analog_optimizer.spice import ROOT, executable
from analog_optimizer.v2.measure import measures, evaluate
from analog_optimizer.v2.planning import read_lines
from analog_optimizer.v2.reporting import deliver
from analog_optimizer.v2.run import equal_measurements

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["replay","report"])
    parser.add_argument("--experiment",choices=["v2-claude-30","v2-unrestricted-count"],default="v2-claude-30")
    parser.add_argument("--calls",type=int,nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    folder=ROOT/"runs"/args.experiment
    out=args.out.resolve()
    if out.is_relative_to(ROOT/"runs"):
        raise SystemExit("Choose a fresh work directory outside archived runs.")
    rows=read_lines(folder/"iterations.jsonl")
    result=json.loads((folder/"result.json").read_text())
    out.mkdir(parents=True,exist_ok=False)
    if args.action=="report":
        for idx in {1,result["final_call"]}:
            label=f"call-{idx:02d}"
            target=out/label
            target.mkdir()
            for name in ("ac.dat","required.dat"):
                shutil.copyfile(folder/label/name,target/name)
        deliver(out,rows,result)
        print(out/"comparison.md")
        return
    cards=ROOT/"circuits/v2/device-models.inc"
    if not cards.is_file(): raise SystemExit("Import the reference semiconductor models first.")
    for idx in args.calls or [1,result["selected_call"],result["final_call"]]:
        if idx<1 or idx>len(rows):raise SystemExit("Unknown call number")
        r=rows[idx-1]
        if "metrics" not in r:raise SystemExit(f"Call {idx} has no completed reference measurements.")
        label=f"call-{idx:02d}"
        target=out/label
        target.mkdir()
        shutil.copyfile(folder/label/"candidate.cir",target/"candidate.cir")
        shutil.copyfile(cards,target/"device-models.inc")
        with (target/"ngspice.log").open("w") as log:
            subprocess.run([str(executable()),"-b","candidate.cir"],cwd=target,stdout=log,stderr=subprocess.STDOUT,timeout=90,check=True)
        m=measures(target,r["p"])
        ok=equal_measurements(m,r["metrics"]) and evaluate(m)==r["checks"]
        (target/"measurements.json").write_text(json.dumps(m,indent=2))
        print(f"{label}: {'PASS' if ok else 'FAIL'} against archived metrics and decisions")
        if not ok:raise SystemExit(1)

if __name__=="__main__":main()
