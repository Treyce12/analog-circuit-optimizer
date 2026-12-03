"""Controlled circuit assembly. Device and bench text never comes from a planner."""
import json
from .library import model_cards, PARTS, ROOT

CFG=json.loads((ROOT/"configs/v2.json").read_text())
BASE=CFG["baseline"]
N="CD4007N__MOS__1"
P="CD4007P__MOS__1"
DISCRETE="2N7000/ON__MOS__1"
PNP="QBD136__BJT_PNP__1"
NPN="QBD135__BJT_NPN__1"
SMALL="2N3904__BJT_NPN__1"


def output_banks(count):
    """Retain individual legacy probes, group extra identical parallel devices."""
    return [1]*count if count<=3 else [1,count-1]


def validate(p):
    if set(p)!=set(BASE):
        raise ValueError("Unexpected or missing circuit parameter")
    for k,values in CFG["choices"].items():
        if k=="parallel":
            if type(p[k]) is not int or p[k]<=0:
                raise ValueError("Parallel device count must be a positive integer")
            continue
        if isinstance(p[k],bool) or p[k] not in values:
            raise ValueError(f"Invalid {k}: {p[k]}")
    if p["front"]>p["rail"]:
        raise ValueError("Input supply must be derived from the available rail")
    if p["stage"]=="push_pull" and any(p[k]!=BASE[k] for k in ("driver","r1","rsense","r2")):
        raise ValueError("Unused sink/driver controls must remain nominal in push-pull stage")
    return p


def amplifier(p):
    validate(p)
    lines=[".subckt amplifier minus plus out front driver rail"]
    devices={}
    def fet(i,d,g,s,b,model):
        if model==DISCRETE:
            lines.extend([f"Vdm{i} {d} md{i} 0",f"Vgm{i} {g} mg{i} 0",f"X{i} md{i} mg{i} {s} {model}"])
        else:
            lines.append(f"M{i} {d} {g} {s} {b} {model} "+" ".join(PARTS[model][6:]))
        devices[f"m{i}"]=(model,d,g,s)
    def bjt(i,c,b,e,model,count=1):
        multiplier=f" m={count}" if count!=1 else ""
        lines.append(f"Q{i} {c} {b} {e} {model}{multiplier}")
        devices[f"q{i}"]=(model,c,b,e)
    def resistor(name,a,b,r):
        lines.append(f"R{name} {a} {b} {r}")
    pair=N if p["pair"]=="CD4007" else DISCRETE
    for i,d,g in [(1,"mirror","minus"),(2,"x","plus")]:
        s=f"s{i}" if p["deg"] else "tail"
        fet(i,d,g,s,"0",pair)
        if p["deg"]: resistor(f"deg{i}",s,"tail",p["deg"])
    fet(3,"mirror","mirror","front","front",P)
    fet(4,"x","mirror","front","front",P)
    fet(5,"bias","bias","0","0",N)
    fet(6,"tail","bias","0","0",N)
    resistor("B","front","bias",p["rb"])
    npn,pnp=(NPN,PNP) if p["output_family"]=="BD135/136" else ("2N2222A__BJT_NPN__1","2N2907A__BJT_PNP__1")
    lines.append(f"CM x out {p['cm_pf']}p")
    if p["local_rf"]: resistor("local","out","x",p["local_rf"])
    if p["stage"]=="sink":
        drv="2N"+p["driver"]+"__BJT_PNP__1"
        resistor("2","driver","y",p["r2"])
        resistor("3","driver","drive",p["r3"])
        resistor("1","driver","sinkbase",p["r1"])
        resistor("5","rail","emitter",p["re"])
        resistor("6","sense","0",p["rsense"])
        for i,n in enumerate(output_banks(p["parallel"])): bjt(10+i,"out","drive","emitter",pnp,n)
        bjt(3,"out","sinkbase","sense",npn)
        bjt(4,"0","x","y",drv)
        bjt(5,"0","y","drive",drv)
        bjt(6,"sinkbase","sense","0",SMALL)
    else:
        # NPN common-emitter driver sets lower base. Two diode-connected BJTs bias the followers.
        resistor("pull","driver","upper",p["r3"])
        resistor("driver","de","0",100)
        bjt(3,"lower","x","de",SMALL)
        bjt(4,"upper","upper","middle",SMALL)
        bjt(5,"middle","middle","lower",SMALL)
        for i,n in enumerate(output_banks(p["parallel"])):
            for j,collector,base,model in [(10,"rail","upper",npn),(20,"0","lower",pnp)]:
                e=f"emit{j+i}"
                bjt(j+i,collector,base,e,model,n)
                resistor(j+i,e,"out",p["re"]/n)
    return "\n".join(lines+[".ends amplifier"]),devices


