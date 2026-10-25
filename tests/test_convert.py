import json
import math
from pathlib import Path
import unittest
from tests.support.fixtures import ies_bytes
from ies_b2c import model as m,parser as p
try:
    from ies_b2c import convert as c
except ImportError: c=None

class ConversionTests(unittest.TestCase):
    def setUp(self): self.assertIsNotNone(c,'coordinate conversion missing')
    def validated(self,**kw): return p.validate_type_b(p.parse_type_b(ies_bytes(**kw),m.Limits()),m.Options())
    def test_literal_off_axis_oracles(self):
        for o in json.loads((Path(__file__).parent/'support/oracles.json').read_text()):
            for got,want in zip(c.b_direction(o['h'],o['v']),o['direction']): self.assertLessEqual(abs(got-want),2e-12)
            for got,want in zip(c.b_to_c(o['h'],o['v']),(o['c'],o['gamma'])): self.assertLessEqual(abs(got-want),1e-10)
            for got,want in zip(c.c_to_b(o['c'],o['gamma']),(o['h'],o['v'])): self.assertLessEqual(abs(got-want),1e-10)
    def test_cardinals_and_poles(self):
        for ca,expected in ((0,(0,90)),(90,(-90,0)),(180,(0,-90)),(270,(90,0)),(360,(0,90))):
            for got,want in zip(c.c_to_b(ca,90),expected): self.assertAlmostEqual(got,want,places=10)
        for ca in (0,45,90,270,360): self.assertEqual(c.c_to_b(ca,0),(0,0))
        for h in (-90,90):
            for v in (-90,0,90):
                direction=c.b_direction(h,v)
                self.assertLessEqual(abs(direction[0]),2e-12)
                self.assertEqual(direction[1],math.copysign(1,h))
                self.assertLessEqual(abs(direction[2]),2e-12)
    def test_near_pole_preserves_small_offset(self):
        self.assertAlmostEqual(c.c_to_b(270,89.999999)[0],89.999999,places=10)
        self.assertAlmostEqual(c.b_to_c(0,0.000001)[1],0.000001,places=12)
    def test_nonuniform_bilinear_exact(self):
        h=(-90,-30,20,90);v=(-90,-40,15,90)
        vals=[10 if abs(a)==90 else 10+.01*a+.02*b+.0001*a*b for a in h for b in v]
        a=self.validated(h=h,v=v,values=vals,fields={2:1})
        self.assertAlmostEqual(c.sample_b(a,-5,-12.5),9.70625,places=12)
    def test_horizontal_reflection_only(self):
        a=self.validated(h=(0,30,90),values=[10,20,30,20,30,40,50,50,50],fields={2:1})
        self.assertEqual(c.sample_b(a,-15,45),30)
        self.assertEqual(c.sample_b(a,15,45),30)
        self.assertEqual(c.sample_b(a,-15,-45),20)
    def test_full_h_preserves_asymmetry(self):
        a=self.validated(h=(-90,-30,0,30,90),values=[4]*3+[5,7,9]+[8,10,12]+[11,13,15]+[8]*3,fields={2:1})
        self.assertEqual(c.sample_b(a,-30,0),7)
        self.assertEqual(c.sample_b(a,30,0),13)
    def test_grid_endpoint_counts(self):
        for step,nh,nv in (('2.5',145,37),('1.25',289,73),('90',5,2)):
            grid=m.Grid(step)
            self.assertEqual((len(grid.c_deg),len(grid.gamma_deg)),(nh,nv))
            self.assertEqual((grid.c_deg[0],grid.c_deg[-1],grid.gamma_deg[-1]),(0,360,90))
        for step in ('0','-1','7','NaN','1e-99','0.1','0.'+'0'*30+'1'):
            with self.subTest(step=step),self.assertRaises(m.PhotometricError):m.Grid(step)
    def test_conversion_does_not_mutate_source(self):
        a=p.parse_type_b(ies_bytes(),m.Limits());before=bytes(a.raw_candela)
        r=c.convert_type_b(a,m.Grid('90'),m.Options())
        self.assertEqual(bytes(a.raw_candela),before)
        self.assertEqual(list(r.candela_cd),[173]*10)
    def test_repeat_conversion_not_rescaled(self):
        a=p.parse_type_b(ies_bytes(),m.Limits())
        first=c.convert_type_b(a,m.Grid('90'),m.Options());second=c.convert_type_b(a,m.Grid('90'),m.Options())
        self.assertEqual(list(first.candela_cd),list(second.candela_cd))
    def test_seam_and_nadir_exact_duplicates(self):
        a=p.parse_type_b(ies_bytes(values=[100]*3+[20,100,40]+[50]*3),m.Limits())
        r=c.convert_type_b(a,m.Grid('2.5'),m.Options());nv=len(r.gamma_deg)
        self.assertEqual(list(r.candela_cd[:nv]),list(r.candela_cd[-nv:]))
        self.assertTrue(all(r.candela_cd[i*nv]==r.candela_cd[0] for i in range(len(r.c_deg))))
    def test_no_extrapolation(self):
        a=self.validated()
        with self.assertRaises(m.PhotometricError): c.sample_b(a,91,0)
        with self.assertRaises(m.PhotometricError): c.sample_b(a,0,-91)
    def test_lowered_output_limit(self):
        a=p.parse_type_b(ies_bytes(),m.Limits())
        with self.assertRaises(m.PhotometricError): c.convert_type_b(a,m.Grid('90'),m.Options(limits=m.Limits(max_output_samples=9)))
