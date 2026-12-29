fetch("/api/catalog").then(r=>r.json()).then(data=>{
  const out=document.getElementById("out");out.replaceChildren();
  Object.entries(data).forEach(([pack,p])=>{
    const h=document.createElement("h2");h.textContent=`${p.title} · ${p.cases} cases`;out.append(h);
    const table=document.createElement("table");
    p.families.forEach(f=>{
      Object.entries(p.traps).forEach(([trap,why])=>{
        const tr=table.insertRow(),a=document.createElement("a");
        a.className="case";a.href=pack==="operations"?`/desk?family=${f.id}&trap=${trap}`:({release:"gate",brokerage:"deal",exceptions:"board"})[pack]?`/${({release:"gate",brokerage:"deal",exceptions:"board"})[pack]}?family=${f.id}&trap=${trap}`:`/try?family=${f.id}&trap=${trap}`;
        a.textContent=`${f.id} / ${trap}`;
        tr.insertCell().append(a);tr.insertCell().textContent=f.mode;tr.insertCell().className="trap";tr.cells[2].textContent=why;
      });
    });
    out.append(table);
  });
}).catch(()=>{});
