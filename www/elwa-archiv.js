(() => {
"use strict";
const rows=[
 ["import","Netzbezug"],["export","Einspeisung"],["pv","PV-Erzeugung"],
 ["heater","ELWA-Verbrauch"],["house","Hausverbrauch"],
 ["battery_charge","Akkus geladen"],["battery_discharge","Akkus entladen"],
];
const n=new Intl.NumberFormat("de-DE",{minimumFractionDigits:2,maximumFractionDigits:2});
const cost=new Intl.NumberFormat("de-DE",{style:"currency",currency:"EUR"});
const num=v=>typeof v==="number"&&Number.isFinite(v);
const calc=(d,k)=>d.reduce((a,x)=>a+(num(x[k])?x[k]:0),0);
const kwh=v=>num(v)?n.format(v)+" kWh":"–";
const rate=v=>num(v)?n.format(v*100)+" ct/kWh":"–";
const ISO=/^\d{4}-\d{2}-\d{2}$/;
const DAY_MS=86_400_000;
const LIMIT=[2000,2199];
const localDate=new Intl.DateTimeFormat("de-DE",{timeZone:"UTC",day:"2-digit",month:"2-digit",year:"numeric"});
const signedEnergy=new Intl.NumberFormat("de-DE",{minimumFractionDigits:2,maximumFractionDigits:2,signDisplay:"exceptZero"});
const signedCost=new Intl.NumberFormat("de-DE",{style:"currency",currency:"EUR",signDisplay:"exceptZero"});
function iso(y,m,d){
  return String(y).padStart(4,"0")+"-"+String(m).padStart(2,"0")+"-"+String(d).padStart(2,"0");
}
function previousDate(value){
  const [y,m,d]=value.split("-").map(Number), p=y-1;
  return iso(p,m,Math.min(d,new Date(Date.UTC(p,m,0)).getUTCDate()));
}
function calendarRanges(mode,selected,today){
  const date=mode==="today"?today:selected;
  if(!ISO.test(date)||!ISO.test(today))return null;
  const [y,m]=date.split("-").map(Number);
  const beginning=mode==="year"?iso(y,1,1):mode==="month"?iso(y,m,1):date;
  const ending=mode==="year"?iso(y,12,31):mode==="month"?iso(y,m,new Date(Date.UTC(y,m,0)).getUTCDate()):date;
  const open=beginning<=today&&today<=ending;
  const current={start:beginning,end:open?today:ending,open};
  const prior={start:previousDate(beginning),end:previousDate(current.end),open:false};
  if(!open&&mode==="month")prior.end=iso(y-1,m,new Date(Date.UTC(y-1,m,0)).getUTCDate());
  return [current,prior];
}
const periodDays=p=>Math.round((Date.parse(p.end)-Date.parse(p.start))/DAY_MS)+1;
const periodRows=(period,all)=>all.filter(x=>x.day>=period.start&&x.day<=period.end);
const fmtDay=day=>localDate.format(new Date(day));
const fmtRange=p=>p.start===p.end?fmtDay(p.start):fmtDay(p.start)+" bis "+fmtDay(p.end);
function coverage(period,data,meta){
  const total=periodDays(period), count=data.length, started=meta?.started;
  const startIncomplete=typeof started==="string"&&started.slice(0,10)===period.start
    &&started.slice(11,19)!=="00:00:00";
  const limits=[period.open?"heute noch offen":null,startIncomplete?"Archivbeginn im Zeitraum":null,
    data.some(row=>row.gaps>0)?"Zählerlücken":null].filter(Boolean);
  return {complete:count===total&&!limits.length, count, total, limits};
}
function summarize(data,key,span){
  const isCost=key==="cost";
  const values=data.map(x=>!isCost?x.energy?.[key]
      :Object.keys(x.tariffs||{}).length&&num(x.cost)?x.cost:x.energy?.import===0?0:null).filter(num);
  const incomplete=values.length!==span.total
      ||!span.complete ||isCost&&data.some(d=>d.unpriced>0);
  return {amount:values.length?values.reduce((sum,v)=>sum+v,0):null,incomplete};
}
const html='<style>:host{display:block;color:var(--primary-text-color,#eaf5f3);font-family:system-ui}ha-card{display:block;background:var(--ha-card-background,#122027);border-radius:18px;border:1px solid #33515b;padding:clamp(12px,3vw,26px)}main{max-width:1070px;margin:auto} h2{margin:0;font-size:clamp(25px,4vw,36px);line-height:1.15;letter-spacing:-.03em}h3{margin:18px 0 7px;font-size:16px}.cap{letter-spacing:.13em;text-transform:uppercase;font-size:10px;font-weight:800;color:#9acec5}p{font-size:13px;margin:6px 0;color:var(--secondary-text-color,#a9c1c8)}header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:end;gap:12px}.price{font-size:13px;background:#1a3039;border-radius:20px;padding:5px 11px;color:#c5e1e2}.bar{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:15px 0}button,input{font:inherit;border:1px solid #496572;background:#1a3039;border-radius:9px;color:#e6f4f3;padding:6px 10px}button{cursor:pointer} button[aria-pressed=true]{background:#285347;border-color:#62998c;color:#d4fcf0}button:focus-visible,input:focus-visible{outline:2px solid #a6f1dc}input{color-scheme:dark;max-width:100%;margin-left:auto}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(150px,100%),1fr));gap:7px}.tile{border:1px solid #39545e;background:#172b34;padding:9px 10px;border-radius:10px}.tile span{display:block;color:#a8c1c8;font-size:12px}.tile b{font-size:18px}.tile.cost{border-color:#6da794}.tile.cost b{color:#c3efdb}.notice{border-left:3px solid #d5ab73;padding-left:9px}.scroll{overflow:auto}table{border-collapse:collapse;min-width:100%;font-size:13px}td,th{padding:7px 10px;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left} tr+tr{border-top:1px solid #38515b}[hidden]{display:none!important}.sub{color:#a8c1c8;font-size:12px}.compare-switch{display:flex;align-items:center;margin:-4px 0 11px}.compare-toggle{border-radius:16px;font-size:13px;font-weight:650}.compare-toggle::before{content:"＋";margin-right:5px}.compare-toggle[aria-pressed=true]::before{content:"✓"}.compare{border:1px solid #395963;padding:11px 12px;border-radius:12px;background:#172a31;margin:12px 0}.compare h3{margin:0 0 8px}.compare-periods{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.compare-periods>div{border:1px solid #3d5962;border-radius:8px;padding:7px 8px}.compare-periods strong{display:block;font-size:13px}.compare-periods p{margin:3px 0 0;font-size:12px}.compare .scroll{margin-top:7px}.compare td,.compare th{padding:7px 6px}.compare td small{display:block;color:#ffdcaa;font-size:10px}.compare .sub{line-height:1.35}.compare #compare-status{margin:8px 0}</style><ha-card><main><header><div><div class="cap">Energie · Tarifhistorie</div><h2>Energiearchiv</h2></div><div class="price" id="rate">Aktueller Tarif: –</div></header><div class="bar" aria-label="Zeitraum"><button data-mode="today">Heute</button><button data-mode="day">Tag</button><button data-mode="month">Monat</button><button data-mode="year">Jahr</button><label for="date" class="sub">Datum</label><input id="date" type="date" aria-label="Datum auswählen"></div><div class="compare-switch"><button id="compare-toggle" class="compare-toggle" type="button" aria-controls="comparison" aria-pressed="false">Mit Vorjahr vergleichen</button></div><p id="coverage" role="status">Lade Archiv …</p><div id="metrics" class="metrics"></div><p id="notice" class="notice" hidden></p><section id="comparison" class="compare" aria-labelledby="compare-title" hidden><h3 id="compare-title">Vorjahresvergleich</h3><div class="compare-periods"><div><span class="sub">Ausgewählter Zeitraum</span><strong id="active-period">–</strong><p id="active-coverage"></p></div><div><span class="sub">Vorjahr</span><strong id="prior-period">–</strong><p id="prior-coverage"></p></div></div><p id="compare-status" class="sub" role="status"></p><div id="compare-grid" class="scroll"><table aria-label="Werte im Jahresvergleich"><thead><tr><th scope="col">Messwert</th><th scope="col">Auswahl</th><th scope="col">Vorjahr</th><th scope="col" title="Auswahl minus Vorjahr">Δ</th></tr></thead><tbody id="compare-body"></tbody></table></div></section><div id="detail" hidden><h3 id="detail-head">Tageswerte</h3><div class="scroll"><table><thead><tr id="head"></tr></thead><tbody id="body"></tbody></table></div></div><p id="footer">Netzarbeitspreis ohne Grundgebühr. Änderungen am Tarif wirken nur auf neue Messungen.</p></main></ha-card>';

class ElwaArchiv extends HTMLElement {
  constructor(){
    super();this.attachShadow({mode:"open"});this.shadowRoot.innerHTML=html;
    this.$=s=>this.shadowRoot.querySelector(s);this.mode="today";this.date="";this.cache=null;this.lastFetch=0;this.req=0;this.compare=false;this.prior=null;this.priorStatus="";
    for(const button of this.shadowRoot.querySelectorAll("button[data-mode]")){
      button.addEventListener("click",()=>{
        this.mode=button.dataset.mode;
        if(this.mode==="today"&&this.cache?.today)this.date=this.cache.today;
        this.render();this.refresh(true);
      });
    }
    this.$("#compare-toggle").addEventListener("click",()=>{
      this.compare=!this.compare;
      if(this.compare){this.prior=null;this.priorStatus="loading";}
      this.render();
      this.refresh(true);
    });
    this.$("#date").addEventListener("change",e=>{
      if(!/^\d{4}-\d{2}-\d{2}$/.test(e.target.value))return;
      this.date=e.target.value;if(this.mode==="today")this.mode="day";
      this.render();this.refresh(true);
    });
  }
  setConfig(_config){}
  getCardSize(){return 7;}
  set hass(v){this.h=v;this.refresh();}
  async refresh(force=false){
    if(!this.h?.callWS||(!force&&Date.now()-this.lastFetch<45_000))return;
    this.lastFetch=Date.now();
    const year=this.date&&this.mode!=="today"?Number(this.date.slice(0,4)):null;
    const seq=++this.req;
    try{
      const payload={type:"elwa_ueberschuss/archive"};
      if(year&&year>=2000&&year<=2199)payload.year=year;
      const data=await this.h.callWS(payload);
      if(seq!==this.req)return;
      this.cache=data;
      if(!this.date||this.mode==="today")this.date=data.today;
      this.prior=null;
      this.priorStatus="";
      const periods=calendarRanges(this.mode,this.date,data.today);
      const priorYear=periods?Number(periods[1].start.slice(0,4)):null;
      const available=priorYear!==null&&priorYear>=LIMIT[0]&&priorYear<=LIMIT[1]
        &&(!Array.isArray(data.years)||data.years.includes(priorYear));
      if(this.compare&&available){
        this.priorStatus="loading";
        this.render();
        try{
          const previous=await this.h.callWS({type:"elwa_ueberschuss/archive",year:priorYear});
          if(seq!==this.req)return;
          this.prior=previous;
          this.priorStatus="";
        }catch{
          if(seq!==this.req)return;
          this.priorStatus="error";
        }
      }
      this.render();
    }catch{
      if(seq!==this.req)return;
      this.$("#coverage").textContent="Archiv nicht erreichbar. Für die Abfrage ist ein HA-Admin-Konto nötig.";
      if(this.compare)this.$("#compare-status").textContent="Archiv konnte nicht geladen werden.";
    }
  }
  renderComparison(data,periods,meta,show){
    const sec=this.$("#comparison");
    sec.hidden=!this.compare;
    if(!this.compare)return;
    const body=this.$("#compare-body"), message=this.$("#compare-status"), grid=this.$("#compare-grid");
    body.replaceChildren();
    grid.hidden=true;
    if(!periods){
      this.$("#active-period").textContent=this.$("#prior-period").textContent="–";
      this.$("#active-coverage").textContent=this.$("#prior-coverage").textContent="";
      message.textContent="Lade passenden Zeitraum …";
      return;
    }
    const [active,prior]=periods;
    this.$("#active-period").textContent=fmtRange(active);
    this.$("#prior-period").textContent=fmtRange(prior);
    const previous=this.prior&&(this.prior.year===undefined||this.prior.year===Number(prior.start.slice(0,4)))
      ?periodRows(prior,this.prior.days):[];
    const a=coverage(active,data,meta), b=coverage(prior,previous,this.prior);
    const caption=x=>x.count===0?"Keine Archivdaten":x.count+" von "+x.total+" "+(x.total===1?"Tag":"Tagen")+" mit Daten"
      +(x.limits.length?" · "+x.limits.join(", "):"");
    this.$("#active-coverage").textContent=caption(a);
    this.$("#prior-coverage").textContent=this.priorStatus==="loading"?"Lade Vorjahr …":
      this.priorStatus==="error"?"Vorjahr nicht erreichbar":caption(b);
    const info=[];
    if(this.priorStatus==="error")info.push("Das Vorjahr konnte nicht geladen werden.");
    else if(this.priorStatus!=="loading"&&(!a.count||!b.count))info.push("Kein vollständiger Vergleich: Es fehlen Archivdaten.");
    if(active.open)info.push("Heute ist noch nicht abgeschlossen; das Vorjahr kann den ganzen Vergleichstag enthalten.");
    if(active.end.endsWith("-02-29")&&prior.end.endsWith("-02-28"))
      info.push("Den 29. Februar gibt es im Vorjahr nicht; der Vergleich endet dort am 28. Februar.");
    if(a.count&&b.count&&(!a.complete||!b.complete))info.push("Teilwerte sind Summen der vorhandenen Messungen. Differenzen nur bei vollständiger Abdeckung.");
    if(this.priorStatus!=="loading"&&(data.some(d=>d.unpriced>0)||previous.some(d=>d.unpriced>0)))
      info.push("Netzkosten enthalten nur Verbrauch mit bekanntem damaligem Tarif.");
    message.textContent=info.join(" ");
    const compareRows=[["cost","Netzkosten"],...rows];
    for(const [key,name] of compareRows){
      const metricKey=key==="cost"?"import":key;
      if(!show.includes(metricKey)&&![...data,...previous].some(d=>num(d.energy?.[metricKey])))continue;
      if(!data.length&&!previous.length)continue;
      const x=summarize(data,key,a), y=summarize(previous,key,b);
      if(!num(x.amount)&&!num(y.amount))continue;
      const display=key==="cost"?v=>cost.format(v):kwh;
      const tr=document.createElement("tr"), th=document.createElement("th");
      th.scope="row";th.textContent=name;tr.append(th);
      for(const value of [x,y]){
        const td=document.createElement("td");
        td.textContent=num(value.amount)?display(value.amount):"–";
        if(value.incomplete&&num(value.amount)){
          const tag=document.createElement("small");
          tag.textContent="Teilwert";td.append(tag);
        }
        tr.append(td);
      }
      const diff=document.createElement("td");
      if(!x.incomplete&&!y.incomplete&&num(x.amount)&&num(y.amount)){
        const delta=x.amount-y.amount;
        diff.textContent=key==="cost"?signedCost.format(delta):signedEnergy.format(delta)+" kWh";
      }else diff.textContent="–";
      tr.append(diff);
      body.append(tr);
    }
    grid.hidden=body.children.length===0;
  }
  render(){
    for(const b of this.shadowRoot.querySelectorAll("[data-mode]"))
      b.setAttribute("aria-pressed",String(b.dataset.mode===this.mode));
    if(this.date)this.$("#date").value=this.date;
    this.$("#compare-toggle").setAttribute("aria-pressed",String(this.compare));
    const a=this.cache;
    if(!a){this.renderComparison([],null,null,[]);return;}
    const key=this.mode==="month"?this.date.slice(0,7):this.mode==="year"?this.date.slice(0,4):this.mode==="today"?a.today:this.date;
    const periods=calendarRanges(this.mode,this.date,a.today);
    const data=periods?periodRows(periods[0],a.days):[];
    const show=Array.isArray(a.sources)?a.sources:[];
    this.renderComparison(data,periods,a,show);
    const current=this.$("#rate");current.textContent="Aktueller Tarif: "+rate(a.rate);
    const metrics=this.$("#metrics");metrics.replaceChildren();
    this.$("#detail").hidden=true;this.$("#notice").hidden=true;
    const covered=this.$("#coverage");
    if(!a.enabled){
      covered.textContent="Archiv pausiert oder noch nicht eingerichtet. In den Integrationsoptionen aktivieren.";
      if(!data.length)return;
    }else if(!data.length){
      covered.textContent="Für "+key+" sind noch keine Zählerdifferenzen gespeichert.";
      return;
    }else{
      covered.textContent=key+" · "+data.length+" "+(data.length===1?"Tag":"Tage")+" mit Archivdaten";
      if(a.started&&key.startsWith(a.started.slice(0,key.length)))covered.textContent+=" · Beginn des Archivs liegt im Zeitraum";
    }
    const add=(name,value,measured=false)=>{
      const e=document.createElement("div"),k=document.createElement("span"),v=document.createElement("b");
      e.className="tile"+(measured?" cost":"");k.textContent=name;v.textContent=value;e.append(k,v);metrics.append(e);
    };
    const total=calc(data,"cost"),unpriced=calc(data,"unpriced"),est=calc(data,"estimated"),gaps=calc(data,"gaps");
    const imports=data.reduce((s,x)=>s+(x.energy?.import||0),0);
    if(show.includes("import")||data.some(x=>num(x.energy?.import))){
      const rated=data.some(d=>Object.keys(d.tariffs||{}).length>0);
      add("Netzkosten",rated||data.some(x=>x.energy?.import===0)&&imports===0?cost.format(total):"–",true);
      add("Ø Preis · bewerteter Bezug",rated&&imports>unpriced?rate(total/(imports-unpriced)):"–");
    }
    for(const [k,label] of rows){
      const meters=data.map(d=>d.energy?.[k]).filter(num);
      if(meters.length||show.includes(k))add(label,meters.length?kwh(meters.reduce((s,x)=>s+x,0)):"–");
    }
    if(unpriced||est||gaps){
      const p=this.$("#notice");p.hidden=false;
      p.textContent=[unpriced?kwh(unpriced)+" ohne gültigen Tarif, nicht in den Kosten":null,
        est?kwh(est)+" am Tarif- oder Tageswechsel zeitlich geschätzt":null,
        gaps?"Zählerlücken oder Rücksetzungen: "+gaps:null].filter(Boolean).join(" · ");
    }
    this.$("#detail").hidden=false;
    const head=this.$("#head"),body=this.$("#body");head.replaceChildren();body.replaceChildren();
    const tableRow=(el,values,tag)=>{
      for(const value of values){const td=document.createElement(tag);td.textContent=value;el.append(td);}
    };
    if(this.mode==="today"||this.mode==="day"){
      this.$("#detail-head").textContent="Netzbezug nach Tarif";
      tableRow(head,["Tarif","Bezug","Arbeitskosten"],"th");
      for(const [p,w] of Object.entries(data[0]?.tariffs||{}).sort((a,b)=>a[0]-b[0])){
        const tr=document.createElement("tr");tableRow(tr,[rate(Number(p)),kwh(w),cost.format(Number(p)*w)],"td");body.append(tr);
      }
      if(unpriced||!body.children.length){
        const tr=document.createElement("tr");
        tableRow(tr,[unpriced?"Tarif fehlt":"Keine Preissätze",unpriced?kwh(unpriced):"–","–"],"td");body.append(tr);
      }
    }else{
      this.$("#detail-head").textContent="Tageswerte";
      tableRow(head,["Datum","Bezug","Einspeisung","ELWA","Netzkosten"],"th");
      for(const d of [...data].reverse()){
        const tr=document.createElement("tr");
        tableRow(tr,[d.day,kwh(d.energy?.import),kwh(d.energy?.export),kwh(d.energy?.heater),
          Object.keys(d.tariffs||{}).length?cost.format(d.cost)+(d.unpriced?" *":""):"–"],"td");body.append(tr);
      }
    }
  }
}
if(!customElements.get("elwa-archiv"))customElements.define("elwa-archiv",ElwaArchiv);
window.customCards=window.customCards||[];
if(!window.customCards.some(card=>card.type==="elwa-archiv"))
  window.customCards.push({type:"elwa-archiv",name:"ELWA Energiearchiv",description:"Energie und damals geltende Tarifkosten nach Zeitraum."});
})();
