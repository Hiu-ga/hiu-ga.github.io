"""Shared journal snapshot loading and small-file output for static hosting."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def read_json(path):return json.loads(Path(path).read_text(encoding='utf8'))
def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf8');temp.replace(path)
def load_journal(j):
    return [p for f in j.get('files',[j['id']+'.json']) for p in read_json(ROOT/f)]
def load_all():
    m=read_json(ROOT/'manifest.json');return [p for j in m['journals'] for p in load_journal(j)]
def save_shards(jid,papers,limit=6_000_000):
    chunks=[];current=[];size=2
    for p in papers:
        n=len(json.dumps(p,ensure_ascii=False,separators=(',',':')).encode('utf8'))+1
        if current and size+n>limit:chunks.append(current);current=[];size=2
        current.append(p);size+=n
    if current or not chunks:chunks.append(current)
    files=[jid+'.json'] if len(chunks)==1 else [jid+'-'+str(i+1)+'.json' for i in range(len(chunks))]
    for name,chunk in zip(files,chunks):write_json(ROOT/name,chunk)
    return files
