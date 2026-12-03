"""Generate the numerical tables and figures from a completed run."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def figures(directory, row):
    folder=directory/f"call-{row['call']:02d}"
    f,ad,_,cl,z,_=np.loadtxt(folder/"ac.dat").T
    t,vi,vo,*_=np.loadtxt(folder/"required.dat").T
    m=row["metrics"]
    fig,axes=plt.subplots(2,2,figsize=(11,7.4),layout="constrained")
    a,b,c,d=axes.flat
    a.semilogx(f,20*np.log10(ad),label="Open-loop differential")
    a.semilogx(f,20*np.log10(cl),label="Inverting closed loop")
    a.axvline(200000,color="0.45",ls=":",label="200 kHz limit")
    if m["bandwidth_hz"]:
        a.scatter(m["bandwidth_hz"],20*np.log10(ad[0])-3.0103,color="black",s=18)
    a.set(xlabel="Frequency (Hz)",ylabel="Gain (dB)",xlim=(100,1e7))
    a.legend(fontsize=8)
    band=(f>=99.99)&(f<=100001)
    b.semilogx(f[band],z[band]/1000)
    b.axhline(200,ls=":",color="0.4")
    b.set(xlabel="Frequency (Hz)",ylabel="Real input impedance (kΩ)")
    select=t>=0.0007
    c.plot(t[select]*1e6,vi[select],label="Input")
    c.plot(t[select]*1e6,vo[select]-m["operating_point"]["v(out)"],label="Output relative to idle")
    c.set(xlabel="Time (µs)",ylabel="Voltage (V)")
    c.legend(fontsize=8)
    heights=np.array([0]+m["harmonic_dbc"])
    d.vlines(np.arange(1,10),min(-100,min(heights)-5),heights)
    d.scatter(np.arange(1,10),heights,s=18)
    d.axhline(-30,color="0.4",ls=":")
    d.set(xlabel="Harmonic of 10 kHz",ylabel="Amplitude relative to H1 (dBc)")
    for ax in axes.flat: ax.grid(alpha=.2)
    fig.suptitle(f"Provisional amplifier · call {row['call']} · 500 mV peak into the inverting input")
    fig.savefig(folder/"evidence.png",dpi=140)
    plt.close(fig)


def export(directory):
    directory=Path(directory)
    rows=[json.loads(x) for x in (directory/"iterations.jsonl").read_text(encoding="utf-8").splitlines()]
    result=json.loads((directory/"result.json").read_text())
    summary=[]
    for r in rows:
        m=r.get("metrics",{})
        s=dict(call=r["call"],stage=r["stage"],**r["p"],decision=r["decision"])
        for key in ("gain_vv","gain_10khz_vv","rin_ohm","bandwidth_hz","thd_percent","fundamental_v","required_swing_v","swing_v","internal_w","supply_w","idle_supply_w","load_w"):
            s[key]=m.get(key)
        s["worst_harmonic_dbc"]=max(m["harmonic_dbc"]) if m else None
        for status in ("pass","fail","unknown"):
            s[status]=", ".join(k for k,v in r.get("checks",{}).items() if v==status)
        s["critic"]=r.get("critic")
        s["error"]=r.get("error")
        summary.append(s)
    with (directory/"iterations.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        w=csv.DictWriter(fp,fieldnames=summary[0].keys())
        w.writeheader()
        w.writerows(summary)
    fig,(a,b)=plt.subplots(2,1,figsize=(8,6),layout="constrained",sharex=True)
    x=[r["call"] for r in rows]
    a.plot(x,[r.get("metrics",{}).get("internal_w",np.nan) for r in rows],"o-",label="Driven amplifier dissipation")
    a.plot(x,[r.get("metrics",{}).get("supply_w",np.nan) for r in rows],"s--",label="Driven rail power")
    a.set(ylabel="Power (W)")
    a.legend()
    for status in ("pass","fail","unknown"):
        b.plot(x,[list(r["checks"].values()).count(status) if r.get("checks") else np.nan for r in rows],"o-",label=status.capitalize())
    invalid=[r["call"] for r in rows if not r.get("checks")]
    if invalid:
        b.scatter(invalid,[0]*len(invalid),color="black",marker="x",label="Invalid run")
    b.set(xlabel="Simulator call (last call repeats selected design)",ylabel="Requirement count",xticks=x)
    b.legend(ncol=3)
    fig.suptitle("Provisional search · "+("feasible design found" if result["feasible"] else "no verified feasible design"))
    if result["feasible"]:
        a.axvline(result["selected_call"],color="green",ls=":")
    fig.savefig(directory/"convergence.png",dpi=140)
    plt.close(fig)
    for r in (rows[0],rows[-1]):
        if r.get("metrics"): figures(directory,r)
    selected=next(r for r in rows if r["call"]==result["selected_call"])
    table=["# Hand reconstruction and selected trial","",
        f"Baseline call {rows[0]['call']}, selected call {selected['call']}, verification call {rows[-1]['call']}.",
        "","| Quantity | Baseline | Selected |","|---|---:|---:|"]
    for key in ("gain_vv","gain_10khz_vv","closed_gain_10khz_vv","bandwidth_hz","rin_ohm","thd_percent","required_swing_v","swing_v","load_w","supply_w","idle_supply_w","internal_w","cmrr_100hz_db"):
        table.append(f"| {key} | {rows[0]['metrics'][key]} | {selected['metrics'][key]} |")
    for k in rows[0]["checks"]:
        table.append(f"| {k} | {rows[0]['checks'][k]} | {selected['checks'][k]} |")
    table.append(f"| Input, driver and output stage shared VCC (V) | {rows[0]['p']['vcc_v']} | {selected['p']['vcc_v']} |")
    table.extend(["", "No compliant power reduction was demonstrated." if not result["feasible"] else
        f"Power reduction: {100*(1-selected['metrics']['internal_w']/rows[0]['metrics']['internal_w']):.3f}%."])
    (directory/"comparison.md").write_text("\n".join(table)+"\n",encoding="utf-8")
