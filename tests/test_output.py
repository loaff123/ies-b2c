import hashlib
import json
import math
import unittest
from unittest.mock import patch
from ies_b2c import model as m,parser as p,convert as c
from tests.support.fixtures import ies_bytes
from tests.support.type_c_reader import read_type_c
try:
    from ies_b2c import diagnostics as d,writer as w
except ImportError: d=w=None

class OutputTests(unittest.TestCase):
    def setUp(self): self.assertIsNotNone(w,'final-output diagnostics and writer missing')
    def result(self,step='90',options=None,**kw):
        return c.convert_type_b(p.parse_type_b(ies_bytes(**kw),m.Limits()),m.Grid(step),options or m.Options())
    def test_constant_flux(self):
        r=self.result()
        self.assertAlmostEqual(r.diagnostics.input_flux_lm,2*math.pi*173,places=10)
        self.assertAlmostEqual(r.diagnostics.output_flux_lm,2*math.pi*173,places=10)
    def test_zero_flux(self):
        r=self.result(values=[0]*9)
        self.assertEqual(r.diagnostics.input_flux_lm,0)
        self.assertIsNone(r.diagnostics.flux_relative_delta)
        self.assertEqual(r.diagnostics.sampled_peak_relative_error,0)
        self.assertIsNone(json.loads(w.report_bytes(r,w.serialize_type_c(r)))['diagnostics']['flux_relative_delta'])
    def test_flux_overflow_rejected(self):
        with self.assertRaises(m.PhotometricError) as ctx:self.result(values=[1e308]*9,fields={2:1})
        self.assertEqual(ctx.exception.code,'NUMERIC_RANGE')
    def test_threshold_uses_serialized_values(self):
        r=self.result(values=[1.000000000000004]*9,fields={2:1})
        self.assertEqual(set(r.candela_cd),{1.})
        self.assertGreater(r.diagnostics.sampled_peak_relative_error,2e-15)
        with self.assertRaises(m.PhotometricError) as ctx:
            self.result(options=m.Options(max_sampled_error=1e-15),values=[1.000000000000004]*9,fields={2:1})
        self.assertEqual(ctx.exception.code,'GRID_ERROR_EXCEEDED')
    def test_results_are_read_only(self):
        r=self.result()
        with self.assertRaises(TypeError):r.candela_cd[0]=0
        self.assertIsInstance(r.candela_cd.obj,bytes)
    def test_emitted_file_contract(self):
        r=self.result('2.5',values=[100]*3+[30,100,60]+[50]*3)
        data=w.serialize_type_c(r); t=read_type_c(data)
        self.assertEqual((len(t.c),len(t.gamma)),(145,37))
        self.assertEqual((t.c[0],t.c[-1],t.gamma[0],t.gamma[-1]),(0,360,0,90))
        self.assertEqual(t.cd,list(r.candela_cd))
        self.assertEqual(t.cd[:37],t.cd[-37:])
        self.assertEqual(len(set(t.cd[::37])),1)
        self.assertEqual((t.scalar[1],t.scalar[10],t.scalar[12]),(-1,.9,10))
        self.assertIn('[ISSUEDATE] 2026-10-24',t.header)
        self.assertNotIn(b'\r',data)
        self.assertTrue(all(len(line)<=132 for line in data.splitlines()))
        report=json.loads(w.report_bytes(r,data))
        self.assertEqual(report['output_sha256'],hashlib.sha256(data).hexdigest())
        self.assertEqual(report['schema_version'],1)
    def test_geometry_warning_in_both_outputs(self):
        r=self.result(options=m.Options(geometry='point'),fields={7:-2})
        data=w.serialize_type_c(r);report=json.loads(w.report_bytes(r,data))
        self.assertEqual(read_type_c(data).scalar[7:10],[0,0,0])
        self.assertIn(b'geometry discarded',data)
        self.assertEqual(report['geometry']['source_dimensions'],[-2,0,0])
        self.assertIn('GEOMETRY_DISCARDED',report['warnings'])
    def test_deterministic_bytes(self):
        a=self.result();b=self.result()
        self.assertEqual(w.serialize_type_c(a),w.serialize_type_c(b))
        self.assertEqual(w.report_bytes(a,w.serialize_type_c(a)),w.report_bytes(b,w.serialize_type_c(b)))
    def test_diagnostics_cover_reflected_nodes(self):
        seen=[];real=d.sample_b
        def sample(model,h,v):seen.append(h);return real(model,h,v)
        with patch.object(d,'sample_b',side_effect=sample):r=self.result(h=(0,30,90))
        self.assertTrue(any(abs(h+30)<1e-10 for h in seen))
        self.assertIn(-90,seen)
        self.assertEqual(r.diagnostics.probe_count,35)
    def test_probe_budget_preflight(self):
        r=self.result(options=m.Options(limits=m.Limits(max_probes=29)))
        self.assertEqual(r.diagnostics.probe_count,29)
        with self.assertRaises(m.PhotometricError) as ctx:self.result(options=m.Options(limits=m.Limits(max_probes=28)))
        self.assertEqual(ctx.exception.code,'LIMIT_EXCEEDED')
    def test_weighted_cell_against_independent_quadrature(self):
        for kind,a,b in (('cos',-40,30),('sin',0,70),('cos',35,35.000001),('sin',0,0.000001)):
            left,right=d.linear_weights(a,b,kind)
            def estimate(n):
                width=math.radians(b-a);start=math.radians(a)
                return sum((2*(1-(i+.5)/n)+5*((i+.5)/n))*getattr(math,kind)(start+width*(i+.5)/n)*width/n for i in range(n))
            coarse,fine=estimate(2000),estimate(4000)
            exact=2*left+5*right
            self.assertLessEqual(abs(exact-fine),abs(coarse-fine)+1e-15)
    def test_rounding_overflow_rejected(self):
        with self.assertRaises(m.PhotometricError):self.result(values=[float.fromhex('0x1.fffffffffffffp+1023')]*9,fields={2:1})
