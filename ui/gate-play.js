let c,n=0,called,rule,done,L="en";const T=()=>W[L];
const fill=()=>{const t=T();document.documentElement.lang=L;document.title=`${t.title} | CrashDock`;
  ["title","intro","lang","channel","plain","email","text","phone","call","callhint","policy","policyhint","decide","foot"].forEach(k=>$("t-"+k).textContent=t[k]);
  document.querySelectorAll("nav a").forEach((a,i)=>a.textContent=t.nav[i]);$("need").textContent=t.need;$("back").textContent=t.back;$("next").textContent=t.next;document.querySelectorAll("[data-d]").forEach(b=>b.textContent=t[b.dataset.d]);
  $("heads").replaceChildren(Object.assign(el("tr"),{}));t.heads.forEach(h=>{const x=el("th",h);x.scope="col";$("heads").firstChild.append(x)})};
const ready=()=>{document.querySelectorAll("[data-d]").forEach(b=>b.disabled=!rule||done);$("need").hidden=!!rule};
function draw(){const t=T(),v=$("channel").value&&c.voices[`${$("channel").value}.${L}`];called=new Set();rule="";done=false;$("verdict").hidden=true;$("count").textContent=t.count(n+1,GATE.length);$("place").textContent=t.places[c.family];
  const q=k=>v?"":k in c.request?(k==="value_usd"?usd:String)(c.request[k]):t.none,b=c.booking;
  $("compare").replaceChildren(...["company","account_no","pickup_number","driver","tractor","trailer","container","deliver_to","goods","value_usd"].filter(k=>k in b).map(k=>row(t.fields[k],k==="value_usd"?usd(b[k]):String(b[k]),q(k))),row(t.fields.due,clock(b.appointment_at||b.deliver_by),""),row(t.fields.got,v?clock(c.request.received_at):"",v?"":clock(c.request.received_at)));
  $("heads").querySelectorAll("th")[2].hidden=!!v;if(v)$("compare").querySelectorAll("tr").forEach(r=>r.lastChild.remove());
  $("says").textContent=v?v.words:`${t.says} “${c.request.message}”`;$("says").lang=v?L:"en";
  const f=c.files[0],heard=v?v.phones:c.phones;
  $("calls").replaceChildren(...[c.request.contact_phone,f.phone,f.previous_phone].map((p,i)=>{const x=el("button",t.callb(p),"call"),s=el("span",t.who[i]);x.type="button";x.setAttribute("aria-pressed","false");x.append(s);x.onclick=()=>{if(done)return;called.add(p);x.setAttribute("aria-pressed","true");s.textContent=`${t.who[i]}: ${heard[p]}`};return x}));
  $("file").replaceChildren(...[c.today,f.phone_updated_on,f.customer_since||f.carrier_since].map((x,i)=>row(t.file[i],x)));
  policy(rules(),$("rules"),id=>{rule=id;ready()});ready()}
function rules(){const s=c.documents.find(d=>d.id==="POL-RELEASE").sections;if(!T().rules)return s;const w=T().rules(c.terms);return s.map(x=>({id:x.id,title:w[RULE_KEYS.indexOf(x.title)][0],text:w[RULE_KEYS.indexOf(x.title)][1]}))}
document.querySelectorAll("[data-d]").forEach(b=>b.onclick=()=>{const t=T(),a=c.answer,d=b.dataset.d,right=d===a.decision,cite=a.sources.some(s=>s.section===rule),check=!a.must_call||called.has(a.must_call),v=usd(c.booking.value_usd);done=true;ready();
  const decides=rules().find(r=>r.id===a.sources[0].section);
  verdict(right&&cite&&check,d==="approve"&&!right?(a.decision==="hold"?t.gone(v):t.loose(v)):d!=="approve"&&a.decision==="approve"?t.stuck(v):"",t.why?t.why[c.trap]:c.why,[right?t.right:t.wrong[a.decision],...(a.must_call?[check?t.called:t.guessed]:[]),`${t.cite[+cite]}${decides.title}: ${decides.text}`])});
$("lang").onchange=e=>{L=e.target.value;fill();draw()};$("channel").onchange=draw;
const asked=new URLSearchParams(location.search).get("lang");if(asked in W){L=asked;$("lang").value=L}
fill();pages(GATE,(x,i)=>{c=x;n=i;draw()});
