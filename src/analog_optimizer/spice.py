"""Build an isolated, self-contained deck and extract metrics from its traces."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
POLICY = json.loads((ROOT / "configs/provisional.json").read_text())
DC_NODES = "v(out) v(minus) v(ref) v(rail) " + " ".join(
    f"v(xdut.{n})" for n in "bias drive mirror sense tail x y sinkbase emitter".split()
)
BJT_TERMINALS = [("out", "xdut.drive", "xdut.emitter")] * 2 + [
    ("out", "xdut.sinkbase", "xdut.sense"), ("0", "xdut.x", "xdut.y"),
    ("0", "xdut.y", "xdut.drive"), ("xdut.sinkbase", "xdut.sense", "0")
]


def deck(p):
    if set(p) != set(POLICY["choices"]) or any(
        value not in POLICY["choices"][k] for k, value in p.items()
    ):
        raise ValueError("Candidate outside discrete design policy")
    circuit = ROOT / "circuits/ecen326"
    params = " ".join(f"{k}={v:.12g}" for k, v in p.items())
    currents = " ".join(f"@q.xdut.q{i}[{port}]" for i in range(1, 7) for port in ("ic", "ib"))
    mos = " ".join(f"@m.xdut.m{i}[id]" for i in range(1, 7))
    def voltage(node):
        return "0" if node == "0" else f"v({node})"
    device_power = []
    for i, (c, b, e) in enumerate(BJT_TERMINALS, 1):
        device_power.append(f"let pq{i} = ({voltage(c)}-{voltage(e)})*@q.xdut.q{i}[ic]+({voltage(b)}-{voltage(e)})*@q.xdut.q{i}[ib]")
    powers = "\n".join(device_power)
    vectors = " ".join(f"pq{i}" for i in range(1, 7))
    return f"""ECEN 326 provisional report reconstruction
.param {params}
{(circuit / 'models.inc').read_text()}
{(circuit / 'amplifier.inc').read_text()}
Vmain rail 0 {{vcc_v}}
Vtone source 0 DC 0 AC 1 SIN(0 0.5 10k)
Escale port 0 source 0 1
Vport port in 0
C1 in coupling 1u
Rg coupling minus 220k
Rf minus out 880k
Rb1 rail ref 10k
Rb2 ref 0 10k
Xdut minus ref out rail amplifier
RL out 0 8
* Independent replica with equal DC gate voltages to the closed-loop DUT.
* Retain feedback network loading at the replica output.
Vrep rail2 0 {{vcc_v}}
Lbiasm formerminus gm 1e9
Cacm gm acm 1
Vgm acm 0 dc 0 ac 0.5 180
Rb1rep rail2 ref2 10k
Rb2rep ref2 0 10k
Lbiasp ref2 gp 1e9
Cacp gp acp 1
Vgp acp 0 dc 0 ac 0.5
Xopen gm gp out2 rail2 amplifier
RLrep out2 0 8
RfRep out2 formerminus 880k
RgRep formerminus formerport 220k
Crep formerport 0 1u
.options reltol=1e-6 abstol=1e-12 vntol=1e-8
.control
set noaskquit
set wr_singlescale
set numdgt=15
save all {currents} {mos}
op
let vminus = v(minus)
let vplus = v(ref)
{powers}
wrdata op.dat {DC_NODES} i(Vmain) {currents} {mos} {vectors}
* Same DC feedback path in both replicas.

