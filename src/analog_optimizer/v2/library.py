"""Retain the exported pin order, geometry and model provenance."""
import json
from pathlib import Path
import re
import subprocess
import numpy as np
from ..spice import ROOT, executable

LIB = ROOT/"circuits/v2"
MODEL_INCLUDE = LIB / "device-models.inc"
PARTS = json.loads((LIB / "instances.json").read_text())

def model_cards():
    if not MODEL_INCLUDE.exists():
        raise FileNotFoundError("Reference models missing. Run scripts/import_models.py with your licensed export.")
    return MODEL_INCLUDE.read_text()

INVENTORY = json.loads((LIB/"inventory.json").read_text())


def qualify(folder):
    """Drive all nine devices independently in one ngspice call, sweep bias off/on."""
    folder.mkdir(parents=True,exist_ok=False)
    lines=["Exported device transfer checks", model_cards(),"Vstep s 0 0"]
    names=[]
    for i,(model,row) in enumerate(PARTS.items()):
        kind=row[0][0]
        negative="PNP" in model or "4007P" in model
        sign=-1 if negative else 1
        drive=0.67 if kind=="q" else 4.5
        lines.extend([f"V{i} d{i} 0 {2*sign}",f"E{i} g{i} 0 s 0 {drive*sign}"])
        pins=f"d{i} g{i} 0"
        if kind=="m":
            lines.append(f"M{i} {pins} 0 {model} "+" ".join(row[6:]))
        else:
            lines.append(f"{kind}{i} {pins} {model}")
        names.append(f"i(V{i})")
    lines.extend([".control","set wr_singlescale","dc Vstep 0 1 1","wrdata transfer.dat "+" ".join(names),"quit",".endc",".end"])
    (folder/"devices.cir").write_text("\n".join(lines)+"\n")
    with (folder/"ngspice.log").open("w") as log:
        subprocess.run([str(executable()),"-b","devices.cir"],cwd=folder,stdout=log,stderr=subprocess.STDOUT,timeout=30,check=True)
    off,on=np.abs(np.loadtxt(folder/"transfer.dat")[:,1:])
    result={name:{"off_a":float(off[i]),"on_a":float(on[i]),"pass":bool(on[i]>max(1e-6,10*off[i]))} for i,name in enumerate(PARTS)}
    (folder/"models.json").write_text(json.dumps(result,indent=2))
    if len(result)!=9 or not all(x["pass"] for x in result.values()):
        raise ValueError("Device qualification failed")
    return result
