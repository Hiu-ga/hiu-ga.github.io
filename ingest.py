"""Download public Crossref records, preserve provenance, and build a static catalogue.

No private credentials are used. Raw abstracts remain in gitignored data/raw.
Only records with a permissive Creative Commons license include a public abstract.
"""
from __future__ import annotations
import argparse, concurrent.futures, datetime as dt, html, json, re, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
START = '2000-01-01'
TAXONOMY = json.loads((ROOT/'taxonomy.json').read_text(encoding='utf8'))

def tag_record(title, abstract):
    tags=[]
    for rule in TAXONOMY['tags']:
        if re.search(rule['pattern'], title, re.I): tags.append({'id':rule['id'],'evidence':'title'})
        elif abstract and re.search(rule['pattern'], abstract, re.I): tags.append({'id':rule['id'],'evidence':'abstract'})
    # An incomplete-information statement must not also imply complete information.
    if any(t['id']=='asymmetric' for t in tags): tags=[t for t in tags if t['id']!='complete']
    return tags
JOURNALS = [
    {'id':'MS','name':'Management Science','issn':'0025-1909','official':'https://pubsonline.informs.org/toc/mnsc/0/0'},
    {'id':'MSOM','name':'Manufacturing & Service Operations Management','issn':'1523-4614','official':'https://pubsonline.informs.org/toc/msom/0/0'},
    {'id':'POM','name':'Production and Operations Management','issn':'1059-1478','official':'https://journals.sagepub.com/toc/pao/0/ja'},
    {'id':'OR','name':'Operations Research','issn':'0030-364X','official':'https://pubsonline.informs.org/toc/opre/0/0'},
    {'id':'JOM','name':'Journal of Operations Management','issn':'0272-6963','official':'https://onlinelibrary.wiley.com/toc/18731317/0/0'},
]

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()

def date_of(w, name):
    parts=w.get(name,{}).get('date-parts',[[]])[0]
    return '-'.join(str(x).zfill(4 if i==0 else 2) for i,x in enumerate(parts)) if parts else None

def public_abstract(w):
    licenses=w.get('license',[])
    reusable=[x.get('URL','') for x in licenses if re.search(r'creativecommons.org/(licenses/by(?:-sa)?/|publicdomain/zero/)',x.get('URL',''),re.I) and x.get('content-version') in ('vor','unspecified',None)]
    return (clean(w.get('abstract')),reusable[0]) if reusable and w.get('abstract') else (None,None)

def classify(text):
    t=text.lower(); methods=[]
    if re.search(r'stylized|game.theor|stackelberg|nash equilibrium|bayesian game|analytical model|analytical framework|strategic (?:consumer|customer)|subgame|signaling game|screening model',t): methods.append('theory')
    if re.search(r'difference.in.differences|instrumental variable|regression discontinuity|empirical|field experiment|randomized|survey data|panel data|natural experiment|quasi.experimental',t): methods.append('empirical')
    if re.search(r'mixed.integer|stochastic programming|approximation algorithm|dynamic programming|queueing|queuing|reinforcement learning|simulation',t): methods.append('analytical')
    topics=[]
    for name,pattern in [('供应链',r'supply chain|supplier|procurement|sourcing'),('库存与定价',r'inventory|pricing|newsvendor|revenue management'),('平台与信息',r'platform|information|blockchain|sharing|disclosure'),('服务与医疗',r'health|hospital|service|queue|patient'),('可持续运营',r'sustainab|carbon|environment|recycl|emission'),('AI 与数字化',r'artificial intelligence|machine learning|algorithm|digital|automation'),('激励与契约',r'incentive|contract|moral hazard|agency|mechanism design')]:
        if re.search(pattern,t): topics.append(name)
    return methods,topics

def normalize(w,jid,seen):
    title=clean(' '.join(w.get('title',[])))
    online=date_of(w,'published-online'); printed=date_of(w,'published-print'); issued=date_of(w,'issued'); published=date_of(w,'published')
    date=online or published or issued or printed
    abstract,license_url=public_abstract(w)
    methods,topics=classify(title+' '+clean(w.get('abstract')))
    authors=[]
    for a in w.get('author',[]):
        authors.append({'name':clean(' '.join(filter(None,[a.get('given'),a.get('family')]))) or clean(a.get('name')) or 'Name unavailable','affiliations':[clean(x.get('name')) for x in a.get('affiliation',[]) if x.get('name')],'orcid':a.get('ORCID')})
    doi=w['DOI'].lower()
    return {'doi':doi,'title':title,'journal':jid,'authors':authors,'date':date,'onlineDate':online,'printDate':printed,'acceptedDate':date_of(w,'accepted'),'issue':w.get('issue'),'volume':w.get('volume'),'pages':w.get('page') or w.get('article-number'),'firstSeen':seen,'sourceUpdated':w.get('deposited',{}).get('date-time'),'source':'Crossref','sourceUrl':'https://api.crossref.org/works/'+doi,'url':'https://doi.org/'+doi,'abstract':abstract,'abstractLicense':license_url,'abstractAvailable':bool(w.get('abstract')),'methods':methods,'topics':topics,'tags':tag_record(title,clean(w.get('abstract'))),'methodEvidence':'keyword' if methods else 'unclassified','recordType':'notice' if re.search(r'^(correction|erratum|corrigendum|retraction|editorial|editor.s|acknowledg|call for|in memoriam|index to|reviewers|referees)',title,re.I) else 'article','updates':w.get('update-to',[])}

