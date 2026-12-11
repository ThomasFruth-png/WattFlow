"""Build the portable, offline preview using the shipped Lovelace card."""
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
SKIN="""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solarstrom &amp; Warmwasser · ELWA-Demo</title><style>
:root{color-scheme:dark}body{margin:0;padding:10px;background:#0a1317;color:#e5f4f3;font:14px/1.35 system-ui}
.stage{display:grid;max-width:1120px;margin:auto;gap:8px}.demo-menu{display:flex;gap:5px;flex-wrap:wrap;justify-content:center;align-items:center;color:#abc3ca;padding:2px 0 1px}
.demo-menu span{margin-right:4px;font-size:10px;letter-spacing:.1em;font-weight:650}
button{color:#dbecee;background:#1a2c35;border:1px solid #3e5863;border-radius:20px;padding:5px 9px;font:inherit;font-size:11px;cursor:pointer}
button[aria-pressed=true]{background:#25504b;color:#d4f4e3;border-color:#5a9c8b}
</style></head><body><div class="stage">
<div class="demo-menu" aria-label="Demodaten wählen"><span>DEMO · KEINE LIVE-DATEN</span>
<button type="button" value="sun" aria-pressed="true">Sonne</button>
<button type="button" value="cloud" aria-pressed="false">Wolke</button>
<button type="button" value="mixed" aria-pressed="false">Akkus im Wechsel</button>
<button type="button" value="night" aria-pressed="false">Nacht</button>
<button type="button" value="wait" aria-pressed="false">ELWA wartet</button>
<button type="button" value="fault" aria-pressed="false">Störung</button></div>
<elwa-energie-seite></elwa-energie-seite></div>
<script>__CODE__</script>
<script>
const page=document.querySelector("elwa-energie-seite");
const integration="sensor.elwa_uberschuss_vorschau_sollleistung";
page.setConfig({entity:integration,battery_style:"marstek-venus-e-v2",
  battery_labels:{"sensor.ac1":"Marstek L1","sensor.ac3":"Marstek L3"}});
const variants={
  sun:{pv:4800,grid:-25,heat:2800,target:2800,b1:650,b3:525,s1:82,s3:76,temp:52.3,reason:"Sollwert stabil"},
  cloud:{pv:920,grid:1890,heat:2360,target:295,b1:0,b3:0,s1:82,s3:76,temp:52.3,reason:"Sofort reduziert: weniger freier Überschuss"},
  mixed:{pv:2550,grid:-142,heat:1190,target:1190,b1:270,b3:-110,s1:85,s3:75,temp:52.7,reason:"Sollwert stabil · Akkuentladung berücksichtigt"},
  night:{pv:0,grid:18,heat:1.3,target:0,b1:-135,b3:-225,s1:81,s3:71,temp:48.2,reason:"Kein ausreichender freier Überschuss zum Start"},
  wait:{pv:1870,grid:-428,heat:1.3,target:0,b1:665,b3:320,s1:78,s3:65,temp:54,reason:"Startüberschuss wird bestätigt"},
  fault:{pv:1870,grid:-428,heat:1.3,target:0,b1:665,b3:320,s1:78,s3:65,temp:54,reason:"Freigabe oder Messwert fehlt – Steuerung aus"}
};
const energyIds={
  energy_import:"sensor.day_import",energy_export:"sensor.day_export",energy_heater:"sensor.day_heater",
  energy_pv:"sensor.day_pv",energy_house:"sensor.day_house",
  energy_battery_charge:"sensor.day_charge",energy_battery_discharge:"sensor.day_discharge",
};
const dailyExamples={
  sun:[1.24,2.85,3.26,14.8,7.44,4.59,0.93],
  cloud:[1.29,2.85,3.31,14.82,7.51,4.59,0.93],
  mixed:[1.31,3.56,4.53,17.92,9.12,5.21,1.21],
  night:[1.9,3.88,5.36,20.52,12.61,6.1,2.24],
};
let demoManual, currentScene, demoStop;
function render(key){
  currentScene=key;
  const scene=variants[key];if(!scene)return;
  document.querySelectorAll("button[value]").forEach(b=>b.setAttribute("aria-pressed",String(b.value===key)));
  const as=(n,u="W")=>({state:String(n),attributes:{unit_of_measurement:u}});
  const kspec={
    internal_temperature:["temp","°C"],battery_status:["status"],operating_mode:["mode"],
    battery_manual_mode:["manual"],stored_energy:["stored","kWh"],battery_total_energy:["capacity","kWh"],
    total_daily_charging_energy:["today_in","kWh"],total_daily_discharging_energy:["today_out","kWh"],
    battery_soh:["soh","%"],battery_voltage:["volt","V"],battery_cycle_count:["cycles"],
    min_cell_voltage:["min","V"],max_cell_voltage:["max","V"],alarm_status:["alarm"],
  };
  const names=i=>Object.fromEntries(Object.entries(kspec).map(([k,[suffix]])=>[k,(k==="battery_manual_mode"?"switch":"sensor")+".omni_demo_"+i+"_"+suffix]));
  const fixtures=(i,vals)=>Object.entries(kspec).map(([k,[,unit]],x)=>[names(i)[k],as(vals[x],unit||"")]);
  const status=w=>w>10?"charging":w< -10?"discharging":"idle";
  const telemetry=[...fixtures(1,[26.4,status(scene.b1),"automatic","off",Math.round(2.56*scene.s1)/100,2.56,2.31,.38,98,53.1,172,3.319,3.337,"ok"]),
                    ...fixtures(3,[24.8,status(scene.b3),"automatic","off",Math.round(2.56*scene.s3)/100,2.56,1.88,.55,99,52.8,129,3.304,3.321,"ok"])];
  const sources=[
    {entity:"sensor.ac1",inverted:true,soc_entity:"sensor.soc1",label:"Marstek L1",omni:names(1)},
    {entity:"sensor.ac3",inverted:true,soc_entity:"sensor.soc3",label:"Marstek L3",omni:names(3)}
  ];
  const budget=Math.max(0,scene.target);
  const demoMode=demoManual?"manual":(key==="mixed"||key==="wait")&&!demoStop?"active":"shadow";
  const demoHeat=demoManual?Math.min(budget,demoManual.power):demoStop?1.3:scene.heat;
  const daily=Object.values(energyIds).map((eid,ix)=>[eid,as((dailyExamples[key]||dailyExamples.sun)[ix],"kWh")]);
  page.hass={user:{is_admin:true},callService:async(domain,service,data)=>{
    if(domain!=="elwa_ueberschuss" || data.entry_id!=="offline-demo")return;
    if(service==="manual_start"){demoManual={power:data.power_w,minutes:data.duration_min};demoStop=false;}
    else if(service==="stop_control"){demoManual=null;demoStop=true;}
    else if(service==="manual_stop")demoManual=null;
    render(currentScene);
  },states:{...Object.fromEntries([...daily,...telemetry]),
    [integration]:{state:String(demoManual?demoHeat:demoStop?0:scene.target),attributes:{unit_of_measurement:"W",mode:demoMode,data_valid:true,
      fault:key==="fault",stop_status:demoStop||key==="fault"?"confirmed":null,
      manual_entry_id:"offline-demo",manual_available:true,manual_min_w:100,manual_cap_w:500,manual_max_min:30,
      manual_target_w:demoManual?.power,manual_remaining_s:demoManual?demoManual.minutes*60:null,
      reason:demoStop?"Steuerung ausgeschaltet – Vorschau":scene.reason,pv_sensor:"sensor.pv",grid_sensor:"sensor.grid",heater_sensor:"sensor.heat",
      temperature_sensor:"sensor.temp",daily_energy_sources:energyIds,battery_sources:sources,profile:"Ausgewogen",reserve_w:25,start_export_w:200,
      house_power_w:Math.max(0,Math.round(scene.pv+scene.grid-scene.heat-scene.b1-scene.b3)),
      soc_min_pct:Math.min(scene.s1,scene.s3)}},
    "sensor.pv":as(scene.pv),"sensor.grid":as(scene.grid),"sensor.heat":as(demoHeat),"sensor.temp":as(scene.temp,"°C"),
    "sensor.ac1":as(-scene.b1),"sensor.ac3":as(-scene.b3),"sensor.soc1":as(scene.s1,"%"),"sensor.soc3":as(scene.s3,"%")
  }};
}
document.querySelectorAll("button[value]").forEach(b=>b.addEventListener("click",()=>{demoStop=false;demoManual=null;render(b.value)}));
render("sun");
</script></body></html>"""
(BASE/"Demo-offline.html").write_text(SKIN.replace("__CODE__",(BASE/"www/elwa-energie-seite.js").read_text()),encoding="utf-8")
