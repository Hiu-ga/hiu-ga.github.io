import {recordKey} from './discovery-core.mjs?v=3';
export const SOURCE_LABELS={SSRN:'SSRN',ARXIV:'arXiv',NBER:'NBER',CEPR:'CEPR',IZA:'IZA',AUTHOR:'作者主页',CONFERENCE:'会议论文'};
export const isWorking=p=>p.journal==='WP'||p.journal==='SSRN';
export const sourceLabel=p=>(p.sources||[p.source]).map(s=>SOURCE_LABELS[s]||s).join(' · ');
export function matchesWorking(p,source='',type=''){
 return (!source||(p.sources||[p.source]).includes(source))&&(!type||p.recordType===type);
}
export function workingBibtex(p){
 const clean=s=>String(s||'').replace(/[{}\\]/g,'');
 const fields={title:p.title,author:p.authors.map(a=>a.name).join(' and '),year:(p.firstPostedDate||p.postedDate||p.metadataDate||'').slice(0,4),url:p.url};
 if(p.recordType==='conference-paper')fields.booktitle=p.venue||'Conference proceedings';else fields.institution=sourceLabel(p);
 if(p.doi)fields.doi=p.doi;
 return '@'+(p.recordType==='conference-paper'?'inproceedings':'techreport')+'{'+clean(recordKey(p)).replace(/[^a-z0-9]/gi,'_')+',\n'+Object.entries(fields).filter(([,v])=>v).map(([k,v])=>'  '+k+' = {'+clean(v)+'}').join(',\n')+'\n}';
}
