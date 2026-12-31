#!/usr/bin/env python3
"""Stream the public CC0 Figshare metadata snapshot and publish bounded search results."""
import argparse, csv, io, json, lzma, os, re, shutil, sys, time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
ARTICLE = 'https://api.figshare.com/v2/articles/5231245/versions/1'
DATA_DOI = 'https://doi.org/10.6084/m9.figshare.5231245.v1'
FILENAME = 'libgen-scimag-2017-04-07.tsv.xz'
MAX_BYTES = 8 * 1024 * 1024
AGENT = 'AutonomousArchiveMetadataExplorer/1.0'

def get(url):
    if urlparse(url).scheme != 'https':
        raise ValueError('Expected HTTPS source')
    return urlopen(Request(url, headers={'User-Agent': AGENT, 'Accept-Encoding':'identity'}), timeout=180)

@contextmanager
def source(local=None):
    if local:
        path = Path(local)
        with (lzma.open(path, 'rb') if path.name.endswith('.xz') else path.open('rb')) as stream:
            with io.TextIOWrapper(stream, encoding='utf-8-sig', newline='') as txt:
                yield txt, {'name':path.name,'test_fixture':True}
        return
    with get(ARTICLE) as response:
        metadata = json.load(response)
    candidates = [f for f in metadata['files'] if f.get('name') == FILENAME and not f.get('is_link_only')]
    if len(candidates) != 1:
        raise ValueError('Could not identify the exact historical TSV.XZ file in Figshare v1')
    entry = candidates[0]
    print('Source: '+FILENAME, flush=True)
    with get(entry['downloadUrl'] if 'downloadUrl' in entry else entry['download_url']) as raw:
        with lzma.LZMAFile(raw, 'rb') as xz:
            with io.TextIOWrapper(xz, encoding='utf-8-sig', newline='') as txt:
                yield txt, {'name':FILENAME,'id':entry.get('id'),'size':entry.get('size'),'doi':DATA_DOI}

def safe_cell(value):
    # Neutralize spreadsheet formulas when exporting.
    return "'" + value if value.startswith(('=','+','-','@','\t','\r')) else value

def run(o):
    if not 1 <= o.limit <= 1000:
        raise ValueError('Result limit must be between 1 and 1000.')
    if o.mode != 'preview' and not o.query.strip():
        raise ValueError('Enter a query for Contains or Exact search, or choose Preview.')
    if len(o.query) > 300 or len(o.field) > 100:
        raise ValueError('Query/field is too long.')
    csv.field_size_limit(4*1024*1024)
    scanned=matched=malformed=stored_bytes=0
    rows=[]; complete=True; cap=None
    started=time.monotonic(); last=started
    with source(o.local) as (text, provenance):
        reader=csv.reader(text,delimiter='\t')
        headers=next(reader, [])
        if len(headers)<2 or not any(h.strip().casefold()=='doi' for h in headers):
            raise ValueError('Source is missing the expected TSV header containing DOI.')
        field_idx=None
        if o.field.strip() and o.mode!='preview':
            matches=[i for i,h in enumerate(headers) if h.strip().casefold()==o.field.strip().casefold()]
            if len(matches)!=1:
                raise ValueError('Field not found/ambiguous. Available fields: '+', '.join(headers))
            field_idx=matches[0]
        query=o.query.strip().casefold(); words=query.split()
        for row in reader:
            scanned+=1
            if len(row)!=len(headers):
                malformed+=1
                continue
            if o.mode=='preview':
                hit=True
            else:
                cells=[row[field_idx].casefold()] if field_idx is not None else [v.casefold() for v in row]
                hit=(query in cells if o.mode=='exact' else all(w in '\t'.join(cells) for w in words))
            if hit:
                matched+=1
                if cap is None:
                    size=len(json.dumps(row,ensure_ascii=False).encode('utf-8'))+1
                    if stored_bytes+size>MAX_BYTES:
                        cap='size'
                    elif len(rows)<o.limit:
                        rows.append(row);stored_bytes+=size
                        if len(rows)==o.limit:cap='record'
                if cap is not None and (not o.full or o.mode=='preview'):
                    complete=False;break
            if time.monotonic()-last>20:
                print(f'{scanned:,} records examined; {matched:,} matched; {len(rows):,} stored',flush=True)
                last=time.monotonic()
    result={'format':1,'query':o.query.strip() if o.mode!='preview' else '',
            'field':o.field.strip() if o.mode!='preview' else '', 'mode':o.mode,
            'complete':complete,'limit_reason':cap,'scanned':scanned,'matches':matched,'malformed':malformed,
            'headers':headers,'rows':rows,'source':provenance,
            'generated_at':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':round(time.monotonic()-started),
            'repository':os.getenv('GITHUB_REPOSITORY',''),'run_id':os.getenv('GITHUB_RUN_ID','')}
    out=Path(o.output);out.mkdir(parents=True,exist_ok=True)
    with (out/'results.json').open('w',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False)
    with (out/'results.tsv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f,delimiter='\t',lineterminator='\n')
        writer.writerow(map(safe_cell,headers))
        for row in rows:writer.writerow(map(safe_cell,row))
    print(f'Finished: scanned={scanned:,}, matched={matched:,}, published={len(rows):,}, malformed={malformed:,}, complete={complete}',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--query',default='')
    p.add_argument('--field',default='')
    p.add_argument('--mode',choices=['preview','contains','exact'],default='preview')
    p.add_argument('--limit',type=int,default=100)
    p.add_argument('--full',action='store_true')
    p.add_argument('--output',default='site')
    p.add_argument('--local',help='Test fixture only; use public Figshare source by default.')
    run(p.parse_args())
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(f'ERROR: {exc}',file=sys.stderr);sys.exit(1)
