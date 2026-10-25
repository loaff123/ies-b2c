"""Small, immutable public data contracts for the supported LM-63 subset."""
from array import array
from dataclasses import dataclass, fields
import math

VERSION = '0.1.0'

class PhotometricError(ValueError):
    def __init__(self, code, message, exit_code=2, *, line=None, field=None, index=None):
        super().__init__(message)
        self.code, self.message, self.exit_code = code, message, exit_code
        self.line, self.field, self.index = line, field, index
    def __str__(self):
        location = ', '.join(f'{k}={v}' for k,v in (("line",self.line),("field",self.field),("index",self.index)) if v is not None)
        return f'{self.code}: {self.message}' + (f' ({location})' if location else '')

@dataclass(frozen=True)
class Limits:
    max_input_bytes: int = 16 * 1024 * 1024
    max_header_bytes: int = 256 * 1024
    max_header_line: int = 132
    max_token_bytes: int = 64
    max_axis: int = 4096
    max_input_samples: int = 1_000_000
    max_output_samples: int = 1_000_000
    max_probes: int = 5_000_000
    def __post_init__(self):
        for f in fields(self):
            v = getattr(self,f.name)
            if type(v) is not int or not 0 < v <= f.default:
                raise PhotometricError('LIMIT_EXCEEDED','Limits may only lower the positive hard caps',5,field=f.name)

@dataclass(frozen=True)
class Options:
    geometry: str = 'reject'
    max_sampled_error: float | None = None
    limits: Limits = Limits()
    def __post_init__(self):
        if self.geometry not in ('reject','point'):
            raise PhotometricError('BAD_OPTION','geometry must be reject or point')
        t=self.max_sampled_error
        if t is not None and (not isinstance(t,(int,float)) or isinstance(t,bool) or not math.isfinite(t) or t<0):
            raise PhotometricError('BAD_OPTION','max_sampled_error must be finite and nonnegative')
        if not isinstance(self.limits,Limits):
            raise PhotometricError('BAD_OPTION','limits must be Limits')

def freeze_doubles(values):
    return memoryview(array('d',values).tobytes()).cast('d')

def positive_product(left, right):
    """Fail rather than silently erase a positive weighted contribution."""
    value = left * right
    if not math.isfinite(value) or (left > 0 and right > 0 and value == 0):
        raise PhotometricError('NUMERIC_RANGE', 'Weighted intensity exceeds binary64 range', 4)
    return value

@dataclass(frozen=True)
class TypeB:
    source_sha256: str
    header_lines: tuple[str,...]
    scalar_tokens: tuple[str,...]
    lamps: int
    lumens_per_lamp: float
    multiplier: float
    photometric_type: int
    units: int
    dimensions: tuple[float,float,float]
    ballast_factor: float
    reserved: float
    watts: float
    h_deg: tuple[float,...]
    v_deg: tuple[float,...]
    raw_candela: memoryview
    input_size: int
    header_size: int

@dataclass(frozen=True)
class PoleCheck:
    h_deg: float
    spread_cd: float
    tolerance_cd: float
    representative_v_deg: float
    representative_cd: float

@dataclass(frozen=True)
class Validation:
    source: TypeB
    candela_cd: memoryview
    mirrored_h: bool
    output_dimensions: tuple[float,float,float]
    pole_checks: tuple[PoleCheck,...]
    warnings: tuple[str,...]
    limits: Limits

@dataclass(frozen=True)
class Grid:
    step: str = '2.5'
    def __post_init__(self):
        import re
        from fractions import Fraction
        if not isinstance(self.step,str) or len(self.step)>32 or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',self.step):
            raise PhotometricError('BAD_GRID','Step must be a plain positive decimal of at most 32 characters')
        step=Fraction(self.step)
        if step<=0 or (n:=Fraction(90)/step).denominator!=1:
            raise PhotometricError('BAD_GRID','Step must divide 90 exactly')
        n=int(n)
        if (4*n+1)*(n+1)>Limits().max_output_samples:
            raise PhotometricError('LIMIT_EXCEEDED','Output grid exceeds sample limit',5)
        object.__setattr__(self,'c_deg',tuple(float(step*i) for i in range(4*n+1)))
        object.__setattr__(self,'gamma_deg',tuple(float(step*i) for i in range(n+1)))
    c_deg: tuple[float,...] = ()
    gamma_deg: tuple[float,...] = ()

@dataclass(frozen=True)
class Conversion:
    validation: Validation
    c_deg: tuple[float,...]
    gamma_deg: tuple[float,...]
    candela_cd: memoryview
    diagnostics: object = None

@dataclass(frozen=True)
class Diagnostics:
    input_flux_lm: float
    output_flux_lm: float
    flux_abs_delta_lm: float
    flux_relative_delta: float | None
    sampled_max_abs_cd: float
    sampled_peak_relative_error: float
    worst_c_deg: float
    worst_gamma_deg: float
    probe_count: int
