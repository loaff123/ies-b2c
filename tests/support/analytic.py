"""Original analytic fixture data generator. Does not import production code."""
import math

def field_value(kind,x,y,z):
    if kind=='constant':return 1.
    if kind=='lambertian':return max(0.,z)
    if kind=='asymmetric':return 1+.2*x+.3*y+.4*z
    if kind=='symmetric':return 1+.2*x+.4*z
    if kind=='zero':return 0.
    if kind=='narrow':return max(0.,.3*x+.4*y+math.sqrt(.75)*z)**64
    raise ValueError(kind)

def make_type_b_fixture(kind,h_deg,v_deg,multiplier=1.):
    values=[]
    for hd in h_deg:
        h=math.radians(hd)
        for vd in v_deg:
            v=math.radians(vd)
            x=math.cos(h)*math.sin(v);y=math.sin(h);z=math.cos(h)*math.cos(v)
            values.append(field_value(kind,x,y,z)/multiplier)
    f=lambda x:format(x,'.17g')
    lines=['IESNA:LM-63-2002','[TEST] ORIGINAL SYNTHETIC '+kind,'[TESTLAB] Synthetic analytic fixture, not measured','[MANUFAC] None - self-authored mathematical data','[ISSUEDATE] 2026-10-24', 'TILT=NONE',f'1 -1 {f(multiplier)} {len(v_deg)} {len(h_deg)} 2 2 0 0 0','1 1 1',' '.join(map(f,v_deg)),' '.join(map(f,h_deg))]
    for i in range(len(h_deg)):
        lines.append(' '.join(f(x) for x in values[i*len(v_deg):(i+1)*len(v_deg)]))
    return ('\n'.join(lines)+'\n').encode('ascii')
