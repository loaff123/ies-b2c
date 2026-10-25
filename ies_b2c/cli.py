"""CLI and the only filesystem boundary in the runtime package."""
import argparse
import os
from pathlib import Path
import stat
import sys
import tempfile
from .model import Limits, Options, Grid, PhotometricError
from .parser import parse_type_b, validate_type_b
from .convert import convert_type_b
from .writer import serialize_type_c, report_bytes


def read_input(path,limits):
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_CLOEXEC',0)
    fd=os.open(path,flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise PhotometricError('NOT_REGULAR_FILE','Input must be a regular file',5)
        with os.fdopen(fd,'rb') as stream:
            fd=None
            data=stream.read(limits.max_input_bytes+1)
        if len(data)>limits.max_input_bytes:raise PhotometricError('LIMIT_EXCEEDED','Input exceeds byte limit',5)
        return data
    finally:
        if fd is not None:os.close(fd)


def _write_temp(directory,data):
    fd,name=tempfile.mkstemp(prefix='.ies-b2c-',dir=directory)
    path=Path(name)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def write_result_directory(path,ies_bytes,json_bytes):
    path=Path(path)
    try:path.mkdir(mode=0o700)
    except FileExistsError as e:raise PhotometricError('OUTPUT_EXISTS','Output path already exists; choose a new directory',5) from e
    owned=[]
    publications=[]
    def publish(temporary, name):
        destination=path/name
        identity=temporary.stat()
        # Record intent before the syscall. An interrupt can arrive after link
        # succeeds but before it returns, so cleanup reconciles inode identity.
        publications.append((destination,(identity.st_dev,identity.st_ino)))
        os.link(temporary,destination)
    try:
        ies_temp=_write_temp(path,ies_bytes);owned.append(ies_temp)
        json_temp=_write_temp(path,json_bytes);owned.append(json_temp)
        # link publishes atomically without replacing any existing destination.
        # Unsupported filesystems fail closed rather than falling back to overwrite.
        publish(ies_temp,'converted.ies')
        ies_temp.unlink();owned.remove(ies_temp)
        publish(json_temp,'conversion.json')
        json_temp.unlink();owned.remove(json_temp)
    except BaseException as original:
        failures=[]
        for item,expected_identity in reversed(publications):
            try:
                actual=item.lstat()
                if (actual.st_dev,actual.st_ino)==expected_identity:
                    item.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                failures.append(item.name)
        for item in reversed(owned):
            try:item.unlink(missing_ok=True)
            except OSError:failures.append(item.name)
        if failures:
            raise OSError('Output incomplete; cleanup failed for '+', '.join(failures)+'. Do not use this output directory.') from original
        raise


def _parser():
    parser=argparse.ArgumentParser(prog='ies_b2c',description='Offline fixed-orientation Type B to Type C conversion, not a photometric certificate.')
    sub=parser.add_subparsers(dest='command',required=True)
    for name in ('check','convert'):
        cmd=sub.add_parser(name)
        cmd.add_argument('input',type=Path)
        cmd.add_argument('--geometry',choices=('reject','point'),default='reject',help='point explicitly discards nonzero luminous dimensions')
        if name=='convert':
            cmd.add_argument('--out',type=Path,required=True,help='new output directory; never overwritten')
            cmd.add_argument('--step',default='2.5')
            cmd.add_argument('--max-sampled-error',type=float,default=None,help='sampled error / source peak, not a global error bound')
    return parser


def main(argv=None):
    try:
        try:args=_parser().parse_args(argv)
        except SystemExit as e:return int(e.code)
        options=Options(geometry=args.geometry,max_sampled_error=getattr(args,'max_sampled_error',None))
        source=parse_type_b(read_input(args.input,options.limits),options.limits)
        if args.command=='check':
            validated=validate_type_b(source,options)
            print(f'Supported Type B: {len(source.h_deg)} x {len(source.v_deg)}; horizontal reflection={validated.mirrored_h}')
            for warning in validated.warnings:print('Warning: '+warning)
            return 0
        result=convert_type_b(source,Grid(args.step),options)
        data=serialize_type_c(result);report=report_bytes(result,data)
        write_result_directory(args.out,data,report)
        print(f'Converted to {args.out}; sampled peak-relative grid error={result.diagnostics.sampled_peak_relative_error:.6g}')
        for warning in result.validation.warnings:print('Warning: '+warning)
        return 0
    except PhotometricError as e:
        print(str(e),file=sys.stderr);return e.exit_code
    except OSError as e:
        print('FILE_ERROR: '+str(e),file=sys.stderr);return 5
    except KeyboardInterrupt:
        print('INTERRUPTED: conversion stopped; do not use incomplete output',file=sys.stderr);return 130
    except Exception as e:
        print(f'INTERNAL: {type(e).__name__}: {e}',file=sys.stderr);return 70
