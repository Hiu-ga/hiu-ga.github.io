"""Refresh a bounded scholar watchlist via Crossref metadata, preserving last good records."""
import datetime as dt, html, json, re, time, unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
ROOT=Path(__file__).resolve().parent
def fold(s):return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower()).strip()

def clean_title(s):
    for _ in range(3):s=html.unescape(s)
    return re.sub(r'\s+',' ',re.sub('<[^>]*>',' ',s)).strip()
def date_of(w,k):
    parts=w.get(k,{}).get('date-parts',[[]])[0]
    return '-'.join(str(v).zfill(4 if i==0 else 2) for i,v in enumerate(parts)) if parts else None
def request(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={'User-Agent':'OMRadar/2.0 public scholarly metadata','Accept':'application/json'}),timeout=25) as r:return json.load(r)['message']
        except Exception:
            if attempt==2:raise
            time.sleep(6*(attempt+1))
def identity_match(author,profile,known_coauthors,work):
    names={fold(n) for n in [profile['name']]+profile.get('aliases',[])}
    name=fold(' '.join([author.get('given',''),author.get('family','')]))
    if name not in names:return False
    if profile.get('orcid') and author.get('ORCID'):return profile['orcid'].rstrip('/').split('/')[-1].lower()==author['ORCID'].rstrip('/').split('/')[-1].lower()
    aff=' '.join(x.get('name','') for x in author.get('affiliation',[]))
    stop={'university','school','department','management','business','professor','operations','science','of','the','and','research','college'}
    distinctive=set(fold(profile.get('institution','')).split())-stop
    if distinctive & set(fold(aff).split()):return True
    collaborators={fold(' '.join([a.get('given',''),a.get('family','')])) for a in work.get('author',[])}-names
    return bool(collaborators & known_coauthors)
def normalize(w,stamp):
    doi=w['DOI'].lower();published=None
    for r in w.get('relation',{}).get('is-preprint-of',[]):
        if r.get('id-type')=='doi':published=r.get('id');break
    return {'id':'ssrn:'+doi.split('.')[-1],'doi':doi,'title':clean_title(' '.join(w.get('title',[]))),'authors':[{'name':' '.join(filter(None,[a.get('given'),a.get('family')])),'affiliations':[x['name'] for x in a.get('affiliation',[]) if x.get('name')],'orcid':a.get('ORCID')} for a in w.get('author',[])],'url':'https://papers.ssrn.com/sol3/papers.cfm?abstract_id='+doi.split('.')[-1],'postedDate':None,'metadataDate':date_of(w,'published') or date_of(w,'issued'),'updatedDate':None,'dateEvidence':'日期来自 Crossref 登记记录；不等同于 SSRN Posted 或 Last revised，本站未推断。','abstract':None,'summary':None,'sourceUrls':['https://api.crossref.org/works/'+doi],'publishedDoi':published,'status':'publication-linked' if published else 'status-unverified','metadataCheckedAt':stamp,'metadataUpdatedAt':w.get('deposited',{}).get('date-time'),'discoveredAt':stamp}
def main():
    profiles=json.loads((ROOT/'profiles.json').read_text(encoding='utf8'));seed=json.loads((ROOT/'ssrn-seed.json').read_text(encoding='utf8'))
    cache=ROOT/'private-raw/ssrn-cache.json';cache.parent.mkdir(exist_ok=True)
    previous=cache if cache.exists() else ROOT/'ssrn.json'
    old=json.loads(previous.read_text(encoding='utf8')) if previous.exists() else {'papers':[]};papers={p['doi']:p for p in old['papers']}
    for p in seed['papers']:papers[p['doi']]={**papers.get(p['doi'],{}),**p}
    journal=[]
    for j in ['MS','MSOM','POM','OR','JOM']:journal.extend(json.loads((ROOT/(j+'.json')).read_text(encoding='utf8')))
    stamp=dt.datetime.now(dt.timezone.utc).isoformat();since=(dt.date.today()-dt.timedelta(days=3*366)).isoformat();checks=[]
    for profile in profiles:
        names={fold(n) for n in [profile['name']]+profile.get('aliases',[])};coauthors=set()
        for p in journal:
            if any(fold(a['name']) in names for a in p['authors']):coauthors.update(fold(a['name']) for a in p['authors'] if fold(a['name']) not in names)
        try:
            q=urlencode({'query.author':profile['name'],'filter':'from-pub-date:'+since,'rows':40,'sort':'published','order':'desc'})
            msg=request('https://api.crossref.org/prefixes/10.2139/works?'+q);matched=0;ambiguous=0
            for w in msg['items']:
                doi=w.get('DOI','').lower()
                if not doi.startswith('10.2139/ssrn.') or not w.get('title'):continue
                if not any(identity_match(a,profile,coauthors,w) for a in w.get('author',[])):
                    if any(fold(' '.join([a.get('given',''),a.get('family','')])) in names for a in w.get('author',[])):ambiguous+=1
                    continue
                matched+=1;new=normalize(w,stamp);prev=papers.get(doi)
                if prev:
                    for field in ['postedDate','updatedDate','dateEvidence','abstract','summary','summaryEvidence','methods','methodEvidence','discoveredAt']:
                        if prev.get(field):new[field]=prev[field]
                    if prev.get('publishedDoi'):new['publishedDoi']=prev['publishedDoi'];new['status']='publication-linked'
                    if prev.get('status')=='working-paper' and not new.get('publishedDoi'):new['status']='working-paper'
                    new['sourceUrls']=list(dict.fromkeys(prev.get('sourceUrls',[])+new['sourceUrls']))
                papers[doi]=new
            checks.append({'name':profile['name'],'checkedAt':stamp,'status':'ok','matched':matched,'ambiguous':ambiguous,'candidateLimit':40});print(profile['name']+': '+str(matched)+' identity matches',flush=True)
        except Exception as e:checks.append({'name':profile['name'],'checkedAt':stamp,'status':'error','message':str(e)[:180]});print(profile['name']+': kept previous records; '+str(e)[:100],flush=True)
        time.sleep(1.5)
    result={'version':2,'checkedAt':stamp,'seedVerifiedAt':seed['verifiedAt'],'status':'ok' if all(c['status']=='ok' for c in checks) else 'partial','checks':checks,'papers':sorted(papers.values(),key=lambda p:p.get('postedDate') or p.get('metadataDate') or '',reverse=True),'coverage':'22 selected scholars; Crossref recent three-year search, up to 40 candidates per author. ORCID, affiliation or known coauthor validation required. Not complete SSRN coverage; SSRN revision dates manually verified.'}
    tmp=cache.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8');tmp.replace(cache)
    (ROOT/'ssrn.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8')
if __name__=='__main__':main()
