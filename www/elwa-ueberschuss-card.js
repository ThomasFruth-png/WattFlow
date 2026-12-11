/* ELWA Überschuss — own DOM; only user-confirmed HA services, no direct device writes. */
const ELWA_NUMBER = new Intl.NumberFormat("de-DE",{maximumFractionDigits:0});
const ELWA_TEMPERATURE = new Intl.NumberFormat("de-DE",{maximumFractionDigits:1});
function elwaWatts(state) {
  if (!state || state.attributes?.restored || typeof state.state !== "string" || !state.state.trim()) return null;
  const n=Number(state.state), unit=state.attributes?.unit_of_measurement;
  return Number.isFinite(n) && ["W","kW"].includes(unit) ? n*(unit==="kW"?1000:1) : null;
}
function wlabel(n) { return Number.isFinite(n) ? ELWA_NUMBER.format(n)+" W" : "–"; }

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
class ElwaUeberschussCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.shadowRoot.innerHTML=`
<style>
:host{display:block;color:#edf4fa;font:14px/1.35 system-ui,sans-serif}
ha-card{display:block;border-radius:20px;overflow:hidden;background:#101b22;border:1px solid #2c3d47;box-shadow:none}
*{box-sizing:border-box}
.wrap{padding:18px;max-width:780px;margin:auto}
h2,h3,p{margin:0} header{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;margin-bottom:15px}
small,.muted{color:#9fb3bf} .cap{font-size:10px;font-weight:650;letter-spacing:.14em;color:#a8beca}
h2{font-size:25px;line-height:1.13;letter-spacing:-.03em}
.badge{white-space:nowrap;display:inline-flex;align-items:center;gap:6px;border-radius:20px;background:#1a3033;color:#b5eddb;padding:6px 9px;font-size:10px;font-weight:700;letter-spacing:.045em}
.badge i,.lamp{width:7px;height:7px;background:#8ad9ba;border-radius:50%;display:inline-block}
.hero{--heat:0;--hot:#ff9a54;position:relative;overflow:hidden;padding:13px;border-radius:16px;background:radial-gradient(ellipse at 68% 52%,#292321 0,#19232a 53%,#18252e 100%);border:1px solid #35424b}
.status{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:700}
.status .lamp{background:#ffbf82}
.reason{color:#c3d0d5;font-size:12px;min-height:34px;margin-top:3px}
.rod-wrap{position:relative;display:grid;place-items:center;min-height:145px;margin:2px 0 3px}
.rod{width:100%;max-width:420px;height:auto;overflow:visible}
.rod-glow{opacity:var(--heat);transition:opacity .55s;filter:drop-shadow(0 0 6px var(--hot));stroke:var(--hot)}
.rod-glow.core{stroke:#fff1b6;opacity:calc(var(--heat)*var(--heat))}
#bubbles{opacity:calc(var(--heat)*.95);transition:opacity .28s}
.bubble-rise{visibility:hidden;transform-box:fill-box;transform-origin:center}
.hero[data-heating=true] .bubble-rise{visibility:visible;animation:rise-water var(--dur,3.8s) linear infinite;animation-delay:var(--delay,0s)}
@keyframes rise-water{0%{transform:translate(0,0) scale(.5);opacity:0}18%{opacity:.92}75%{opacity:.64}100%{transform:translate(var(--drift,5px),-88px) scale(1.05);opacity:0}}
.stats{display:flex;align-items:center;justify-content:space-between;border-top:1px solid #36434a;gap:8px;padding-top:9px}
.stats strong{font-size:22px;line-height:1;font-variant-numeric:tabular-nums;color:#a7e4f6;white-space:nowrap}
.note{font-size:10px;margin-top:8px;color:#aab8bf}
.flow{margin-top:13px;padding:12px;border:1px solid #2b3d47;border-radius:16px;background:#17262e}
.flow h3{font-size:15px}.flow header{margin-bottom:8px}
.routes{display:grid;gap:6px;padding:0;margin:0;list-style:none}
.route{--signal:#75929d;display:grid;grid-template-columns:1fr auto;align-items:center;gap:7px;min-width:0;background:#1d3039;border-radius:9px;padding:8px 8px}
.route[data-kind=pv]{--signal:#ffd177}.route[data-kind=grid]{--signal:#c7b1ff}.route[data-kind=batt]{--signal:#8ad9ba}.route[data-kind=heat]{--signal:#ffab69}
.path{display:grid;grid-template-columns:minmax(47px,.9fr) minmax(17px,26px) minmax(51px,1fr);align-items:center;gap:5px;min-width:0;font-size:11px;font-weight:650;color:#d4e5eb}
.path span:last-child{text-align:left}
.arrow{position:relative;display:block;width:100%;height:2px;color:#6b8794;background:currentColor;border-radius:2px}
.arrow::after{content:"";position:absolute;right:0;top:-2.5px;width:5px;height:5px;border-right:2px solid currentColor;border-top:2px solid currentColor;transform:rotate(45deg)}
.arrow::before{content:"";position:absolute;left:1px;top:-1px;width:4px;height:4px;background:var(--signal);border-radius:50%;box-shadow:0 0 4px var(--signal);opacity:0}
.route.active .arrow{color:var(--signal)}
.route.active .arrow::before{opacity:1;animation:route-light 1.15s linear infinite}
.route.idle .arrow::after{display:none}
.route.mixed .arrow{color:var(--signal);height:0;border-top:2px dotted currentColor;background:none}
.route.mixed .arrow::after{display:none}
@keyframes route-light{from{left:1px;opacity:.35}to{left:calc(100% - 3px);opacity:1}}
.flow-val{text-align:right;min-width:70px}.flow-val strong,.flow-val small{display:block}
.flow-val strong{font-size:13px;letter-spacing:-.03em;white-space:nowrap;font-variant-numeric:tabular-nums}
.flow-val small{font-size:9.5px;color:#b5c8cf;white-space:nowrap}
@media (max-width:355px){.path{font-size:10px;grid-template-columns:minmax(37px,.8fr) minmax(12px,22px) minmax(43px,1fr)}.route{padding:7px 5px}}
.cfg{display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-top:12px;font-size:11px;color:#aec4ce}
@media (min-width:600px){.main{display:grid;grid-template-columns:1.1fr 1fr;gap:13px;align-items:stretch}.flow{margin-top:0}.hero{padding:15px}}
@media(prefers-reduced-motion:reduce){*,*::after{animation:none!important;transition:none!important}}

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

.control-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.device-view .control-toolbar #detail-close{margin-bottom:0}
.device-view .control-toolbar #control-stop{background:#542e28;border-color:#bb776a;color:#fff4ec}
.device-view .control-toolbar #control-stop:disabled{background:#243139;border-color:#4f6169;color:#b1c0c7;opacity:1}
.run-notice{margin:8px 0 11px;padding:10px 12px;border:1px solid #6f5940;border-left:3px solid #f0bf77;border-radius:10px;background:#302a22;color:#ffe9ca;font-size:13px;overflow-wrap:anywhere}
.run-notice[data-kind=fault]{border-color:#94575b;border-left-color:#f29696;background:#3a2729;color:#ffe1e0}
.run-notice strong{display:block;font-size:13px}.run-notice p{margin:3px 0 0}
#control-result:not(:empty),#control-device-state{border-left:3px solid #f4bc6b;padding:5px 8px;margin:0 0 9px;color:#ffe9ce;overflow-wrap:anywhere}
</style>
<ha-card><div class="wrap"><div id="device-overview"><header><div><div class="cap">ENERGIE · WARMWASSER</div><h2>ELWA Überschuss</h2></div><div class="badge"><i></i> <span id="mode-label">VORSCHAU</span></div></header>
<aside id="run-notice" class="run-notice" role="status" hidden><strong id="run-title"></strong><p id="run-reason"></p></aside>
<div class="main"><section class="hero" aria-label="ELWA 2 Heizleistung">
<div class="status"><i class="lamp"></i><span id="status">Warte auf Messwerte</span></div>
<p class="reason" id="reason"></p>
<div class="rod-wrap">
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
</svg><span class="rod-hint"><span id="rod-state">Aus</span><span id="rod-action-label">ELWA öffnen ›</span></span></button></div>
<div class="stats"><small id="proposal-label">Heizvorgabe · Vorschau</small><strong id="proposal">–</strong></div>
<p class="note">Glühen und Bläschen zeigen Heizleistung, kein Kochen.</p>
</section>
<section class="flow" aria-label="Leistung am Hausnetz">
<header><h3>Energiefluss</h3><small id="data">–</small></header>
<ul class="routes">
<li class="route idle" data-kind="pv" id="pvline"><div class="path"><span>PV</span><i class="arrow" aria-hidden="true"></i><span>Hausnetz</span></div><div class="flow-val"><strong id="pv">–</strong><small id="pvnote"></small></div></li>
<li class="route idle" data-kind="grid" id="gridline"><div class="path"><span id="gridfrom">Netz</span><i class="arrow" aria-hidden="true"></i><span id="gridto">Hausnetz</span></div><div class="flow-val"><strong id="grid">–</strong><small id="gridnote"></small></div></li>
<li class="route idle" data-kind="batt" id="batline"><div class="path"><span id="batfrom">Hausnetz</span><i class="arrow" aria-hidden="true"></i><span id="batto">Marstek</span></div><div class="flow-val"><strong id="batt">–</strong><small id="battstate"></small></div></li>
<li class="route idle" data-kind="heat" id="heatline"><div class="path"><span>Hausnetz</span><i class="arrow" aria-hidden="true"></i><span>ELWA 2</span></div><div class="flow-val"><strong id="heat">–</strong><small>Ist siehe Display</small></div></li>
</ul></section></div>
<div class="cfg"><span id="reserve">Reserve –</span><span id="allow">Nur Mitlesen</span></div>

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
</div></ha-card>`;
    this.nodes = Object.fromEntries([...this.shadowRoot.querySelectorAll("[id]")].map(e=>[e.id,e]));
    this.hero=this.shadowRoot.querySelector(".hero");
    this.artAnchor=document.createComment("ELWA overview position");
    this.hero.before(this.artAnchor);
    this.nodes["rod-open"].addEventListener("click",()=>this._openDevice());
    this.nodes["detail-close"].addEventListener("click",()=>this._closeDevice());
    this.nodes["manual-form"].addEventListener("submit",e=>{e.preventDefault();this._runManual();});
    this.nodes["control-stop"].addEventListener("click",()=>this._stopControl());

  }
  setConfig(config) {
    if (!config || !/^sensor\.[a-z0-9_]+$/.test(config.entity||"")) throw Error("Wähle die ELWA-Sollleistung der Vorschau als entity.");
    const max=Number(config.max_power??3500);
    if (!Number.isFinite(max)||max<100||max>6500) throw Error("max_power muss zwischen 100 und 6500 W liegen.");
    this.config={entity:config.entity,max};
    if(this.lastHass) this.hass=this.lastHass;
  }
  getCardSize(){return 7;}
  static getStubConfig(hass) {
    return {entity:Object.values(hass?.states||{}).find(s=>s.attributes?.mode==="shadow")?.entity_id||"sensor.elwa_uberschuss_vorschau_sollleistung"};
  }

  _openDevice() {
    const n=this.nodes, a=this.manualData||{};
    n["manual-result"].textContent="";
    n["control-result"].textContent="";
    n["manual-power"].value=String(Math.max(a.manual_min_w||100,Math.min(500,a.manual_cap_w||500)));
    n["manual-duration"].value=String(Math.min(15,a.manual_max_min||30));
    n["device-overview"].hidden=true;
    n["device-view"].hidden=false;
    n["detail-art"].append(this.hero);
    n["rod-open"].disabled=true;
    this._refreshManual();
    n["detail-close"].focus();
  }
  _closeDevice() {
    const n=this.nodes;
    this.artAnchor.after(this.hero);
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
    if (!this.config) return;
    const source=hass.states[this.config.entity], a=source?.attributes||{};
    const val=(id,invert=false) => {
      const n=elwaWatts(hass.states[id]);return n===null?null:(invert?-n:n);
    };
    const t=(k,v)=>{const e=this.nodes[k];if(e.textContent!==v)e.textContent=v;};
    const route=(k,active,mixed=false)=>{const e=this.nodes[k];e.classList.toggle("active",active);e.classList.toggle("mixed",mixed);e.classList.toggle("idle",!active&&!mixed);};
    const valid=["shadow","active","manual"].includes(a.mode) && a.data_valid===true;
    let actual=val(a.heater_sensor);
    const heaterState=hass.states[a.heater_sensor];
    const latest=Date.parse(heaterState?.last_reported||heaterState?.last_updated||"");
    if (Number.isFinite(latest) && Date.now()-latest>5000) actual=null;
    const proposed=valid?elwaWatts(source):null;
    const rawGrid=val(a.grid_sensor,a.grid_inverted===true), pv=val(a.pv_sensor);
    const gridAt=Date.parse(hass.states[a.grid_sensor]?.last_reported||hass.states[a.grid_sensor]?.last_updated||"");
    const grid=Number.isFinite(gridAt)&&Date.now()-gridAt>3000?null:rawGrid;
    const batteryList=Array.isArray(a.battery_sources)?a.battery_sources:
      [a.battery_1_sensor,a.battery_3_sensor].filter(Boolean).map(entity=>({entity,inverted:a.battery_inverted===true}));
    const bat=batteryList.map(i=>val(i.entity,i.inverted===true));
    this.nodes["mode-label"].textContent=a.mode==="manual"?"MANUELL":a.mode==="active"?"AUTOMATIK AKTIV":"VORSCHAU";
    this.nodes["proposal-label"].textContent=a.mode==="manual"?"Heizvorgabe · Manuell":a.mode==="active"?"Heizvorgabe · Automatik":"Heizvorgabe · Vorschau";
    const reason=typeof a.reason==="string"?a.reason:"Vorschau-Sensor nicht verfügbar";
    const heat=actual===null||actual<=5?0:Math.min(1,Math.max(0,actual/this.config.max));
    this.hero.style.setProperty("--heat",heat===0?"0":Math.min(1,.12+.88*heat).toFixed(3));
    this.hero.style.setProperty("--hot","hsl("+(26-19*heat)+" 100% "+(60-7*heat)+"%)");
    this.hero.dataset.heat=heat.toFixed(3);
    this.hero.dataset.heating=String(heat>0);
    this.manualData=a;
    const runNotice=elwaRunNotice(a,grid,actual,proposed,wlabel,hass.states[a.ready_sensor]);
    this._renderRunNotice(runNotice);
    if(!this.nodes["device-view"].hidden) this._refreshManual();
    const led=a.fault===true?"fault":actual!==null&&actual>15?"heating":actual===null?"unknown":
      ["active","manual"].includes(a.mode)?"waiting":"idle";
    this.nodes["rod-led"].dataset.state=led;
    t("rod-state",({fault:"Störung",heating:"Heizt",waiting:"Wartet",idle:"Aus",unknown:"Kein Istwert"})[led]);
    const mm=Number.isFinite(a.manual_remaining_s)?Math.ceil(a.manual_remaining_s/60):null;
    t("rod-action-label",a.mode==="manual"&&mm!==null?mm+" min übrig · ELWA öffnen ›":"ELWA öffnen ›");
    this.nodes["rod-meter"].setAttribute("width",(73*heat).toFixed(1));
    const title=a.fault===true?"Steuerung gestoppt":!valid?"Messwerte prüfen":runNotice?"Wartet / pausiert":reason.includes("reduziert")?"Regelt runter":
          /spitze|schwankung|versatz/i.test(reason)?"Sollwert bleibt":
          /warten|Wiederanlauf|bestätigt/.test(reason)?"Wartet auf Überschuss":
          proposed>0?"PV-Überschuss nutzen":"Heizpause";
    t("status",title);t("reason",reason);t("rod-actual",wlabel(actual));t("proposal",wlabel(proposed));
    t("data",valid?"Messwerte gültig":"Messwerte prüfen");
    t("grid",wlabel(grid===null?null:Math.abs(grid)));
    t("gridnote",grid===null?"nicht verfügbar":grid>0?"Bezug":grid<0?"Einspeisung":"ausgeglichen");
    t("gridfrom",grid<0?"Hausnetz":"Netz");t("gridto",grid<0?"Netz":"Hausnetz");
    t("pv",wlabel(pv));t("pvnote",a.pv_sensor?"Nur Anzeige":"Nicht verbunden");
    const bn=n=>n===null?"–":(n>0?"+":n<0?"−":"")+ELWA_NUMBER.format(Math.abs(n));
    const totalCharge=bat.reduce((sum,n)=>sum+Math.max(0,n??0),0);
    const totalDischarge=bat.reduce((sum,n)=>sum+Math.max(0,-(n??0)),0);
    const charge=totalCharge>10, discharge=totalDischarge>10, mixed=charge&&discharge;
    const validBats=bat.length>0&&bat.every(n=>n!==null);
    const shortBattery=bat.length<=2?bat.map(bn).join(" / "):
      (mixed?bn(totalCharge)+" / "+bn(-totalDischarge):bn(totalCharge-totalDischarge));
    t("batt",bat.some(n=>n!==null)?shortBattery+" W":"–");
    const soc=Number.isFinite(a.soc_min_pct)?" · SOC "+a.soc_min_pct+" %":"";
    t("battstate",(!bat.length?"Keine Akkus":!validBats?"Messwert fehlt":
      mixed?"Laden / Entladen":discharge?"Entladen":charge?"Laden":"Leerlauf")+soc);
    t("batfrom",mixed?"Akkus":discharge?"Akkus":"Hausnetz");
    t("batto",mixed?"Hausnetz":discharge?"Hausnetz":"Akkus");
    const tank=hass.states[a.temperature_sensor];
    const temp=typeof tank?.state==="string"&&tank.state.trim()?Number(tank.state):NaN;
    const tempAt=Date.parse(tank?.last_reported||tank?.last_updated||"");
    const tempValid=Number.isFinite(temp)&&tank?.attributes?.unit_of_measurement==="°C"
      &&(!Number.isFinite(tempAt)||Date.now()-tempAt<=900000);
    t("rod-temperature",(tempValid?ELWA_TEMPERATURE.format(temp):"–")+" °C");
    t("allow",(a.mode==="manual"?"Manuell":a.mode==="active"?"Automatik":"Nur Mitlesen")+(a.profile?" · "+a.profile:""));
    t("heat",actual===null?"–":actual>5?"Heizt":"Standby");
    t("reserve",typeof a.reserve_w==="number"?"Reserve "+wlabel(a.reserve_w)+" · Start "+wlabel(a.start_export_w):"Reserve –");
    route("gridline",grid!==null&&grid!==0);route("pvline",pv>0);
    route("batline",(charge||discharge)&&!mixed,mixed);route("heatline",actual>5);
  }
}
if(!customElements.get("elwa-ueberschuss-card"))customElements.define("elwa-ueberschuss-card",ElwaUeberschussCard);
window.customCards=window.customCards||[];
if(!window.customCards.some(card=>card.type==="elwa-ueberschuss-card"))
  window.customCards.push({type:"elwa-ueberschuss-card",name:"ELWA Überschuss",description:"Energiefluss, animierter Heizstab und sicher begrenzter Handbetrieb."});
