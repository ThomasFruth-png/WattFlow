/* Own HA view. Only user-confirmed HA services; no direct device writes. */
(() => {
"use strict";
const W=new Intl.NumberFormat("de-DE",{maximumFractionDigits:0});
const D=new Intl.NumberFormat("de-DE",{maximumFractionDigits:1});
const KWH=new Intl.NumberFormat("de-DE",{minimumFractionDigits:2,maximumFractionDigits:2});
const ENERGY_TILES=[
  ["energy_import","Netzbezug","Netz → Haus","import"],
  ["energy_export","Einspeisung","Haus → Netz","export"],
  ["energy_heater","ELWA-Verbrauch","Warmwasser","heater"],
  ["energy_pv","PV-Erzeugung","solar erzeugt","pv"],
  ["energy_house","Hausverbrauch","gesamt gemessen","house"],
  ["energy_battery_charge","Akku geladen","alle Akkus","charge"],
  ["energy_battery_discharge","Akku entladen","alle Akkus","discharge"],
];
const ENERGY_FACTORS=new Map([["Wh",0.001],["kWh",1],["MWh",1000]]);
function energyKWh(state) {
  if(typeof state?.state!=="string" || !state.state.trim()) return null;
  const factor=ENERGY_FACTORS.get(state.attributes?.unit_of_measurement);
  const energy=Number(state.state)*factor;
  return Number.isFinite(energy) && energy>=0?energy:null;
}
const eid=/^sensor\.[a-z0-9_]+$/;
const watts=n=>n===null?"–":W.format(n)+" W";
const signW=n=>n===null?"–":n>0?"+"+watts(n):n<0?"−"+watts(-n):"0 W";
function value(state, units, age) {
  if (!state || state.attributes?.restored || typeof state.state!=="string" || !state.state.trim()) return null;
  const unit=state.attributes?.unit_of_measurement;
  if (!units.includes(unit)) return null;
  const at=Date.parse(state.last_reported||state.last_updated||"");
  if (Number.isFinite(at) && Date.now()-at>age*1000) return null;
  const n=Number(state.state);
  return Number.isFinite(n)? n*(unit==="kW"?1000:1):null;
}
const ART=`
<svg viewBox="24 4 136 151" class="pack-art" aria-hidden="true">
<defs>
<linearGradient id="pack-front" x1="0%" y1="0%" x2="95%" y2="100%"><stop stop-color="#343c44"/><stop offset=".43" stop-color="#171e25"/><stop offset="1" stop-color="#0c1218"/></linearGradient>
<linearGradient id="pack-alloy" x1="0%" y1="5%" x2="92%" y2="95%"><stop stop-color="#424a52"/><stop offset=".37" stop-color="#5a626b"/><stop offset=".7" stop-color="#899099"/><stop offset="1" stop-color="#4a535b"/></linearGradient>
<linearGradient id="pack-edge" x1="0%" y1="0%" x2="100%" y2="0%"><stop stop-color="#414d57"/><stop offset=".6" stop-color="#1b262f"/><stop offset="1" stop-color="#111a24"/></linearGradient>
<pattern id="pack-brush" width="2.4" height="3" patternUnits="userSpaceOnUse"><path d="M.8 0v3" stroke="#fff" stroke-opacity=".13" stroke-width=".34"/></pattern>
</defs>
<ellipse cx="92" cy="145" rx="62" ry="7" fill="#060b10" opacity=".8"/>
<path d="M44 132v9q0 3 4 3h7q4 0 4-3v-8m58-1v9q0 3 4 3h7q4 0 4-3v-10" fill="#161d24" stroke="#485762" stroke-width="1"/>
<path d="M36 19 52 11h81q7 0 11 5l8 9v100q0 9-9 10l-18 4z" fill="url(#pack-edge)" stroke="#58646e" stroke-width="1"/>
<path d="M112 20 135 14l14 11-21 7z" fill="#52606a" opacity=".76"/>
<rect x="34" y="18" width="99" height="118" rx="10" fill="url(#pack-front)" stroke="#71808b" stroke-width="1.1"/>
<path class="v2-only" d="M35 88 132 105v20q0 10-10 10H44q-9 0-9-10z" fill="url(#pack-alloy)"/>
<path class="v2-only" d="M35 88 132 105v20q0 10-10 10H44q-9 0-9-10z" fill="url(#pack-brush)" opacity=".55"/>
<path class="v2-only" d="M36 89 131 105" stroke="#a1aeb5" stroke-width="1" opacity=".5"/>
<path d="M40 23q-4 3-4 8v92q0 8 7 11" stroke="#b8c2c8" opacity=".36" fill="none" stroke-width="1.35"/>
<path d="M45 20h71q8 0 12 4" stroke="#99aab3" opacity=".48" fill="none"/>
<rect x="68" y="29" width="36" height="13" rx="6.5" fill="#111a21" stroke="#6b7881" stroke-width=".6"/>
<path d="M77 36h5m2 0h5m2 0h5" stroke="#8ba8b5" opacity=".56" stroke-width="1" stroke-linecap="round"/>
<circle class="pack-led" cx="98" cy="35.5" r="1.9" fill="#86e4c8"/>
<text class="v2-only" x="83" y="122" text-anchor="middle" fill="#e1cf9c" font-family="system-ui,sans-serif" font-size="7.5" font-weight="800" letter-spacing=".9">MARSTEK</text>
<path d="M142 38v23m3-22v19" stroke="#6b7981" opacity=".36" stroke-width="1"/>
</svg>`;
const SOLAR='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.6"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
const HOUSE='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m3.3 10.7 8.7-7.4 8.7 7.4v8.4a1.6 1.6 0 0 1-1.6 1.6H4.9a1.6 1.6 0 0 1-1.6-1.6z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="m12.9 9.2-3.1 4h3.1l-1.4 3.2" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/></svg>';
const GRID='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 22 10 4h4l4 18m-9-14H5m10 0h4m-11 5H3m13 0h5M9 10l7 6m-1-6-7 6m0 1 9 4m-1-4-9 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const BAT_ICON='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="6" y="5" width="12" height="16" rx="2" stroke="currentColor" stroke-width="1.7"/><path d="M10 5V3h4v2m-5 8h6m-3-3v6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>';
const PACK_FLOW='<span class="pack-flow" aria-hidden="true"><span class="pack-flow-icon">'+HOUSE+'</span><span class="pack-flow-line"><i class="pack-flow-particle"></i><i class="pack-flow-particle second"></i></span><span class="pack-flow-icon">'+BAT_ICON+'</span></span>';
const PACK_ROWS=[
  ["internal_temperature","Akkutemperatur","temp"],["battery_status","OmniBattery-Status","text"],
  ["operating_mode","Betriebsmodus","text"],["battery_manual_mode","Handbetrieb","switch"],
  ["stored_energy","Gespeichert","energy"],["battery_total_energy","Kapazität","energy"],
  ["total_daily_charging_energy","Heute geladen","energy"],["total_daily_discharging_energy","Heute entladen","energy"],
];
const PACK_DIAGNOSTICS=[
  ["battery_soh","Akkugesundheit","pct"],["battery_voltage","Akkuspannung","volt"],["battery_cycle_count","Ladezyklen","int"],
  ["min_cell_voltage","Kleinste Zellspannung","cell"],["max_cell_voltage","Größte Zellspannung","cell"],
  ["alarm_status","Alarmstatus","text"],
];
const CELL=new Intl.NumberFormat("de-DE",{minimumFractionDigits:3,maximumFractionDigits:3});
function packMetric(state,kind) {
  if(!state || state.attributes?.restored || typeof state.state!=="string" || !state.state.trim() ||
     ["unknown","unavailable","none"].includes(state.state.toLowerCase()))return "–";
  const at=Date.parse(state.last_reported||state.last_updated||"");
  if(Number.isFinite(at)&&Date.now()-at>(kind==="energy"?7200:900)*1000)return "–";
  const n=Number(state.state), unit=state.attributes?.unit_of_measurement;
  if(kind==="text"){
    const labels={charging:"Lädt",discharging:"Entlädt",idle:"Leerlauf",standby:"Standby",auto:"Automatik",automatic:"Automatik",manual:"Manuell",normal:"Normal",warning:"Warnung",fault:"Störung",ok:"OK"};
    return labels[state.state.toLowerCase()]||state.state.slice(0,82);
  }
  if(kind==="switch")return state.state==="on"?"An":state.state==="off"?"Aus":"–";
  if(!Number.isFinite(n))return "–";
  if(kind==="energy"){
    const e=energyKWh(state);
    return e===null?"–":KWH.format(e)+" kWh";
  }
  if(kind==="temp")return unit==="°C"&&n>=-50&&n<=130?D.format(n)+" °C":"–";
  if(kind==="pct")return unit==="%"&&n>=0&&n<=100?D.format(n)+" %":"–";
  if(kind==="int")return n>=0&&(!unit||unit==="cycles"||unit==="Zyklen")?W.format(n):"–";
  const v=unit==="V"?n:unit==="mV"?n/1000:NaN;
  return Number.isFinite(v)&&v>=0?(kind==="cell"?CELL.format(v):D.format(v))+" V":"–";
}
function packMarkup(suffix,withHint) {
  return '<span class="pack-head"><span class="pack-title"></span><span class="pack-soc"></span></span>'+
    ART.replace(/pack-(front|alloy|edge|brush)/g,m=>m+'-'+suffix)+PACK_FLOW+
    '<span class="pack-power"></span><span class="pack-state"></span>'+
    (withHint?'<span class="pack-tap">Akku öffnen ›</span>':'');
}
function energyMarkup(rows) {
  return rows.map(([key,label,_,tone])=>
    `<div class="daily-tile" id="${key}" data-tone="${tone}" hidden><dt>${label}</dt><dd><strong>–</strong><small class="daily-unit">kWh</small><span class="daily-hint"></span></dd></div>`).join("");
}

function elwaRunNotice(a,grid,actual,proposed,formatW,ready) {
  const reason=typeof a.reason==="string"?a.reason.split(" | ",1)[0].slice(0,200):"";
  if(a.stop_status==="ownership_lost"){
    return {kind:"fault",title:"Steuerung aus · Altregler prüfen",detail:"Die neue Steuerung sendet nichts, weil der alte Regler nicht sicher aus ist."};
  }
  if(a.stop_status==="unconfirmed"){
    return {kind:"fault",title:"Stopp nicht bestätigt",detail:"Bitte den Heizstab prüfen. Bei Verbindungsverlust muss der Geräte-Timeout übernehmen."};
  }
  if(a.fault===true) {
    return {kind:"fault",title:"Störung · Steuerung aus",detail:reason||"Die Regelung wurde gestoppt. Prüfe den Istwert und die Geräteverbindung."};
  }
  if(!Number.isFinite(grid) || grid>=0 || actual>15)return null;
  const title="Einspeisung "+formatW(-grid)+" · ELWA "+(actual===null?"nicht beurteilbar":"heizt nicht");
  if(actual===null)return {kind:"wait",title,detail:"Die gemessene Istleistung fehlt oder ist veraltet."};
  const active=a.mode==="active"||a.mode==="manual";
  if(!active)return {kind:"wait",title,detail:a.mode==="shadow"?
    (/ausgeschaltet|manuelle laufzeit abgelaufen|manueller betrieb beendet/i.test(reason)?reason+". Die Vorschau sendet keine Heizbefehle.":"Die neue Steuerung ist aus. Die Vorschau sendet keine Heizbefehle."):"Der Modus der ELWA-Steuerung ist nicht verfügbar."};
  if(ready?.state==="off"&&!ready.attributes?.restored){
    const name=typeof ready.attributes?.friendly_name==="string"?ready.attributes.friendly_name.slice(0,65):"Heizfreigabe";
    return {kind:"wait",title,detail:"Die Freigabe „"+name+"“ ist aus."};
  }
  if(Number.isFinite(proposed)&&proposed>0){
    return {kind:"wait",title,detail:formatW(proposed)+" sind vorgegeben, aber die ELWA zeigt noch keine Heizleistung. "+
      (reason && /warte|sperr|freigabe|temperatur|timer/i.test(reason)?reason:"Das Gerät meldet keinen eindeutigen Grund.")};
  }
  let detail=reason;
  if(/startüberschuss wird bestätigt/i.test(reason))detail="Wartet, bis der Startüberschuss stabil ist.";
  if(/wiederanlaufpause/i.test(reason))detail="Wiederanlaufpause nach dem letzten Stopp.";
  if(/kein ausreichender freier überschuss|überschuss reicht nicht/i.test(reason)&&Number.isFinite(a.start_export_w)){
    detail="Nach Akkuvorrang und Reserve reicht der freie Überschuss noch nicht. Startschwelle: "+formatW(a.start_export_w)+".";
  }
  if(!detail || /^(Test|Sollwert stabil)$/.test(detail))detail="Die Regelung gibt aktuell 0 W vor. Ein genauerer Grund ist nicht verfügbar.";
  return {kind:"wait",title,detail};
}
class ElwaEnergieSeite extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.shadowRoot.innerHTML=`
<style>
:host{display:block;color:#e8f4f4;font:14px/1.35 system-ui,sans-serif;--bg:#0e171c;--panel:#17252d;--stroke:#30434d;--muted:#a9c0c9;--mint:#91dbc2;--solar:#ffd089;--grid:#c9b9ff;--heat:#ffaf7c}
*{box-sizing:border-box}
ha-card{display:block;background:radial-gradient(ellipse at 9% -14%,#203a40 0,transparent 52%),var(--bg);border:1px solid #273b43;border-radius:22px;box-shadow:none;color:inherit;overflow:hidden}
main{width:min(1120px,100%);margin:auto;padding:clamp(16px,3.8vw,33px)}h1,h2,h3,p{margin:0}
small,.small{color:var(--muted)}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.kicker,.subcap{letter-spacing:.15em;font-size:10px;font-weight:760;color:#a7ccc6;text-transform:uppercase}
h1{font-size:clamp(25px,4.4vw,47px);line-height:1.04;letter-spacing:-.043em;margin-top:5px;max-width:18ch}
.badge{color:#c0e8d9;border:1px solid #3b5d58;background:#203737;border-radius:999px;padding:7px 10px;display:inline-flex;align-items:center;gap:6px;white-space:nowrap;font-size:10px;font-weight:760;letter-spacing:.055em}
.badge i,.point{display:inline-block;width:7px;height:7px;background:var(--mint);border-radius:50%;flex:none}
.status{margin-top:16px;padding:11px 12px 11px 14px;display:flex;gap:9px;align-items:center;border:1px solid #39524f;border-radius:12px;background:#1a2c2d}
.status[data-kind=down]{border-color:#6a5142;background:#332922}.status[data-kind=down] .point{background:var(--heat)}
.status[data-kind=wait] .point{background:var(--solar)}
#headline{font-weight:770;white-space:nowrap;font-size:13px}#why{font-size:11px;color:#c0d0d1;overflow-wrap:anywhere}
.panel{background:linear-gradient(160deg,#1b2b34,#142229);border:1px solid var(--stroke);border-radius:18px;padding:clamp(12px,2.1vw,19px);min-width:0}
.head{display:flex;align-items:flex-start;justify-content:space-between;gap:7px}
.head h2{font-size:17px;font-weight:750;letter-spacing:-.02em}
.bus-panel{margin-top:13px;padding-block:12px 13px}.bus-panel .head{margin-bottom:9px}
.bus{display:grid;grid-template-columns:minmax(0,1fr) clamp(17px,8%,55px) minmax(0,1fr) clamp(17px,8%,55px) minmax(0,1fr);align-items:center;gap:4px;max-width:680px;margin:auto}
.node{min-width:0;background:#233740;border-radius:11px;padding:6px 6px 7px;text-align:center;min-height:78px;border:1px solid #345160}
.node .icon{height:20px;display:grid;place-items:center;margin-bottom:3px}.node svg{width:20px;height:20px}
.node b,.node strong,.node small{display:block;white-space:nowrap}.node b{color:#d8e7eb;font-size:10px}
.node strong{font-size:15px;margin-top:1px;font-variant-numeric:tabular-nums;letter-spacing:-.03em}
.node small{font-size:9px;margin-top:1px}
.pv-node .icon{color:var(--solar)}.grid-node .icon{color:var(--grid)}.house-node .icon{color:#9edce4}.house-node{background:#234451}
.house-node strong{color:#c4e6ed}
.wire{display:block;height:2px;color:#587987;background:currentColor;position:relative;min-width:10px;border-radius:2px}
.wire.active{color:var(--signal,var(--mint))}.wire.active:after{position:absolute;content:"";right:0;top:-2px;border-top:2px solid currentColor;border-right:2px solid currentColor;transform:rotate(45deg);width:5px;height:5px}
.wire.active.reverse:after{right:auto;left:0;transform:rotate(-135deg)}
.pulse-label{font-size:10px;color:var(--muted);text-align:center;line-height:1.25;margin-top:5px}
.link{min-width:0;margin-top:5px}.link[data-kind=solar]{--signal:var(--solar)}.link[data-kind=grid]{--signal:var(--grid)}
.link .wire.active:before{content:"";position:absolute;top:-1px;width:4px;height:4px;left:0;border-radius:50%;background:currentColor;box-shadow:0 0 4px currentColor;animation:ac-flow 1.4s linear infinite}
.link .wire.active.reverse:before{animation-direction:reverse}
@keyframes ac-flow{from{left:0;opacity:.5}to{left:calc(100% - 4px);opacity:1}}
.daily{margin-top:13px;padding-block:12px 13px}
.daily .head{margin-bottom:8px;align-items:center}
.daily-clock{font-size:10px;white-space:nowrap;color:#c0d0d5;background:#233740;padding:4px 8px;border-radius:20px}
.daily-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(103px,30%),1fr));gap:7px}
.daily-grid[hidden],.daily-empty[hidden],.daily-tile[hidden]{display:none}
.daily-secondary{margin-top:7px;grid-template-columns:repeat(auto-fit,minmax(min(112px,48%),1fr))}
.daily-tile{--daily-color:#a9c7d4;min-width:0;padding:7px 8px 7px 9px;border:1px solid #37505b;border-radius:9px;background:#1a303a}
.daily-primary .daily-tile{border-top:2px solid var(--daily-color)}
.daily-tile[data-tone=import]{--daily-color:#c9b9ff}.daily-tile[data-tone=export]{--daily-color:#91dbc2}
.daily-tile[data-tone=heater],.daily-tile[data-tone=discharge]{--daily-color:#ffbf91}
.daily-tile[data-tone=pv]{--daily-color:#ffd089}.daily-tile[data-tone=charge]{--daily-color:#91dbc2}
.daily-tile dt{font-size:11px;line-height:1.2;color:#deeaeb;font-weight:720;overflow-wrap:anywhere}
.daily-tile dd{margin:2px 0 0;color:var(--daily-color);font-variant-numeric:tabular-nums;line-height:1.2}
.daily-tile dd strong{font-size:18px;letter-spacing:-.03em}.daily-secondary dd strong{font-size:15px}
.daily-tile small{font-size:9px}.daily-unit{margin-left:3px}
.daily-hint,.daily-empty{font-size:10px;line-height:1.3;color:var(--muted)}
.daily-hint{display:block;margin-top:3px}.daily-empty{padding:1px 0 0}
.stage{display:grid;grid-template-columns:minmax(0,.95fr) minmax(0,1.25fr);gap:13px;align-items:start;margin-top:13px}
.thermal{--heat:0;--hot:#ff9a54;background:radial-gradient(ellipse at 65% 58%,#342b29,#192c35 59%);min-height:250px}
.thermal .rod{display:block;width:100%;max-width:382px;margin:3px auto 0;height:auto;overflow:visible}
.rod-glow{opacity:var(--heat);transition:opacity .55s;filter:drop-shadow(0 0 6px var(--hot));stroke:var(--hot)}
.rod-glow.core{stroke:#fff1b6;opacity:calc(var(--heat)*var(--heat))}
#bubbles{opacity:calc(var(--heat)*.95);transition:opacity .28s}
.bubble-rise{visibility:hidden;transform-box:fill-box;transform-origin:center}
.thermal[data-heating=true] .bubble-rise{visibility:visible;animation:rise-water var(--dur,3.8s) linear infinite;animation-delay:var(--delay,0s)}
@keyframes rise-water{0%{transform:translate(0,0) scale(.5);opacity:0}18%{opacity:.92}75%{opacity:.64}100%{transform:translate(var(--drift,5px),-88px) scale(1.05);opacity:0}}
.nobreak{white-space:nowrap}.tag{border-radius:999px;font-size:9px;letter-spacing:.05em;padding:4px 7px;border:1px solid #456068;color:#bee6e4;font-weight:700;white-space:nowrap}
.thermal[data-heating=true] .tag{background:#423227;border-color:#805a40;color:#ffd2af}
.thermal-foot{display:flex;align-items:center;justify-content:space-between;gap:9px;border-top:1px solid #41545b;padding-top:7px;margin-top:3px}
.thermal-foot strong{color:#ace6f6;font-size:18px;white-space:nowrap;letter-spacing:-.03em}
.thermal-foot small{font-size:10px}
.devices{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,48%),1fr));gap:7px;margin-top:9px}
.pack{position:relative;min-width:0;border:1px solid #314953;border-radius:13px;background:radial-gradient(ellipse at 48% 32%,#2c3d46,#15242c 54%);padding:7px 8px 8px}
.pack-head{display:flex;justify-content:space-between;gap:2px;align-items:flex-start;min-height:18px}
.pack-title{display:inline-block;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:11px;font-weight:760}
.pack-soc{color:var(--mint);font-size:12px;font-weight:800;white-space:nowrap}
.pack-art{display:block;width:100%;max-width:139px;height:auto;margin:-1px auto -5px;overflow:visible}
.pack[data-style=generic] .v2-only{display:none}.pack[data-dir=idle] .pack-led,.pack[data-dir=unknown] .pack-led{opacity:.27}
.pack[data-dir=out] .pack-led{fill:#ffbc83}.pack[data-dir=in] .pack-led,.pack[data-dir=out] .pack-led{animation:pack-led 2.8s ease-in-out infinite}
@keyframes pack-led{50%{opacity:.52}}
.pack-state{font-size:10px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pack-power{font-size:16px;color:#e7f2ef;font-weight:760;letter-spacing:-.025em;font-variant-numeric:tabular-nums;white-space:nowrap}
.pack[data-dir=in] .pack-power{color:var(--mint)}.pack[data-dir=out] .pack-power{color:#ffc795}
.under{margin-top:8px;font-size:10px;color:var(--muted);overflow-wrap:anywhere}
details{margin-top:12px;border:1px solid var(--stroke);border-radius:11px;background:#17262e}
summary{font-size:12px;font-weight:750;cursor:pointer;padding:9px 11px;display:list-item}
.details-body{color:#c0d3da;padding:0 12px 9px;display:grid;grid-template-columns:repeat(auto-fit,minmax(115px,1fr));gap:7px;font-size:11px}
.details-body b{color:#e5f1f3;display:block;margin-bottom:3px}
@media (max-width:630px){.stage{grid-template-columns:1fr;gap:9px;margin-top:10px}.panel{padding:10px 11px}.status{gap:7px;flex-wrap:wrap;margin-top:12px}.status #why{width:100%;padding-left:14px}.top .badge{margin-top:3px}.thermal .rod{max-width:318px}.thermal{min-height:0}.pack-art{max-width:123px}.bus-panel{margin-top:10px}.pack{padding-inline:7px}}
@media (max-width:380px){.daily-grid{gap:5px}.daily-tile{padding-inline:6px}.daily-tile dt{font-size:10px}.daily-tile dd strong{font-size:15px}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}

.rod-action{display:block;width:100%;margin:0;padding:0 6px 6px;border:1px solid transparent;border-radius:12px;background:none;color:inherit;font:inherit;cursor:pointer}
.rod-action:hover,.rod-action:focus-visible{border-color:#76aca9;background:#15282e;outline:none}
.rod-hint{display:flex;align-items:center;justify-content:center;gap:8px;flex-wrap:wrap;font-size:11px;color:#bfd0d4}
.rod-hint span:first-child{color:#def0f2;font-weight:650}
.rod-hint span+span::before{content:"·";padding-right:7px;color:#8da8af}
.rod-led .lens{fill:#738693}.rod-led[data-state=heating] .lens{fill:#79ffa3;filter:drop-shadow(0 0 3px #79ffa3)}
.rod-led[data-state=waiting] .lens{fill:#ffd268;filter:drop-shadow(0 0 3px #ffd268)}
.rod-led[data-state=fault] .lens{fill:#ff797d;filter:drop-shadow(0 0 3px #ff797d)}
[hidden]{display:none!important}
.device-view{font:14px/1.45 system-ui;color:#e8f4f3}
.device-view button:not(.rod-action){background:#203a43;border:1px solid #486672;color:#f0f9f8;min-height:44px;border-radius:10px;padding:8px 13px;font:inherit;font-weight:650;cursor:pointer}
.device-view button:disabled{opacity:.55;cursor:not-allowed}
.device-view button:focus-visible,.device-view input:focus-visible{outline:2px solid #9de7ca;outline-offset:3px}
#detail-close{margin-bottom:13px;background:#172a33}
.device-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 15px}
.device-head h2{font-size:clamp(24px,4vw,36px);line-height:1.13;letter-spacing:-.03em}
.device-kicker{display:block;color:#a6c1ca;font-size:10px;font-weight:750;letter-spacing:.13em;text-transform:uppercase}
.device-mode{display:flex;align-items:center;gap:7px;min-height:30px;padding:5px 10px;border:1px solid #4d606b;border-radius:20px;background:#21323b;color:#d9e8ed;font-size:12px;font-weight:750}
.device-mode i{width:7px;height:7px;border-radius:50%;background:currentColor}
.device-mode[data-mode=active]{color:#a7ead1;border-color:#487e72;background:#193830}
.device-mode[data-mode=manual]{color:#ffd39e;border-color:#896341;background:#3d2c20}
.device-mode[data-mode=fault]{color:#ffb1b2;border-color:#925458;background:#41282d}
.device-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:13px;align-items:start}
.device-grid>*{min-width:0}
.device-controls{display:grid;gap:9px}
.device-block{background:#172a33;border:1px solid #384e59;border-radius:13px;padding:clamp(11px,3vw,17px)}
.device-block h3{margin:0;font-size:16px}
.device-block p{margin:5px 0 0;color:#c2d6dc;font-size:13px;overflow-wrap:anywhere}
.device-auto{display:flex;justify-content:space-between;align-items:center;gap:7px;flex-wrap:wrap}
#detail-auto-state{font-size:12px;color:#d8e6e9}
#detail-auto[data-active=true] #detail-auto-state{color:#a7ead1;font-weight:700}
.manual-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:12px}
.manual-fields label{min-width:0;font-weight:650}
.device-view input{box-sizing:border-box;width:100%;min-width:0;margin:5px 0 2px;padding:8px 9px;min-height:43px;border:1px solid #5b7c87;border-radius:8px;background:#0d1d24;color:#edf4fa;font:inherit;font-size:16px}
.manual-fields small{display:block}
.device-view #manual-start{background:#2b5b54;width:100%;margin-top:11px}
.device-view #manual-stop{background:#513b2c;border-color:#90634a;width:100%;margin-top:11px}
.device-view #manual-result:not(:empty){border-left:3px solid #f4bc6b;padding-left:9px;margin:9px 0 0;color:#ffe9ce}
.device-view #rod-open{opacity:1;cursor:default;border-color:transparent;background:none}
.device-view #rod-action-label{display:none}
.device-view .thermal .head h2{display:none}
@media (max-width:660px){.device-grid{grid-template-columns:1fr;gap:9px}.device-head{margin-bottom:11px}}
/* ELWA and storage share one grid track and the same visual height. */
.stage{--stage-art:clamp(152px,18vw,208px);grid-template-columns:repeat(2,minmax(0,1fr));align-items:stretch}
.stage>.panel{display:grid;grid-template-rows:auto 1fr auto;min-height:0}
.stage .rod-action{align-self:center}
.stage .thermal .rod{height:var(--stage-art);max-width:100%;margin:0 auto}
.stage .devices:empty{min-height:var(--stage-art)}
.pack{display:block;width:100%;font:inherit;text-align:left;color:inherit;--flow-color:#668895;--flow-time:1.55s}
button.pack{cursor:pointer;min-height:44px}
button.pack:hover,button.pack:focus-visible{border-color:#81bdbe;background:#243a42;outline:2px solid #97caca;outline-offset:1px}
.pack .pack-art{height:var(--stage-art,208px);width:100%;max-width:100%;margin:0 auto}
.pack-power,.pack-state,.pack-tap{display:block;text-align:center}
.pack-state{font-size:11px}.pack-tap{font-size:10px;font-weight:700;color:#abd0d3;margin-top:3px}
.pack[data-dir=in]{--flow-color:#91dbc2}
.pack[data-dir=out]{--flow-color:#ffc795}
.pack-flow{display:grid;grid-template-columns:16px minmax(0,1fr) 16px;align-items:center;gap:7px;max-width:143px;margin:0 auto 4px;color:var(--flow-color)}
.pack-flow-icon,.pack-flow-icon svg{display:block;width:16px;height:16px}
.pack-flow-line{display:block;height:2px;position:relative;background:currentColor;border-radius:4px;opacity:.48;min-width:0}
.pack-flow-particle{display:none;position:absolute;left:0;top:-2px;width:6px;height:6px;border-radius:50%;background:currentColor;box-shadow:0 0 7px currentColor}
.pack[data-dir=in] .pack-flow-line,.pack[data-dir=out] .pack-flow-line{opacity:.95}
.pack[data-dir=in] .pack-flow-line::after,.pack[data-dir=out] .pack-flow-line::after{content:"";position:absolute;top:-2.5px;right:0;width:5px;height:5px;border-right:2px solid;border-top:2px solid;transform:rotate(45deg)}
.pack[data-dir=out] .pack-flow-line::after{left:0;right:auto;transform:rotate(-135deg)}
.pack[data-dir=in] .pack-flow-particle,.pack[data-dir=out] .pack-flow-particle{display:block;animation:ac-flow var(--flow-time) linear infinite}
.pack[data-dir=out] .pack-flow-particle{animation-direction:reverse}
.pack .pack-flow-particle.second{animation-delay:calc(-1 * var(--flow-time) / 2)}
.pack[data-dir=idle] .pack-flow,.pack[data-dir=unknown] .pack-flow{opacity:.55}
.pack-detail-screen .device-mode[data-mode=in]{color:#a7ead1;border-color:#487e72;background:#193830}
.pack-detail-screen .device-mode[data-mode=out]{color:#ffd39e;border-color:#896341;background:#3d2c20}
#battery-portrait{--stage-art:clamp(185px,24vw,242px);padding:11px 16px 13px}
#battery-portrait .pack-art{max-width:282px}
#battery-portrait .pack-head{align-items:center}
#battery-portrait .pack-title{font-size:12px}
#battery-portrait .pack-soc{font-size:20px}
#battery-portrait .pack-power{font-size:27px}
.pack-detail-screen h3{margin:0 0 7px;font-size:15px}
.pack-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,48%),1fr));gap:7px;margin:0}
.pack-metrics div{min-width:0;background:#172a33;border:1px solid #384e59;border-radius:10px;padding:8px 10px}
.pack-metrics dt{color:#b4cbd0;font-size:11px;font-weight:650;overflow-wrap:anywhere}
.pack-metrics dd{margin:3px 0 0;color:#e8f4f3;font-size:16px;font-weight:750;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.pack-detail-screen details{padding:0 8px 8px}
.pack-detail-screen #battery-source-note{font-size:12px;color:#b5c8cf;margin-top:8px}
@media (max-width:630px){.stage{grid-template-columns:1fr;grid-auto-rows:1fr;--stage-art:clamp(139px,39vw,174px)}.stage>.panel{min-height:calc(var(--stage-art) + 146px)}.stage .pack-art{max-width:none}}

.control-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.device-view .control-toolbar #detail-close{margin-bottom:0}
.device-view .control-toolbar #control-stop{background:#542e28;border-color:#bb776a;color:#fff4ec}
.device-view .control-toolbar #control-stop:disabled{background:#243139;border-color:#4f6169;color:#b1c0c7;opacity:1}
.run-notice{margin:8px 0 11px;padding:10px 12px;border:1px solid #6f5940;border-left:3px solid #f0bf77;border-radius:10px;background:#302a22;color:#ffe9ca;font-size:13px;overflow-wrap:anywhere}
.run-notice[data-kind=fault]{border-color:#94575b;border-left-color:#f29696;background:#3a2729;color:#ffe1e0}
.run-notice strong{display:block;font-size:13px}.run-notice p{margin:3px 0 0}
#control-result:not(:empty),#control-device-state{border-left:3px solid #f4bc6b;padding:5px 8px;margin:0 0 9px;color:#ffe9ce;overflow-wrap:anywhere}
</style>
<ha-card><main><div id="device-overview"><header class="top"><div><div class="kicker">Energie · Haus &amp; Speicher</div><h1>Solarstrom &amp; Warmwasser</h1></div><div class="badge"><i></i> <span id="mode-label">VORSCHAU</span></div></header>
<div id="status" class="status" data-kind="wait"><i class="point"></i><strong id="headline">Messwerte prüfen</strong><span id="why">Warte auf den Vorschau-Sensor</span></div>
<aside id="run-notice" class="run-notice" role="status" hidden><strong id="run-title"></strong><p id="run-reason"></p></aside>
<section class="panel bus-panel" aria-label="Energiefluss"><header class="head"><h2>Energiefluss</h2><small id="telemetry">–</small></header>
<div class="bus"><div class="node pv-node"><div class="icon">${SOLAR}</div><b>PV</b><strong id="pv">–</strong><small>Erzeugung</small></div>
<div class="link" data-kind="solar"><i id="pv-wire" class="wire"></i><div class="pulse-label">Solar</div></div>
<div class="node house-node"><div class="icon">${HOUSE}</div><b>Hausverbrauch</b><strong id="house">–</strong><small id="house-note" title="Geschätzter Hausverbrauch aus PV, Netz, Speicher und gemessener ELWA-Leistung">ohne ELWA</small></div>
<div class="link" data-kind="grid"><i id="grid-wire" class="wire"></i><div class="pulse-label" id="grid-short">–</div></div>
<div class="node grid-node"><div class="icon">${GRID}</div><b>Netz</b><strong id="grid">–</strong><small id="grid-label">–</small></div></div></section>
<section class="panel daily" aria-labelledby="daily-title">
<header class="head"><div><div class="subcap">Energie</div><h2 id="daily-title">Heute</h2></div><span class="daily-clock">Seit 00:00 Uhr</span></header>
<dl id="daily-primary" class="daily-grid daily-primary" style="margin-block:0" hidden>${energyMarkup(ENERGY_TILES.slice(0,3))}</dl>
<dl id="daily-secondary" class="daily-grid daily-secondary" style="margin-bottom:0" hidden>${energyMarkup(ENERGY_TILES.slice(3))}</dl>
<p id="daily-empty" class="daily-empty">Tageszähler kannst du im Einrichtungsassistenten hinzufügen.</p>
</section>
<div class="stage">
<section class="panel thermal" aria-label="ELWA im Warmwasserspeicher"><header class="head"><div><div class="subcap">Warmwasser</div><h2>my-PV AC ELWA 2</h2></div><span class="tag" id="heating-label">–</span></header>
<button type="button" id="rod-open" class="rod-action" aria-label="ELWA öffnen" aria-describedby="rod-state" aria-controls="device-view"><svg class="rod" viewBox="0 0 365 215" role="img" aria-labelledby="rolename" aria-describedby="lcd-power rod-actual lcd-temperature rod-temperature">
<title id="rolename">AC ELWA 2 im Warmwasserspeicher</title>
<defs>
<linearGradient id="sleeve"><stop stop-color="#4f6571"/><stop offset=".23" stop-color="#a4b7bc"/><stop offset=".44" stop-color="#d8e1de"/><stop offset=".74" stop-color="#879da6"/><stop offset="1" stop-color="#3b5563"/></linearGradient>
<linearGradient id="water" x2="0" y2="100%"><stop stop-color="#28536c"/><stop offset="1" stop-color="#123149"/></linearGradient>
<linearGradient id="silver" x2="90%" y2="100%"><stop stop-color="#e2eceb"/><stop offset=".58" stop-color="#aebbc1"/><stop offset="1" stop-color="#728791"/></linearGradient>
<linearGradient id="glass" x2="100%" y2="100%"><stop stop-color="#26343e"/><stop offset=".49" stop-color="#10181e"/><stop offset="1" stop-color="#2c3b44"/></linearGradient>
<linearGradient id="lcd" x2="0" y2="100%"><stop stop-color="#236e98"/><stop offset="1" stop-color="#153950"/></linearGradient>
<clipPath id="window"><rect x="61" y="46" width="157" height="139" rx="33"/></clipPath>
</defs>
<ellipse cx="153" cy="199" rx="116" ry="8" fill="#121d23"/>
<path d="M101 35V17q0-5-5-5H81" fill="none" stroke="#7eaace" stroke-width="8" stroke-linecap="round"/>
<path d="M173 34V15q0-5 5-5h14" fill="none" stroke="#c59884" stroke-width="8" stroke-linecap="round"/>
<rect x="72" y="182" width="19" height="15" rx="4" fill="#6a828c"/>
<rect x="190" y="182" width="19" height="15" rx="4" fill="#5a737f"/>
<rect x="51" y="32" width="178" height="158" rx="42" stroke="#c8d6d9" stroke-width="1.2" fill="url(#sleeve)"/>
<rect x="60" y="44" width="160" height="142" rx="34" fill="#133044" stroke="#7696a2" stroke-width="1.3"/>
<g clip-path="url(#window)">
<path d="M58 67Q91 62 126 67T188 67T224 65V191H57Z" fill="url(#water)"/>
<path d="M57 67Q91 62 126 67T188 67T224 65" fill="none" stroke="#72b3d0" stroke-width="1.2" opacity=".8"/>
<path d="M64 85C100 82 176 91 217 84M65 103c45-5 105 3 151-2" fill="none" stroke="#6cabc5" opacity=".18"/>
<path d="M73 87v71q0 12 9 18" fill="none" stroke="#c9e8ef" stroke-width="2" opacity=".18" stroke-linecap="round"/>
<g id="bubbles" fill="#c6efff" fill-opacity=".09" stroke="#91d8f6" stroke-width="1">
<circle class="bubble-rise" cx="105" cy="139" r="3.3" style="--dur:3.1s;--delay:-1.6s;--drift:-5px"/>
<circle class="bubble-rise" cx="120" cy="144" r="2.4" style="--dur:4.3s;--delay:-2.7s;--drift:7px"/>
<circle class="bubble-rise" cx="136" cy="151" r="4.3" style="--dur:3.8s;--delay:-.5s;--drift:-4px"/>
<circle class="bubble-rise" cx="151" cy="148" r="3.6" style="--dur:4.5s;--delay:-1.8s;--drift:4px"/>
<circle class="bubble-rise" cx="165" cy="149" r="2.2" style="--dur:3.5s;--delay:-2.1s;--drift:-8px"/>
<circle class="bubble-rise" cx="184" cy="151" r="3" style="--dur:3.7s;--delay:-.9s;--drift:4px"/>
<circle class="bubble-rise" cx="200" cy="155" r="2.7" style="--dur:4.1s;--delay:-1.4s;--drift:4px"/>
</g></g>
<text x="140" y="56" text-anchor="middle" fill="#c5e0e6" font-size="7.5" font-weight="700" font-family="system-ui" letter-spacing="1.5">WARMWASSERSPEICHER</text>
<path d="M230 135H108a6 6 0 0 0 0 12h92a6 6 0 0 1 0 12H113a5 5 0 0 0 0 10h117" fill="none" stroke="#102027" stroke-width="9" stroke-linecap="round"/>
<path d="M230 135H108a6 6 0 0 0 0 12h92a6 6 0 0 1 0 12H113a5 5 0 0 0 0 10h117" fill="none" stroke="url(#silver)" stroke-width="6.6" stroke-linecap="round"/>
<path class="rod-glow" d="M205 135H108a6 6 0 0 0 0 12h92a6 6 0 0 1 0 12H113a5 5 0 0 0 0 10h92" fill="none" stroke-width="6" stroke-linecap="round"/>
<path class="rod-glow core" d="M205 135H108a6 6 0 0 0 0 12h92a6 6 0 0 1 0 12H113a5 5 0 0 0 0 10h92" fill="none" stroke-width="1.7" stroke-linecap="round"/>
<path d="M219 139h24v30h-24l-4-7v-16z" fill="#987448" stroke="#cfac78"/>
<path d="M220 141v24m6-24v24m6-24v24" stroke="#d4ae73" stroke-width="1.3"/>
<path d="M302 183v6q0 7 11 7h8q7 0 7 7v4" fill="none" stroke="#0e1a20" stroke-width="4" stroke-linecap="round"/>
<path d="M234 113q4-11 17-11h83l20 12v60q0 13-13 13h-92q-11 0-15-9z" fill="url(#silver)" stroke="#d6e0e5" stroke-width="1"/>
<path d="M334 104l18 11v58q0 10-10 12h-8z" fill="#758793"/>
<path d="M342 120v50m5-48v44" stroke="#bac8cb" stroke-width="1" opacity=".6"/>
<path d="M238 119q2-9 12-10h78q9 0 9 9v54q-2 10-10 10h-79q-8 0-10-8z" fill="url(#glass)" stroke="#384852"/>
<text id="rod-brand" x="287.5" y="118" text-anchor="middle" fill="#e1c47b" font-size="7.1" font-weight="750" font-family="system-ui">my-PV · AC ELWA 2</text>
<g id="rod-led" class="rod-led" data-state="idle" aria-hidden="true"><circle cx="329" cy="116.5" r="3.3" fill="#192329" stroke="#647a88" stroke-width=".6"/><circle class="lens" cx="329" cy="116.5" r="1.85"/></g>
<rect id="rod-lcd" x="244" y="122" width="87" height="56" rx="4" fill="url(#lcd)" stroke="#467998"/>
<text id="lcd-power" x="287.5" y="131" text-anchor="middle" fill="#c9ecfb" font-size="6.8" font-weight="750" font-family="system-ui" letter-spacing=".85">ISTLEISTUNG</text>
<text id="rod-actual" x="287.5" y="146" text-anchor="middle" fill="#f3fbff" font-size="15.8" font-weight="780" font-family="system-ui">–</text>
<rect x="251" y="149.5" width="73" height="1.7" rx=".85" fill="#4a839b"/>
<rect id="rod-meter" x="251" y="149.5" width="0" height="1.7" rx=".85" fill="#f6c477"/>
<text id="lcd-temperature" x="287.5" y="160" text-anchor="middle" fill="#c9ecfb" font-size="6.8" font-weight="750" font-family="system-ui" letter-spacing=".85">PUFFER</text>
<text id="rod-temperature" x="287.5" y="172.5" text-anchor="middle" fill="#e0f6ff" font-size="13.8" font-weight="750" font-family="system-ui">– °C</text>
</svg><span class="rod-hint"><span id="rod-state">Aus</span><span id="rod-action-label">ELWA öffnen ›</span></span></button>
<div class="thermal-foot"><small id="proposal-label">Heizvorgabe · Vorschau</small><strong id="proposal">–</strong></div></section>
<section class="panel storage-panel" aria-label="Speicher"><header class="head"><div><div class="subcap">Akkuvorrang</div><h2>Speicher</h2></div><span class="tag" id="storage-count">–</span></header>
<div class="devices" id="devices"></div><p class="under" id="soc-foot"></p></section>
</div>
<details><summary>Reglerdetails</summary><div class="details-body"><div><b>Profil</b><span id="profile">–</span></div><div><b>Einspeisereserve</b><span id="reserve">–</span></div><div><b>Start ab</b><span id="start">–</span></div><div><b>Betriebsart</b><span id="operation">Vorschau</span></div></div></details>

</div>
<section id="device-view" class="device-view" aria-labelledby="detail-title" hidden>
<div class="control-toolbar"><button id="detail-close" type="button" aria-label="Zurück zur Übersicht">← Übersicht</button><button id="control-stop" type="button" disabled>Steuerung ausschalten</button></div><p id="control-result" role="status"></p><p id="control-device-state" role="status" hidden></p>
<header class="device-head"><div><span class="device-kicker">Warmwasser · Heizstab</span><h2 id="detail-title">AC ELWA 2</h2></div>
<span id="detail-mode" class="device-mode"><i aria-hidden="true"></i><span id="detail-mode-text">Vorschau</span></span></header>
<aside id="detail-notice" class="run-notice" role="status" hidden><strong id="detail-notice-title"></strong><p id="detail-notice-reason"></p></aside>
<div class="device-grid">
<div id="detail-art"></div>
<div class="device-controls">
<section id="detail-auto" class="device-block" aria-labelledby="auto-title">
<div class="device-auto"><h3 id="auto-title">Automatik</h3><span id="detail-auto-state">Aus</span></div>
<p id="detail-auto-info">Regelt nach PV-Überschuss mit Akkuvorrang.</p>
</section>
<section class="device-block" aria-labelledby="manual-title">
<h3 id="manual-title">Manuell heizen</h3><p id="manual-state">Nur Vorschau</p>
<form id="manual-form" hidden>
<div class="manual-fields">
<label>Wunschleistung (W)<input id="manual-power" type="number" step="1" inputmode="numeric" required><small id="manual-cap"></small></label>
<label>Laufzeit (min)<input id="manual-duration" type="number" min="1" step="1" inputmode="numeric" required><small id="manual-duration-label"></small></label>
</div><button type="submit" id="manual-start">Manuell starten</button>
</form>
<p id="manual-result" role="status"></p>
</section>
</div></div></section>
<section id="battery-view" class="device-view pack-detail-screen" aria-labelledby="battery-detail-title" hidden>
<button id="battery-close" type="button" aria-label="Zurück zur Übersicht">← Übersicht</button>
<header class="device-head"><div><span class="device-kicker">Speicher · Gerätedaten</span><h2 id="battery-detail-title">Speicher</h2></div>
<span id="battery-badge" class="device-mode"><i aria-hidden="true"></i><span id="battery-badge-label">–</span></span></header>
<div class="device-grid">
<div id="battery-portrait"></div>
<div>
<h3 id="battery-metrics-title">Messwerte</h3>
<dl id="battery-metrics" class="pack-metrics" aria-labelledby="battery-metrics-title"></dl>
<details id="battery-diagnostics" hidden><summary>Akku und Zellen</summary><dl id="battery-diag-list" class="pack-metrics"></dl></details>
<p id="battery-source-note"></p>
</div></div></section>
</main></ha-card>`;
    this.nodes = Object.fromEntries([...this.shadowRoot.querySelectorAll("[id]")].map(e=>[e.id,e]));
    this.thermal=this.shadowRoot.querySelector(".thermal");
    this.energyNodes=ENERGY_TILES.map(([key,,hint])=>{
      const tile=this.nodes[key];
      return {key,hint,tile,num:tile.querySelector("strong"),sub:tile.querySelector(".daily-hint")};
    });
    this.packs=[];
    this.packKey="";
    this.batteryViews=new Map();
    this.batterySelection=null;
    this.nodes["battery-close"].addEventListener("click",()=>this._closeBattery());

    this.artAnchor=document.createComment("ELWA overview position");
    this.thermal.before(this.artAnchor);
    this.nodes["rod-open"].addEventListener("click",()=>this._openDevice());
    this.nodes["detail-close"].addEventListener("click",()=>this._closeDevice());
    this.nodes["manual-form"].addEventListener("submit",e=>{e.preventDefault();this._runManual();});
    this.nodes["control-stop"].addEventListener("click",()=>this._stopControl());

  }
  setConfig(config) {
    if (!config || !eid.test(config.entity||"")) throw Error("Wähle die ELWA-Vorschau-Sollleistung als entity.");
    const max=Number(config.max_power??3500);
    if (!Number.isFinite(max)||max<100||max>6500) throw Error("max_power muss zwischen 100 und 6500 W liegen.");
    const style=config.battery_style||"generic";
    if (!["generic","marstek-venus-e-v2"].includes(style)) throw Error("battery_style: generic oder marstek-venus-e-v2");
    this.config={entity:config.entity,max,style,labels:config.battery_labels||{},socs:config.battery_soc||{}};
    this.packKey=null;
    if (this.lastHass) this.hass=this.lastHass;
  }
  getCardSize(){return 10;}
  static getStubConfig(hass) {
    return {entity:Object.values(hass?.states||{}).find(s=>s.attributes?.mode==="shadow")?.entity_id||"sensor.elwa_uberschuss_vorschau_sollleistung"};
  }
  _renderEnergy(states, sources) {
    let primary=0,secondary=0;
    this.energyNodes.forEach(({key,hint,tile,num,sub},i)=>{
      const id=sources?.[key], selected=typeof id==="string"&&eid.test(id);
      tile.hidden=!selected;
      if(!selected)return;
      if(i<3)primary++; else secondary++;
      const amount=energyKWh(states[id]), display=amount===null?"–":KWH.format(amount);
      if(num.textContent!==display)num.textContent=display;
      const label=amount===null?"Kein Messwert":hint;
      if(sub.textContent!==label)sub.textContent=label;
    });
    this.nodes["daily-primary"].hidden=primary===0;
    this.nodes["daily-secondary"].hidden=secondary===0;
    this.nodes["daily-empty"].hidden=primary+secondary>0;
  }
  _renderPacks(sources) {
    const key=JSON.stringify([this.config.style, sources.map(b=>b.entity)]);
    if(key===this.packKey)return;
    const container=this.nodes.devices;
    container.replaceChildren();
    this.packs=sources.map((_,i)=>{
      const e=document.createElement("button");
      e.type="button";
      e.className="pack";
      e.dataset.style=this.config.style;
      e.setAttribute("aria-controls","battery-view");
      e.innerHTML=packMarkup(i,true);
      e.addEventListener("click",()=>this._openBattery(sources[i].entity));
      container.appendChild(e);
      return e;
    });
    this.packKey=key;
  }

  _paintPack(pack,data) {
    const {dir,label,soc,p,caption}=data;
    const set=(sel,v)=>{const e=pack.querySelector(sel);if(e.textContent!==v)e.textContent=v;};
    pack.dataset.dir=dir;
    pack.style.setProperty("--flow-time",(Math.max(.7,1.9-Math.min(1.2,Math.abs(p||0)/900))).toFixed(2)+"s");
    set(".pack-title",label);pack.querySelector(".pack-title").title=label;
    set(".pack-soc",soc!==null?W.format(soc)+" %":"–");
    set(".pack-power",signW(p));set(".pack-state",caption);
  }

  _openBattery(eid) {
    if(!this.batteryViews.has(eid) || !this.nodes["device-view"].hidden)return;
    const n=this.nodes;
    this.batterySelection=eid;
    n["device-overview"].hidden=true;
    n["battery-view"].hidden=false;
    n["battery-portrait"].className="pack";
    n["battery-portrait"].innerHTML=packMarkup("detail",false);
    n["battery-diagnostics"].open=false;
    this._refreshBattery();
    n["battery-close"].focus();
  }

  _closeBattery() {
    const origin=this.batteryViews.get(this.batterySelection)?.pack;
    this.batterySelection=null;
    this.nodes["battery-view"].hidden=true;
    this.nodes["battery-portrait"].className="";
    this.nodes["battery-portrait"].replaceChildren();
    this.nodes["device-overview"].hidden=false;
    ((origin?.isConnected&&origin)||this.packs[0]||this.nodes["rod-open"]).focus();
  }

  _refreshBattery() {
    const n=this.nodes, data=this.batteryViews.get(this.batterySelection);
    if(!data){this._closeBattery();return;}
    const say=(key,v)=>{if(n[key].textContent!==v)n[key].textContent=v;};
    say("battery-detail-title",data.label);
    say("battery-badge-label",({in:"Lädt",out:"Entlädt",idle:"Leerlauf",unknown:"Kein Messwert"})[data.dir]);
    n["battery-badge"].dataset.mode=data.dir;
    n["battery-portrait"].dataset.style=this.config.style;
    this._paintPack(n["battery-portrait"],{...data,label:"Ladezustand"});
    n["battery-portrait"].querySelector(".pack-power").setAttribute("aria-label","AC-Leistung "+signW(data.p));
    const omni=data.source.omni||{};
    const states=this.lastHass?.states||{};
    const map=rows=>rows.filter(([k])=>typeof omni[k]==="string"&&/^(?:sensor|switch|select|binary_sensor)\.[a-z0-9_]+$/.test(omni[k]))
       .map(([k,label,kind])=>[label,packMetric(states[omni[k]],kind)]);
    const main=map(PACK_ROWS), diag=map(PACK_DIAGNOSTICS);
    if(!omni.battery_cycle_count&&eid.test(omni.battery_cycle_count_calc||""))
      diag.push(["Ladezyklen (berechnet)",packMetric(states[omni.battery_cycle_count_calc],"int")]);
    const update=(key,values)=>{
      const parent=n[key], tag=JSON.stringify(values);
      if(parent._renderedValues===tag)return;
      parent._renderedValues=tag;
      const frag=document.createDocumentFragment();
      for(const [label,v] of values){
        const div=document.createElement("div"), field=document.createElement("dt"), data=document.createElement("dd");
        field.textContent=label;data.textContent=v;div.append(field,data);frag.append(div);
      }
      parent.replaceChildren(frag);
    };
    update("battery-metrics",main);
    n["battery-metrics"].hidden=!main.length;
    n["battery-metrics-title"].hidden=!main.length;
    update("battery-diag-list",diag);
    n["battery-diagnostics"].hidden=diag.length===0;
    say("battery-source-note",main.length||diag.length||eid.test(omni.battery_soc||"")
       ?"Zusatzwerte von OmniBattery · nur Anzeige"
       :"Keine OmniBattery-Zusatzwerte zugeordnet. Die Leistungsanzeige bleibt unabhängig.");
  }

  _openDevice() {
    const n=this.nodes, a=this.manualData||{};
    n["manual-result"].textContent="";
    n["control-result"].textContent="";
    n["manual-power"].value=String(Math.max(a.manual_min_w||100,Math.min(500,a.manual_cap_w||500)));
    n["manual-duration"].value=String(Math.min(15,a.manual_max_min||30));
    n["device-overview"].hidden=true;
    n["device-view"].hidden=false;
    n["detail-art"].append(this.thermal);
    n["rod-open"].disabled=true;
    this._refreshManual();
    n["detail-close"].focus();
  }
  _closeDevice() {
    const n=this.nodes;
    this.artAnchor.after(this.thermal);
    n["rod-open"].disabled=false;
    n["device-view"].hidden=true;
    n["device-overview"].hidden=false;
    n["rod-open"].focus();
  }
  _refreshManual() {
    const n=this.nodes, a=this.manualData||{}, mode=a.mode;
    const manual=mode==="manual", auto=mode==="active";
    const admin=this.lastHass?.user?.is_admin===true;
    const ready=!!a.manual_entry_id && a.manual_available===true && admin && mode==="shadow" && !a.fault;
    const modeLabel=a.fault===true?"Störung · Steuerung aus":auto?"Automatik aktiv":manual?"Manuell aktiv":mode==="shadow"?"Aus · Vorschau":"Kein Status";
    n["detail-mode"].dataset.mode=a.fault===true?"fault":auto?"active":manual?"manual":"off";
    n["detail-mode-text"].textContent=modeLabel;
    n["detail-auto"].dataset.active=String(auto && !a.fault);
    n["detail-auto-state"].textContent=auto&&!a.fault?"Aktiv":mode?"Aus":"–";
    n["detail-auto-info"].textContent=auto&&!a.fault
      ?"Regelt nach PV-Überschuss. Die Akkus haben Vorrang."
      :"Nutzt freien PV-Überschuss nach den Akkus.";
    const stop=(manual||auto)&&!!a.manual_entry_id&&admin;
    const remaining=Number.isFinite(a.manual_remaining_s)?Math.max(0,Math.ceil(a.manual_remaining_s)):null;
    const remainingLabel=remaining===null?"–":Math.floor(remaining/60)+":"+String(remaining%60).padStart(2,"0");
    n["manual-state"].textContent=manual
      ?"Läuft noch "+remainingLabel+" min · Limit "+(a.manual_target_w??"–")+" W"
      :auto?"Schalte die Automatik aus, bevor du manuell startest."
      :ready?"Die Wunschleistung ist eine Obergrenze. Ohne freien PV-Überschuss heizt die ELWA nicht."
      :!admin?"Nur Home-Assistant-Administratoren können manuell heizen."
      :a.fault?"Die Steuerung hat gestoppt. Prüfe zuerst die Störung."
      :"Manuell ist erst nach der sicheren Übergabe verfügbar. Der alte Regler muss dafür aus sein.";
    n["manual-form"].hidden=manual||auto||!ready;
    n["manual-power"].min=String(a.manual_min_w||100);
    n["manual-power"].max=String(a.manual_cap_w||500);
    n["manual-duration"].max=String(a.manual_max_min||30);
    n["manual-cap"].textContent=(a.manual_min_w||100)+"–"+(a.manual_cap_w||500)+" W";
    n["manual-duration-label"].textContent="1–"+(a.manual_max_min||30)+" min";
    n["manual-start"].disabled=!!this.manualPending||!!this.stopPending||!ready||manual||auto;
    n["control-stop"].disabled=!!this.stopPending||!stop;
    const deviceState=n["control-device-state"];
    const message=({
      pending:"0 W gesendet. Die Modbus-Rückmeldung steht noch aus.",
      confirmed:"Modbus bestätigt 0 W Sollwert. Die Istleistung siehst du im Display.",
    })[a.stop_status]||"";
    deviceState.hidden=!message;
    if(deviceState.textContent!==message)deviceState.textContent=message;
    if(a.stop_status&&a.stop_status!=="pending"&&!this.stopPending&&n["control-result"].textContent.startsWith("Stopp angefordert"))
      n["control-result"].textContent="";
    n["control-stop"].title=stop?"Beendet den aktiven ELWA-Betrieb":(manual||auto)?"Nur für Home-Assistant-Administratoren":"Steuerung ist bereits aus";
  }
  async _runManual() {
    const n=this.nodes, a=this.manualData||{};
    if(this.manualPending||this.stopPending||typeof this.lastHass?.callService!=="function"
       || this.lastHass?.user?.is_admin!==true || !a.manual_entry_id
       || a.manual_available!==true || a.mode!=="shadow" || a.fault || !n["manual-form"].reportValidity())return;
    this.manualPending=true;
    this._refreshManual();
    n["manual-result"].textContent="Start wird geprüft …";
    try {
      await this.lastHass.callService("elwa_ueberschuss","manual_start",{
        entry_id:a.manual_entry_id,power_w:n["manual-power"].valueAsNumber,duration_min:n["manual-duration"].valueAsNumber,
      });
      n["manual-result"].textContent="Manuell freigegeben. Die Istleistung siehst du im Display.";
    } catch(e) {
      n["manual-result"].textContent=e?.message||"Steuerung nicht erreichbar. Bitte den Status prüfen.";
    } finally {
      this.manualPending=false;
      this._refreshManual();
    }
  }
  async _stopControl() {
    const a=this.manualData||{}, n=this.nodes;
    if(this.stopPending||typeof this.lastHass?.callService!=="function"
       ||this.lastHass?.user?.is_admin!==true||!a.manual_entry_id||!["manual","active"].includes(a.mode))return;
    this.stopPending=true;
    this._refreshManual();
    n["control-result"].textContent="Stopp wird geprüft …";
    try {
      await this.lastHass.callService("elwa_ueberschuss","stop_control",{entry_id:a.manual_entry_id});
      n["manual-result"].textContent="";
      n["control-result"].textContent="Stopp angefordert. Der Istwert am Display zeigt, ob die ELWA noch heizt.";
    } catch(e) {
      n["control-result"].textContent=e?.message||"Stopp nicht bestätigt. Bitte Heizstab und Verbindung prüfen.";
    } finally {
      this.stopPending=false;
      this._refreshManual();
    }
  }
  _renderRunNotice(notice) {
    const n=this.nodes;
    const set=(key,v)=>{if(n[key].textContent!==v)n[key].textContent=v;};
    for(const [box,title,detail] of [
      ["run-notice","run-title","run-reason"],["detail-notice","detail-notice-title","detail-notice-reason"]
    ]){
      n[box].hidden=!notice;
      if(!notice)continue;
      n[box].dataset.kind=notice.kind;
      set(title,notice.title);set(detail,notice.detail);
    }
  }
  set hass(hass) {
    this.lastHass=hass;
    if(!this.config)return;
    const sh=hass.states[this.config.entity], a=sh?.attributes||{};
    const valid=["shadow","active","manual"].includes(a.mode) && a.data_valid===true;
    this._renderEnergy(hass.states,["shadow","active","manual"].includes(a.mode)?a.daily_energy_sources:null);
    const reading=(id,age,flip)=>{let n=value(hass.states[id],["W","kW"],age);return n===null?null:flip?-n:n;};
    const t=(key,v)=>{const e=this.nodes[key];if(e.textContent!==v)e.textContent=v;};
    const drawWire=(name,dir)=>{const e=this.nodes[name];e.classList.toggle("active",dir!==0);e.classList.toggle("reverse",dir<0);};
    const grid=reading(a.grid_sensor,3,a.grid_inverted===true);
    const pv=reading(a.pv_sensor,20,false);
    const actual=reading(a.heater_sensor,5,false);
    const proposed=valid?value(sh,["W","kW"],10):null;
    const tank=hass.states[a.temperature_sensor];
    const temp=value(tank && {...tank,last_reported:tank.last_reported||tank.last_updated},["°C"],900);
    this.nodes["mode-label"].textContent=a.mode==="manual"?"MANUELL":a.mode==="active"?"AUTOMATIK AKTIV":"VORSCHAU";
    this.nodes["proposal-label"].textContent=a.mode==="manual"?"Heizvorgabe · Manuell":a.mode==="active"?"Heizvorgabe · Automatik":"Heizvorgabe · Vorschau";
    const reason=typeof a.reason==="string"?a.reason:"Vorschau-Sensor fehlt";
    const heat=actual===null||actual<=5?0:Math.min(1,actual/this.config.max);
    this.thermal.dataset.heating=String(heat>0);
    this.thermal.style.setProperty("--heat",heat===0?"0":Math.min(1,.12+.88*heat).toFixed(3));
    this.thermal.style.setProperty("--hot","hsl("+(26-19*heat)+" 100% "+(60-7*heat)+"%)");
    this.manualData=a;
    const runNotice=elwaRunNotice(a,grid,actual,proposed,watts,hass.states[a.ready_sensor]);
    this._renderRunNotice(runNotice);
    if(!this.nodes["device-view"].hidden) this._refreshManual();
    const led=a.fault===true?"fault":actual!==null&&actual>15?"heating":actual===null?"unknown":
      ["active","manual"].includes(a.mode)?"waiting":"idle";
    this.nodes["rod-led"].dataset.state=led;
    t("rod-state",({fault:"Störung",heating:"Heizt",waiting:"Wartet",idle:"Aus",unknown:"Kein Istwert"})[led]);
    const mm=Number.isFinite(a.manual_remaining_s)?Math.ceil(a.manual_remaining_s/60):null;
    t("rod-action-label",a.mode==="manual"&&mm!==null?mm+" min übrig · ELWA öffnen ›":"ELWA öffnen ›");
    this.nodes["rod-meter"].setAttribute("width",(73*heat).toFixed(1));
    t("rod-actual",watts(actual));t("proposal",watts(proposed));
    t("rod-temperature",(temp===null?"–":D.format(temp))+" °C");
    t("heating-label",actual===null?"KEIN ISTWERT":heat>0?"HAUS → ELWA":"STANDBY");
    const down=valid&&reason.includes("reduziert");
    const wait=!valid||!proposed||/Wart|bestätigt|warten|Sperre/.test(reason);
    this.nodes.status.dataset.kind=down?"down":wait?"wait":"ok";
    t("headline",a.fault===true?"Steuerung gestoppt":!valid?"Messwerte prüfen":runNotice?"Wartet / pausiert":down?"Regelt runter":wait?"Wartet / pausiert":"Nutzt PV-Überschuss");
    t("operation",a.mode==="manual"?"Manuell":a.mode==="active"?"Automatik":"Vorschau");t("why",reason);t("telemetry",valid?"Messwerte gültig":"Messwerte prüfen");
    t("pv",watts(pv));t("grid",watts(grid===null?null:Math.abs(grid)));
    t("grid-label",grid===null?"kein Messwert":grid>0?"Bezug":grid<0?"Einspeisung":"ausgeglichen");
    drawWire("pv-wire",pv>0?1:0);drawWire("grid-wire",grid>0?-1:grid<0?1:0);
    t("grid-short",grid>0?"←":grid<0?"→":"–");
    const sources=Array.isArray(a.battery_sources)?a.battery_sources.filter(s=>s&&eid.test(s.entity)).slice(0,8):[];
    const ages=Number.isFinite(a.battery_max_age_s)?a.battery_max_age_s:12;
    const batteryPower=sources.map(b=>reading(b.entity,ages,b.inverted===true));
    const house=Number.isFinite(a.house_power_w)&&a.house_power_w>=0?a.house_power_w:null;
    t("house",house===null?"–":"≈ "+watts(house));
    t("house-note",house===null?"kein Wert":"ohne ELWA");
    this._renderPacks(sources);
    const n=sources.length;
    t("storage-count",n===0?"NICHT VERBUNDEN":n===1?"1 SPEICHER":n+" SPEICHER");
    this.batteryViews.clear();
    this.packs.forEach((pack,i)=>{
      const b=sources[i];
      const p=batteryPower[i];
      const mapped=this.config.socs[b.entity]||b.soc_entity||b.omni?.battery_soc;
      const parsedSoc=eid.test(mapped||"")?value(hass.states[mapped],["%"],900):null;
      const soc=parsedSoc!==null&&parsedSoc>=0&&parsedSoc<=100?parsedSoc:null;
      const userLabel=this.config.labels[b.entity]||b.label;
      const dir=p===null?"unknown":p>10?"in":p< -10?"out":"idle";
      const label=typeof userLabel==="string"&&userLabel.trim()?userLabel.slice(0,60):"Akku "+(i+1);
      const caption=dir==="in"?"Haus → Akku · Lädt":dir==="out"?"Akku → Haus · Entlädt":dir==="idle"?"Leerlauf":"Messwert fehlt";
      const data={source:b,p,dir,label,caption,soc,pack};
      this.batteryViews.set(b.entity,data);
      pack.setAttribute("aria-label",label+" öffnen");
      this._paintPack(pack,data);
    });
    if(!this.nodes["battery-view"].hidden)this._refreshBattery();
    t("soc-foot",n===0?"Akkus im Einrichtungsassistenten wählen.":Number.isFinite(a.soc_min_pct)
      ?"Niedrigster ausgewählter SOC: "+a.soc_min_pct+" %":"Akkus werden nur gelesen, nicht gesteuert.");
    t("profile",typeof a.profile==="string"?a.profile:"–");
    t("reserve",typeof a.reserve_w==="number"?watts(a.reserve_w):"–");
    t("start",typeof a.start_export_w==="number"?watts(a.start_export_w):"–");
  }
}
if(!customElements.get("elwa-energie-seite"))customElements.define("elwa-energie-seite",ElwaEnergieSeite);
window.customCards=window.customCards||[];
if(!window.customCards.some(card=>card.type==="elwa-energie-seite"))
  window.customCards.push({type:"elwa-energie-seite",name:"ELWA Energieübersicht",description:"Ganzseitige ELWA- und Speicheransicht im Vorschaumodus."});
})();
