"""Integrals of the represented models and finite-grid error probes."""
import math
from .model import Diagnostics, PhotometricError, positive_product
from .convert import sample_b, sample_table, b_to_c, c_to_b, _lerp


def linear_weights(a_deg,b_deg,kind):
    """Exact linear-basis integrals against sin/cos, with stable small cells."""
    width=math.radians(b_deg-a_deg);d=width/2
    if width<=0: raise PhotometricError('BAD_ANGLES','Integration interval must increase')
    mid=math.radians(a_deg+(b_deg-a_deg)/2)
    if abs(d)<1e-3:
        d2=d*d
        k=d2*(-1/3+d2*(1/30+d2*(-1/840+d2/45360)))
    else:k=math.cos(d)-math.sin(d)/d
    if kind=='cos': base=math.cos(mid)*math.sin(d); correction=math.sin(mid)*k
    elif kind=='sin':base=math.sin(mid)*math.sin(d);correction=-math.cos(mid)*k
    else:raise ValueError('weight must be sin or cos')
    return base-correction,base+correction

def _finite(value):
    if not math.isfinite(value):raise PhotometricError('NUMERIC_RANGE','Integral or diagnostic exceeds binary64 range',4)
    return value

def _sum(terms):
    try:return _finite(math.fsum(terms))
    except OverflowError as e:raise PhotometricError('NUMERIC_RANGE','Integral exceeds binary64 range',4) from e

def integrate_b(validated):
    a=validated.source;nv=len(a.v_deg);values=validated.candela_cd
    def cells():
        for i,(lo,hi) in enumerate(zip(a.h_deg,a.h_deg[1:])):
            wl,wr=linear_weights(lo,hi,'cos')
            for j,(v0,v1) in enumerate(zip(a.v_deg,a.v_deg[1:])):
                left=_lerp(values[i*nv+j],values[i*nv+j+1],.5)
                right=_lerp(values[(i+1)*nv+j],values[(i+1)*nv+j+1],.5)
                weighted=positive_product(left,wl)+positive_product(right,wr)
                yield positive_product(weighted,math.radians(v1-v0))
    value=_sum(cells())
    return _finite(value*(2 if validated.mirrored_h else 1))

def integrate_c(c_deg,gamma_deg,candela_cd):
    ng=len(gamma_deg)
    weights=[linear_weights(a,b,'sin') for a,b in zip(gamma_deg,gamma_deg[1:])]
    def cells():
        for i,(a,b) in enumerate(zip(c_deg,c_deg[1:])):
            dc=math.radians(b-a)
            for j,(wl,wr) in enumerate(weights):
                low=_lerp(candela_cd[i*ng+j],candela_cd[(i+1)*ng+j],.5)
                high=_lerp(candela_cd[i*ng+j+1],candela_cd[(i+1)*ng+j+1],.5)
                weighted=positive_product(low,wl)+positive_product(high,wr)
                yield positive_product(weighted,dc)
    return _sum(cells())

def probe_count(validated,c_deg,gamma_deg):
    nh=len(validated.source.h_deg);nv=len(validated.source.v_deg)
    count=(2*nh-1 if validated.mirrored_h else nh)*nv+5*(len(c_deg)-1)*(len(gamma_deg)-1)
    if count>validated.limits.max_probes:raise PhotometricError('LIMIT_EXCEEDED','Diagnostic probe budget exceeded',5)
    return count

def diagnose(validated,c_deg,gamma_deg,candela_cd):
    expected=probe_count(validated,c_deg,gamma_deg)
    phi_b=integrate_b(validated);phi_c=integrate_c(c_deg,gamma_deg,candela_cd)
    peak=max(validated.candela_cd);worst=-1.;wc=wg=0.;count=0
    def probe(c,g):
        nonlocal worst,wc,wg,count
        h,v=c_to_b(c,g)
        original=sample_b(validated,h,v)
        reconstructed=sample_table(c_deg,gamma_deg,candela_cd,c,g)
        error=_finite(abs(original-reconstructed));count+=1
        if error>worst:worst,wc,wg=error,c,g
    hs=validated.source.h_deg
    if validated.mirrored_h:hs=tuple(-h for h in reversed(hs[1:]))+hs
    for h in hs:
        for v in validated.source.v_deg:probe(*b_to_c(h,v))
    for a,b in zip(c_deg,c_deg[1:]):
        cm=(a+b)/2
        for lo,hi in zip(gamma_deg,gamma_deg[1:]):
            gm=(lo+hi)/2
            for cc,gg in ((cm,gm),(a,gm),(b,gm),(cm,lo),(cm,hi)):probe(cc,gg)
    if count!=expected:raise PhotometricError('INTERNAL','Probe accounting mismatch',70)
    if peak==0 and worst!=0:raise PhotometricError('INTERNAL','Zero source produced nonzero output',70)
    relative=_finite(worst/peak) if peak else 0.
    delta=_finite(abs(phi_c-phi_b))
    return Diagnostics(phi_b,phi_c,delta,_finite(delta/phi_b) if phi_b else None,worst,relative,wc,wg,count)
