"""Public working-paper feeds, curated page watches and source-specific dates."""
import argparse,datetime as dt,email.utils,hashlib,json,re,time,xml.etree.ElementTree as ET
from urllib.parse import urlencode,urljoin,urlsplit
from urllib.request import Request,urlopen
from bs4 import BeautifulSoup
from datasets import ROOT,read_json,write_json
from working_core import SOURCES,clean,fold,uid,canonical_url,url_identifier,deduplicate
STAMP=dt.datetime.now(dt.timezone.utc).isoformat()
TODAY=STAMP[:10]
SINCE=str(int(TODAY[:4])-3)+'-01-01'
TOPIC=re.compile(r'\bAI\b|artificial intelligence|supply.chain|pricing|procurement|inventory|platform|gig econom|labor market|labour market|algorithmic|auction|mechanism design|information design|matching market|service system|call center|call centre|logistics|operations management',re.I)
CONFERENCE_TOPIC=re.compile(r'supply.chain|pricing|procurement|inventory|revenue management|auction|mechanism design|information design|matching market|causal|treatment effect|experiment design|human.AI|AI.human|queueing|resource allocation|demand learning|marketplace|bandit|platform.*(?:market|pric|competi)',re.I)
NS={'a':'http://www.w3.org/2005/Atom','x':'http://arxiv.org/schemas/atom','dc':'http://purl.org/dc/elements/1.1/'}

def get(url,timeout=20):
    req=Request(url,headers={'User-Agent':'OMRadar/3.0 (academic metadata; https://lingyaowang-chloe.github.io/)','Accept':'text/html,application/atom+xml,application/rss+xml,application/xml;q=0.9,*/*;q=0.5'})
    with urlopen(req,timeout=timeout) as response:return response.read(8_000_000).decode('utf8',errors='replace')
def soup(url):return BeautifulSoup(get(url),'html.parser')
def date(s):
    if not s:return None
    s=clean(s).replace('/','-')
    if re.fullmatch(r'\d{4}(?:-\d{2}){0,2}',s):return s
    if re.match(r'^\d{4}-\d{2}-\d{2}T',s):return s[:10]
    try:return email.utils.parsedate_to_datetime(s).date().isoformat()
    except (ValueError,TypeError):return None
def citation(page,name):return [clean(m.get('content','')) for m in page.select('meta[name]') if m.get('name','').lower()==name and m.get('content')]
def reorder_name(s):
    if s.count(',')==1:
        family,given=s.split(',');return clean(given+' '+family)
    return clean(s)
def relevant(title,names,profiles):
    if TOPIC.search(title):return True
    known={fold(x) for p in profiles for x in [p['name']]+p.get('aliases',[])}
    return bool(known & {fold(n) for n in names})
def record(source,rid,title,names,url,posted=None,updated=None,**kwargs):
    return {'id':rid,'source':source,'title':clean(title),'authors':[{'name':clean(n),'affiliations':[]} for n in names if clean(n)],'url':canonical_url(url),'postedDate':posted,'updatedDate':updated,'metadataDate':None,'doi':None,'summary':None,'abstract':None,'methods':[],'sourceUrls':[url],'dateEvidence':'来源尚未披露明确日期。','recordType':'working-paper','publishedDoi':None,'metadataCheckedAt':STAMP,**kwargs}
def parse_arxiv(xml):
    root=ET.fromstring(xml);out=[]
    for e in root.findall('a:entry',NS):
        url=e.findtext('a:id','',NS);m=re.search(r'(\d{4}\.\d{4,5})(v\d+)?',url)
        if not m:continue
        names=[a.findtext('a:name','',NS) for a in e.findall('a:author',NS)]
        posted=date(e.findtext('a:published','',NS));updated=date(e.findtext('a:updated','',NS))
        # arxiv:doi is the associated publisher DOI, not an arXiv identifier.
        published=clean(e.findtext('x:doi','',NS)) or None
        if published and published.lower().startswith('10.48550/arxiv.'):published=None
        title=e.findtext('a:title','',NS);abstract=e.findtext('a:summary','',NS)
        from ingest import classify,tag_record
        methods,_=classify(title+' '+abstract)
        out.append(record('ARXIV','arxiv:'+m[1],title,names,'https://arxiv.org/abs/'+m[1],posted,updated if updated!=posted else None,doi='10.48550/arxiv.'+m[1],version=m[2],categories=[c.get('term') for c in e.findall('a:category',NS)],publishedDoi=published,methods=methods,tags=tag_record(title,abstract),methodEvidence='keyword' if methods else 'unclassified',dateEvidence='arXiv Atom：published 为首发，updated 为最近版本时间；日期相同时不单列修订。',abstractAvailable=True))
    return out
