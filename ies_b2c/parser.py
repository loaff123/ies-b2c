"""Strict bounded parser. Unsupported inputs are rejected, never repaired."""
from array import array
import hashlib
import math
import re
from .model import Limits, Options, TypeB, Validation, PoleCheck, PhotometricError, freeze_doubles

_NUMBER = re.compile(rb'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z')
_INTEGER = re.compile(rb'[+-]?[0-9]+\Z')
_REQUIRED = {'TEST','TESTLAB','MANUFAC','ISSUEDATE'}
_NAMES = ('lamps','lumens_per_lamp','multiplier','nV','nH','photometric_type','units','width','length','height','ballast_factor','reserved','watts')

def _error(code,message,exit_code=2,**location):
    raise PhotometricError(code,message,exit_code,**location)

def _number(token,line,field,integer=False):
    if not (_INTEGER if integer else _NUMBER).fullmatch(token):
        _error('BAD_NUMBER','Invalid numeric syntax',line=line,field=field)
    value = int(token) if integer else float(token)
    if not integer:
        if not math.isfinite(value):
            _error('NONFINITE','Numeric value must be finite',line=line,field=field)
        mantissa = re.split(rb'[eE]',token,1)[0]
        if value==0 and any(c in b'123456789' for c in mantissa):
            _error('NUMERIC_RANGE','Nonzero input underflows binary64',line=line,field=field)
    return value

def _tokens(data,pos,line,limits):
    # finditer is streaming; a hostile giant token is checked before decoding.
    previous=pos
    for match in re.finditer(rb'[^ \t\r\n\v\f,]+',data[pos:]):
        start,end=pos+match.start(),pos+match.end()
        line += data.count(b'\n',previous,start)
        previous=start
        if end-start>limits.max_token_bytes:
            _error('LIMIT_EXCEEDED','Numeric token too long',5,line=line)
        yield data[start:end],line


def parse_type_b(data:bytes,limits:Limits=Limits())->TypeB:
    if not isinstance(data,bytes) or not isinstance(limits,Limits):
        _error('BAD_INPUT','Expected bytes and Limits')
    if len(data)>limits.max_input_bytes:
        _error('LIMIT_EXCEEDED','Input exceeds byte limit',5)
    if not data.isascii() or b'\x00' in data:
        _error('BAD_ENCODING','Input must be ASCII without NUL')
    pos=0; line_no=0; headers=[]; header_size=0
    while True:
        if pos>=len(data): _error('TILT_UNSUPPORTED','Missing TILT=NONE',3)
        end=data.find(b'\n',pos)
        end=len(data) if end<0 else end+1
        raw=data[pos:end]; pos=end; line_no+=1
        line=raw.removesuffix(b'\n').removesuffix(b'\r')
        if len(line)>limits.max_header_line:
            _error('LIMIT_EXCEEDED','Header line too long',5,line=line_no)
        if line_no==1:
            if line!=b'IESNA:LM-63-2002': _error('UNSUPPORTED_VERSION','Only LM-63-2002 is supported',3,line=1)
        elif line.startswith(b'TILT='):
            if line!=b'TILT=NONE': _error('TILT_UNSUPPORTED','Only TILT=NONE is supported',3,line=line_no)
            break
        else:
            if any(c<32 and c!=9 for c in line): _error('BAD_ENCODING','Invalid control character in header',line=line_no)
            header_size+=len(raw)
            if header_size>limits.max_header_bytes: _error('LIMIT_EXCEEDED','Description exceeds byte limit',5,line=line_no)
            headers.append(line.decode('ascii'))
    keys={s[1:s.find(']')] for s in headers if s.startswith('[') and ']' in s}
    if not _REQUIRED<=keys: _error('MISSING_KEYWORD','Required keyword missing: '+','.join(sorted(_REQUIRED-keys)))
    tokens=_tokens(data,pos,line_no+1,limits)
    def take(field,integer=False):
        try: token,line=next(tokens)
        except StopIteration: _error('TRUNCATED','Unexpected end of numeric data',field=field)
        return _number(token,line,field,integer),token.decode('ascii')
    scalars=[]; raw_tokens=[]
    for i,name in enumerate(_NAMES):
        val,tok=take(name,i in (0,3,4,5,6)); scalars.append(val); raw_tokens.append(tok)
    nv,nh=scalars[3:5]
    if nv<2 or nh<2: _error('BAD_COUNT','Each angular axis needs at least two samples')
    if max(nv,nh)>limits.max_axis or nv*nh>limits.max_input_samples: _error('LIMIT_EXCEEDED','Declared grid exceeds input limits',5)
    v=tuple(take('vertical_angles')[0] for _ in range(nv))
    h=tuple(take('horizontal_angles')[0] for _ in range(nh))
    cd=array('d')
    for i in range(nv*nh): cd.append(take(f'candela[{i}]')[0])
    try: extra=next(tokens)
    except StopIteration: pass
    else: _error('EXTRA_DATA','Unexpected trailing numeric content',line=extra[1])
    result=TypeB(hashlib.sha256(data).hexdigest(),tuple(headers),tuple(raw_tokens),scalars[0],scalars[1],scalars[2],scalars[5],scalars[6],tuple(scalars[7:10]),scalars[10],scalars[11],scalars[12],h,v,freeze_doubles(cd),len(data),header_size)
    _validate_structure(result,limits)
    return result


