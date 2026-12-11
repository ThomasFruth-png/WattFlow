"""Put a second, fully offline archive tab beside the already interactive demo."""
from pathlib import Path
import os
base=Path(__file__).resolve().parents[1]
src=(base/"Demo-offline.html").read_text()
assert '<div class="demo-menu"' in src and "<elwa-energie-seite></elwa-energie-seite></div>" in src
src=src.replace('<div class="demo-menu"', '''<nav aria-label="Demo-Reiter" style="display:flex;gap:8px;align-items:center;margin:3px 4px 5px">
<button id="tab-live" aria-pressed="true" type="button">Solarwärme</button>
<button id="tab-hist" aria-pressed="false" type="button">Archiv</button>
<span style="font-size:11px;color:#a6cad0">BEISPIELDATEN · KEIN ZUGRIFF AUF HA</span></nav>
<section id="live-view"><div class="demo-menu"''',1)
src=src.replace('<elwa-energie-seite></elwa-energie-seite></div>',
                '<elwa-energie-seite></elwa-energie-seite></section><section id="hist-view" hidden><elwa-archiv></elwa-archiv></section></div>',1)
src=src.replace("</body></html>", "<script>"+(base/"www/elwa-archiv.js").read_text()+"</script>"+'''<script>
const hist = document.querySelector("elwa-archiv");
hist.setConfig({});
const items=[
 {day:"2025-11-30",energy:{import:3,export:.2,pv:6,heater:1.55,house:6.4,battery_charge:.9,battery_discharge:.4},tariffs:{"0.20":3},unpriced:0,cost:.6,estimated:0,gaps:0},
 {day:"2025-12-09",energy:{import:8,export:.25,pv:5,heater:1,house:10,battery_charge:1.7,battery_discharge:.67},tariffs:{"0.24":8},unpriced:0,cost:1.92,estimated:0,gaps:0},
 {day:"2025-12-11",energy:{import:4.85,export:1.1,pv:8.86,heater:2.55,house:9.11,battery_charge:2.11,battery_discharge:1.33},tariffs:{"0.25":4.85},unpriced:0,cost:1.2125,estimated:0,gaps:0},
 {day:"2025-12-12",energy:{import:39,export:.1,pv:.25,heater:0,house:40,battery_charge:0,battery_discharge:1},tariffs:{"0.28":39},unpriced:0,cost:10.92,estimated:0,gaps:0},
 {day:"2026-11-30",energy:{import:2.1,export:.15,pv:6.25,heater:1.04,house:6.1,battery_charge:.6,battery_discharge:.4},tariffs:{"0.28":2.1},unpriced:0,cost:.588,estimated:0,gaps:0},
 {day:"2026-12-09",energy:{import:5.61,export:.32,pv:7.45,heater:1.6,house:11.2,battery_charge:1.63,battery_discharge:.84},tariffs:{"0.28":5.61},unpriced:0,cost:1.5708,estimated:0,gaps:0},
 {day:"2026-12-10",energy:{import:4.06,export:0,pv:.15,heater:.01,house:2.98,battery_charge:1.23,battery_discharge:0},tariffs:{"0.28":4.06},unpriced:0,cost:1.1368,estimated:0,gaps:0},
 {day:"2026-12-11",energy:{import:1.24,export:2.85,pv:14.8,heater:3.26,house:7.44,battery_charge:4.59,battery_discharge:.93},tariffs:{"0.28":.6,"0.33":.64},unpriced:0,cost:.3792,estimated:.16,gaps:0}
];
const mock={rate:.33, today:"2026-12-11",enabled:true,sources:Object.keys(items[0].energy),years:[2026,2025],started:"2025-11-30T00:00:00+01:00"};
const archiveQueries=[];
const simulateArchive=async v=>{
  archiveQueries.push(v);
  const year=v.year||Number(mock.today.slice(0,4));
  return {...mock,year,days:items.filter(i=>i.day.slice(0,4)==String(year))};
};
const dash=show=>{
  document.querySelector("#live-view").hidden=show;
  document.querySelector("#hist-view").hidden=!show;
  document.querySelector("#tab-live").setAttribute("aria-pressed",String(!show));
  document.querySelector("#tab-hist").setAttribute("aria-pressed",String(show));
  if(show)hist.hass={callWS:simulateArchive};
};
document.querySelector("#tab-live").addEventListener("click",()=>dash(false));
document.querySelector("#tab-hist").addEventListener("click",()=>dash(true));
if(location.hash==="#archiv")dash(true);
</script></body></html>''')
Path(os.environ.get("ELWA_ARCHIVE_DEMO_PATH",str(base/"Demo-Zwei-Reiter.html"))).write_text(src,encoding="utf-8")