def arxiv_feed(profiles,seeds):
    terms=' OR '.join('au:"'+p['name'].replace('"','')+'"' for p in profiles)
    start=SINCE.replace('-','')+'0000'
    q='('+terms+') AND submittedDate:['+start+' TO '+TODAY.replace('-','')+'2359]'
    url='https://export.arxiv.org/api/query?'+urlencode({'search_query':q,'start':0,'max_results':100,'sortBy':'lastUpdatedDate','sortOrder':'descending'})
    from datasets import load_all
    coauthors={fold(n):set() for p in profiles for n in [p['name']]+p.get('aliases',[])}
    for p in load_all():
        names={fold(a['name']) for a in p['authors']}
        for n in names & coauthors.keys():coauthors[n].update(names-{n})
    candidates=parse_arxiv(get(url,45));out=[]
    for p in candidates:
        names={fold(a['name']) for a in p['authors']}
        identity=any(coauthors[n] & (names-{n}) for n in names & coauthors.keys())
        topic=bool(set(p['categories']) & {'econ.TH','econ.EM','cs.GT','math.OC'}) and bool(TOPIC.search(p['title']))
        if identity or topic:out.append(p)
    ambiguous=len(candidates)-len(out);time.sleep(3)
    q='(cat:econ.TH OR cat:econ.EM OR cat:cs.GT OR cat:math.OC) AND (ti:pricing OR ti:"supply chain" OR ti:inventory OR ti:platform OR ti:"mechanism design") AND submittedDate:['+start+' TO '+TODAY.replace('-','')+'2359]'
    u='https://export.arxiv.org/api/query?'+urlencode({'search_query':q,'start':0,'max_results':60,'sortBy':'lastUpdatedDate','sortOrder':'descending'})
    out.extend(parse_arxiv(get(u,45)));time.sleep(3)
    ids=list({k.split(':',1)[1] for p in seeds for k in [url_identifier(p['url'])] if k and k.startswith('arxiv:')})
    if ids:out.extend(parse_arxiv(get('https://export.arxiv.org/api/query?'+urlencode({'id_list':','.join(ids)}),35)))
    return out,{'url':url,'mode':'arXiv Atom API','scope':'22位作者查询最多100条，须有已知合作者或OM学科与题名依据；另查OM题名最近60条，非全库','ambiguousExcluded':ambiguous}
def parse_cepr(xml):
    out=[]
    for e in ET.fromstring(xml).findall('.//item'):
        url=clean(e.findtext('link'));title=clean(e.findtext('title'))
        names=[clean(v.text) for v in e.findall('dc:creator',NS) if clean(v.text)]
        if len(names)==1:names=re.split(r'\s*;\s*|\s+and\s+',names[0])
        out.append(record('CEPR','cepr:'+uid(url),title,names,url,date(e.findtext('pubDate')),dateEvidence='CEPR 官方 RSS pubDate：目录公布日期；未推断修订日。'))
    return out
def cepr_feed(profiles):
    url='https://cepr.org/rss/discussion-paper';rows=parse_cepr(get(url))
    return [p for p in rows if relevant(p['title'],[a['name'] for a in p['authors']],profiles)],{'url':url,'mode':'官方 RSS','scope':'官方最新50条中按OM关键词或关注作者筛选'}