def fetch_json(url):
    error=None
    for attempt in range(4):
        try:
            with urlopen(Request(url,headers={'User-Agent':'OMRadar/2.0 (public academic metadata research)','Accept':'application/json'}),timeout=40) as r: return json.load(r)
        except Exception as e:
            error=e; print(f'Request retry {attempt+1}: {e}',flush=True); time.sleep(min(5*2**attempt,40))
    raise RuntimeError(f'Crossref request failed: {error}')

def ingest(j, until, refresh):
    rawdir=ROOT/'private-raw'; rawdir.mkdir(parents=True,exist_ok=True)
    outdir=ROOT; outdir.mkdir(parents=True,exist_ok=True)
    rawfile=rawdir/(j['id']+'.json'); outfile=outdir/(j['id']+'.json')
    existing={p['doi']:p for p in json.loads(outfile.read_text(encoding='utf8'))} if outfile.exists() else {}
    stamp=dt.datetime.now(dt.timezone.utc).isoformat()
    if rawfile.exists() and not refresh:
        payload=json.loads(rawfile.read_text(encoding='utf8')); works=payload['works']; total=payload['total']; stamp=payload['fetchedAt']
        if payload.get('rangeStart')!=START or payload.get('rangeEnd')!=until: return ingest(j,until,True)
    else:
        cursor='*'; works=[]; total=None
        while True:
            print(f"Fetching {j['id']} after {len(works)} records",flush=True)
            query=urlencode({'filter':f'from-pub-date:{START},until-pub-date:{until},type:journal-article','rows':100,'cursor':cursor,'select':'DOI,title,author,published-online,published-print,published,issued,abstract,license,volume,issue,page,article-number,deposited,update-to'})
            msg=fetch_json(f"https://api.crossref.org/journals/{j['issn']}/works?{query}")['message']
            total=msg['total-results']; batch=msg['items']; works.extend(batch)
            print(f"{j['id']}: {len(works)}/{total}",flush=True)
            next_cursor=msg.get('next-cursor')
            if not batch or len(works)>=total: break
            if not next_cursor: raise RuntimeError('Crossref cursor missing before catalogue complete')
            if len(works)>len(batch) and {x.get('DOI') for x in batch} <= {x.get('DOI') for x in works[:-len(batch)]}: raise RuntimeError('Crossref repeated a page; refusing incomplete catalogue')
            cursor=next_cursor; time.sleep(1.1)
        if len(works)<total: raise RuntimeError(f"Incomplete {j['id']}: {len(works)}/{total}")
        rawfile.write_text(json.dumps({'works':works,'total':total,'fetchedAt':stamp,'rangeStart':START,'rangeEnd':until},ensure_ascii=False),encoding='utf8')
    bydoi={}
    excluded=0
    for w in works:
        if not w.get('DOI') or not w.get('title'): continue
        doi=w['DOI'].lower(); p=normalize(w,j['id'],existing.get(doi,{}).get('firstSeen',stamp))
        # Prefer first public-online year, not the later printed issue year.
        if not p['date'] or not (START[:4]<=p['date'][:4]<=until[:4]) or p['date']>until:
            excluded+=1; continue
        bydoi[doi]=p
    papers=sorted(bydoi.values(),key=lambda p:(p['date'],p['doi']),reverse=True)
    tmp=outfile.with_suffix('.tmp');tmp.write_text(json.dumps(papers,ensure_ascii=False,separators=(',',':')),encoding='utf8');tmp.replace(outfile)
    return {**j,'count':len(papers),'crossrefReported':total,'excludedOutsideFirstPublicDate':excluded,'fetchedAt':stamp,'oldest':min((p['date'] for p in papers),default=None),'newest':max((p['date'] for p in papers),default=None),'openAbstractCount':sum(bool(p['abstract']) for p in papers),'status':'ok','years':{str(y):sum(p['date'][:4]==str(y) for p in papers) for y in range(2000,int(until[:4])+1)}}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--until',default=dt.datetime.now(dt.timezone.utc).date().isoformat());parser.add_argument('--refresh',action='store_true');args=parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(lambda j:ingest(j,args.until,args.refresh),JOURNALS))
    manifest={'version':2,'rangeStart':START,'rangeEnd':args.until,'generatedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'journals':results,'total':sum(j['count'] for j in results),'coverage':'Crossref journal-article records with first public date from 2000. Publisher indexing may lag. Not a complete list of private acceptances.'}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'total':manifest['total'],'journals':{j['id']:j['count'] for j in results}},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
