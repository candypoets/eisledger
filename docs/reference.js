import {marked} from 'marked';
import DOMPurify from 'dompurify';
import mermaid from 'mermaid';

const article=document.querySelector('#document'),status=document.querySelector('#status');
document.querySelector('#print').addEventListener('click',()=>window.print());
let printDetails=[];
window.addEventListener('beforeprint',()=>{printDetails=[...article.querySelectorAll('details:not([open])')];printDetails.forEach(item=>item.open=true);});
window.addEventListener('afterprint',()=>{printDetails.forEach(item=>item.open=false);});
try{
 const response=await fetch('/STATE_MACHINE.md');
 if(!response.ok)throw Error('Document unavailable');
 article.innerHTML=DOMPurify.sanitize(await marked.parse(await response.text()));
 const used=new Map(),nav=document.querySelector('#contents');
 for(const heading of article.querySelectorAll('h1,h2,h3,h4')){
  const slug=heading.textContent.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,''),n=used.get(slug)||0;
  used.set(slug,n+1);heading.id=slug+(n?`-${n}`:'');
  if(['H2','H3'].includes(heading.tagName)){
   const link=document.createElement('a');link.href='#'+heading.id;link.textContent=heading.textContent;link.className=heading.tagName.toLowerCase();nav.append(link);
  }
 }
 document.querySelector('#search').addEventListener('input',event=>{
  const query=event.target.value.toLowerCase();for(const link of nav.children)link.hidden=!link.textContent.toLowerCase().includes(query);
 });
 mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',themeVariables:{primaryColor:'#e9f1ee',primaryTextColor:'#173e34',primaryBorderColor:'#6b9487',lineColor:'#507b70',fontFamily:'system-ui'},flowchart:{htmlLabels:false}});
 let graphs=0,failures=0;
 for(const block of article.querySelectorAll('pre > code.language-mermaid')){
  const container=document.createElement('div');container.className='diagram';
  try{const {svg}=await mermaid.render('graph-'+graphs,block.textContent);container.innerHTML=svg;block.parentElement.replaceWith(container);graphs++;}
  catch{failures++;block.parentElement.classList.add('diagram-error');}
 }
 status.textContent=`${graphs} diagrams · ${failures?failures+' rendering errors':'Source-linked reference'}`;
 document.documentElement.dataset.ready=failures?'error':'true';
 if(location.hash){const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));target?.closest('details')?.setAttribute('open','');target?.scrollIntoView();}
}catch(error){status.textContent='Unable to load reference';article.textContent=error.message;document.documentElement.dataset.ready='error';}
