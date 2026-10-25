"""Deterministic LM-63-2002 Type C and JSON output."""
from dataclasses import asdict
import hashlib
import json
import math
from .model import Conversion, Diagnostics, PhotometricError, VERSION


def _format(value):return '0' if value==0 else format(value,'.15g')

def _lines(tokens):
    line=''
    for token in tokens:
        if len(token)>132:raise PhotometricError('BAD_OUTPUT','Output token too long',70)
        if line and len(line)+1+len(token)>132:
            yield line;line=token
        else:line=(line+' '+token) if line else token
    if line:yield line

def serialize_type_c(result:Conversion)->bytes:
    if not isinstance(result,Conversion) or not isinstance(result.diagnostics,Diagnostics):raise PhotometricError('BAD_OUTPUT','Conversion needs completed diagnostics')
    a=result.validation.source;nc,ng=len(result.c_deg),len(result.gamma_deg)
    if len(result.candela_cd)!=nc*ng:raise PhotometricError('BAD_OUTPUT','Wrong candela shape')
    if any(x<0 or not math.isfinite(x) or float(_format(x))!=x for x in result.candela_cd):raise PhotometricError('BAD_OUTPUT','Candela values are not final canonical values')
    lines=['IESNA:LM-63-2002',*a.header_lines]
    lines.extend([f'[_CONVERT] IES B2C {VERSION}; fixed B-zero to C-nadir; bilinear; multiplier baked once.',
                  '[MORE] Frame: +x=C0/gamma90; +y=C270/gamma90; +z=nadir; C gamma=0..90 only.',
                  '[MORE] Input SHA256: '+a.source_sha256,
                  '[MORE] Far-field point approximation; geometry discarded.' if 'GEOMETRY_DISCARDED' in result.validation.warnings else '[MORE] Zero source dimensions retained; no geometry reconstruction.',
                  'TILT=NONE'])
    head=list(a.scalar_tokens);head[2]='1';head[3]=str(ng);head[4]=str(nc);head[5]='1';head[7:10]=['0','0','0']
    lines.extend(_lines(head[:10]));lines.extend(_lines(head[10:]))
    lines.extend(_lines(_format(x) for x in result.gamma_deg))
    lines.extend(_lines(_format(x) for x in result.c_deg))
    for i in range(nc):lines.extend(_lines(_format(x) for x in result.candela_cd[i*ng:(i+1)*ng]))
    return ('\n'.join(lines)+'\n').encode('ascii')

def report_bytes(result,ies_bytes):
    a=result.validation.source;v=result.validation
    report={
        'schema_version':1,'tool':'IES B2C','tool_version':VERSION,
        'input_sha256':a.source_sha256,'output_sha256':hashlib.sha256(ies_bytes).hexdigest(),
        'input_format':'IESNA:LM-63-2002 Type B TILT=NONE',
        'input_grid':{'horizontal_range':[a.h_deg[0],a.h_deg[-1]],'vertical_range':[a.v_deg[0],a.v_deg[-1]],'horizontal_count':len(a.h_deg),'vertical_count':len(a.v_deg)},
        'output_grid':{'c_range':[0,360],'gamma_range':[0,90],'c_count':len(result.c_deg),'gamma_count':len(result.gamma_deg),'step_degrees':result.gamma_deg[1]-result.gamma_deg[0]},
        'frame':{'x':'C0/gamma90','y':'C270/gamma90','z':'nadir','orientation':'B zero to C nadir'},
        'interpolation':'piecewise bilinear in original H/V; no extrapolation or flux normalization',
        'horizontal_reflection':v.mirrored_h,
        'intensity':{'source_multiplier':a.multiplier,'output_multiplier':1,'applied_exactly_once':True,'ballast_factor_preserved':a.ballast_factor,'ballast_rescaling_applied':False,'lamp_lumen_rescaling_applied':False},
        'geometry':{'source_dimensions':list(a.dimensions),'output_dimensions':list(v.output_dimensions),'units':a.units,'discarded':'GEOMETRY_DISCARDED' in v.warnings},
        'pole_checks':[asdict(x) for x in v.pole_checks],'warnings':list(v.warnings),
        'diagnostic_definitions':{'flux':'Integral of the represented piecewise bilinear intensity model, in lumens; not a measurement certificate.', 'sampled_error':'Final rounded Type C model versus validated Type B model at expanded source nodes and five probes per output cell; not a global error bound.', 'peak_normalization':'Validated Type B peak after multiplier and pole canonicalization.', 'zero_flux_relative_delta':'null when input model flux is zero.'},
        'diagnostics':asdict(result.diagnostics)}
    return (json.dumps(report,ensure_ascii=True,allow_nan=False,indent=2)+'\n').encode('ascii')
