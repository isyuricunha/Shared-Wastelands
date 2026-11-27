import {t,errorText} from './i18n';
type List={known:boolean,active:string[],plugins:string[]};
type Snapshot=List&{revision:string,hash:string,exists:boolean};
const $=<T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T;
const known=$<HTMLSelectElement>('mod-known');
const save=$<HTMLButtonElement>('mod-save');
const discard=$<HTMLButtonElement>('mod-discard');
const importer=$<HTMLInputElement>('mod-import');
let baseline:Snapshot|null=null;
let draft:List={known:false,active:[],plugins:[]};
let busy=false,stopped=false;
const clone=(v:List):List=>({known:v.known,active:[...v.active],plugins:[...v.plugins]});
const dirty=()=>baseline!==null&&JSON.stringify(clone(baseline))!==JSON.stringify(draft);
const say=(v:string)=>{$('mod-message').textContent=t(v);};
function status(){
 const edited=dirty();
 $('mods-view').dataset.dirty=String(edited||busy);
 $('mod-dirty').textContent=t(edited?'Unsaved mod changes':'No unsaved changes');
 $('mod-edit-state').textContent=t(stopped?'Server stopped safely. You can save the list.':'Stop the server safely before editing mods');
 save.disabled=!baseline||!edited||!stopped||busy;
 discard.disabled=!edited||busy;
 known.disabled=!baseline||busy;
 ($('mods-reload') as HTMLButtonElement).disabled=busy||edited;
 ($('mod-import-btn') as HTMLButtonElement).disabled=!baseline||busy;
 ($('mod-export') as HTMLButtonElement).disabled=!baseline?.known||busy;
 $('mod-empty-message').hidden=!baseline||baseline.known||edited;
 $('mod-export-note').hidden=!baseline||baseline.known;
 for(const el of document.querySelectorAll<HTMLInputElement|HTMLButtonElement>('#mod-active button,#mod-plugins button,#mod-add input,#mod-add button,#plugin-add input,#plugin-add button'))el.disabled=!baseline||busy||!draft.known||el.dataset.edge==='true';
}
function rowButton(label:string,action:()=>void,disabled=false){
 const b=document.createElement('button');b.type='button';b.className='yu-btn yu-btn-outline mod-row-button';b.textContent=t(label);b.disabled=disabled;b.dataset.edge=String(disabled);b.addEventListener('click',action);return b;
}
function render(){
 known.value=String(draft.known);
 $('mod-list-state').textContent=t(draft.known?'Registered list':'No list');
 $('mod-summary').textContent=String(draft.active.length)+' '+t('active mods')+' · '+String(draft.plugins.length)+' '+t('plugin DLLs');
 for(const [key,id] of [['active','mod-active'],['plugins','mod-plugins']] as const){
  const root=$(id);root.replaceChildren();
  const rows=draft[key];
  if(!rows.length){const p=document.createElement('p');p.className='muted';p.textContent=t('No entries');root.append(p);}
  rows.forEach((raw,i)=>{
   const [name,...rest]=raw.split('|');
   const row=document.createElement('div');row.className='mod-row';
   const info=document.createElement('div');const title=document.createElement('strong');title.textContent=(key==='active'?(i+1)+'. ':'')+name;
   const detail=document.createElement('small');detail.className='mono';detail.textContent=(key==='active'?t('Version')+': '+rest[0]+' · ':'')+t('Checksum')+': '+rest[rest.length-1];
   info.append(title,detail);const actions=document.createElement('div');actions.className='actions';
   if(key==='active'){
    for(const [label,to] of [['Move up',i-1],['Move down',i+1]] as const){
     const b=rowButton(label,()=>{if(to<0||to>=rows.length)return;[rows[i],rows[to]]=[rows[to],rows[i]];render();root.querySelectorAll<HTMLElement>('.mod-row')[to]?.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus();},to<0||to>=rows.length);b.setAttribute('aria-label',t(label)+': '+name);actions.append(b);
    }
   }
   const remove=rowButton('Remove',()=>{rows.splice(i,1);render();});remove.setAttribute('aria-label',t('Remove')+': '+name);actions.append(remove);row.append(info,actions);root.append(row);
  });
 }
 status();
 for(const b of document.querySelectorAll<HTMLButtonElement>('[data-edge=true]'))b.disabled=true;
}
async function api(path:string,body?:object){
 const res=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json','X-SW-Panel':'1'},body:JSON.stringify(body)}:{cache:'no-store'});
 if(res.status===401){location.replace('/login');throw Error('Session expired');}
 const data=await res.json();if(!res.ok)throw Error(data.error||'Operation failed');return data;
}
async function load(){
 if(busy||dirty())return;
 busy=true;status();
 try{baseline=await api('/api/mods') as Snapshot;draft=clone(baseline);say('');}
 catch(e){baseline=null;say(errorText(e,'Could not load mod list'));}
 finally{busy=false;render();}
}
export function updateModStatus(state:string,clean:boolean){stopped=state==='stopped'&&clean;status();}
export function initMods(){
 known.addEventListener('change',()=>{
  if(known.value==='false'&&(draft.active.length||draft.plugins.length)){
   known.value='true';say('Remove all entries before disabling the list.');return;
  }
  draft.known=known.value==='true';render();
 });
 $('mods-reload').addEventListener('click',()=>void load());
 discard.addEventListener('click',()=>{if(baseline){draft=clone(baseline);render();say('');}});
 $('mod-policy-link').addEventListener('click',()=>{const filter=$<HTMLInputElement>('filter');filter.value=t('Different mods');filter.dispatchEvent(new Event('input'));});
 $('mod-import-btn').addEventListener('click',()=>importer.click());
 importer.addEventListener('change',async()=>{
  const file=importer.files?.[0];importer.value='';if(!file||busy||!baseline)return;
  if(file.size>2*1024*1024){say('Mod list is too large');return;}
  busy=true;status();
  try{
   const text=(await file.text()).replace(/^﻿/,'');const next:List={known:false,active:[],plugins:[]};let got=false;
   for(const line of text.split(/\r?\n/)){
    if(!line||line.startsWith('#'))continue;
    if(line==='known=0'||line==='known=1'){if(got)throw Error();got=true;next.known=line==='known=1';}
    else if(line.startsWith('a='))next.active.push(line.slice(2));
    else if(line.startsWith('p='))next.plugins.push(line.slice(2));
    else if(!/^(hash|by|at)=/.test(line))throw Error();
   }
   if(!got||(!next.known&&(next.active.length||next.plugins.length))||next.active.length>1024||next.plugins.length>1024)throw Error();
   const valid=(rows:string[],plugin:boolean)=>{const names=new Set<string>();return rows.every(row=>{const a=row.split('|');if(a.length!==(plugin?2:3)||!a[0]||a[0]!==a[0].trim()||new TextEncoder().encode(row).length>512||/[\x00-\x1f\x7f]/.test(row)||names.has(a[0])||(!plugin&&!/^-?\d+$|^\?$/.test(a[1]))||!/^([0-9a-f]{8}|-1|\?)$/.test(a[a.length-1])||(plugin&&(a[0]!==a[0].toLowerCase()||a[0].includes('/')||a[0].includes('\\'))))return false;names.add(a[0]);return true;});};
   if(!valid(next.active,false)||!valid(next.plugins,true))throw Error();
   draft=next;render();say('Imported into draft. Review and save.');
  }catch{say('Import failed. Choose a Shared Wastelands mods.txt exported from a registered world, not Kenshi data/mods.cfg or a Workshop collection.');}
  finally{busy=false;render();}
 });
 $('mod-export').addEventListener('click',()=>{
  if(!baseline?.known)return;
  const v=baseline;const text='# Shared Wastelands world mod list\nknown='+Number(v.known)+'\nhash='+v.hash+'\n'+v.active.map(x=>'a='+x+'\n').join('')+v.plugins.map(x=>'p='+x+'\n').join('');
  const url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='mods.txt';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 for(const [id,key] of [['mod-add','active'],['plugin-add','plugins']] as const){
  const form=$<HTMLFormElement>(id);form.addEventListener('submit',e=>{
   e.preventDefault();if(!draft.known||busy||!form.reportValidity())return;
   const fd=new FormData(form);const name=String(fd.get('name')).trim();const crc=String(fd.get('crc'));const version=String(fd.get('version')??'');
   const row=key==='active'?name+'|'+version+'|'+crc:name+'|'+crc;
   if(!name||/[\x00-\x1f\x7f]/.test(name)||name.includes('|')||new TextEncoder().encode(row).length>512||draft[key].length>=1024||draft[key].some(x=>x.split('|')[0]===name)||(key==='plugins'&&(name!==name.toLowerCase()||name.includes('/')||name.includes('\\')))){say('Invalid or duplicate mod row');return;}
   draft[key].push(row);if(key==='plugins')draft.plugins.sort();form.reset();render();
  });
 }
 save.addEventListener('click',async()=>{
  if(!baseline||!dirty()||!stopped||busy)return;
  const dialog=$<HTMLDialogElement>('mod-confirm');if(dialog.open)return;dialog.returnValue='cancel';dialog.showModal();
  await new Promise<void>(resolve=>dialog.addEventListener('close',()=>resolve(),{once:true}));
  if(dialog.returnValue!=='confirm'||!stopped||busy||!baseline)return;
  busy=true;status();
  try{baseline=await api('/api/mods',{confirm:true,revision:baseline.revision,changes:draft}) as Snapshot;draft=clone(baseline);say('Mod list saved.');}
  catch(e){say(errorText(e,'Could not save mod list'));}
  finally{busy=false;render();}
 });
 const activate=()=>{if(location.hash==='#mods-view'&&!busy&&!dirty())void load();};
 window.addEventListener('hashchange',activate);activate();
}
