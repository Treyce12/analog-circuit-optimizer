"""Extract independent electrical, component and physical verdicts from saved traces."""
from pathlib import Path
import json
import subprocess
import numpy as np
from ..spice import bandwidth, executable, harmonics, sample_cycles
from .circuit import CFG, DISCRETE, NPN, PNP, amplifier, make_deck, output_banks


def crossings(f, x, target):
    """Return each crossing, interpolating linearly in x over log frequency."""
    out=[]
    for i in np.flatnonzero((x[:-1]>=target)!=(x[1:]>=target)):
        t=(target-x[i])/(x[i+1]-x[i])
        out.append((i,t,float(f[i]*(f[i+1]/f[i])**t)))
    return out


def margins(f, loop):
    db=20*np.log10(np.maximum(np.abs(loop),1e-30))
    phase=np.rad2deg(np.unwrap(np.angle(loop)))
    ug=crossings(f,db,0)
    pc=[]
    for target in range(-180,int(min(phase))-361,-360):
        pc.extend(crossings(f,phase,target))
    pm=[float(180+phase[i]+t*(phase[i+1]-phase[i])) for i,t,_ in ug]
    gm=[float(-db[i]-t*(db[i+1]-db[i])) for i,t,_ in pc]
    return dict(unity_hz=[v for _,_,v in ug],phase_margin_deg=min(pm,default=None),
        gain_margin_db=min(gm,default=None),high_end_db=float(db[-1]),
        loop_gain_10khz=float(np.interp(1e4,f,np.abs(loop))))


def measures(path,p):
    f,ad,_,cl,rin,_=np.loadtxt(path/"ac.dat").T
    cm=np.loadtxt(path/"common.dat")[:,1]
    v,i=(np.loadtxt(path/f"{s}.dat") for s in ("tv","ti"))
    if not np.array_equal(v[:,0],i[:,0]) or not np.array_equal(v[:,0],f):
        raise ValueError("Loop sweeps differ")
    tv=v[:,1]+1j*v[:,2]
    ti=i[:,1]+1j*i[:,2]
    loop=(tv*ti-1)/(tv+ti+2)
    if not np.isfinite(loop).all(): raise ValueError("Nonfinite return ratio")
    op=np.loadtxt(path/"op.dat")[1:]
    if abs(op[1]-op[6])>0.001: raise ValueError("Open-loop bias mismatch")
    traces=sample_cycles(path/"required.dat")
    vin,out,fi,di,oi,ip=traces[:6]
    cap_in,cap=sample_cycles(path/"swing.dat")
    small_in,small=sample_cycles(path/"small.dat")
    swing_input=float(np.clip(2.08/np.interp(1e4,f,cl),.55,1.))
    for sig,amplitude in [(vin,.5),(cap_in,swing_input),(small_in,.005)]:
        if abs(harmonics(sig)[0]/amplitude-1)>.001: raise ValueError("Wrong input excitation")
    if np.corrcoef(vin,out)[0,1]>=0: raise ValueError("Closed-loop sign is invalid")
    peak,h,thd=harmonics(out)
    def swing(w):return float(min(op[1]-min(w),max(w)-op[1]))
    swings=[swing(w) for w in (out,cap) if max(harmonics(w)[1])<-30]
    stage=dict(input=float(-p["front"]*fi.mean()),driver=float(-p["rail"]*di.mean()),output=float(-p["rail"]*oi.mean()))
    supply=sum(stage.values())
    load=float(np.mean(out**2)/8)
    useful=float(peak**2/16)
    dc=float(out.mean()**2/8)
    device={}
    pos=0
    mos_op=iter(np.loadtxt(path/"mos_regions.dat")[1:])
    for name,(model,*_) in amplifier(p)[1].items():
        power,current,vds,vgs=traces[6+4*pos:10+4*pos]
        p0,i0,v0,g0=op[11+4*pos:15+4*pos]
        count=output_banks(p["parallel"])[int(name[1:])%10] if name.startswith("q") and int(name[1:])>=10 else 1
        power,current,p0,i0=power/count,current/count,p0/count,i0/count
        pos+=1
        # Datasheet reference screen for the ST BD135/136 family at <=25 C ambient.
        screen="unknown"
        if model in (NPN,PNP):
            ok=max(abs(v0),np.max(abs(vds)))<=45 and max(abs(i0),np.max(abs(current)))<=1.5 and max(p0,power.mean())<=1.25
            screen="within-reference" if ok else "fail"
        elif model.startswith("2N3904"):
            ok=max(abs(v0),np.max(abs(vds)))<=40 and max(abs(i0),np.max(abs(current)))<=0.2 and max(p0,power.mean())<=0.625
            screen="within-reference" if ok else "fail"
        polarity=-1 if "PNP" in model else 1
        device[name]=dict(model=model,identical_device_count=count,idle_current_a=float(i0),idle_vds_v=float(v0),
            idle_vgs_v=float(g0),idle_power_w=float(p0),average_w=float(power.mean()),peak_w=float(power.max()),
            peak_current_a=float(max(abs(current))),peak_vds_v=float(max(abs(vds))),screen=screen,
            dc_bc_forward_v=float(polarity*(g0-v0)) if name.startswith("q") else None)
        if name.startswith("q"):
            device[name]["dc_region_screen"]=("low-current" if abs(i0)<1e-6 else
                "both-junctions-forward" if polarity*(g0-v0)>0.45 else "forward-active candidate")
        elif model!=DISCRETE:
            sat,threshold=next(mos_op),next(mos_op)
            device[name].update(vdsat_v=float(sat),vth_v=float(threshold),dc_region_screen=
                "below threshold" if abs(g0)<abs(threshold) else "saturation" if abs(v0)>=abs(sat) else "linear")
    band=(f>=99.99)&(f<=100001)
    m=dict(gain_vv=float(ad[0]),gain_10khz_vv=float(np.interp(10000,f,ad)),bandwidth_hz=bandwidth(f,ad),
        closed_gain_10khz_vv=float(np.interp(1e4,f,cl)),closed_bandwidth_hz=bandwidth(f,cl),
        rin_ohm=float(min(rin[band])),cmrr_100hz_db=float(20*np.log10(np.interp(100,f,ad)/np.interp(100,f,cm))),
        thd_percent=thd,harmonic_dbc=h,fundamental_v=peak,small_gain_vv=harmonics(small)[0]/.005,
        required_swing_v=swing(out),swing_test_input_peak_v=swing_input,swing_v=max([0.]+swings),stage_supply_w=stage,supply_w=supply,
        idle_supply_w=float(-np.dot(op[2:5],[p["front"],p["rail"],p["rail"]])),idle_load_w=float(op[1]**2/8),
        load_w=load,dc_load_w=dc,ac_load_w=load-dc,useful_ac_w=useful,efficiency=useful/supply,
        internal_w=supply+float(np.mean(vin*ip))-load,
        cycle_change_v=float(np.max(np.abs(out[-1024:]-out[-2048:-1024]))),
        nodes=dict(zip(["out","open_out","x","mirror","tail","bias"],op[[1,6,7,8,9,10]].tolist())),
        devices=device,**margins(f,loop))
    if m["internal_w"]<0 or m["supply_w"]<=0 or m["efficiency"]>1:
        raise ValueError("Nonphysical energy balance")
    json.dumps(m,allow_nan=False)
    return m


