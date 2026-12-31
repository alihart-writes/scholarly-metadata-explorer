#!/usr/bin/env python3
"""Search Internet Archive texts; download only explicitly reusable public PDF files."""
import argparse,csv,json,os,re,time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote,urlencode,urlparse
from download_pdfs import cc_code,jget,save
IA='https://archive.org/'
def values(v):
    return [str(x) for x in v] if isinstance(v,list) else ([str(v)] if v is not None else [])
def plain(v):return '; '.join(values(v))
def truth(v):return str(v).strip().lower() in ('1','true','yes','y')
def rights(meta):
    for s in values(meta.get('licenseurl')):
        if cc_code(s):return s
        p=urlparse(s)
        if p.hostname in ('creativecommons.org','www.creativecommons.org') and p.path.startswith('/publicdomain/mark/1.0'):return s
    for s in values(meta.get('rights')):
        if s.strip().lower().rstrip('.') in ('public domain','in the public domain','public domain mark 1.0','cc0 1.0 universal','no copyright'):
            return s
        if cc_code(s):return s
    return ''
def candidates(identifier):
    meta_url=IA+'metadata/'+quote(identifier,safe='')
    try:
        item=jget(meta_url);meta=item.get('metadata',{})
        restricted=truth(item.get('is_dark')) or truth(meta.get('access-restricted-item')) or truth(item.get('access-restricted-item')) or any(x.lower() in ('inlibrary','printdisabled','lendinglibrary','loggedin') for x in values(meta.get('collection')))
        lic=rights(meta)
        if restricted or not lic or meta.get('mediatype')!='texts':return
        files=[]
        for f in item.get('files',[]):
            name=str(f.get('name',''))
            if truth(f.get('private')) or truth(f.get('restricted')) or not name.lower().endswith('.pdf') or 'encrypted' in name.lower() or 'encrypted' in str(f.get('format','')).lower():continue
            size=int(f.get('size') or 0)
            if size>100*1024*1024:continue
            files.append(f)
        files.sort(key=lambda f:(str(f.get('format','')).lower() not in ('text pdf','pdf'),f.get('source')!='original',int(f.get('size') or 0)))
        for f in files[:3]:
            yield {'url':IA+'download/'+quote(identifier,safe='')+'/'+quote(f['name'],safe='/'),'license':lic,'license_evidence':meta_url,'source':'Internet Archive public text','title':plain(meta.get('title')),'authors':plain(meta.get('creator')),'version':plain(meta.get('date')),'md5':f.get('md5','')}
    except Exception as e:yield {'error':type(e).__name__,'source':'Internet Archive metadata'}
def run(query,field,limit,site,pdf_limit,bulk):
    if not query.strip() or len(query)>300:raise ValueError('Books mode requires search text up to 300 characters.')
    if not 1<=limit<=1000:raise ValueError('Result limit 1–1000')
    terms=re.findall(r'[\w\-]+',query,flags=re.UNICODE)
    if not terms:raise ValueError('Enter a book title, author or subject')
    allowed={'title':'title','author':'creator','creator':'creator','subject':'subject','isbn':'isbn'}
    if field and field.casefold() not in allowed:raise ValueError('Books mode fields: title, author, creator, subject, ISBN; or blank.')
    fields=[allowed[field.casefold()]] if field else ['title','creator','subject','description']
    clauses=['('+' OR '.join(f'{f}:"{term}"' for f in fields)+')' for term in terms[:20]]
    search='mediatype:texts AND ('+' AND '.join(clauses)+') AND (licenseurl:* OR rights:"public domain")'
    params=[('q',search),('output','json'),('rows',str(limit)),('page','1')]+[('fl[]',x) for x in ('identifier','title','creator','date','licenseurl','rights','isbn','subject')]
    response=jget(IA+'advancedsearch.php?'+urlencode(params)).get('response',{})
    docs=response.get('docs',[]);total=int(response.get('numFound',len(docs)))
    headers=['Identifier','Title','Authors','Date','ISBN','Subject','Catalog rights','Archive URL']
    rows=[]
    for d in docs:
        ident=plain(d.get('identifier'))
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,200}',ident):continue
        rows.append([ident,plain(d.get('title')),plain(d.get('creator')),plain(d.get('date')),plain(d.get('isbn')),plain(d.get('subject')),plain(d.get('licenseurl') or d.get('rights')),IA+'details/'+ident])
    result={'format':1,'query':query,'field':field,'mode':'books','complete':len(docs)>=total,'limit_reason':None if len(docs)>=total else 'record','scanned':len(docs),'matches':total,'malformed':0,'headers':headers,'rows':rows,'source':{'name':'Internet Archive public text catalog','url':IA},'generated_at':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':0,'repository':os.getenv('GITHUB_REPOSITORY',''),'run_id':os.getenv('GITHUB_RUN_ID','')}
    site=Path(site);site.mkdir(parents=True,exist_ok=True)
    (site/'results.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    with (site/'results.tsv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f,delimiter='\t');w.writerow(headers)
        for row in rows:w.writerow(["'"+v if v.startswith(('=','+','-','@')) else v for v in row])
    if bulk:save(result,site,pdf_limit,find=candidates,kind='books')
    print(f'Internet Archive catalog matched {total} items; displayed {len(rows)}. Rights and file availability are checked separately.',flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--query',required=True);p.add_argument('--field',default='');p.add_argument('--limit',type=int,default=100);p.add_argument('--output',default='site');p.add_argument('--pdf-limit',type=int,default=25);p.add_argument('--bulk',action='store_true');a=p.parse_args()
    if not 1<=a.pdf_limit<=100:p.error('PDF limit 1–100')
    run(a.query,a.field,a.limit,a.output,a.pdf_limit,a.bulk)
if __name__=='__main__':main()
