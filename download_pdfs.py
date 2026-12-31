#!/usr/bin/env python3
"""Discover explicitly licensed PDFs by DOI and create a bounded ZIP. No credentials."""
import argparse, csv, hashlib, io, ipaddress, json, re, socket, time, zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

PMC='https://pmc-oa-opendata.s3.amazonaws.com/'
EPMC='https://www.ebi.ac.uk/europepmc/webservices/rest/search'
CROSSREF='https://api.crossref.org/works/'
MAX_FILE=25*1024*1024
MAX_TOTAL=150*1024*1024
MAX_SECONDS=1200
CC={'cc0','cc-by','cc-by-sa','cc-by-nd','cc-by-nc','cc-by-nc-sa','cc-by-nc-nd'}
AGENT='AutonomousArchiveMetadataExplorer/2.0 (open-access scholarly research)'
def public_https(url):
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('Unsafe/non-HTTPS URL')
    for result in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(result[4][0]).is_global:raise ValueError('Non-public network destination')
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        public_https(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=build_opener(Redirect())
def request(url,accept='application/json',limit=2*1024*1024):
    public_https(url)
    req=Request(url,headers={'User-Agent':AGENT,'Accept':accept,'Accept-Encoding':'identity'})
    with OPENER.open(req,timeout=15) as res:
        size=res.headers.get('Content-Length')
        if size and int(size)>limit:raise ValueError('File exceeds size limit')
        content=res.read(limit+1)
        if len(content)>limit:raise ValueError('File exceeds size limit')
        return content,res.geturl()
def jget(url):
    return json.loads(request(url)[0])
def norm_doi(s):
    return re.sub(r'^https?://(?:dx\.)?doi\.org/','',str(s or '').strip(),flags=re.I).casefold()
def cc_code(s):
    if not isinstance(s,str):return ''
    s=s.lower().strip().replace('_','-')
    if s in CC:return s
    s=re.sub(r'[- ]\d\.\d$','',s) if not s.startswith(('http:','https:')) else s
    if s in CC:return s
    if s.replace(' ','-') in CC:return s.replace(' ','-')
    if s in ('cc-zero','cc zero'):return 'cc0'
    p=urlparse(s)
    if p.scheme in ('http','https') and p.hostname in ('creativecommons.org','www.creativecommons.org'):
        parts=p.path.strip('/').split('/')
        if len(parts)>=3 and parts[0]=='licenses' and re.fullmatch(r'\d\.\d',parts[2]):
            code='cc-'+parts[1];return code if code in CC else ''
        if len(parts)>=3 and parts[:2]==['publicdomain','zero']:return 'cc0'
    return ''
def pmc_candidates(doi):
    """Use Europe PMC only for DOI->PMCID; retrieve bytes from the permitted NLM cloud."""
    query='DOI:"'+doi.replace('"','')+'"'
    records=jget(EPMC+'?'+urlencode({'query':query,'format':'json','pageSize':25,'resultType':'core'})).get('resultList',{}).get('result',[])
    for article in records:
        if norm_doi(article.get('doi'))!=doi:continue
        pmcid=article.get('pmcid','')
        if not re.fullmatch(r'PMC\d+',pmcid):continue
        raw,_=request(PMC+'?'+urlencode({'list-type':'2','prefix':pmcid+'.','delimiter':'/'}),'application/xml')
        root=ET.fromstring(raw)
        ns={'s':'http://s3.amazonaws.com/doc/2006-03-01/'}
        versions=[e.text.rstrip('/') for e in root.findall('s:CommonPrefixes/s:Prefix',ns) if e.text and re.fullmatch(re.escape(pmcid)+r'\.\d+/',e.text)]
        for version in sorted(versions,key=lambda s:int(s.rsplit('.',1)[1]),reverse=True):
            meta=jget(PMC+version+'/'+version+'.json')
            lic=cc_code(meta.get('license_code'))
            if norm_doi(meta.get('doi'))!=doi or not lic or not meta.get('pdf_url'):continue
            # Metadata URL may be S3 or HTTPS; use only the official public PMC bucket.
            p=urlparse(meta['pdf_url'])
            if p.scheme=='s3' and p.netloc=='pmc-oa-opendata':
                url=PMC+p.path.lstrip('/')+('?' + p.query if p.query else '')
            elif p.scheme=='https' and p.hostname=='pmc-oa-opendata.s3.amazonaws.com':url=meta['pdf_url']
            else:continue
            digest=parse_qs(p.query).get('md5',[''])[0]
            yield {'url':url,'license':lic,'license_evidence':PMC+version+'/'+version+'.json','source':'NLM PMC Article Datasets (AWS)','title':meta.get('title',''),'authors':article.get('authorString',''),'version':version,'md5':digest}
def crossref_candidates(doi):
    url=CROSSREF+quote(doi,safe='')
    msg=jget(url).get('message',{})
    if norm_doi(msg.get('DOI'))!=doi:return
    titles=msg.get('title') or []
    authors='; '.join(' '.join(filter(None,[a.get('given'),a.get('family'),a.get('name')])) for a in msg.get('author',[]))
    for link in msg.get('link',[]):
        if link.get('content-type','').lower()!='application/pdf':continue
        version=link.get('content-version')
        if not version:continue
        for lic in msg.get('license',[]):
            if lic.get('content-version')!=version or not cc_code(lic.get('URL')):continue
            start=lic.get('start',{}).get('date-time','')
            if start:
                try:
                    if datetime.fromisoformat(start.replace('Z','+00:00'))>datetime.now(timezone.utc):continue
                except (ValueError,TypeError):continue
            pdf=link.get('URL','')
            if not pdf.startswith('https://'):continue
            yield {'url':pdf,'license':lic['URL'],'license_evidence':url,'source':'Crossref publisher-deposited PDF link','title':titles[0] if titles else '', 'authors':authors,'version':version,'md5':''}
            break
def candidates(doi):
    for provider in (pmc_candidates,crossref_candidates):
        try:yield from provider(doi)
        except Exception as e:
            # Failure is distinct from a definitive absence; do not log sensitive URLs.
            yield {'error':type(e).__name__,'source':provider.__name__}
def save(data,site,limit,find=candidates,fetch=request,kind='papers'):
    start=time.monotonic();site=Path(site)
    headers=data['headers'];key='identifier' if kind=='books' else 'doi';idx=next((i for i,h in enumerate(headers) if h.strip().casefold()==key),None)
    if idx is None:raise ValueError('Missing identifier field')
    manifest=[];seen={};total=0;count=0
    bundle=site/'matched-pdfs.zip'
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for row_id,row in enumerate(data['rows'],1):
            doi=str(row[idx]).strip() if kind=='books' else norm_doi(row[idx]);m={'row':row_id,'doi':doi if kind=='papers' else '', 'identifier':doi if kind=='books' else '','status':'','source':'','title':'','authors':'','version':'','license':'','license_evidence':'','url':'','file':'','bytes':0,'sha256':'','note':''}
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,200}' if kind=='books' else r'10\.\d{4,9}/\S+',doi) or len(doi)>512:m['status']='invalid_identifier'
            elif doi in seen:m.update({'status':'duplicate','note':'See row '+str(seen[doi])})
            elif count>=limit or total>=MAX_TOTAL or time.monotonic()-start>MAX_SECONDS:m.update({'status':'not_checked_limit','note':'PDF count, byte or processing-time limit reached'})
            else:
                seen[doi]=row_id;errors=[];found=False
                for candidate in find(doi):
                    if time.monotonic()-start>MAX_SECONDS:errors.append('time_limit');break
                    if 'error' in candidate:errors.append(candidate['source']+': '+candidate['error']);continue
                    found=True
                    try:
                        pdf,final_url=fetch(candidate['url'],'application/pdf',min(100*1024*1024 if kind=='books' else MAX_FILE,MAX_TOTAL-total))
                        if not pdf.startswith(b'%PDF-'):raise ValueError('Not a PDF')
                        if candidate.get('md5') and hashlib.md5(pdf).hexdigest().lower()!=candidate['md5'].lower():raise ValueError('Source MD5 mismatch')
                        name=f"pdfs/{row_id:04d}-{hashlib.sha256(doi.encode()).hexdigest()[:12]}.pdf"
                        z.writestr(name,pdf)
                        m.update({k:candidate.get(k,'') for k in ('title','authors','version','license','license_evidence','source')})
                        m.update({'status':'downloaded','url':candidate['url'],'file':name,'bytes':len(pdf),'sha256':hashlib.sha256(pdf).hexdigest()})
                        count+=1;total+=len(pdf);break
                    except Exception as e:errors.append(candidate.get('source','')+': '+type(e).__name__+' '+str(e)[:100] if isinstance(e,ValueError) else candidate.get('source','')+': '+type(e).__name__)
                if not m['status']:
                    m['status']='download_failed' if found else ('lookup_failed' if errors else 'no_licensed_pdf_found')
                    m['note']='; '.join(errors)[:500]
                time.sleep(1 if kind=='books' else .25)
            manifest.append(m)
            if row_id%10==0:print(f'{row_id} records checked or classified; {count} PDFs downloaded',flush=True)
        if manifest:
            buf=io.StringIO(newline='');writer=csv.DictWriter(buf,fieldnames=list(manifest[0]),delimiter='\t');writer.writeheader()
            for row in manifest:writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
            tsv=buf.getvalue()
        else:tsv='row\tdoi\tstatus\n'
        z.writestr('pdf-manifest.tsv',tsv)
        z.writestr('README.txt','The Autonomous Archive — PDF bundle\nIncludes unmodified PDFs with declared Creative Commons reuse licenses or explicit public-domain statements. See manifest for attribution, source and license evidence. Individual articles can contain third-party materials with separate rights. NLM PMC article dataset source: https://registry.opendata.aws/ncbi-pmc. This is a point-in-time collection, not necessarily the most current version; no NLM endorsement is implied. PDFs not discovered by these providers may be available elsewhere.\n')
    (site/'pdf-manifest.tsv').write_text(tsv,encoding='utf-8')
    summary={'kind':kind,'downloaded':count,'bytes':total,'processed_rows':len(manifest),'limit':limit,'statuses':{},'entries':manifest,'zip':'matched-pdfs.zip' if count else None}
    for m in manifest:summary['statuses'][m['status']]=summary['statuses'].get(m['status'],0)+1
    if not count:bundle.unlink()
    (site/'pdf-summary.json').write_text(json.dumps(summary,ensure_ascii=False),encoding='utf-8')
    print(f'PDF bulk download: {count} saved; {total} bytes. See manifest for all outcomes.',flush=True)
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--site',default='site');p.add_argument('--limit',type=int,default=25)
    a=p.parse_args()
    if not 1<=a.limit<=100:p.error('limit must be 1–100')
    site=Path(a.site)
    save(json.loads((site/'results.json').read_text()),site,a.limit)
if __name__=='__main__':main()