def evaluate(m):
    lim=CFG["stability"]
    deficit={}
    for key,target in [("gain_vv",25),("rin_ohm",200000),("bandwidth_hz",200000),("swing_v",2),("phase_margin_deg",lim["min_phase_margin_deg"])]:
        val=m[key]
        deficit[key]=max(0,1-val/target) if val is not None else 1.
    if m["bandwidth_hz"]==200000: deficit["bandwidth_hz"]=1e-12
    deficit["harmonics"]=max(0,10**((max(m["harmonic_dbc"])+30)/20)-1)
    if max(m["harmonic_dbc"])==-30: deficit["harmonics"]=1e-12
    gm=m["gain_margin_db"]
    deficit["gain_margin"]=max(0,1-gm/lim["min_gain_margin_db"]) if gm is not None else float(m["high_end_db"]>=-20)
    deficit["late_cycle_repeatability"]=max(0,m["cycle_change_v"]/lim["cycle_change_v"]-1)
    failed=[k for k,v in deficit.items() if v>0]
    physical="fail" if any(d["screen"]=="fail" for d in m["devices"].values()) else "unverified"
    return dict(electrically_feasible=not failed,failed=failed,deficit=deficit,
        component_thermal=physical,laboratory="unverified",full_compliance=False)


def simulate(folder,p):
    folder.mkdir(exist_ok=False)
    (folder/"candidate.cir").write_text(make_deck(p))
    with (folder/"ngspice.log").open("w") as log:
        subprocess.run([str(executable()),"-b","candidate.cir"],cwd=folder,stdout=log,stderr=subprocess.STDOUT,timeout=65,check=True)
    if "fourier analysis" not in (folder/"ngspice.log").read_text(errors="replace").lower():
        raise ValueError("Required Fourier analysis missing")
    m=measures(folder,p)
    (folder/"measurements.json").write_text(json.dumps(m,indent=2))
    return m