def detail_metadata(url,source,rid=None):
    page=soup(url);titles=citation(page,'citation_title');names=[reorder_name(n) for n in citation(page,'citation_author')]
    if not titles or not names:raise ValueError('页面缺少可核验的论文题名或作者元数据')
    published=citation(page,'citation_publication_date') or citation(page,'citation_date')
    doi=citation(page,'citation_doi');posted=date(published[0]) if published else None
    result=record(source,rid or source.lower()+':'+uid(url),titles[0],names,url,posted,doi=doi[0].lower().replace('https://doi.org/','') if doi else None,dateEvidence='官方详情页 citation_publication_date / citation_date；保留原始日期精度。')
    abstract=citation(page,'citation_abstract');result['abstractAvailable']=bool(abstract)
    if source=='NBER':
        if not result['doi']:
            match=re.search(r'/papers/(w\d+)',url)
            if match:result['doi']='10.3386/'+match[1]
        for box in page.find_all(['div','span']):
            if re.match(r'^Revision Date',box.get_text(' ',strip=True)) and box.find('time'):
                result['updatedDate']=date(box.find('time').get('datetime'));break
        result['dateEvidence']='NBER citation_publication_date 为上线日；Revision Date 的 time datetime 为修订日，未用 Issue Date 补日。'
    if source=='CONFERENCE':
        result['recordType']='conference-paper';result['venue']=(citation(page,'citation_conference_title') or citation(page,'citation_journal_title') or ['会议论文集'])[0]
        result['dateEvidence']='会议官方论文页面 citation_publication_date；这是会议出版日期，不是期刊接收日期。'
    related=[]
    for a in page.select('a[href]'):
        link=urljoin(url,a['href'])
        if url_identifier(link) and ('arxiv.org/' in link or 'ssrn.com/' in link):related.append(link)
    result['relatedUrls']=list(dict.fromkeys(related))
    return result
def nber_feed(profiles):
    url='https://www.nber.org/rss/new.xml';root=ET.fromstring(get(url));out=[];failed=0
    for e in root.findall('.//item')[:40]:
        raw=clean(e.findtext('title'));title=raw.split(' -- by ')[0];names=raw.split(' -- by ')[1:] or []
        if not relevant(title,names,profiles):continue
        paperurl=canonical_url(clean(e.findtext('link')))
        try:out.append(detail_metadata(paperurl,'NBER'));time.sleep(.4)
        except Exception:failed+=1
    return out,{'url':url,'mode':'官方 RSS + 详情元数据','scope':'最新RSS中按OM题名关键词或关注作者筛选','detailFailures':failed,'status':'partial' if failed else 'ok'}
def iza_feed(profiles):
    url='https://www.iza.org/publications/dp';page=soup(url);links={}
    for a in page.select('a[href]'):
        link=urljoin(url,a['href']);text=a.get_text(' ',strip=True)
        if re.search(r'/publications/dp/\d+/',link) and len(text)>15 and relevant(text,[],profiles):links[canonical_url(link)]=text
    out=[];failed=0
    for link,title in list(links.items())[:12]:
        try:out.append(detail_metadata(link,'IZA'));time.sleep(.5)
        except Exception:failed+=1
    if not page.select('a[href*="/publications/dp/"]'):raise ValueError('IZA目录结构未能识别；保留已核验记录')
    if links and not out:raise ValueError('IZA目录可读，但详情元数据未解析；保留人工核验记录')
    return out,{'url':url,'mode':'公开目录与详情页','scope':'公开列表中按OM题名关键词筛选，非全库','detailFailures':failed,'status':'partial' if failed else 'ok'}
