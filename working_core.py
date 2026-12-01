"""Source-aware identifiers and conservative cross-source version grouping."""
import hashlib,html,json,re,unicodedata
from urllib.parse import urlsplit,urlunsplit,parse_qs
SOURCES={'SSRN':'SSRN','ARXIV':'arXiv','NBER':'NBER','CEPR':'CEPR','IZA':'IZA','AUTHOR':'作者主页','CONFERENCE':'会议论文'}
def fold(s):return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',str(s or '')).encode('ascii','ignore').decode().lower()).strip()
def clean(s):return re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',html.unescape(str(s or '')))).strip()
def uid(url):return hashlib.sha256(url.encode()).hexdigest()[:16]
def canonical_url(url):
    u=urlsplit(url);return urlunsplit((u.scheme.lower(),u.netloc.lower(),u.path.rstrip('/'),u.query,''))
def url_identifier(url):
    u=urlsplit(url);host=u.netloc.lower();path=u.path
    if 'ssrn.com' in host:
        n=(parse_qs(u.query).get('abstract_id') or parse_qs(u.query).get('abstractid') or [None])[0]
        if not n:n=path.rstrip('/').split('/')[-1] if path.rstrip('/').split('/')[-1].isdigit() else None
        if n:return 'doi:10.2139/ssrn.'+n
    if host.endswith('arxiv.org'):
        m=re.search(r'/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?',path)
        if m:return 'arxiv:'+m[1]
    if host=='doi.org':return 'doi:'+path.lstrip('/').lower()
    if host.endswith('nber.org'):
        m=re.search(r'/papers/(w\d+)',path)
        if m:return 'doi:10.3386/'+m[1]
    return None
def identifiers(p):
    keys={'url:'+canonical_url(p['url'])}
    if p.get('doi'):keys.add('doi:'+p['doi'].lower())
    for u in [p['url']]+p.get('relatedUrls',[]):
        k=url_identifier(u)
        if k:keys.add(k)
    return keys
def record_key(p):return p.get('doi') or p['id']
def deduplicate(records):
    """Only explicit URL/identifier relationships merge. Same title stays a candidate."""
    records=sorted(records,key=lambda p:(p.get('source')!='SSRN',p['id']))
    parent=list(range(len(records)))
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    owners={}
    for i,p in enumerate(records):
        for k in identifiers(p):
            if k in owners:parent[root(i)]=root(owners[k])
            else:owners[k]=i
    groups={}
    for i,p in enumerate(records):groups.setdefault(root(i),[]).append(p)
    out=[]
    for group in groups.values():
        primary=next((p for p in group if p['source']=='SSRN'),group[0]);p=dict(primary)
        p['key']=record_key(primary);p['versions']=[];p['sources']=[];p['aliases']=[]
        for v in group:
            if v['source'] not in p['sources']:p['sources'].append(v['source'])
            p['aliases'].extend([v['id'],record_key(v)])
            p['versions'].append({k:v.get(k) for k in ['id','source','url','doi','postedDate','updatedDate','metadataDate','dateEvidence','recordType','version','sourcePage','metadataCheckedAt']})
            for k in ['summary','summaryEvidence','publishedDoi','abstract','abstractLicense']:
                if not p.get(k) and v.get(k):p[k]=v[k]
            if len(v.get('authors',[]))>len(p.get('authors',[])):p['authors']=v['authors']
            p['methods']=list(dict.fromkeys(p.get('methods',[])+v.get('methods',[])))
        p['aliases']=list(dict.fromkeys(p['aliases']));p['sourceUrls']=list(dict.fromkeys(u for v in group for u in v.get('sourceUrls',[])))
        dates=[v.get('postedDate') for v in group if v.get('postedDate')]
        p['firstPostedDate']=min(dates) if dates else None
        updates=[v.get('updatedDate') for v in group if v.get('updatedDate')]
        p['lastRevisionDate']=max(updates) if updates else None
        p['date']=p['firstPostedDate'] or p.get('metadataDate');p['journal']='WP'
        p['recordType']='conference-paper' if all(v.get('recordType')=='conference-paper' for v in group) else 'working-paper'
        p['mergeEvidence']='explicit-identifiers' if len(group)>1 else None
        p['possibleVersions']=[];out.append(p)
    titles={}
    for p in out:titles.setdefault(fold(p['title']),[]).append(p)
    for group in titles.values():
        if len(group)<2:continue
        for p in group:
            names={fold(a['name']) for a in p['authors']}
            p['possibleVersions']=[{'key':q['key'],'source':q['source'],'title':q['title'],'url':q['url']} for q in group if q is not p and names & {fold(a['name']) for a in q['authors']}]
    return sorted(out,key=lambda p:(p.get('date') or '',p['key']),reverse=True)
