"""Fixed spherical coordinate conversion; no renderer-dependent rotations."""
from array import array
from bisect import bisect_right
import math
from .model import Grid, Options, Conversion, PhotometricError, freeze_doubles, positive_product
from .parser import validate_type_b


def _sincos(degrees):
    cardinal={0:(0.,1.),90:(1.,0.),180:(0.,-1.),270:(-1.,0.)}
    return cardinal.get(degrees%360) or (math.sin(math.radians(degrees)),math.cos(math.radians(degrees)))

def b_direction(h_deg,v_deg):
    sh,ch=_sincos(h_deg); sv,cv=_sincos(v_deg)
    return ch*sv,sh,ch*cv

def b_to_c(h_deg,v_deg):
    x,y,z=b_direction(h_deg,v_deg)
    # atan2/hypot is the stable equivalent of acos(z) for a unit direction.
    gamma=math.degrees(math.atan2(math.hypot(x,y),z))
    c=math.degrees(math.atan2(-y,x))%360 if x or y else 0.
    return c,gamma

def c_to_b(c_deg,gamma_deg):
    if not math.isfinite(c_deg) or not math.isfinite(gamma_deg) or not 0<=c_deg<=360 or not 0<=gamma_deg<=90:
        raise PhotometricError('UNSUPPORTED_DOMAIN','Type C direction outside lower hemisphere',3)
    if gamma_deg==0: return 0.,0.
    sg,cg=_sincos(gamma_deg); sc,cc=_sincos(c_deg)
    x,y,z=sg*cc,-sg*sc,cg
    # Equivalent to asin(y), retaining tiny offsets near the horizontal poles.
    h=math.degrees(math.atan2(y,math.hypot(x,z)))
    v=math.degrees(math.atan2(x,z)) if x or z else 0.
    return h,v

def _bracket(axis,x):
    if not math.isfinite(x) or x<axis[0] or x>axis[-1]:
        raise PhotometricError('OUT_OF_DOMAIN','Interpolation cannot extrapolate',4)
    i=min(max(bisect_right(axis,x)-1,0),len(axis)-2)
    return i,(x-axis[i])/(axis[i+1]-axis[i])

def _lerp(a,b,t):
    if t == 0:
        return a
    if t == 1:
        return b
    # Anchor at the smaller endpoint: constants remain exactly constant, and
    # no subtraction of nearly equal large terms can erase the small endpoint.
    if a <= b:
        return a + positive_product(b-a, t)
    return b + positive_product(a-b, 1-t)

def sample_table(h_axis,v_axis,values,h,v):
    ih,th=_bracket(h_axis,h); iv,tv=_bracket(v_axis,v); nv=len(v_axis)
    lo=_lerp(values[ih*nv+iv],values[ih*nv+iv+1],tv)
    hi=_lerp(values[(ih+1)*nv+iv],values[(ih+1)*nv+iv+1],tv)
    value=_lerp(lo,hi,th)
    if not math.isfinite(value): raise PhotometricError('NUMERIC_RANGE','Interpolation exceeded numeric range',4)
    return value

def sample_b(validated,h_deg,v_deg):
    a=validated.source
    h=abs(h_deg) if validated.mirrored_h else h_deg
    return sample_table(a.h_deg,a.v_deg,validated.candela_cd,h,v_deg)

def canonical(value):
    rounded=float(format(value,'.15g'))
    if not math.isfinite(rounded): raise PhotometricError('NUMERIC_RANGE','Output rounding exceeded binary64 range',4)
    return 0. if rounded==0 else rounded

def convert_type_b(model,grid:Grid=Grid(),options:Options=Options())->Conversion:
    validated=validate_type_b(model,options)
    if not isinstance(grid,Grid): raise PhotometricError('BAD_GRID','Expected Grid')
    nc,ng=len(grid.c_deg),len(grid.gamma_deg)
    if nc*ng>options.limits.max_output_samples: raise PhotometricError('LIMIT_EXCEEDED','Output grid exceeds limit',5)
    from .diagnostics import probe_count, diagnose
    probe_count(validated,grid.c_deg,grid.gamma_deg)
    cd=array('d'); nadir=canonical(sample_b(validated,0.,0.))
    for c in grid.c_deg[:-1]:
        cd.append(nadir)
        for gamma in grid.gamma_deg[1:]:
            h,v=c_to_b(c,gamma)
            cd.append(canonical(sample_b(validated,h,v)))
    cd.extend(cd[:ng])
    frozen=freeze_doubles(cd)
    diagnostics=diagnose(validated,grid.c_deg,grid.gamma_deg,frozen)
    if options.max_sampled_error is not None and diagnostics.sampled_peak_relative_error>options.max_sampled_error:
        raise PhotometricError('GRID_ERROR_EXCEEDED',f'Sampled grid error {diagnostics.sampled_peak_relative_error:.15g} exceeds requested bound {options.max_sampled_error:.15g}',4)
    return Conversion(validated,grid.c_deg,grid.gamma_deg,frozen,diagnostics)
