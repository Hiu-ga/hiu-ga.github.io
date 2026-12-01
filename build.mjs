import {mkdir,copyFile,readFile,writeFile,rm} from 'node:fs/promises';
import {buildIdentities,inferredTags,linkVersions,recordKey} from './discovery-core.mjs';
const read=async f=>JSON.parse(await readFile(f,'utf8'));
const manifest=await read('manifest.json'),analyses=await read('analyses.json'),taxonomy=await read('taxonomy.json'),profiles=await read('profiles.json');
const dataFiles=manifest.journals.flatMap(j=>j.files||[j.id+'.json']);
const records=(await Promise.all(dataFiles.map(async f=>(await read(f)).map(p=>({...p,dataFile:f}))))).flat();
const journalMap=new Map(manifest.journals.map(j=>[j.id,j]));
let ssrn=await read('working-papers.json');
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
for(const p of ssrn.papers){p.journal='WP';p.date=p.firstPostedDate||p.metadataDate||null;p.tags=p.tags||inferredTags(p.title,p.abstract,taxonomy);p.methods=p.methods||[];}
ssrn.papers=linkVersions(ssrn.papers,records);
// Working-paper name matches need additional identity evidence before joining a curated profile.
const profileNames=new Map(),coauthors=new Map();
const nameKey=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
for(const profile of profiles)for(const n of [profile.name,...profile.aliases||[]]){profileNames.set(nameKey(n),profile);coauthors.set(nameKey(n),new Set());}
for(const p of records){const names=p.authors.map(a=>nameKey(a.name));for(const n of names)if(coauthors.has(n))for(const other of names)if(other!==n)coauthors.get(n).add(other);}
for(const p of ssrn.papers)for(const a of p.authors){const n=nameKey(a.name),profile=profileNames.get(n);if(!profile)continue;const trustedSSRN=p.sources?.includes('SSRN');const sourceHome=p.versions?.some(v=>v.sourcePage===profile.homepage);const shared=p.authors.some(other=>nameKey(other.name)!==n&&coauthors.get(n).has(nameKey(other.name)));const orcid=a.orcid&&profile.orcid&&a.orcid.replace(/https?:\/\/orcid.org\//,'')===profile.orcid.replace(/https?:\/\/orcid.org\//,'');a.identityUnverified=!(trustedSSRN||sourceHome||shared||orcid);}
const authors=buildIdentities([...records,...ssrn.papers],profiles);
const workingKeys=new Set(ssrn.papers.map(recordKey));
for(const a of authors){a.ssrd=a.dois.filter(d=>workingKeys.has(d));a.dois=a.dois.filter(d=>!workingKeys.has(d));}
const catalogue=records.map(p=>({doi:p.doi,dataFile:p.dataFile,utd:!!journalMap.get(p.journal)?.utd,core:['MS','MSOM','POM','OR','JOM'].includes(p.journal),title:p.title,journal:p.journal,date:p.date,onlineDate:p.onlineDate,authors:p.authors.map(a=>({id:a.id,name:a.name})),authorIds:p.authorIds,methods:p.methods,methodEvidence:p.methodEvidence,tags:p.tags,recordType:p.recordType,hasAnalysis:p.hasAnalysis,question:analysisMap.get(p.doi)?.question||null}));
if(new Set(records.map(p=>p.doi)).size!==records.length||records.length!==manifest.total)throw Error('Catalogue count or DOI integrity failure');
if(!analyses.every(a=>records.some(p=>p.doi===a.doi)&&a.sources?.length))throw Error('Missing source record for analysis');
// _site is generated output inside this repository.
const output=new URL('./_site/',import.meta.url);if(!output.pathname.endsWith('/_site/'))throw Error('Unexpected output path');
await rm(output,{recursive:true,force:true});await mkdir(output,{recursive:true});
for(const file of ['index.html','radar.html','guide.html','app-v3.mjs','core.mjs','discovery-core.mjs','working-view.mjs','site.css','favicon.svg','manifest.json','analyses.json','taxonomy.json',...dataFiles])await copyFile(file,'_site/'+file);
await writeFile('_site/catalog-v3.json',JSON.stringify(catalogue));await writeFile('_site/authors-v3.json',JSON.stringify(authors));await writeFile('_site/working-papers.json',JSON.stringify(ssrn));await writeFile('_site/.nojekyll','');
console.log(JSON.stringify({records:records.length,authorGroups:authors.length,profiles:profiles.length,workingGroups:ssrn.papers.length,workingSourceRecords:ssrn.sourceRecordCount,journals:manifest.journals.length,analyses:analyses.length}));
