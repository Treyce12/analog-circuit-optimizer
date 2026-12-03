"""D1–D7 evidence, with machine-readable metrics at full precision."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .planning import read_lines
from .bom import inventory_sheet

METRICS={"gain_vv":"Low-frequency open-loop gain (V/V)","gain_10khz_vv":"Open-loop gain at 10 kHz (V/V)",
    "bandwidth_hz":"Open-loop bandwidth (Hz)","closed_bandwidth_hz":"Closed-loop bandwidth (Hz)",
    "closed_gain_10khz_vv":"Closed-loop gain magnitude at 10 kHz","rin_ohm":"Minimum real input impedance (Ω)",
    "cmrr_100hz_db":"Matched-model CMRR at 100 Hz (dB)","phase_margin_deg":"Minimum phase margin (degrees)",
    "gain_margin_db":"Minimum gain margin when observed (dB)","fundamental_v":"Required-test fundamental (V peak)",
    "required_swing_v":"Required-test symmetric swing (V peak)","swing_v":"Tested swing capability (V peak)",
    "swing_test_input_peak_v":"Capability-test input (V peak)","thd_percent":"Required-test THD (%)",
    "idle_supply_w":"Idle supply power (W)","supply_w":"Driven supply power (W)","internal_w":"Driven internal dissipation (W)",
    "idle_load_w":"Idle DC load (W)","dc_load_w":"Driven DC load (W)","load_w":"Total driven load (W)",
    "useful_ac_w":"Fundamental load power (W)","efficiency":"Useful AC efficiency (fraction)",
    "cycle_change_v":"Maximum late cycle change (V)","small_gain_vv":"5 mV diagnostic gain (V/V)"}


def electrical_figure(folder,row):
    f,ad,_,cl,rin,_=np.loadtxt(folder/"ac.dat").T
    data=np.loadtxt(folder/"required.dat",usecols=(0,1,2))
    m=row["metrics"]
    fig,axs=plt.subplots(2,2,figsize=(10,7),layout="constrained")
    a,b,c,d=axs.flat
    a.semilogx(f,20*np.log10(ad),label="Differential open loop")
    a.semilogx(f,20*np.log10(cl),label="Closed loop")
    a.axvline(200000,ls=":",color="gray")
    a.set(xlabel="Frequency (Hz)",ylabel="Gain (dB)",xlim=(100,1e8));a.legend()
    use=(f>=99.99)&(f<=100001)
    b.semilogx(f[use],rin[use]/1000);b.axhline(200,ls=":",color="gray")
    b.set(xlabel="Frequency (Hz)",ylabel="Real input impedance (kΩ)")
    t,vi,vo=data[data[:,0]>=.0007].T
    c.plot(t*1e6,vi,label="Input");c.plot(t*1e6,vo-m["nodes"]["out"],label="Load relative to idle")
    c.legend();c.set(xlabel="Time (µs)",ylabel="Voltage (V)")
    d.stem(range(1,10),[0]+m["harmonic_dbc"],bottom=-120);d.axhline(-30,ls=":",color="gray")
    d.set(xlabel="Harmonic of 10 kHz",ylabel="Relative to H1 (dBc)")
    fig.savefig(folder/"evidence.png",dpi=140);plt.close(fig)


def deliver(folder,rows,result):
    first=rows[0]
    chosen=rows[result["selected_call"]-1]
    (folder/"selected-bom.json").write_text(json.dumps(inventory_sheet(chosen["p"]),indent=2))
    summary=[]
    for r in rows:
        m=r.get("metrics",{});check=r.get("checks",{})
        summary.append(dict(call=r["call"],run_stage=r["stage"],**r["p"],
            **{k:m.get(k) for k in METRICS},worst_harmonic_dbc=max(m["harmonic_dbc"]) if m else None,
            electrical=check.get("electrically_feasible"),component_thermal=check.get("component_thermal"),
            fails=", ".join(check.get("failed",[])),exception=r.get("error"),critic=r["critic"]))
    with (folder/"iterations.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        w=csv.DictWriter(fp,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
    fig,(a,b)=plt.subplots(2,1,sharex=True,figsize=(9,6),layout="constrained")
    x=[r["call"] for r in rows]
    for k,label in [("internal_w","Internal amplifier"),("supply_w","Total supply")]:
        a.plot(x,[r.get("metrics",{}).get(k,np.nan) for r in rows],"o-",label=label)
    a.set(ylabel="Driven power (W)");a.legend()
    if result["electrically_feasible"]:
        a.scatter(chosen["call"],chosen["metrics"]["internal_w"],marker="*",color="green",s=160,zorder=4)
    for good in (True,False):
        b.plot(x,[sum((v==0)==good for v in r["checks"]["deficit"].values()) if "checks" in r else np.nan for r in rows],"o-",label="Pass" if good else "Fail")
    b.set(xlabel="ngspice call, including final replay",ylabel="Electrical checks",xticks=x);b.legend()
    fig.savefig(folder/"convergence.png",dpi=140);plt.close(fig)
    for r in [first,rows[-1]]:
        if "metrics" in r:electrical_figure(folder/f"call-{r['call']:02d}",r)
    table=["# V2 experiment results","",f"Execution mode: {result['mode']}. Selected call {chosen['call']}. Independent replay: {result['replay_ok']}.",
        "","| Measurement | Hand reconstruction | Selected trial |","|---|---:|---:|"]
    for k,label in METRICS.items():
        def fmt(r):
            val=r["metrics"].get(k)
            return "No crossing" if val is None else f"{val:.7g}"
        table.append(f"| {label} | {fmt(first)} | {fmt(chosen)} |")
    for k in ("input","driver","output"):
        table.append(f"| {k} stage rail (V) | {first['p']['front' if k=='input' else 'rail']} | {chosen['p']['front' if k=='input' else 'rail']} |")
        table.append(f"| {k} stage driven supply power (W) | {first['metrics']['stage_supply_w'][k]:.6f} | {chosen['metrics']['stage_supply_w'][k]:.6f} |")
    for k in first["checks"]["deficit"]:
        table.append(f"| {k} | {'pass' if first['checks']['deficit'][k]==0 else 'fail'} | {'pass' if chosen['checks']['deficit'][k]==0 else 'fail'} |")
    delta=100*(1-chosen["metrics"]["internal_w"]/first["metrics"]["internal_w"])
    table.extend(["",f"Selected internal dissipation change relative to baseline: {-delta:+.3f}%.",
        f"Component/thermal status: {result['component_thermal']}. Laboratory status: unverified. Full compliance: unverified."])
    (folder/"comparison.md").write_text("\n".join(table)+"\n",encoding="utf-8")
    critique=["# Engineering assessment","",f"The selected design is {chosen['p']}. Its independently measured open-loop bandwidth is {chosen['metrics']['bandwidth_hz']:.1f} Hz. The separate closed-loop measurement is {chosen['metrics']['closed_bandwidth_hz']:.1f} Hz.",
        "",f"The selected required 500 mV run produced {chosen['metrics']['required_swing_v']:.4f} V of symmetric excursion. The separate capability test used {chosen['metrics']['swing_test_input_peak_v']:.4f} V peak input. Only the required waveform supplied H2–H9 and THD.",
        "",f"The numerical verifier found these failed electrical checks: {chosen['checks']['failed']}. Physical matching, temperatures, operating area and laboratory results remain unverified.",
        "",f"The planner's recorded reason for selecting the trial was: {chosen['rationale']}",f"Critic observation: {chosen['critic']}",
        "",f"Invalid simulator calls: {result['invalid_calls']}. Non-dominated calls: {result['frontier_calls']}. A timeout supplies no passing metrics.",
        "","The historical V1 critic mistook the tail-bias resistor for the main feedback resistor. V2 supplies the component map and active netlist. The generator fixes the 8 Ω load, topology connections and test conditions. The planner can still give an incorrect physical explanation for a valid component change. Numeric verdicts use saved simulator traces.",
        "","D1 architecture and additional manual engineering checks are in docs/v2.md. D2 exact rules and values are in experiment.json. D3 is iterations.csv and iterations.jsonl. D4 is convergence.png. D5 is comparison.md. D6 is the final call directory. Reproduction instructions and source files accompany the package."]
    (folder/"assessment.md").write_text("\n".join(critique)+"\n",encoding="utf-8")