def make_deck(p):
    body,dev=amplifier(p)
    ac="ac dec 60 10 100meg"
    # Positive currents into DUT at the input and from each stage supply.
    nets=f"""ECEN326 V2 loaded amplifier
{model_cards()}
{body}
Vf front 0 {p['front']}
Vd driver 0 {p['rail']}
Vo rail 0 {p['rail']}
Vin src 0 dc 0 ac 1 sin(0 .5 10k)
Escale port 0 src 0 1
Vport port in 0
C1 in cp 1u
Rg cp minus {p['rg']}
Rf fb minus {p['rf']}
Vtest out tap 0 ac 0
Vsense tap fb 0
Itest 0 tap 0 ac 0
Rtop front ref 10k
Rbottom ref 0 10k
Xdut minus ref out front driver rail amplifier
RL out 0 8
* Separate replica keeps identical DC feedback and load. Exclude its rail powers.
Vfr front2 0 {p['front']}
Vor rail2 0 {p['rail']}
Xopen gm gp out2 front2 rail2 rail2 amplifier
RLrep out2 0 8
Rfr out2 minus2 {p['rf']}
Rgr minus2 cp2 {p['rg']}
Cgr cp2 0 1u
Rref1 front2 ref2 10k
Rref2 ref2 0 10k
Lbm minus2 gm 1e9
Lbp ref2 gp 1e9
Cgm gm acm 1
Cgp gp acp 1
Vgm acm 0 0 ac .5 180
Vgp acp 0 0 ac .5
.options reltol=1e-6 abstol=1e-12 vntol=1e-8 {'method=gear maxord=2' if p['stage']=='push_pull' else ''}
"""
    def voltage(node):
        if node=="0": return "0"
        if node in ("minus","out","front","driver","rail"): return f"v({node})"
        if node=="plus": return "v(ref)"
        return f"v(xdut.{node})"
    currents=[]
    quantities=[]
    for name,(model,d,g,s) in dev.items():
        prefix=f"@{name[0]}.xdut.{name}"
        drain=f"i(v.xdut.vd{name})" if model==DISCRETE else prefix+("[ic]" if name.startswith("q") else "[id]")
        currents.append(drain)
        vds=f"({voltage(d)}-{voltage(s)})"
        vgs=f"({voltage(g)}-{voltage(s)})"
        sign=-1 if model==P else 1
        power=f"{sign}*{vds}*{drain}"
        if model==DISCRETE:
            power+=f"+{vgs}*i(v.xdut.vg{name})"
        if name.startswith("q"):
            base=prefix+"[ib]"
            currents.append(base)
            power+=f"+{vgs}*{base}"
        quantities.extend([power,drain,vds,vgs])
    # ngspice wrdata accepts vector names. Define expressions before writing each trace.
    lets="\n".join(f"let z{i} = {v}" for i,v in enumerate(quantities))
    vectors=" ".join(f"z{i}" for i in range(len(quantities)))
    mos_op=" ".join(f"@m.xdut.{name}[{field}]" for name,(model,*_) in dev.items() if name.startswith("m") and model!=DISCRETE for field in ("vdsat","vth"))
    common="v(in) v(out) i(Vf) i(Vd) i(Vo) i(Vport)"
    control=f""".control
set noaskquit
set wr_singlescale
set numdgt=15
save all {' '.join(currents)}
op
{lets}
wrdata mos_regions.dat {mos_op}
wrdata op.dat {common} v(out2) v(xdut.x) v(xdut.mirror) v(xdut.tail) v(xdut.bias) {vectors}
{ac}
let ad=v(out2)/(v(gp)-v(gm))
let z=v(in)/i(Vport)
wrdata ac.dat mag(ad) ph(ad) mag(v(out)/v(in)) real(z) imag(z)
let clmag=mag(v(out)/v(in))
meas ac gain10 find clmag at=10k
let drive_factor=min(2.0,max(1.1,4.16/gain10))
set swingfactor=$&drive_factor
alter @vgm[acphase]=0
{ac}
wrdata common.dat mag(v(out2)/v(gp))
alter @vin[acmag]=0
alter @vtest[acmag]=1
{ac}
let tv=-v(out)/v(fb)
wrdata tv.dat real(tv) imag(tv)
alter @vtest[acmag]=0
alter @itest[acmag]=1
{ac}
let ti=-i(vtest)/i(vsense)
wrdata ti.dat real(ti) imag(ti)
tran .1u 1m 0 .1u
{lets}
wrdata required.dat {common} {vectors}
fourier 10k v(out)
alter @escale[gain]=$swingfactor
tran .1u 1m 0 .1u
wrdata swing.dat v(in) v(out)
alter @escale[gain]=0.01
tran .1u 1m 0 .1u
wrdata small.dat v(in) v(out)
quit
.endc
.end
"""
    return nets+control
