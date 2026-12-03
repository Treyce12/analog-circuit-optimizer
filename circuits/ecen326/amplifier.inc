* Report Fig 1 reconstruction. The two PNP emitters share R5.
.subckt amplifier minus plus out rail
M1 mirror minus tail 0 CD4007N__MOS__1 L=10u W=170u Ad=8500p As=8500p Pd=440u Ps=440u NRD=0.1 NRS=0.1
M2 x plus tail 0 CD4007N__MOS__1 L=10u W=170u Ad=8500p As=8500p Pd=440u Ps=440u NRD=0.1 NRS=0.1
M3 mirror mirror rail rail CD4007P__MOS__1 L=10u W=360u Ad=18000p As=18000p Pd=820u Ps=820u NRS=0.54 NRD=0.54
M4 x mirror rail rail CD4007P__MOS__1 L=10u W=360u Ad=18000p As=18000p Pd=820u Ps=820u NRS=0.54 NRD=0.54
M5 bias bias 0 0 CD4007N__MOS__1 L=10u W=170u Ad=8500p As=8500p Pd=440u Ps=440u NRD=0.1 NRS=0.1
M6 tail bias 0 0 CD4007N__MOS__1 L=10u W=170u Ad=8500p As=8500p Pd=440u Ps=440u NRD=0.1 NRS=0.1
RB rail bias {rb_ohm}
R2 rail y {r2_ohm}
R3 rail drive 1k
R1 rail sinkbase 330
R5 rail emitter 0.22
R6 sense 0 3.3k
CM out x {cm_pf*1p}
Q1 out drive emitter QBD136__BJT_PNP__1
Q2 out drive emitter QBD136__BJT_PNP__1
Q3 out sinkbase sense QBD135__BJT_NPN__1
Q4 0 x y 2N3906__BJT_PNP__1
Q5 0 y drive 2N3906__BJT_PNP__1
Q6 sinkbase sense 0 2N3904__BJT_NPN__1
.ends amplifier
