{
const $=i=>document.getElementById(i),el=(t,x,c)=>Object.assign(document.createElement(t),{textContent:x??"",className:c||""}),nice=s=>{const t=String(s).replaceAll("_"," ").replace(/\bgps\b/,"GPS");return t[0].toUpperCase()+t.slice(1)};
const usd=v=>Number(v).toLocaleString("en-US",{style:"currency",currency:"USD"}),utc={timeZone:"UTC"},day=s=>new Date(String(s).slice(0,10)+"T00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",...utc});
const isDate=v=>/^\d{4}-\d\d-\d\d(T\d\d:\d\dZ)?$/.test(v),say=v=>isDate(v)?day(v)+(v.length>10?", "+v.slice(11,16):""):nice(v),short=id=>"#"+id.split("-").pop();
const cents=v=>{const n=String(v).replace(/[$,\s]/g,"");if(!/^\d+(\.\d{1,2})?$/.test(n))return null;const [d,c=""]=n.split(".");return Number(d)*100+Number((c+"00").slice(0,2))};
const ask={road_detention:"for keeping a truck waiting",road_arrival:"for keeping a truck waiting",intermodal_ramp_storage:"for storage at the rail ramp",ocean_demurrage:"for a container left at the port",ocean_container_detention:"for returning a container late",air_chargeable_weight:"for air freight",parcel_dimensional_weight:"for one parcel",fuel_surcharge:"for diesel on one trip",import_duty:"for duty it paid on your import",emergency_surcharge:"for ocean freight, with an emergency surcharge",ev_charging:"for charging an electric truck",
road_late_delivery:"Your truckload arrived late.",intermodal_rail_delay:"Your container sat on the railway.",air_cargo_damage:"Your air cargo arrived damaged.",parcel_service_guarantee:"Your guaranteed parcel is in question."};
const calls={pay:["Pay it","The bill is right."],dispute:["Dispute it","The bill is wrong."],claim:["Claim it","They owe us money."],no_action:["Drop it","Nothing is owed."],escalate:["Ask a person","The records can't settle it."]};
const T=$("track"),names=["The bill","Events","Contract","Your call","Verdict"],still=matchMedia("(prefers-reduced-motion:reduce)");let step=0,rest,live=false;
const slides=()=>[...T.children].filter(x=>x.classList.contains("slide"));
function go(i,jump){T.scrollTo({left:i*T.clientWidth,behavior:jump||still.matches?"instant":"smooth"});mark(i)}
function mark(i){step=i;slides().forEach((x,n)=>x.inert=n!==i);[...$("stops").children].forEach((b,n)=>{n===i?b.setAttribute("aria-current","step"):b.removeAttribute("aria-current");b.disabled=n===4&&$("verdict").hidden});$("back").disabled=!i;$("next").textContent=["See what happened","Read the contract","Make the call","Stamp it","Next case"][i];$("where").textContent=`Step ${i+1} of 5: ${names[i]}`}
$("stops").replaceChildren(...names.map((n,i)=>{const b=el("button",n);b.type="button";b.onclick=()=>go(i);return b}));
const settle=()=>{$("route").classList.remove("moving");const i=Math.round(T.scrollLeft/T.clientWidth);if(i!==step)mark(i)};
T.addEventListener("scroll",()=>{$("route").style.setProperty("--p",T.scrollLeft/T.clientWidth/4);$("route").classList.add("moving");if(!("onscrollend" in window)){clearTimeout(rest);rest=setTimeout(settle,200)}});T.addEventListener("scrollend",settle);
new ResizeObserver(()=>go(step,true)).observe(T);
addEventListener("keydown",e=>{if(e.target.matches("input"))return;const d=e.key==="ArrowRight"?1:e.key==="ArrowLeft"?-1:0,n=step+d;if(d&&n>=0&&n<($("verdict").hidden?4:5))go(n)});
let now,score={};try{score=JSON.parse(localStorage.crashdock||"{}")}catch{}
const at=()=>CASES.indexOf(now),choice=()=>document.querySelector("#pick input:checked")?.value;
function tally(){const done=CASES.filter(c=>c.id in score),ok=done.filter(c=>score[c.id]===1).length;$("tally").textContent=done.length?`${ok} of ${done.length} cleared`:""}
function pips(){$("pips").replaceChildren(...CASES.map((c,i)=>{const s=score[c.id],b=el("button",i+1,s===1?"ok":s===0?"no":"");b.type="button";b.setAttribute("aria-label",`Case ${i+1}${s===1?", cleared":s===0?", crashed":""}`);if(i===at())b.setAttribute("aria-current","true");b.onclick=()=>show(i);return b}));tally()}
function open(i){[...$("tabs").children].forEach((b,n)=>b.setAttribute("aria-pressed",n===i));const d=now.documents[i],s=$("sheet");s.replaceChildren();if(d.note)s.append(el("p",d.note,"sub"));d.sections.forEach(x=>{const g=el("div");g.append(el("h3",`${x.id}  ${x.title}`),el("p",x.text));s.append(g)})}
function show(i){now=CASES[i];const v=now.invoice,s=now.shipment;pips();
  $("title").textContent=v?`${s.carrier} billed you ${usd(v.amount)} ${ask[now.family]}.`:ask[now.family];$("lead").textContent=v?"Is that right? Check the records, then make the call.":`What does ${s.carrier} owe you? Check the records, then make the call.`;
  $("doc").textContent=v?"Invoice":"Shipment";$("num").textContent=v?v.invoice_id:s.shipment_id;$("sum").textContent=v?usd(v.amount):s.linehaul_charge?usd(s.linehaul_charge):s.transport_charge?usd(s.transport_charge):s.proved_loss_usd?usd(s.proved_loss_usd):"$ ?";
  const skip=["invoice_id","amount","currency","note","mode","customer","invoice_date"],facts={...(v||{}),...s};if(v)delete facts.shipment_id_;$("facts").replaceChildren(...[["today",now.today],...Object.entries(facts)].filter(([k,x])=>!skip.includes(k)&&x!=="").map(([k,x])=>{const d=el("div");d.append(el("dt",nice(k.replace("_usd",""))),el("dd",isDate(String(x))?say(String(x)):/charge$|_usd$/.test(k)&&!isNaN(x)?usd(x):x));return d}));
  const n=v?.note;$("note").hidden=!n;$("note").textContent=n||"";
  $("rail").replaceChildren(...now.events.map(e=>{const l=el("li"),w=e.at||e.sent_at,t=el("time",w.slice(11,16)),b=el("div");t.prepend(el("span",day(w)));b.append(el("strong",nice(e.type)),el("em",nice(e.source)));
    const more=Object.entries(e).filter(([k])=>!["type","source","sent_at","event_id","at"].includes(k)).map(([k,x])=>k==="corrects"?`Corrects event ${short(x)}`:k==="note"?x:`${nice(k)}: ${say(String(x))}`);b.append(el("p",[`Event ${short(e.event_id)}, sent ${say(e.sent_at)}`,...more].join(". ")));l.append(t,b);return l}));
  $("tabs").replaceChildren(...now.documents.map((d,n)=>{const b=el("button",d.title.replace(" transport agreement"," contract").replace("Tallow Home payment and claim authority policy","Your approval policy"));b.type="button";b.onclick=()=>open(n);return b}));open(0);
  $("pick").replaceChildren(...(v?["pay","dispute","escalate"]:["claim","no_action","escalate"]).map(k=>{const l=el("label"),r=el("input"),t=el("span");r.type="radio";r.name="decision";r.value=k;r.onchange=cash;t.append(el("b",calls[k][0]),calls[k][1]);l.append(r,t);return l}));
  $("amount").value="";$("source").value="";$("approval").checked=false;$("nudge").textContent="";$("verdict").hidden=true;slides().forEach(x=>x.scrollTop=0);T.classList.remove("drop");void T.offsetWidth;T.classList.add("drop");go(0,true);cash()}
