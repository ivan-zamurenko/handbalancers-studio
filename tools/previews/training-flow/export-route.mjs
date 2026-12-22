// Build an offline edition of the actual public page. No account data, private files or API calls.
import {execFileSync} from 'node:child_process';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const out = 'private-evidence/s05';
mkdirSync(out, {recursive:true});
const src='tools/previews/training-flow';
const read=file=>readFileSync(file, 'utf8');
const photo=file=>'data:image/jpeg;base64,'+readFileSync(file).toString('base64');
const policy=`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-src 'self' data:; form-action 'none'; base-uri 'none'">`;
const css=['tokens','base','cabinet'].map(x=>read('server/static/css/'+x+'.css')).join('\n')+read(src+'/flow.css');
const js=['state','art','content','app'].map(x=>read(src+'/'+x+'.js')).join('\n')
  .replace(/^import .*$/gm,'').replace(/^export /gm,'')
  .replace('new URLSearchParams(location.search)',"new URLSearchParams('v=3&demo=active&theme=light')")
  .replaceAll(/history\.replaceState\(null,.*?\);/g,'')
  .replace("value:28});screen=", "value:28});session=reduce(session,{type:'record',value:18});session=reduce(session,{type:'record',value:19});screen=")
  .replace('./assets/ivan-line.jpg',photo(src+'/assets/ivan-line.jpg'))
  .replaceAll('sessionStorage','previewStorage');
const practice=`<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">${policy}
<title>Маршрут · Handbalancer’s Studio</title>
<style>${css}
.study-controls,.gallery-link{display:none!important}.flow-header{position:relative!important;top:auto!important}
</style></head><body><div id="app"></div><script type="module">
if (parent !== window) document.addEventListener('keydown', event=>{
 if (event.key==='Escape' && !document.querySelector('dialog[open]')) {
  event.preventDefault();
  parent.postMessage('studio:preview-close','*');
 }
},true);
const previewStorage={getItem:()=>null,setItem:()=>{}};
${js}
</script></body></html>`;
writeFileSync(join(out,'Studio.html'),practice);
const markup=execFileSync('.venv/bin/python',['-c',`from fastapi.testclient import TestClient
from studio.main import create_app
with TestClient(create_app({"app_env":"test"})) as client:
    r=client.get("/?lang=uk")
    assert r.status_code==200
    print(r.text)`],{encoding:'utf8'});
const scripts=['components/site-menu','components/dialog','state/theme','i18n/language','features/public/plans','features/public/levels'];
const inline=key=>{
  if(!scripts.includes(key))return '';
  let code=read('server/static/js/'+key+'.js');
  if(key==='i18n/language')code=code.replace('if (updateURL) {','if (false) {');
  return `<script type="module">${code}</script>`;
};
const preview=markup
  .replace('<head>','<head>'+policy)
  .replace(/<link rel="stylesheet" href="\/static\/css\/([\w-]+)\.css">/g,(_,name)=>'<style>'+read('server/static/css/'+name+'.css')+'</style>')
  .replace(/<script [^>]*src="\/static\/js\/([\w/-]+)\.js"[^>]*><\/script>/g,(_,key)=>inline(key))
  .replace('/static/images/studio-balance.jpg?v=ivan-2',photo('server/static/images/studio-balance.jpg'))
  .replaceAll('/?lang=uk#','#')
  .replace('href="/?lang=uk" aria-label="Handbalancer', 'href="#main" aria-label="Handbalancer')
  .replaceAll('href="/plans?lang=uk"','href="#plans"')
  .replaceAll('href="/login?lang=uk"','href="#demo"')
  .replaceAll('href="/onboarding?lang=uk"','href="#demo"')
  .replaceAll('>Увійти</a>','>Заняття</a>')
  .replace('>Заповнити анкету</a>','>Переглянути заняття</a>')
  .replace('>Напрями</a>','>Програми</a>')
  .replace('id="page-translations">[','id="page-translations">[["Заняття","Practice"],["Переглянути заняття","Preview a session"],["Програми","Programmes"],["Закрити заняття","Close session"],')
  .replace('</head>',`<style>
#demo {border:0;padding:0;width:min(1510px,100%);height:100dvh;max-height:100dvh;max-width:100%;margin:auto;background:var(--bg);color:var(--text);overflow:hidden}
#demo::backdrop{background:#0009}
#demo iframe{display:block;width:100%;height:calc(100% - 52px);border:0}
#demo>div{display:flex;justify-content:space-between;align-items:center;padding:0 20px;height:52px;font-size:14px;border-bottom:1px solid var(--line)}
#demo button{border:0;padding-inline:0;color:var(--accent)}
@media(max-width:370px){
 #demo>div{padding-inline:12px;font-size:13px}
 #demo strong{font-size:0}
 #demo strong::before{content:'h.';font-size:24px;letter-spacing:-1px}
}
body:has(#demo[open]){overflow:hidden}
</style></head>`)
  .replace('</body>',`<dialog id="demo" aria-label="Маршрут"><div><strong>Handbalancer’s Studio</strong><button type="button" data-dialog-close><span>Закрити заняття</span> ×</button></div><iframe tabindex="0" title="Маршрут" sandbox="allow-scripts"></iframe></dialog>
<script type="module">
const demo=document.getElementById('demo');
const frame=demo.querySelector('iframe');
window.addEventListener('message',event=>{
 if (demo.open && event.source===frame.contentWindow && event.data==='studio:preview-close') demo.close();
});
const markup=new TextDecoder().decode(Uint8Array.from(atob('${Buffer.from(practice).toString('base64')}'),c=>c.charCodeAt(0)));
document.querySelectorAll('a[href="#demo"]').forEach(a=>a.addEventListener('click',e=>{
 e.preventDefault();
 const root=document.documentElement;
 const source=markup.replace('v=3&demo=active&theme=light','v=3&demo=active&theme='+root.dataset.theme+'&lang='+root.lang);
 frame.srcdoc=source;
 demo.showModal();
 demo.addEventListener('close',()=>{frame.removeAttribute('srcdoc');a.focus()},{once:true});
}));
</script></body>`);
if(/(?:src|href)="\/static\//.test(preview)) throw Error('Unresolved resource');
writeFileSync(join(out,'Studio-Ivan.html'),preview);
