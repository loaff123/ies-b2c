"""Independent test-only reader for the emitted Type C subset (no production imports)."""
from dataclasses import dataclass
import bisect
import re

@dataclass
class ParsedC:
    header: list
    scalar: list
    gamma: list
    c: list
    cd: list

def read_type_c(data):
    lines=data.decode('ascii').splitlines()
    assert lines[0]=='IESNA:LM-63-2002'
    tilt=lines.index('TILT=NONE')
    tokens=re.split(r'[\s,]+','\n'.join(lines[tilt+1:]).strip())
    a=list(map(float,tokens)); nv,nh=int(a[3]),int(a[4])
    assert a[5]==1 and a[2]==1
    assert len(a)==13+nv+nh+nv*nh
    return ParsedC(lines[1:tilt],a[:13],a[13:13+nv],a[13+nv:13+nv+nh],a[13+nv+nh:])

def sample_c(table,c,gamma):
    i=min(len(table.c)-2,max(0,bisect.bisect_right(table.c,c)-1))
    j=min(len(table.gamma)-2,max(0,bisect.bisect_right(table.gamma,gamma)-1))
    u=(c-table.c[i])/(table.c[i+1]-table.c[i]);v=(gamma-table.gamma[j])/(table.gamma[j+1]-table.gamma[j]);nv=len(table.gamma)
    return sum(w*table.cd[row*nv+col] for row,col,w in ((i,j,(1-u)*(1-v)),(i+1,j,u*(1-v)),(i,j+1,(1-u)*v),(i+1,j+1,u*v)))