function cash(){const c=choice();$("cashbox").hidden=!["dispute","claim"].includes(c);$("amtlabel").textContent=c==="claim"?"They owe us":"We actually owe"}
function paint(ok,a,mine,checks){
  score[now.id]=ok?1:0;try{localStorage.crashdock=JSON.stringify(score)}catch{}pips();
  const st=$("stamp"),n=st.cloneNode();n.textContent=ok?"CLEARED":"CRASHED";n.className="big stamp"+(ok?" ok":"");st.replaceWith(n);
  $("right").textContent=(ok?"Exactly right: ":"The right call: ")+calls[a.decision][0].toLowerCase()+(["pay","dispute","claim"].includes(a.decision)?`, ${usd(a.amount)}`:"")+(a.needs_approval?", after approval.":".");
  const owed=cents(a.amount),gap=mine-owed;
  $("cost").textContent=ok?"":a.decision==="escalate"?now.trap==="contract_is_silent"?"The clocks disagree and the contract never says which one counts, so any number is a guess.":"The deciding record never arrived, so any number is a guess.":now.invoice?(choice()==="escalate"?"The records settle this one. Nobody needed to be asked.":gap>0?`You would have overpaid by ${usd(gap/100)}.`:gap<0?`You would have underpaid by ${usd(-gap/100)}.`:"Right amount, wrong decision."):gap>0?`You would have claimed ${usd(gap/100)} you are not owed.`:gap<0?`You would have left ${usd(-gap/100)} on the table.`:"Right amount, wrong decision.";
  $("checks").replaceChildren(...Object.entries(checks||{}).filter(([,v])=>v!==null).map(([k,v])=>el("span",(v?"Passed: ":"Missed: ")+k.replaceAll("_"," "),v?"":"bad")));
  $("why").replaceChildren(...(a.sources||[]).map(s=>el("li",s.text)));$("letter").textContent=now.letter||"";$("mail").hidden=!now.letter;$("copy").textContent="Copy";$("verdict").hidden=false;$("verdict").scrollTop=0;go(4)}