op
wrdata bias_check.dat v(out) v(out2)
ac dec 60 10 10meg
let ad = v(out2)/(v(gp)-v(gm))
let acl = v(out)/v(in)
let zin = v(in)/i(Vport)
wrdata ac.dat mag(ad) ph(ad) mag(acl) real(zin) imag(zin)
alter @vgm[acphase]=0
ac dec 60 10 10meg
let acm = v(out2)/v(gp)
wrdata common.dat mag(acm)
tran 0.1u 1m 0 0.1u
{powers}
wrdata required.dat v(in) v(out) i(Vmain) i(Vport) {vectors}
fourier 10k v(out)
alter @escale[gain]=1.1
tran 0.1u 1m 0 0.1u
wrdata swing.dat v(in) v(out)
quit
.endc
.end
"""


def bandwidth(freq, magnitude):
    """Find first falling half-power crossing from the low-frequency plateau."""
    threshold = magnitude[0] / math.sqrt(2)
    idx = np.flatnonzero((magnitude[:-1] >= threshold) & (magnitude[1:] < threshold))
    if not idx.size:
        return None
    i = int(idx[0])
    fraction = math.log(threshold / magnitude[i]) / math.log(magnitude[i+1] / magnitude[i])
    return float(freq[i] * (freq[i+1] / freq[i]) ** fraction)


def sample_cycles(path):
    data = np.loadtxt(path, ndmin=2)
    start, stop = 0.0006, 0.001
    if data[0, 0] > start or data[-1, 0] < stop - 1e-12 or not np.isfinite(data).all():
        raise ValueError(f"Incomplete transient in {path.name}")
    grid = np.linspace(start, stop, 4096, endpoint=False)
    return np.array([np.interp(grid, data[:, 0], col) for col in data[:, 1:].T])


def harmonics(out):
    centered = out - out.mean()
    peaks = 2 * np.abs(np.fft.rfft(centered)[4:37:4]) / len(out)
    if peaks[0] < 1e-12:
        raise ValueError("Missing 10 kHz fundamental")
    ratios = peaks[1:] / peaks[0]
    return float(peaks[0]), (20*np.log10(np.maximum(ratios, 1e-30))).tolist(), float(100*np.linalg.norm(ratios))


def measure(folder, p):
    op = np.loadtxt(folder / "op.dat")[1:]
    bias = np.loadtxt(folder / "bias_check.dat")[1:]
    if abs(bias[0] - bias[1]) > 0.001:
        raise ValueError("Replica DC output differs by more than 1 mV")
    freq, ad, phase, acl, rin, _ = np.loadtxt(folder / "ac.dat").T
    cm = np.loadtxt(folder / "common.dat")[:, 1]
    data = sample_cycles(folder / "required.dat")
    vin, out, irail, iport = data[:4]
    peak, dbc, thd = harmonics(out)
    input_peak, _, _ = harmonics(vin)
    if abs(input_peak - 0.5) > 0.001 or np.corrcoef(vin, out)[0, 1] >= 0:
        raise ValueError("Required inverting 500 mV bench failed")
    vaux, aux = sample_cycles(folder / "swing.dat")
    if abs(harmonics(vaux)[0] - 0.55) > 0.001:
        raise ValueError("Swing capability bench excitation failed")
    def symmetric(signal):
        return float(min(signal.max()-op[0], op[0]-signal.min()))
    _, aux_dbc, _ = harmonics(aux)
    swing = max([0.] + [symmetric(v) for v, spec in [(out, dbc), (aux, aux_dbc)] if max(spec) < -30])
    supplied = float(-p["vcc_v"] * irail.mean())
    load = float(np.mean(out**2) / 8)
    absorbed = float(np.mean(vin*iport))
    band = (freq >= 99.9999) & (freq <= 100000.1)
    g10 = float(np.interp(10000, freq, ad))
    names = DC_NODES.split() + ["i(vmain)"] + [f"q{i}_{c}" for i in range(1,7) for c in ("ic","ib")] + [f"m{i}_id" for i in range(1,7)] + [f"q{i}_w" for i in range(1,7)]
    result = dict(gain_vv=float(ad[0]), gain_10khz_vv=g10, loop_gain_10khz=g10*0.2,
        loop_phase_10khz_deg=float(np.interp(10000,freq,phase)*180/np.pi),
        closed_gain_10khz_vv=float(np.interp(10000, freq, acl)),
        bandwidth_hz=bandwidth(freq, ad), rin_ohm=float(min(rin[band])),
        cmrr_100hz_db=float(20*np.log10(np.interp(100,freq,ad)/np.interp(100,freq,cm))),
        fundamental_v=peak, required_swing_v=symmetric(out), swing_v=swing,
        harmonic_dbc=dbc, thd_percent=thd, load_w=load, supply_w=supplied,
        idle_supply_w=float(-p["vcc_v"]*op[13]), idle_load_w=float(op[0]**2/8),
        internal_w=supplied+absorbed-load, input_w=absorbed,
        device_mean_w=data[4:].mean(axis=1).tolist(), device_peak_w=data[4:].max(axis=1).tolist(),
        operating_point=dict(zip(names,op.tolist(),strict=True)))
    json.dumps(result, allow_nan=False)
    return result


def simulate(folder, p, exe):
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"candidate.cir").write_text(deck(p))
    start = time.monotonic()
    with (folder/"ngspice.log").open("w") as log:
        response = subprocess.run([str(exe), "-b", "candidate.cir"], cwd=folder, stdout=log,
            stderr=subprocess.STDOUT, timeout=90, check=False)
    if response.returncode or "fourier analysis" not in (folder/"ngspice.log").read_text(errors="replace").lower():
        raise RuntimeError("ngspice failed or Fourier output missing. Inspect ngspice.log.")
    result = measure(folder,p)
    result["elapsed_s"] = time.monotonic()-start
    (folder/"measurements.json").write_text(json.dumps(result, indent=2))
    return result


def executable():
    explicit = os.environ.get("NGSPICE_EXE")
    path = explicit or shutil.which("ngspice_con") or shutil.which("ngspice") or ROOT/".tools/Spice64/bin/ngspice_con.exe"
    return Path(path).resolve(strict=True)

