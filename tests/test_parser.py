import dataclasses
import hashlib
import math
import unittest
from tests.support.fixtures import ies_bytes
try:
    from ies_b2c import model as m, parser as p
except ImportError:
    m = p = None

class ParserTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(p, 'parser implementation missing')
    def parse(self, data=None, limits=None):
        return p.parse_type_b(ies_bytes() if data is None else data, limits or m.Limits())
    def reject(self, data, code=None, limits=None):
        with self.assertRaises(m.PhotometricError) as ctx:
            model = self.parse(data, limits)
            p.validate_type_b(model, m.Options(limits=limits or m.Limits()))
        if code:
            self.assertEqual(ctx.exception.code, code)
    def test_parse_header_order_and_multiplier(self):
        data = ies_bytes()
        a = self.parse(data)
        self.assertEqual(a.source_sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual((a.lamps, a.lumens_per_lamp, a.multiplier, a.ballast_factor), (1, -1, 1.730, .9))
        self.assertEqual(list(a.raw_candela), [100] * 9)
        self.assertEqual(a.header_lines[0], '[TEST] synthetic')
    def test_validator_scales_once(self):
        a = self.parse()
        for _ in range(2):
            self.assertEqual(list(p.validate_type_b(a, m.Options()).candela_cd), [173] * 9)
        self.assertEqual(list(a.raw_candela), [100] * 9)
    def test_numeric_delimiters(self):
        for ending in ('\n', '\r\n'):
            for sep in (' ', ', ', '\t'):
                with self.subTest(ending=ending, sep=sep):
                    a = self.parse(ies_bytes(ending=ending, sep=sep, values=['1E2'] * 9))
                    self.assertEqual(list(a.raw_candela), [100] * 9)
    def test_reject_invalid_input(self):
        data = ies_bytes()
        cases = [data.replace(b'2002', b'1995'), data.replace(b'TILT=NONE', b'TILT=INCLUDE'), data.replace(b'TILT=NONE', b'TILT=other.ies'), data.replace(b'[TEST] synthetic\n', b''), data + b'1', data.replace(b'100 100 100\n', b'100\n'), data + b'\x00', data + b'\xff', ies_bytes(v=(0, 45, 90)), ies_bytes(h=(-80, 0, 90)), ies_bytes(h=(-90, 0, 0)), ies_bytes(v=(-90, 0, 89.99999999999)), ies_bytes(fields={5:1})]
        for data in cases:
            with self.subTest(data=data[:50]): self.reject(data)
        for value in ('-1', 'NaN', 'Infinity', '1_0', '0x10', '1e999', 'bad'):
            with self.subTest(value=value): self.reject(ies_bytes(values=[value] * 9))
    def test_header_scalar_validation(self):
        for field, value in ((0,0),(0,'1.0'),(1,0),(1,-2),(2,0),(2,-1),(3,1),(4,1),(5,3),(6,3),(10,0),(11,2),(12,-1)):
            with self.subTest(field=field, value=value): self.reject(ies_bytes(fields={field:value}))
        p.validate_type_b(self.parse(ies_bytes(values=[0]*9)), m.Options())
    def test_poles_record_and_normalize(self):
        a = self.parse(ies_bytes(values=[1, 1.0000001, 1, 2, 3, 4, 5, 5, 5], fields={2:1}))
        v = p.validate_type_b(a, m.Options())
        self.assertEqual(list(v.candela_cd[:3]), [1.0000001]*3)
        self.assertGreater(v.pole_checks[0].spread_cd, 0)
        self.reject(ies_bytes(values=[1, 2, 1, 2, 3, 4, 5, 5, 5]), 'POLE_INCONSISTENT')
        tie = self.parse(ies_bytes(v=(-90,-20,20,90), values=[1,1.0000001,1.0000002,1]*3, fields={2:1}))
        self.assertEqual(p.validate_type_b(tie,m.Options()).candela_cd[0],1.0000001)
    def test_geometry_requires_opt_in(self):
        for width in (1, -1):
            a = self.parse(ies_bytes(fields={7:width}))
            with self.assertRaises(m.PhotometricError) as ctx: p.validate_type_b(a,m.Options())
            self.assertEqual(ctx.exception.code,'GEOMETRY_UNVERIFIED')
            v = p.validate_type_b(a,m.Options(geometry='point'))
            self.assertEqual(v.output_dimensions,(0,0,0))
            self.assertEqual(v.source.dimensions,(width,0,0))
            self.assertIn('GEOMETRY_DISCARDED',v.warnings)
    def test_underflow_is_not_silent(self):
        self.reject(ies_bytes(values=['1e-999']*9),'NUMERIC_RANGE')
        self.reject(ies_bytes(values=['1e-300']*9,fields={2:'1e-300'}),'NUMERIC_RANGE')
    def test_constructed_model_revalidated(self):
        a=self.parse()
        for changes in ({'raw_candela':m.freeze_doubles([-1]*9)}, {'h_deg':(-90,0,80)}, {'lamps':0}, {'multiplier':math.inf}, {'raw_candela':m.freeze_doubles([1]*8)}):
            with self.subTest(changes=changes),self.assertRaises(m.PhotometricError):
                p.validate_type_b(dataclasses.replace(a,**changes),m.Options())
    def test_constructed_metadata_revalidated(self):
        a=self.parse()
        for changes in ({'header_lines':('[TEST] x',)}, {'header_lines':a.header_lines+('[OTHER] '+ 'x'*133,)}, {'scalar_tokens':('NaN',)*13}, {'watts':20}, {'input_size':-1}, {'source_sha256':'x\nTILT=NONE'}):
            with self.subTest(changes=changes),self.assertRaises(m.PhotometricError):
                p.validate_type_b(dataclasses.replace(a,**changes),m.Options())
    def test_arrays_are_read_only(self):
        a=self.parse()
        with self.assertRaises(TypeError): a.raw_candela[0]=5
        self.assertIsInstance(a.raw_candela.obj,bytes)
    def test_limits_before_allocation(self):
        data=ies_bytes()
        self.parse(data,m.Limits(max_input_bytes=len(data)))
        self.reject(data,'LIMIT_EXCEEDED',m.Limits(max_input_bytes=len(data)-1))
        self.parse(data,m.Limits(max_input_samples=9,max_axis=3))
        self.reject(data,'LIMIT_EXCEEDED',m.Limits(max_input_samples=8))
        self.reject(data,'LIMIT_EXCEEDED',m.Limits(max_axis=2))
        self.reject(ies_bytes(fields={3:4097}),'LIMIT_EXCEEDED')
        self.reject(ies_bytes(fields={3:4096,4:4096}),'LIMIT_EXCEEDED')
        self.reject(ies_bytes(values=['1'*65]*9),'LIMIT_EXCEEDED')
        self.parse(ies_bytes(values=['0.'+'0'*61+'1']*9))
        meta=['[TEST] x','[TESTLAB] x','[MANUFAC] x','[ISSUEDATE] x','[OTHER] '+ 'x'*124]
        self.parse(ies_bytes(metadata=meta))
        self.reject(ies_bytes(metadata=meta[:-1]+[meta[-1]+'x']),'LIMIT_EXCEEDED')
        size=sum(len(x)+1 for x in meta)
        self.parse(ies_bytes(metadata=meta),m.Limits(max_header_bytes=size))
        self.reject(ies_bytes(metadata=meta),'LIMIT_EXCEEDED',m.Limits(max_header_bytes=size-1))
        with self.assertRaises(m.PhotometricError): m.Limits(max_input_samples=1000001)
    def test_repeat_conversion_warning(self):
        a=self.parse(ies_bytes(metadata=['[TEST] x','[TESTLAB] x','[MANUFAC] x','[ISSUEDATE] x','[_CONVERT] earlier']))
        self.assertIn('PREVIOUSLY_CONVERTED',p.validate_type_b(a,m.Options()).warnings)