def _validate_structure(a,limits):
    if not isinstance(a,TypeB): _error('BAD_INPUT','Expected TypeB model')
    for name in ('header_lines','scalar_tokens','dimensions','h_deg','v_deg'):
        if type(getattr(a,name)) is not tuple:
            _error('BAD_INPUT','Source containers must be immutable tuples',field=name)
    values=a.raw_candela
    try:
        frozen=(isinstance(values,memoryview) and values.readonly
                and isinstance(values.obj,bytes) and values.format=='d'
                and values.ndim==1 and values.c_contiguous)
    except ValueError:
        frozen=False
    if not frozen:
        _error('BAD_INPUT','Candela must be a read-only, bytes-backed double vector',field='raw_candela')
    if not isinstance(a.source_sha256,str) or not re.fullmatch(r'[0-9a-f]{64}',a.source_sha256): _error('BAD_INPUT','Invalid source SHA-256')
    scalars=(a.lumens_per_lamp,a.multiplier,*a.dimensions,a.ballast_factor,a.reserved,a.watts)
    if len(a.dimensions)!=3 or any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in scalars): _error('NONFINITE','All scalar fields must be finite')
    if type(a.lamps) is not int or a.lamps<=0 or (a.lumens_per_lamp<=0 and a.lumens_per_lamp!=-1) or a.multiplier<=0 or a.ballast_factor<=0 or a.watts<0: _error('BAD_SCALAR','Invalid lamp, multiplier, ballast, or power field')
    if a.photometric_type!=2: _error('UNSUPPORTED_TYPE','Only Type B is supported',3)
    if a.units not in (1,2): _error('BAD_SCALAR','Units must be 1 or 2')
    if a.reserved!=1: _error('UNSUPPORTED_FIELD','2002 reserved field must be 1',3)
    if type(a.input_size) is not int or a.input_size<0 or type(a.header_size) is not int or a.header_size<0:
        _error('BAD_INPUT','Invalid source size metadata')
    keys=set(); header_bytes=0
    for line in a.header_lines:
        if not isinstance(line,str) or not line.isascii() or any(ord(c)<32 and c!='\t' for c in line):
            _error('BAD_ENCODING','Invalid header metadata')
        if line.startswith('TILT='):
            _error('BAD_INPUT','Header metadata cannot contain a TILT section delimiter')
        if len(line)>limits.max_header_line: _error('LIMIT_EXCEEDED','Header line too long',5)
        header_bytes+=len(line)+1
        if line.startswith('[') and ']' in line: keys.add(line[1:line.index(']')])
    if header_bytes>limits.max_header_bytes: _error('LIMIT_EXCEEDED','Header exceeds limit',5)
    if not _REQUIRED<=keys: _error('MISSING_KEYWORD','Required header metadata missing')
    actual=(a.lamps,a.lumens_per_lamp,a.multiplier,len(a.v_deg),len(a.h_deg),a.photometric_type,a.units,*a.dimensions,a.ballast_factor,a.reserved,a.watts)
    if len(a.scalar_tokens)!=13: _error('BAD_INPUT','Scalar tokens missing')
    for i,token in enumerate(a.scalar_tokens):
        if not isinstance(token,str) or not token.isascii() or len(token)>limits.max_token_bytes: _error('BAD_INPUT','Invalid scalar token')
        if _number(token.encode('ascii'),None,_NAMES[i],i in (0,3,4,5,6))!=actual[i]:
            _error('BAD_INPUT','Scalar metadata differs from numeric model',field=_NAMES[i])
    nv,nh=len(a.v_deg),len(a.h_deg)
    if min(nv,nh)<2: _error('BAD_COUNT','Each angular axis needs at least two samples')
    if a.input_size>limits.max_input_bytes or a.header_size>limits.max_header_bytes or max(nv,nh)>limits.max_axis or nv*nh>limits.max_input_samples: _error('LIMIT_EXCEEDED','Model exceeds input limits',5)
    if len(a.raw_candela)!=nv*nh: _error('BAD_COUNT','Candela count does not match grid')
    for axis in (a.v_deg,a.h_deg):
        if any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in axis): _error('NONFINITE','Angles must be finite')
        if any(b<=a for a,b in zip(axis,axis[1:])): _error('BAD_ANGLES','Angles must be strictly increasing')
    if a.v_deg[0]!=-90 or a.v_deg[-1]!=90 or a.h_deg[0] not in (-90,0) or a.h_deg[-1]!=90: _error('UNSUPPORTED_DOMAIN','Require V=-90..90 and H=-90..90 or 0..90',3)
    for i,x in enumerate(a.raw_candela):
        if not math.isfinite(x): _error('NONFINITE','Candela must be finite',index=i)
        if x<0: _error('NEGATIVE_CANDELA','Candela cannot be negative',index=i)