def page_watches(config,records,oldpages):
    results=[];papers=[];known={}
    for p in records:
        for u in [p['url']]+p.get('relatedUrls',[]):
            k=url_identifier(u)
            if k:known[k]=p
    for watch in config:
        url=watch['url'];old=oldpages.get(url,{})
        try:
            page=soup(url)
            for e in page(['script','style','nav','footer','header']):e.decompose()
            text=page.get_text(' ',strip=True);digest=hashlib.sha256(text.encode()).hexdigest()
            linked=[]
            for a in page.select('a[href]'):
                target=urljoin(url,a['href']);k=url_identifier(target);p=known.get(k)
                if not p:continue
                rid='author:'+uid(url+'|'+p['id'])
                if any(q['id']==rid for q in papers):continue
                papers.append(record('AUTHOR',rid,p['title'],[a['name'] for a in p['authors']],target,sourcePage=url,relatedUrls=[p['url']],sourceUrls=[url,target],dateEvidence='作者主页链接已核验；主页未单独披露首发或修订日期。',summary=p.get('summary'),methods=p.get('methods',[])))
                linked.append(p['title'])
            results.append({**watch,'checkedAt':STAMP,'status':'ok','digest':digest,'changedAt':STAMP if old.get('digest') and digest!=old['digest'] else old.get('changedAt'),'lastSuccessAt':STAMP,'linkedPapers':len(linked),'changeMeaning':'网页文本变化仅表示页面更新，不能证明论文内容已修订。'})
        except Exception as e:results.append({**old,**watch,'checkedAt':STAMP,'status':'error','message':str(e)[:180]})
        time.sleep(.25)
    return papers,results
def conference_feed(config,profiles,known):
    results=[];out=[]
    for watch in config:
        url=watch['url']
        try:
            page=soup(url);links=[]
            if not page.select('div.paper'):raise ValueError('会议目录未找到可识别的论文条目，保留已有记录')
            for entry in page.select('div.paper'):
                title=entry.select_one('.title');names=entry.select_one('.authors')
                knownNames={fold(p['name']) for p in profiles};entryNames={fold(n) for n in re.split(r',\s*',names.get_text(' ',strip=True))} if names else set()
                if not title or not (CONFERENCE_TOPIC.search(title.get_text(' ',strip=True)) or knownNames & entryNames):continue
                for a in entry.select('a[href]'):
                    href=urljoin(url,a['href'])
                    if re.search(r'proceedings\.mlr\.press/v\d+/[^/]+\.html$',href):links.append(href)
            found=0;failed=0
            for href in [u for u in dict.fromkeys(links) if canonical_url(u) not in known][:12]:
                try:out.append(detail_metadata(href,'CONFERENCE'));found+=1;time.sleep(.3)
                except Exception:failed+=1
            results.append({**watch,'checkedAt':STAMP,'status':'partial' if failed else 'ok','lastSuccessAt':STAMP,'newRecords':found,'candidateCount':len(links),'detailFailures':failed})
        except Exception as e:results.append({**watch,'checkedAt':STAMP,'status':'error','message':str(e)[:180]})
    return out,results
