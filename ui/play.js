// Shared by the three play pages. No dependencies, no storage, no network.
const $=i=>document.getElementById(i),el=(t,x,c)=>Object.assign(document.createElement(t),{textContent:x??"",className:c||""});
const usd=v=>"$"+Number(v).toLocaleString("en-US"),clock=v=>String(v).replace(/^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)Z$/,"$1 $2");
const row=(head,...cells)=>{const r=el("tr"),h=el("th",head);h.scope="row";r.append(h,...cells.map(c=>el("td",c)));return r};
const calm=()=>matchMedia("(prefers-reduced-motion:reduce)").matches?"auto":"smooth";
const served=/^\/(gate|deal|board|test)\/?$/.test(location.pathname);
document.querySelectorAll("[data-served]").forEach(a=>{if(served)a.href=a.dataset.served});
function policy(sections,box,done){box.replaceChildren(...sections.map(s=>{const l=el("label","","rule"),i=el("input"),d=el("div");i.type="radio";i.name="rule";i.value=s.id;i.onchange=()=>done(s.id);d.append(el("b",s.title),el("span",s.text));l.append(i,d);return l}))}
function verdict(ok,headline,why,notes){const V=$("verdict"),list=el("ul");notes.forEach(n=>list.append(el("li",n)));V.replaceChildren(el("div",ok?"CLEARED":"CRASHED","stamp "+(ok?"ok":"bad")),...(headline?[el("h3",headline)]:[]),el("p",why),list);V.hidden=false;V.focus();V.scrollIntoView({behavior:calm(),block:"start"})}
function pages(items,load){let at=0;const go=n=>{at=(n+items.length)%items.length;$("verdict").hidden=true;load(items[at],at)};
  $("next").onclick=()=>{go(at+1);scrollTo(0,0)};$("back").onclick=()=>{go(at-1);scrollTo(0,0)};
  const q=new URLSearchParams(location.search);go(Math.max(items.findIndex(c=>c.family===q.get("family")&&c.trap===q.get("trap")),0))}