def validate_type_b(model:TypeB,options:Options=Options())->Validation:
    if not isinstance(options,Options): _error('BAD_OPTION','Expected Options')
    a=model; _validate_structure(a,options.limits)
    geometry=any(x!=0 for x in a.dimensions)
    if geometry and options.geometry!='point': _error('GEOMETRY_UNVERIFIED','Nonzero geometry requires explicit --geometry point',3)
    warnings=[]
    if geometry: warnings.append('GEOMETRY_DISCARDED')
    if any(s.startswith('[_CONVERT]') for s in a.header_lines): warnings.append('PREVIOUSLY_CONVERTED')
    cd=array('d')
    for i,raw in enumerate(a.raw_candela):
        val=raw*a.multiplier
        if not math.isfinite(val) or (raw>0 and val==0): _error('NUMERIC_RANGE','Candela scaling exceeds binary64 range',4,index=i)
        cd.append(val)
    nv=len(a.v_deg); poles=[]
    representative=min(range(nv),key=lambda i:(abs(a.v_deg[i]),a.v_deg[i]))
    for ih,h in enumerate(a.h_deg):
        if abs(h)!=90: continue
        row=cd[ih*nv:(ih+1)*nv]; spread=max(row)-min(row); tol=1e-6+1e-6*max(row)
        if spread>tol: _error('POLE_INCONSISTENT','Same-direction pole samples disagree',index=ih)
        value=row[representative]
        poles.append(PoleCheck(h,spread,tol,a.v_deg[representative],value))
        for iv in range(nv): cd[ih*nv+iv]=value
    return Validation(a,freeze_doubles(cd),a.h_deg[0]==0,(0.,0.,0.),tuple(poles),tuple(warnings),options.limits)
