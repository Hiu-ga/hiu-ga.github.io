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
from datasets import read_json,write_json,load_journal,save_shards
JOURNALS = read_json(ROOT/'journals.json')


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
    date=min((d for d in [online,published,issued,printed] if d),default=None)
    abstract,license_url=public_abstract(w)
    methods,topics=classify(title+' '+clean(w.get('abstract')))
    authors=[]
    for a in w.get('author',[]):
        authors.append({'name':clean(' '.join(filter(None,[a.get('given'),a.get('family')]))) or clean(a.get('name')) or 'Name unavailable','affiliations':[clean(x.get('name')) for x in a.get('affiliation',[]) if x.get('name')],'orcid':a.get('ORCID')})
    doi=w['DOI'].lower()
    return {'doi':doi,'title':title,'journal':jid,'authors':authors,'date':date,'onlineDate':online,'printDate':printed,'acceptedDate':date_of(w,'accepted'),'issue':w.get('issue'),'volume':w.get('volume'),'pages':w.get('page') or w.get('article-number'),'firstSeen':seen,'sourceUpdated':w.get('deposited',{}).get('date-time'),'source':'Crossref','sourceUrl':'https://api.crossref.org/works/'+doi,'url':'https://doi.org/'+doi,'abstract':abstract,'abstractLicense':license_url,'abstractAvailable':bool(w.get('abstract')),'methods':methods,'topics':topics,'tags':tag_record(title,clean(w.get('abstract'))),'methodEvidence':'keyword' if methods else 'unclassified','recordType':'notice' if re.search(r'^(correction|erratum|corrigendum|retraction|editorial|editor.s|acknowledg|call for|in memoriam|index to|reviewers|referees)',title,re.I) else 'article','updates':w.get('update-to',[])}

def fetch_json(url):
    error=None
    for attempt in range(5):
        try:
            with urlopen(Request(url,headers={'User-Agent':'OMRadar/3.0 (public scholarly metadata)','Accept':'application/json'}),timeout=65) as r:return json.load(r)
        except Exception as e:
            error=e;print(f'Request retry {attempt+1}: {e}',flush=True);time.sleep(min(8*2**attempt,60))
    raise RuntimeError(f'Crossref request failed: {error}')

def fetch_works(j,until,since=None,recent=False):
    cursor='*';works=[];seen=set();total=None
    start=(dt.date.fromisoformat(until)-dt.timedelta(days=14)).isoformat() if recent else START
    filters=f'from-pub-date:{start},until-pub-date:{until},type:journal-article'
    if since and not recent:filters+=',from-index-date:'+since
    while True:
        query=urlencode({'filter':filters,'rows':500,'cursor':cursor,'select':'DOI,title,author,published-online,published-print,published,issued,abstract,license,volume,issue,page,article-number,deposited,update-to'})
        msg=fetch_json(f"https://api.crossref.org/journals/{j['issn']}/works?{query}")['message']
        batch=msg['items'];total=msg['total-results'];fresh={x.get('DOI') for x in batch}-seen
        if batch and not fresh:raise RuntimeError('Crossref repeated a page; refusing incomplete catalogue')
        works.extend(batch);seen.update(fresh)
        print(f"{j['id']} {'recent' if recent else 'incremental' if since else 'full'}: {len(works)}/{total}",flush=True)
        if len(batch)<500 or len(works)>=total:break
        cursor=msg.get('next-cursor')
        if not cursor:raise RuntimeError('Crossref cursor missing')
        time.sleep(1.5)
    if len(works)<total:raise RuntimeError(f"Incomplete {j['id']}: {len(works)}/{total}")
    return works,total

