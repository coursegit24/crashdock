const $=i=>document.getElementById(i),el=(t,x,c)=>Object.assign(document.createElement(t),{textContent:x??"",className:c||""});
const params=new URLSearchParams(location.search);let live=false,session=null,state=null,demo=window.DESK||[];
function showBrief(file){const box=el("div","", "order");box.append(el("b",`${file.family} / ${file.trap}`),el("p",file.brief));
  (file.messages||[]).forEach(m=>box.append(el("p",`${m.message_id} ${m.kind}${m.note?" — "+m.note:""}`)));return box}
function paint(){if(!state)return;$("title").textContent=`${state.family.replaceAll("_"," ")}`;$("briefing").textContent=state.brief;$("hint").textContent=state.hint||"";
  $("inbox").replaceChildren(...state.messages.map(m=>{const d=el("div","","msg");d.append(el("b",`${m.message_id} · ${m.kind}`),el("span",Object.entries(m).filter(([k])=>!["message_id","kind","note"].includes(k)).map(([k,v])=>`${k} ${v}`).join(" · ")));if(m.note)d.append(el("div",m.note,"note"));return d}));
  $("orders").replaceChildren(...state.orders.map(o=>{const d=el("div","","order");d.append(el("b",`${o.order_id} · ${o.status}${o.locked?" · locked":""}`),el("div",`${o.customer} · ${o.origin} → ${o.destination}`),el("div",`Pickup ${o.pickup_at||"—"} · deliver ${o.deliver_at||"—"} · container ${o.container||"missing"}`),el("div",`Rate ${o.rate_id} · linehaul $${o.linehaul} · profit $${o.profit}`));if(o.cover)d.append(el("div",`Cover: ${o.cover.kind} ${o.cover.id}`));return d}));
  $("market").replaceChildren(el("p",`Drivers: ${state.drivers.map(d=>`${d.driver_id} ${d.name} (${d.hours_left}h, $${d.cost})`).join("; ")}`),
    el("p",`Vendors: ${state.vendors.map(v=>`${v.vendor_id} ${v.name} $${v.cost}${v.approved?"":" unapproved"}`).join("; ")}`),
    el("p",`Rates: ${state.rates.map(r=>`${r.rate_id} ${r.kind} ${r.origin}→${r.destination} $${r.linehaul}`).join("; ")}`));
  $("rules").replaceChildren(...Object.entries(state.rules.rules||{}).map(([k,v])=>el("p",`${k}: ${v}`)));
  $("tool").replaceChildren(...state.tools.map(t=>new Option(t.name,t.name)));fields();
  $("verdict").replaceChildren();if(state.grade){const s=el("div",state.grade.passed?"CLEARED":"CRASHED","stamp "+(state.grade.passed?"ok":"bad"));
    $("verdict").append(s,el("p",`Status ${state.answer.status}`+(state.answer.profit?` · profit $${state.answer.profit}`:"")),
      el("p",Object.entries(state.grade.checks).filter(([,v])=>v===false).map(([k])=>k).join(", ")||"Every check passed."));}}
function fields(){const spec=state.tools.find(t=>t.name===$("tool").value);$("fields").replaceChildren();if(!spec)return;
  Object.entries(spec.properties).forEach(([name,p])=>{const lab=el("label",name);lab.htmlFor=name;let input;
    if(p.enum){input=document.createElement("select");p.enum.forEach(v=>input.append(new Option(v,v)))}else{input=document.createElement("input")}
    input.id=name;input.name=name;lab.append(input);$("fields").append(lab)})}
$("tool").onchange=fields;
$("send").onclick=async()=>{if(!session)return;const spec=state.tools.find(t=>t.name===$("tool").value),args={};
  Object.keys(spec.properties).forEach(n=>{const v=$(n).value;if(v!==""||spec.required.includes(n))args[n]=v});
  const reply=await fetch(`/api/desk/${session}/call`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({tool:spec.name,args})});
  state=await reply.json();session=state.session;$("log").textContent=JSON.stringify(state.result,null,2);paint()};
async function openCase(family,trap){const reply=await fetch("/api/desk",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({family,trap,seed:"1"})});
  state=await reply.json();session=state.session;$("log").textContent="Ready.";$("verdict").replaceChildren();paint();[...$("cases").children].forEach(b=>b.setAttribute("aria-current",b.dataset.k===family+"|"+trap))}
async function boot(){try{const ping=await fetch("/api/demo");if(ping.ok){live=true;demo=(await ping.json()).desk;document.querySelector(".bar a").href="/try";document.querySelectorAll(".bar a")[1].href="/scoreboard"}}catch{}
  if(!live){$("offline").hidden=false;$("brief").replaceChildren(...demo.map(showBrief));return}
  $("live").hidden=false;$("cases").replaceChildren(...demo.map(c=>{const b=el("button",`${c.family.replaceAll("_"," ")} · ${c.trap.replaceAll("_"," ")}`,"case");b.type="button";b.dataset.k=c.family+"|"+c.trap;b.onclick=()=>openCase(c.family,c.trap);return b}));
  const family=params.get("family")||demo[0].family,trap=params.get("trap")||demo[0].trap;openCase(family,trap)}
boot();
