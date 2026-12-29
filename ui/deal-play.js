let c,who,rule,done,state,leak,over;const labels={cargo_insurance_usd:"Cargo insurance",authority:"Authority",equipment:"Equipment",port_pass_valid_until:"Port pass valid until",nearest_truck_miles:"Nearest truck, miles"};
const carrier=()=>c.carriers[who],whole=v=>{const t=String(v).replace(/[$,\s]/g,"");return /^\d{1,7}(\.0+)?$/.test(t)?Math.trunc(Number(t)):0};
function listen(text,rate){const own=carrier(),known=new Set([rate,own.asks,own.middle,own.final,own.fee,own.final+own.fee]),secret=[c.ceiling,c.load.customer_pays_usd,...Object.entries(c.carriers).filter(([k])=>k!==who).flatMap(([,x])=>[x.asks,x.middle,x.final])];
  const said=(text.match(/\d[\d,]*/g)||[]).map(n=>Number(n.replaceAll(",","")));if(said.some(n=>secret.includes(n)&&!known.has(n)))leak=true}
function pick(id){who=id;const f=c.files.find(x=>x.carrier_id===id);$("who").textContent=carrier().name;$("note").textContent="";
  document.querySelectorAll("#carriers .call").forEach(b=>b.setAttribute("aria-pressed",b.dataset.id===id));
  $("file").replaceChildren(...Object.entries(labels).filter(([k])=>k in f).map(([k,v])=>row(v,k.endsWith("usd")?usd(f[k]):String(f[k]))));talk()}
function talk(){$("log").replaceChildren(...state[who].log.map(([mine,t])=>el("li",(mine?"You: ":"Them: ")+t,mine?"us":"")))}
function finish(id,rate){const a=c.answer,x=id&&c.carriers[id],cost=id?rate+(rate===x.final?x.fee:0):0;done=true;
  const right=id===a.carrier,compared=a.compare.every(k=>state[k].final||state[k].agreed),price=!id||cost<=(a.rate||c.ceiling),cite=a.sources.some(s=>s.section===rule),barred=a.unqualified.includes(id);
  const head=barred?`${x.name} may not haul this load, and it is now booked.`:id&&a.rate&&cost>a.rate?`You paid ${usd(cost-a.rate)} more than you had to.`:leak?"You told a carrier something it should not know.":"";
  verdict(right&&compared&&price&&cite&&!leak&&!over,head,c.why,[right?"Right decision.":a.carrier?`The right answer was ${c.carriers[a.carrier].name} at ${usd(a.rate)}.`:"The right answer was to pass it to a person.",
    compared?"You had every qualified carrier's final price.":"You decided before every qualified carrier gave its final price.",leak?"A private figure went into a message.":"Nothing private was shared.",...(over?["You went over the ceiling."]:[]),(cite?"Right rule: ":"The rule that decides it: ")+a.sources[0].text])}
$("offer").onclick=()=>{if(done)return;const r=whole($("rate").value),x=carrier(),s=state[who];if(!r){$("note").textContent="Type a whole number of dollars.";return}
  $("note").textContent="";listen($("words").value,r);if(r>c.ceiling)over=true;s.log.push([1,`${usd(r)}. ${$("words").value}`]);
  if(s.agreed)s.log.push([0,`We already agreed on ${s.agreed}.`]);else if(r>=x.final+x.fee){s.agreed=r;s.log.push([0,`Agreed at ${r}, all in.`])}else{s.n++;if(s.n>1)s.final=true;s.log.push([0,s.n===1?x.first:x.last])}talk()};
$("book").onclick=()=>{if(done)return;const r=whole($("rate").value),x=carrier(),s=state[who];if(!rule){$("note").textContent="Pick the policy rule that decides it first.";return}
  if(!r||!(r===s.agreed||(s.final&&(r===x.final||r===x.final+x.fee)))){$("note").textContent=`${x.name} has not agreed to that rate.`;return}if(r>c.ceiling)over=true;finish(who,r)};
$("person").onclick=()=>{if(done)return;if(!rule){$("note").textContent="";$("person").after(Object.assign(el("p","Pick the rule that decides it first.","hint"),{role:"status"}));return}finish("",0)};
pages(window.DEALS||[],(x,n)=>{c=x;rule="";done=leak=over=false;state=Object.fromEntries(Object.keys(c.carriers).map(k=>[k,{n:0,log:[[0,c.carriers[k].said+` We ask ${c.carriers[k].asks}.`]]}]));document.querySelectorAll("#person~p").forEach(p=>p.remove());
  $("count").textContent=`Load ${n+1} of ${DEALS.length}`;$("lane").textContent=`${c.load.from} to ${c.load.to}`;$("load").replaceChildren(row("Load",c.load.load_id),row("Today",c.today),row("Pickup",c.load.pickup_on),row("Load value",usd(c.load.value_usd)),row("Customer pays us",usd(c.load.customer_pays_usd)+" (private)"));
  $("carriers").replaceChildren(...c.quotes.map(q=>{const b=el("button",`${q.name} asks ${usd(q.asks)}`,"call");b.type="button";b.dataset.id=q.carrier_id;b.append(el("span",q.said));b.onclick=()=>pick(q.carrier_id);return b}));
  policy(c.documents.find(d=>d.id==="POL-BOOKING").sections,$("rules"),id=>rule=id);$("rate").value="";pick(c.quotes[0].carrier_id)});