def ingest(j,until,refresh=False,full=False,previous=None):
    cache=ROOT/'private-cache'/(j['id']+'.json');baseline=None
    if cache.exists():
        candidate=read_json(cache)
        if candidate.get('rangeStart')==START and candidate.get('rangeEnd','')<=until:baseline=candidate
    if baseline is None and previous:
        baseline={'papers':load_journal(previous),'meta':previous,'rangeStart':START,'rangeEnd':previous.get('rangeEnd',until)}
    stamp=dt.datetime.now(dt.timezone.utc).isoformat();excluded=0;mode='snapshot'
    if baseline and not refresh and not full:
        papers=baseline['papers'];meta={**j,**baseline['meta']};stamp=meta.get('fetchedAt',stamp)
    else:
        existing={p['doi']:p for p in baseline['papers']} if baseline else {}
        since=None
        if baseline and not full:
            last=baseline['meta'].get('fetchedAt',baseline['rangeEnd'])[:10]
            since=(dt.date.fromisoformat(last)-dt.timedelta(days=2)).isoformat()
        works,total=fetch_works(j,until,since);mode='incremental' if since else 'full'
        if since:
            recent,_=fetch_works(j,until,recent=True);works.extend(recent)
        bydoi=dict(existing) if since else {}
        for w in works:
            if not w.get('DOI') or not w.get('title'):continue
            doi=w['DOI'].lower();p=normalize(w,j['id'],existing.get(doi,{}).get('firstSeen',stamp))
            if not p['title']:
                excluded+=1;bydoi.pop(doi,None);continue
            if not p['date'] or not START[:4]<=p['date'][:4]<=until[:4] or p['date']>until:
                excluded+=1;bydoi.pop(doi,None);continue
            bydoi[doi]=p
        papers=sorted(bydoi.values(),key=lambda p:(p['date'],p['doi']),reverse=True)
        meta={**j,'lastQueryReported':total,'excludedOutsideFirstPublicDate':excluded,'fetchedAt':stamp,'refreshMode':mode}
    # Some archives were digitised years after print publication (not new papers).
    for p in papers:
        p['date']=min((d for d in [p.get('onlineDate'),p.get('printDate'),p.get('date')] if d),default=None)
        p['dateBasis']='print' if p.get('printDate') and p['date']==p['printDate'] and p.get('onlineDate') and p['printDate']<p['onlineDate'] else 'online' if p['date']==p.get('onlineDate') else 'publication'
        if re.match(r'^(book reviews?\b|one on one\b|front matter\b|back matter\b|table of contents\b|preface\b|announcements?\b)',p.get('title',''),re.I):p['recordType']='notice'
    papers=[p for p in papers if p.get('date') and START[:4]<=p['date'][:4]<=until[:4] and p['date']<=until]
    papers.sort(key=lambda p:(p['date'],p['doi']),reverse=True)
    missingTitle=sum(not p.get('title') for p in papers)
    papers=[p for p in papers if p.get('title')]
    if missingTitle:meta['excludedMissingTitle']=meta.get('excludedMissingTitle',0)+missingTitle
    files=save_shards(j['id'],papers)
    meta={**meta,**j,'files':files,'count':len(papers),'oldest':min((p['date'] for p in papers),default=None),'newest':max((p['date'] for p in papers),default=None),'openAbstractCount':sum(bool(p.get('abstract')) for p in papers),'status':'ok','rangeEnd':until,'years':{str(y):sum(p['date'][:4]==str(y) for p in papers) for y in range(2000,int(until[:4])+1)}}
    write_json(cache,{'papers':papers,'meta':meta,'rangeStart':START,'rangeEnd':until})
    print(f"{j['id']} ready: {len(papers)} records, {len(files)} data files",flush=True)
    return meta

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--until',default=dt.datetime.now(dt.timezone.utc).date().isoformat());parser.add_argument('--refresh',action='store_true',help='Incremental update with an overlap and a recent-publication check');parser.add_argument('--full',action='store_true');parser.add_argument('--only',default='');parser.add_argument('--workers',type=int,default=2);args=parser.parse_args()
    old=read_json(ROOT/'manifest.json') if (ROOT/'manifest.json').exists() else {'journals':[]}
    prior={j['id']:j for j in old['journals']};chosen=[j for j in JOURNALS if not args.only or j['id'] in args.only.split(',')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(2,args.workers))) as pool:results=list(pool.map(lambda j:ingest(j,args.until,args.refresh,args.full,prior.get(j['id'])),chosen))
    allmeta={**prior,**{j['id']:j for j in results}}
    if any(j['id'] not in allmeta for j in JOURNALS):
        print('Selected journals cached; manifest retained until all 20 journals are present.',flush=True);return
    results=[allmeta[j['id']] for j in JOURNALS]
    manifest={'version':3,'rangeStart':START,'rangeEnd':args.until,'generatedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'journals':results,'total':sum(j['count'] for j in results),'coverage':'20 selected journals, Crossref records from 2000 or journal inception. Daily incremental indexing updates plus a 14-day publication overlap; not private acceptances.'}
    write_json(ROOT/'manifest.json',manifest)
    print(json.dumps({'total':manifest['total'],'journals':{j['id']:j['count'] for j in results}},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