def merge_records(records,incoming):
    byurl={(p['source'],canonical_url(p['url'])):k for k,p in records.items()}
    for p in incoming:
        if not p.get('title') or not p.get('authors') or p.get('postedDate','') and p['postedDate']>TODAY:continue
        key=byurl.get((p['source'],canonical_url(p['url'])),p['id']);old=records.get(key,{})
        p['id']=key
        for f in ['summary','summaryEvidence','methods','abstract','abstractLicense','postedDate','updatedDate','publishedDoi']:
            if old.get(f) and (not p.get(f) or f in ['summary','summaryEvidence','methods']):p[f]=old[f]
        p['sourceUrls']=list(dict.fromkeys(old.get('sourceUrls',[])+p.get('sourceUrls',[])))
        p['relatedUrls']=list(dict.fromkeys(old.get('relatedUrls',[])+p.get('relatedUrls',[])))
        records[key]={**old,**p};byurl[(p['source'],canonical_url(p['url']))]=key
    return records
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--offline',action='store_true');parser.add_argument('--sources',default='ARXIV,NBER,CEPR,IZA,AUTHOR,CONFERENCE');args=parser.parse_args()
    config=read_json(ROOT/'working-sources.json');profiles=read_json(ROOT/'profiles.json');seed=read_json(ROOT/'working-seed.json')
    cache=ROOT/'private-cache/working-raw.json';old=read_json(cache) if cache.exists() else read_json(ROOT/'working-archive.json') if (ROOT/'working-archive.json').exists() else {'records':[],'checks':[],'pages':[]}
    records={p['id']:p for p in old.get('records',[])}
    for p in seed['papers']:records[p['id']]={**records.get(p['id'],{}),**p}
    ssrn=read_json(ROOT/'ssrn.json');incoming=[{**p,'source':'SSRN','recordType':'working-paper'} for p in ssrn['papers']];merge_records(records,incoming)
    checks={c['source']:c for c in old.get('checks',[])};pages=old.get('pages',[])
    ssrnFailures=sum(c['status']=='error' for c in ssrn.get('checks',[]))
    checks['SSRN']={'source':'SSRN','label':'SSRN','checkedAt':ssrn.get('checkedAt'),'status':'partial' if ssrnFailures else 'ok','mode':'Crossref 作者查询 + 人工日期核验','scope':'22 位重点作者，非 SSRN 全库；修订日期人工核验','url':'https://www.ssrn.com/','failureCount':ssrnFailures}
    if not args.offline:
        adapters={'ARXIV':lambda:arxiv_feed(profiles,seed['papers']),'NBER':lambda:nber_feed(profiles),'CEPR':lambda:cepr_feed(profiles),'IZA':lambda:iza_feed(profiles)}
        for source in args.sources.split(','):
            previous=checks.get(source,{})
            try:
                if source in adapters:items,meta=adapters[source]()
                elif source=='AUTHOR':
                    items,current=page_watches(config['authorPages'],list(records.values()),{p['url']:p for p in pages});pages=[p for p in pages if p.get('source')!='AUTHOR']+[{**p,'source':'AUTHOR'} for p in current]
                    failures=sum(p['status']=='error' for p in current);meta={'mode':'已核验作者页链接与页面变更监测','scope':str(len(current))+' 个指定主页；自动关联已有论文标识，不把网页变更当论文修订','status':'partial' if failures else 'ok','failureCount':failures}
                elif source=='CONFERENCE':
                    items,current=conference_feed(config['conferencePages'],profiles,{canonical_url(p['url']) for p in records.values()});pages=[p for p in pages if p.get('source')!='CONFERENCE']+[{**p,'source':'CONFERENCE'} for p in current]
                    failures=sum(p['status']!='ok' for p in current);meta={'mode':'指定官方会议论文集目录','scope':'当前指定 PMLR 会议中按OM关键词与关注作者筛选，每个目录每次最多12篇新记录','status':'partial' if failures else 'ok','failureCount':failures}
                else:continue
                merge_records(records,items);checks[source]={**previous,'source':source,'label':SOURCES[source],'checkedAt':STAMP,'lastSuccessAt':STAMP,'status':'ok',**meta,'matched':len(items)}
                print(source+': '+str(len(items))+' source records; '+checks[source]['status'],flush=True)
            except Exception as e:
                checks[source]={**previous,'source':source,'label':SOURCES[source],'checkedAt':STAMP,'status':'error','message':str(e)[:200]};print(source+': failed; previous records retained: '+str(e)[:150],flush=True)
    for source,label in SOURCES.items():
        checks.setdefault(source,{'source':source,'label':label,'status':'seed','checkedAt':None,'scope':'人工核验种子；自动检查尚未完成'})
        checks[source]['recordCount']=sum(p['source']==source for p in records.values())
    merged=deduplicate(list(records.values()))
    output={'version':3,'checkedAt':STAMP,'status':'partial' if any(c['status'] in ['error','partial','seed'] for c in checks.values()) else 'ok','sources':list(checks.values()),'pages':pages,'checks':ssrn.get('checks',[]),'papers':merged,'sourceRecordCount':len(records),'coverage':'Bounded sources and selected author/topic watches, not exhaustive. Cross-source groups merge only on explicit identifiers/links; title matches are candidates. Source dates remain separate.'}
    write_json(ROOT/'working-papers.json',output);write_json(cache,{'records':list(records.values()),'checks':list(checks.values()),'pages':pages});write_json(ROOT/'working-archive.json',{'records':list(records.values()),'checks':list(checks.values()),'pages':pages})
    print(json.dumps({'groups':len(merged),'sourceRecords':len(records),'sources':{s:sum(p['source']==s for p in records.values()) for s in SOURCES}}),flush=True)
if __name__=='__main__':main()
