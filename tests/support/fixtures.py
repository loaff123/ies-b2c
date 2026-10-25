"""Original, intentionally small test inputs, not manufacturer photometry."""
def ies_bytes(h=(-90, 0, 90), v=(-90, 0, 90), values=None, fields=None,
              metadata=None, ending='\n', sep=' '):
    values = [100] * (len(h) * len(v)) if values is None else values
    head = ['1', '-1', '1.730', str(len(v)), str(len(h)), '2', '2', '0', '0', '0', '0.9', '1', '10']
    for index, value in (fields or {}).items():
        head[index] = str(value)
    meta = ['[TEST] synthetic', '[TESTLAB] self-authored', '[MANUFAC] synthetic', '[ISSUEDATE] 2026-10-24'] if metadata is None else metadata
    lines = ['IESNA:LM-63-2002', *meta, 'TILT=NONE', sep.join(head), sep.join(map(str, v)), sep.join(map(str, h)), sep.join(map(str, values))]
    return (ending.join(lines) + ending).encode('ascii')
