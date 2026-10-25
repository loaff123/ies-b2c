import ast
import math
from pathlib import Path
import unittest
from ies_b2c import Limits,Options,Grid,parse_type_b,convert_type_b,serialize_type_c
from tests.support.type_c_reader import read_type_c,sample_c
try:
    from tests.support.analytic import field_value,make_type_b_fixture
except ImportError:field_value=make_type_b_fixture=None

class PhysicsTests(unittest.TestCase):
    def setUp(self):self.assertIsNotNone(make_type_b_fixture,'independent analytic fixtures missing')
    def test_analytic_fields_refine_with_derived_bounds(self):
        for kind in ('constant','lambertian','asymmetric'):
            errors=[]
            for step in (10,5,2.5,1.25):
                n=round(180/step);axis=[-90+i*step for i in range(n+1)]
                source=parse_type_b(make_type_b_fixture(kind,axis,axis,1.730),Limits())
                result=convert_type_b(source,Grid(str(step)),Options());table=read_type_c(serialize_type_c(result))
                h=math.radians(step)
                if kind=='constant':bound=0;flux=2*math.pi
                elif kind=='lambertian':bound=3*h*h/8;flux=math.pi
                else:bound=(2*math.sqrt(.29)+math.sqrt(.2)+math.sqrt(.13))*h*h/8;flux=2.4*math.pi
                largest=0
                angles=[(c,g) for c in table.c for g in table.gamma]
                angles.extend(((a+b)/2,(lo+hi)/2) for a,b in zip(table.c,table.c[1:]) for lo,hi in zip(table.gamma,table.gamma[1:]))
                for ca,ga in angles:
                    cr,gr=math.radians(ca),math.radians(ga)
                    expected=field_value(kind,math.sin(gr)*math.cos(cr),-math.sin(gr)*math.sin(cr),math.cos(gr))
                    largest=max(largest,abs(sample_c(table,ca,ga)-expected))
                with self.subTest(kind=kind,step=step):
                    self.assertLessEqual(largest,bound+5e-12)
                    self.assertLessEqual(abs(result.diagnostics.output_flux_lm-flux),2*math.pi*bound+1e-10*max(1,flux))
                errors.append(largest)
            if kind!='constant':self.assertTrue(all(b<a for a,b in zip(errors,errors[1:])),errors)
    def test_nonuniform_and_half_range_symmetric_field(self):
        h=[0,12,35,68,90];v=[-90,-61,-27,0,18,52,90]
        a=parse_type_b(make_type_b_fixture('symmetric',h,v,1.730),Limits())
        result=convert_type_b(a,Grid('2.5'),Options());t=read_type_c(serialize_type_c(result))
        for ca,ga in ((45,30),(315,30),(110,50),(250,50)):
            self.assertAlmostEqual(sample_c(t,ca,ga),sample_c(t,360-ca,ga),places=11)
        self.assertNotAlmostEqual(sample_c(t,0,40),sample_c(t,180,40),places=3)
    def test_asymmetric_directional_values(self):
        axis=list(range(-90,91,5));r=convert_type_b(parse_type_b(make_type_b_fixture('asymmetric',axis,axis,1),Limits()),Grid('1.25'),Options())
        t=read_type_c(serialize_type_c(r))
        # Literal intensities and directions from independent geometric calculation.
        self.assertAlmostEqual(sample_c(t,326.309932474020,64.3410937267447),1.47320508075689,delta=.0012)
        self.assertAlmostEqual(sample_c(t,33.6900675259798,64.3410937267447),1.17320508075689,delta=.0012)
    def test_c_zero_not_assumed_peak(self):
        axis=list(range(-90,91,5));r=convert_type_b(parse_type_b(make_type_b_fixture('narrow',axis,axis,1),Limits()),Grid('2.5'),Options())
        self.assertGreater(max(r.candela_cd),10*r.candela_cd[0])
        self.assertLessEqual(max(r.candela_cd),max(r.validation.candela_cd)+1e-14)
    def test_independent_support_has_no_production_imports(self):
        for filename in ('analytic.py','type_c_reader.py'):
            tree=ast.parse((Path(__file__).parent/'support'/filename).read_text())
            for node in ast.walk(tree):
                names=[node.module or ''] if isinstance(node,ast.ImportFrom) else [a.name for a in node.names] if isinstance(node,ast.Import) else []
                self.assertTrue(all(not name.startswith('ies_b2c') for name in names))
