# IES B2C

**Interactive demo** · [Trace a ray across Type B and Type C grids](https://loaff123.github.io/ies-b2c/)

**交互演示** · [查看同一条光线在 B 型与 C 型坐标中的位置](https://loaff123.github.io/ies-b2c/#zh)

Offline, fixed-orientation LM-63-2002 Type B → Type C converter and Python library. This small tool performs spherical remapping, not renderer-specific flipping. It is not a photometric certificate, and no renderer compatibility is claimed.

## Run without installation

Extract the source archive, enter its directory, and use Python 3.11 or newer. No third-party runtime or test dependencies are required. Actual tested platforms and versions are listed in VALIDATION.md.

```sh
python -m ies_b2c check examples/constant-b.ies
python -m ies_b2c convert examples/constant-b.ies --out result
python -m ies_b2c convert examples/asymmetric-b.ies --out finer --step 1.25
python -m ies_b2c convert examples/geometry-b.ies --out point --geometry point
python -m unittest discover -s tests -v
```

The output directory must not already exist. The two completed outputs are `converted.ies` and `conversion.json`. The JSON includes input/output hashes, orientation, source scaling, geometry handling and diagnostic definitions. Input files are never changed or automatically uploaded. A failed conversion may leave an incomplete directory; a successful run has both files and a matching output hash. Hard-link support in the destination filesystem is required for no-replace atomic publication; unsupported filesystems fail without overwriting data.

## Deliberately narrow input contract

- Exact LM-63-2002, Type B, TILT=NONE; required TEST, TESTLAB, MANUFAC and ISSUEDATE metadata.
- Full V=-90..90; H=-90..90 or standard H=0..90 with lateral reflection only. Nonuniform input grids are supported.
- V=0..90, arbitrary cropped grids, other versions/types and tilt files are rejected, not guessed or filled with zeros.
- Inconsistent samples at H=±90 are rejected beyond `1e-6 cd + 1e-6 × row maximum`. Within tolerance, the sample nearest V=0 (lower V on a tie) canonically represents the whole pole row; this is recorded.
- Nonzero/shape-encoded dimensions are rejected by default. `--geometry point` explicitly sets output dimensions to zero and records original dimensions. This is a far-field point approximation, not a near-field or luminance model.

Output covers C=0..360 and gamma=0..90 only. No upper-hemisphere samples are fabricated. The right-handed frame is +x=C0/gamma90, +y=C270/gamma90, +z=nadir. B zero maps to C nadir; photometric zero need not be the peak. The multiplier is baked exactly once; ballast, lamp counts/lumens and watts are preserved without additional intensity scaling.

## Accuracy and controls

Default step is 2.5 degrees (145×37 values). `--step` is a positive plain decimal exactly dividing 90. Bilinear interpolation operates on the original H/V angles. Finer output sampling does not recover unmeasured source detail. No peak or flux renormalization is performed.

`--max-sampled-error 0.01` rejects when sampled output-grid error exceeds 1% of the validated source peak. It is not a global bound or measurement-accuracy guarantee. Diagnostics use the same 15-significant-digit values emitted in the file. They report integrals of the represented models and compare expanded source directions plus five probes per output cell. These probes can miss structure between them.

Hard caps: 16 MiB input; 256 KiB description; 132-byte description lines; 64-byte numeric tokens; 4096 angles per input axis; one million input/output intensities; five million diagnostic probes. Library callers can lower but not raise caps.

Exit codes: 0 success, 2 invalid input/arguments, 3 unsupported scope, 4 numerical/diagnostic failure, 5 file/resource failure, 70 internal error, 130 interrupted. Expected errors have stable codes and locations where available, without tracebacks.

## Library

```python
from ies_b2c import Limits, Options, Grid, parse_type_b, convert_type_b, serialize_type_c
limits = Limits()
with open('input.ies', 'rb') as stream:
    source = parse_type_b(stream.read(limits.max_input_bytes + 1), limits)
result = convert_type_b(source, Grid('2.5'), Options())
output_bytes = serialize_type_c(result)
```

`validate_type_b(source, Options())` validates without conversion. Raw input and final output vectors are read-only. Prefer the CLI for bounded file reading; if using the library, bound reads before passing bytes. The library performs no network or filesystem operations.

If constructing a TypeB model manually, metadata, dimensions and angular axes must be immutable tuples; raw candela must be a read-only, bytes-backed double memoryview. Mutable containers are rejected rather than retained in completed results. Prefer `parse_type_b` over manual construction. Known non-blocking API/warning limitations are listed in VALIDATION.md.

Positive contributions that underflow to zero during weighted arithmetic are rejected with NUMERIC_RANGE instead of exporting invented darkness or zero flux. Extreme numerical ranges may therefore fail even when a differently scaled algorithm could represent the final result. Catchable interruptions are cleaned up using publication identities; forced process termination, power-loss durability and hostile concurrent directory replacement are not guaranteed.

## Provenance and licensing

Code is MIT licensed; original synthetic example data and literal geometric oracles use CC0-1.0 (see fixtures/LICENSE). Examples are mathematical fixtures, not measurements. The converter is not the first B/C converter: commercial alternatives exist. Its contribution is a small, auditable offline implementation with an explicit supported subset.

Coordinate references: [official LM-63-02 preview, printed page 1](https://webstore.ansi.org/preview-pages/IESNA/preview_ANSI%2BIESNA%2BLM-63-02.pdf), [ANSYS spherical-web diagrams](https://ansyshelp.ansys.com/public/Views/Secured/corp/v252/en/Optis_UG_SPE/Optis/UG_SPE/parameters_of_an_intensity_sensor_35155.html), and [AGi32 conversion/range documentation](https://docs.agi32.com/PhotometricToolbox/Content/Convert_Tool/convert_photometric_type_and_or_angles.htm). No source-code implementation is used as the sole correctness oracle.

## Continuous verification and source delivery

GitHub Actions runs the standard-library test suite and compilation on Linux with
Python 3.12 and 3.13. It also builds an allowlisted archive, tests a clean extraction,
runs the four CLI examples above, verifies input/output hashes, and checks a
byte-identical rebuild. The workflow is read-only and does not publish packages.
No green result is implied for an unrun commit; inspect that commit's CI checks.

To make a deterministic source ZIP without installing build tools:

```sh
python tools/package_source.py ies-b2c-source.zip
```

The destination must not exist. The archive includes the workflow and the complete
official CC0 text at fixtures/CC0-1.0.txt, not development history or private notes.
