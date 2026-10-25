"""Regressions for independently reproduced delivery-blocking edge cases."""
import dataclasses
from array import array
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ies_b2c import Limits, Options, Grid, parse_type_b, convert_type_b
from ies_b2c.model import PhotometricError
from ies_b2c import cli
from tests.support.fixtures import ies_bytes


class ReviewRegressionTests(unittest.TestCase):
    def test_subnormal_conversion_never_silently_loses_positive_values(self):
        # Removing downstream range checks would accept invented zeros/flux.
        for raw, expected_flux in (('5e-324', 3e-323), ('1e-323', 6e-323)):
            for step in ('90', '2.5'):
                with self.subTest(raw=raw, step=step):
                    source = parse_type_b(ies_bytes(values=[raw] * 9, fields={2: 1}), Limits())
                    try:
                        result = convert_type_b(source, Grid(step), Options())
                    except PhotometricError as error:
                        self.assertEqual(error.code, 'NUMERIC_RANGE')
                        self.assertEqual(error.exit_code, 4)
                    else:
                        self.assertEqual(set(result.candela_cd), {float(raw)})
                        self.assertEqual(result.diagnostics.input_flux_lm, expected_flux)
                        self.assertEqual(result.diagnostics.output_flux_lm, expected_flux)
                        self.assertEqual(result.diagnostics.sampled_peak_relative_error, 0)

    def test_interrupt_after_publication_leaves_no_completion_record(self):
        # A real link succeeds before the injected catchable interrupt.
        real_link = cli.os.link
        for leaf in ('converted.ies', 'conversion.json'):
            with self.subTest(leaf=leaf), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / 'result'
                def publish_then_interrupt(source, destination):
                    real_link(source, destination)
                    if Path(destination).name == leaf:
                        raise KeyboardInterrupt
                with patch.object(cli.os, 'link', side_effect=publish_then_interrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        cli.write_result_directory(output, b'IES', b'{}')
                self.assertFalse((output / 'conversion.json').exists())
                self.assertFalse((output / 'converted.ies').exists())

    def test_publication_collision_never_deletes_foreign_file(self):
        real_link = cli.os.link
        for leaf in ('converted.ies', 'conversion.json'):
            with self.subTest(leaf=leaf), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / 'result'
                def collide(source, destination):
                    if Path(destination).name == leaf:
                        Path(destination).write_bytes(b'foreign')
                    real_link(source, destination)
                with patch.object(cli.os, 'link', side_effect=collide):
                    with self.assertRaises(FileExistsError):
                        cli.write_result_directory(output, b'IES', b'{}')
                self.assertEqual((output / leaf).read_bytes(), b'foreign')

    def test_mutable_source_containers_cannot_enter_completed_results(self):
        # Without this boundary, later list/array edits change provenance/output.
        source = parse_type_b(ies_bytes(), Limits())
        changes = [
            {name: list(getattr(source, name))}
            for name in ('header_lines', 'scalar_tokens', 'dimensions', 'h_deg', 'v_deg')
        ]
        changes.extend((
            {'raw_candela': array('d', source.raw_candela)},
            {'raw_candela': memoryview(array('d', source.raw_candela)).toreadonly()},
        ))
        for change in changes:
            with self.subTest(field=next(iter(change))):
                with self.assertRaises(PhotometricError) as caught:
                    convert_type_b(dataclasses.replace(source, **change), Grid('90'), Options())
                self.assertEqual(caught.exception.code, 'BAD_INPUT')

    def test_header_cannot_inject_numeric_section_delimiter(self):
        source = parse_type_b(ies_bytes(), Limits())
        for delimiter in ('TILT=NONE', 'TILT=INCLUDE', 'TILT=other.ies'):
            with self.subTest(delimiter=delimiter):
                forged = dataclasses.replace(source, header_lines=source.header_lines+(delimiter,))
                with self.assertRaises(PhotometricError) as caught:
                    convert_type_b(forged, Grid('90'), Options())
                self.assertEqual(caught.exception.code, 'BAD_INPUT')
