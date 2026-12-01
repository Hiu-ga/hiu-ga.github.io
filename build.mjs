import {mkdir,copyFile,readFile,readdir,writeFile} from 'node:fs/promises';
const manifest=JSON.parse(await readFile('manifest.json','utf8'));
const analyses=JSON.parse(await readFile('analyses.json','utf8'));
if(manifest.journals.length!==5||!analyses.every(a=>a.sources?.length&&a.findings?.every(f=>f.condition&&f.locator)))throw Error('Invalid catalogue or missing evidence');
await mkdir('_site',{recursive:true});
const files=['index.html','radar.html','guide.html','app.mjs','core.mjs','site.css','favicon.svg','manifest.json','analyses.json',...manifest.journals.map(j=>j.id+'.json')];
for(const file of files)await copyFile(file,'_site/'+file);
await writeFile('_site/.nojekyll','');
console.log(`Built ${manifest.total} records and ${analyses.length} full-text reading notes.`);
