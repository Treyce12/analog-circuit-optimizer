"""Generate build quantities from the actual DUT, excluding simulator replicas."""
from collections import Counter
from .circuit import BASE, amplifier, output_banks
from .library import INVENTORY


def inventory_sheet(p):
    p={**BASE,**p}
    circuit,devices=amplifier(p)
    kit={str(r["value"]):r["quantity"] for r in INVENTORY["parts"]}
    resistors=Counter()
    for line in circuit.splitlines():
        if line.startswith("R"):
            name,*_,value=line.split()
            if p["stage"]=="push_pull" and name[1:].isdigit() and int(name[1:])>=10:
                resistors[p["re"]]+=output_banks(p["parallel"])[int(name[1:])%10]
            else:
                resistors[float(value)]+=1
    resistors[10000]+=2
    resistors[p["rg"]]+=1
    if p["rf"] in (880000,1080000):
        resistors[p["rf"]/4]+=4
    else:
        resistors[p["rf"]]+=1
    stock={float(str(r["value"]).replace("k",""))*(1000 if "k" in str(r["value"]) else 1):r["quantity"]
        for r in INVENTORY["parts"] if r["type"]=="Resistor"}
    count=Counter()
    for name,(model,*_) in devices.items():
        if "BJT" in model:
            count[model.split("__")[0].lstrip("Q")]+=output_banks(p["parallel"])[int(name[1:])%10] if int(name[1:])>=10 else 1
    count["CD4007"]=2
    if p["pair"]=="2N7000":count["2N7000"]=2
    entries=[dict(part=name,required=qty,kit=kit.get(name,0),additional=max(0,qty-kit.get(name,0))) for name,qty in count.items()]
    entries += [dict(part=f"{v:g} ohm fixed",required=n,kit=stock.get(v,0),additional=max(0,n-stock.get(v,0))) for v,n in sorted(resistors.items())]
    # The 1 uF input capacitor and rated 8 ohm load are separately sourced fixed bench parts.
    entries.extend([dict(part=f"{p['cm_pf']} pF Miller",required=1,kit=2 if p["cm_pf"]==100 else 0,
        additional=int(p["cm_pf"]!=100)),dict(part="1 uF input",required=1,kit=0,additional=1),
        dict(part="8 ohm suitably rated load",required=1,kit=0,additional=1)])
    return entries