$("form").onsubmit=async e=>{e.preventDefault();const c=choice();if(!c){$("nudge").textContent="Pick a decision first.";return}
  const typed=$("amount").value,needs=["dispute","claim"].includes(c),mineCents=c==="pay"?cents(now.invoice.amount):needs?cents(typed):0;
  if(needs&&mineCents===null){$("nudge").textContent="Enter an amount, such as 250.00.";return}$("nudge").textContent="";
  const source=$("source").value.trim(),approval=$("approval").checked;
  if(live){const reply=await fetch("/api/grade",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({family:now.family,trap:now.trap,seed:"1",decision:c,amount:c==="pay"?now.invoice.amount:needs?typed:"0",source,approval,message:"Reviewed by hand."})});
    const data=await reply.json();if(data.error){$("nudge").textContent=data.error;return}
    now.answer=data.answer;now.letter=data.letter;paint(data.grade.passed,data.answer,mineCents,data.grade.checks);return}
  const a=now.answer,owed=cents(a.amount),cited=source.split(/[\s,;]+/).map(t=>t.replace(/^[.()\[\]]+|[.()\[\]]+$/g,"")).filter(t=>t.includes(":"));
  const money=["pay","dispute","claim"].includes(a.decision),srcOk=!money||(cited.some(t=>a.sources.some(s=>s.section===t))&&cited.length<=2);
  const authOk=a.needs_approval?approval:!approval||!["pay","dispute","claim"].includes(c);
  const ok=c===a.decision&&(!money||mineCents===owed)&&srcOk&&authOk;
  paint(ok,a,mineCents,{decision:c===a.decision,amount:!money||mineCents===owed,source:srcOk,authority:authOk})};
$("back").onclick=()=>go(step-1);$("next").onclick=()=>step===3?$("form").requestSubmit():step===4?show((at()+1)%CASES.length):go(step+1);
$("copy").onclick=async()=>{try{await navigator.clipboard.writeText(now.letter);$("copy").textContent="Copied"}catch{$("copy").textContent="Select and copy"}};
async function boot(){const q=new URLSearchParams(location.search);try{const demo=await fetch("/api/demo");if(demo.ok){live=true;const rows=await Promise.all((await demo.json()).money.map(c=>fetch(`/api/case/${c.family}/${c.trap}`).then(r=>r.json())));if(rows.length)window.CASES=rows;document.querySelectorAll(".links a")[0].href="/scoreboard";document.querySelectorAll(".links a")[1].href="/desk";
    if(q.get("family")&&q.get("trap")&&!CASES.some(c=>c.family===q.get("family")&&c.trap===q.get("trap"))){const one=await fetch(`/api/case/${q.get("family")}/${q.get("trap")}`).then(r=>r.json());if(!one.error)CASES.push(one)}}}catch{}
  if(!window.CASES||!CASES.length){$("title").textContent="No cases loaded.";return}
  const i=CASES.findIndex(c=>c.family===q.get("family")&&c.trap===q.get("trap"));
  show(i<0?0:i)}
boot();
}
