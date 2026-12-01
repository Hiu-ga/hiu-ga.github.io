import {mkdir,copyFile,readFile,writeFile} from 'node:fs/promises';
import {buildIdentities,inferredTags,linkVersions} from './discovery-core.mjs';
const read=async f=>JSON.parse(await readFile(f,'utf8'));
const manifest=await read('manifest.json'),analyses=await read('analyses.json'),taxonomy=await read('taxonomy.json'),profiles=await read('profiles.json');
const records=(await Promise.all(manifest.journals.map(j=>read(j.id+'.json')))).flat();
let ssrn;try{ssrn=await read('ssrn.json');}catch{const seed=await read('ssrn-seed.json');ssrn={version:2,seedVerifiedAt:seed.verifiedAt,checkedAt:null,status:'seed',checks:[],papers:seed.papers};}
const manuallyTagged={
 '10.1287/mnsc.2023.4851':['supply-chain','digital','disclosure','competition','bayesian-game','simultaneous','sequential'],
 '10.1287/msom.2022.1161':['supply-chain','digital','contract','moral-hazard'],
 '10.1287/mnsc.2021.4225':['platform','digital','finance','moral-hazard','contract'],
 '10.1287/mnsc.2019.3434':['supply-chain','digital','finance','signaling','asymmetric'],
 '10.1111/poms.13518':['platform','supply-chain','disclosure','pricing','competition'],
 '10.1111/poms.13343':['supply-chain','disclosure','competition','pricing'],
 '10.1287/opre.2020.2008':['pricing','strategic','dynamic'],
 '10.1287/opre.2019.1976':['service','queueing','stochastic'],
 '10.1002/joom.1239':['supply-chain','disclosure','experiment']};
const analysisMap=new Map(analyses.map(a=>[a.doi,a]));
for(const p of records){const a=analysisMap.get(p.doi);p.tags=p.tags||inferredTags(p.title,p.abstract,taxonomy);if(a){p.methods=[a.method||'theory'];p.methodEvidence='fulltext';p.tags=[...p.tags.filter(t=>!manuallyTagged[p.doi]?.includes(t.id)),...(manuallyTagged[p.doi]||[]).map(id=>({id,evidence:'fulltext'}))];p.date=a.onlineDate||p.date;p.onlineDate=a.onlineDate||p.onlineDate;}p.hasAnalysis=!!a;}
for(const p of ssrn.papers){p.journal='SSRN';p.date=p.postedDate||p.metadataDate||null;p.recordType='working-paper';p.tags=inferredTags(p.title,p.abstract,taxonomy);p.methods=p.methods||[];}
ssrn.papers=linkVersions(ssrn.papers,records);
const authors=buildIdentities([...records,...ssrn.papers],profiles);
for(const a of authors){a.ssrd=a.dois.filter(d=>d.startsWith('10.2139/'));a.dois=a.dois.filter(d=>!d.startsWith('10.2139/'));}
const catalogue=records.map(p=>({doi:p.doi,title:p.title,journal:p.journal,date:p.date,onlineDate:p.onlineDate,authors:p.authors.map(a=>({id:a.id,name:a.name})),authorIds:p.authorIds,methods:p.methods,methodEvidence:p.methodEvidence,tags:p.tags,recordType:p.recordType,hasAnalysis:p.hasAnalysis,question:analysisMap.get(p.doi)?.question||null}));
if(new Set(records.map(p=>p.doi)).size!==records.length||records.length!==manifest.total)throw Error('Catalogue count or DOI integrity failure');
if(!analyses.every(a=>records.some(p=>p.doi===a.doi)&&a.sources?.length))throw Error('Missing source record for analysis');
await mkdir('_site',{recursive:true});
for(const file of ['index.html','radar.html','guide.html','app-v2.mjs','core.mjs','discovery-core.mjs','site.css','favicon.svg','manifest.json','analyses.json','taxonomy.json',...manifest.journals.map(j=>j.id+'.json')])await copyFile(file,'_site/'+file);
await writeFile('_site/catalog-v2.json',JSON.stringify(catalogue));await writeFile('_site/authors-v2.json',JSON.stringify(authors));await writeFile('_site/ssrn.json',JSON.stringify(ssrn));await writeFile('_site/.nojekyll','');
console.log(JSON.stringify({records:records.length,authorGroups:authors.length,profiles:profiles.length,ssrn:ssrn.papers.length,analyses:analyses.length}));
