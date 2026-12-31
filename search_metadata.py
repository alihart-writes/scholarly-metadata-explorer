#!/usr/bin/env python3
"""Local fallback for large files: stream TSV, TSV.XZ or ZIP containing TSV.XZ."""
import argparse, csv, io, lzma, pathlib, sys, zipfile
from contextlib import contextmanager, ExitStack
@contextmanager
def open_source(path):
    with ExitStack() as stack:
        name = str(path).lower()
        if name.endswith('.zip'):
            archive = stack.enter_context(zipfile.ZipFile(path))
            members = [m for m in archive.infolist() if not m.is_dir() and m.filename.lower().endswith(('.tsv.xz','.tsv'))]
            if len(members) != 1:
                raise ValueError('Expected exactly one TSV or TSV.XZ member in ZIP.')
            member = members[0]
            raw = stack.enter_context(archive.open(member))
            if member.filename.lower().endswith('.xz'):
                raw = stack.enter_context(lzma.LZMAFile(raw))
        elif name.endswith('.xz'):
            raw = stack.enter_context(lzma.open(path, 'rb'))
        elif name.endswith(('.tsv','.txt')):
            raw = stack.enter_context(open(path,'rb'))
        else:
            raise ValueError('Use a TSV, TSV.XZ or ZIP containing one of them.')
        yield stack.enter_context(io.TextIOWrapper(raw,encoding='utf-8-sig',newline=''))
def safe(value):
    return "'"+value if value.startswith(('=','+','-','@','\t','\r')) else value
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=pathlib.Path);p.add_argument('query',nargs='?',default='')
    p.add_argument('--field',help='Header name (case insensitive)');p.add_argument('--exact',action='store_true')
    p.add_argument('--limit',type=int,default=500);p.add_argument('--full',action='store_true')
    p.add_argument('--output',type=pathlib.Path,default=pathlib.Path('results.tsv'))
    a=p.parse_args()
    if a.limit<1: p.error('--limit must be positive')
    if a.output.resolve()==a.source.resolve():p.error('Output must differ from input')
    csv.field_size_limit(4*1024*1024)
    scanned=matches=shown=0;complete=True
    with open_source(a.source) as src, open(a.output,'x',encoding='utf-8',newline='') as dest:
        reader=csv.reader(src,delimiter='\t'); writer=csv.writer(dest,delimiter='\t',lineterminator='\n')
        header=next(reader)
        if len(header)<2:raise ValueError('Expected tab-separated header')
        writer.writerow(map(safe,header))
        idx=None if not a.field else [h.casefold() for h in header].index(a.field.casefold())
        needle=a.query.casefold();words=needle.split()
        for row in reader:
            if len(row)!=len(header):raise ValueError(f'Column count mismatch near record {scanned+1}')
            scanned+=1
            cells=[row[idx].casefold()] if idx is not None else [v.casefold() for v in row]
            hit=not words or (needle in cells if a.exact else all(word in '\t'.join(cells) for word in words))
            if hit:
                matches+=1
                if shown<a.limit:writer.writerow(map(safe,row));shown+=1
                if shown>=a.limit and not a.full:complete=False;break
            if scanned%1000000==0:print(f'{scanned:,} records scanned',file=sys.stderr)
    print(f'Scanned {scanned:,}; matches {matches:,}; exported {shown:,}; full scan: {complete}. Output: {a.output}')
if __name__=='__main__':
    try:main()
    except (OSError, ValueError, StopIteration, csv.Error, zipfile.BadZipFile, lzma.LZMAError) as e:
        sys.exit(f'Error: {e}. Any output may be partial.')
