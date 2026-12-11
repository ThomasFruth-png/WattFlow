"""Run with Playwright and Chromium; only local assets/test data."""
from pathlib import Path
import math
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
js = root/"www"/"elwa-ueberschuss-card.js"
target = "sensor.test_soll"
doc = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#0b141a;font-family:system-ui;display:grid;place-items:start center;padding:8px;box-sizing:border-box}elwa-ueberschuss-card{width:100%;max-width:760px}</style>
<elwa-ueberschuss-card></elwa-ueberschuss-card>"""
function = """data => {
  const watts=(w)=>({state:String(w),attributes:{unit_of_measurement:'W'}});
  const card=document.querySelector('elwa-ueberschuss-card');
  card.hass={states:{
    'sensor.test_soll':{state:String(data.target),attributes:{unit_of_measurement:'W',mode:'shadow',
      reason:data.reason,data_valid:data.valid,reserve_w:25,start_export_w:200,grid_sensor:'sensor.grid',
      heater_sensor:'sensor.heat',pv_sensor:'sensor.pv',battery_sources:data.sources,profile:"Ausgewogen",soc_min_pct:88,temperature_sensor:"sensor.tank",battery_1_sensor:'sensor.b1',battery_3_sensor:'sensor.b3'}},
    'sensor.grid':watts(data.grid),'sensor.heat':watts(data.actual),'sensor.pv':watts(data.pv),
    'sensor.b1':watts(data.b1),'sensor.b3':watts(data.b3),'sensor.b4':watts(data.b4||0),
    'sensor.tank':data.tank??{state:"52.3",attributes:{unit_of_measurement:"°C"}}}};
}"""

def show(page, actual=0, target_w=0, grid=-500, pv=2700, b1=600, b3=600, reason="Sollwert stabil", valid=True):
    page.evaluate(function,dict(actual=actual,target=target_w,grid=grid,pv=pv,b1=b1,b3=b3,reason=reason,valid=valid))

def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),
                                     args=["--no-sandbox","--disable-gpu"])
        page=browser.new_page(viewport={"width":414,"height":920},device_scale_factor=2)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.set_content(doc)
        page.add_script_tag(path=str(js))
        page.evaluate("document.querySelector('elwa-ueberschuss-card').setConfig({entity:'sensor.test_soll'})")
        card=page.locator("elwa-ueberschuss-card")
        h=card.locator(".hero")
        show(page,actual=0,target_w=2950)
        assert h.get_attribute("data-heat")=="0.000", "Soll allein darf niemals glühen"
        assert card.locator("svg.rod #rod-actual").text_content()=="0 W"
        assert h.get_attribute("data-heating")=="false"
        assert card.locator(".bubble-rise").first.evaluate("n=>getComputedStyle(n).visibility")=="hidden"
        show(page,actual=1.3,target_w=2950)
        assert h.get_attribute("data-heat")=="0.000", "Standby darf nicht glühen"
        show(page,actual=1200,target_w=2950)
        assert h.get_attribute("data-heat")=="0.343"
        assert card.locator("svg.rod #rod-actual").text_content()=="1.200 W"
        assert card.locator(".stats").text_content().strip()=="Heizvorgabe · Vorschau2.950 W"
        assert card.locator(".bubble-rise").first.evaluate("n=>getComputedStyle(n).visibility")=="visible"
        show(page,actual=2850,target_w=300,grid=1000,reason="Sofort reduziert: weniger freier Überschuss")
        assert h.get_attribute("data-heat")=="0.814" and card.locator("#status").inner_text()=="Regelt runter"
        assert card.locator("#gridnote").inner_text()=="Bezug"
        assert card.locator("#gridfrom").inner_text()=="Netz"
        assert card.locator("#gridto").inner_text()=="Hausnetz"
        show(page,actual=400,target_w=300,grid=-25)
        assert h.get_attribute("data-heat")=="0.114" and card.locator("#gridnote").inner_text()=="Einspeisung"
        assert card.locator("#gridfrom").inner_text()=="Hausnetz"
        assert card.locator("#gridto").inner_text()=="Netz"
        show(page,b1=-100,b3=150)
        assert card.locator("#batline").evaluate("n=>n.classList.contains('mixed')")
        show(page,b1=-125,b3=0)
        assert card.locator("#batfrom").inner_text()=="Akkus"
        assert card.locator("#batto").inner_text()=="Hausnetz"
        show(page,b1=100,b3=100)
        assert card.locator("#batfrom").inner_text()=="Hausnetz"
        assert card.locator("#batto").inner_text()=="Akkus"
        page.evaluate(function,dict(actual=400,target=300,grid=-25,pv=2200,b1=100,b3=150,b4=20,
                             valid=True,reason="Sollwert stabil",sources=[
                             {"entity":"sensor.b1","inverted":False},{"entity":"sensor.b3","inverted":True},
                             {"entity":"sensor.b4","inverted":False}]))
        assert card.locator("#batline").evaluate("n=>n.classList.contains('mixed')")
        assert card.locator("#batt").inner_text()=="+120 / −150 W"
        assert "SOC 88 %" in card.locator("#battstate").inner_text()
        assert card.locator("svg.rod #rod-temperature").text_content()=="52,3 °C"
        page.evaluate(function,dict(actual=400,target=300,grid=-25,pv=2200,b1=100,b3=150,
                      valid=True,reason="Sollwert stabil",tank={"state":"42.1",
                      "attributes":{"unit_of_measurement":"°C"},"last_reported":"2025-01-01T00:00:00Z"}))
        assert card.locator("svg.rod #rod-temperature").text_content()=="– °C"
        assert "Ausgewogen" in card.locator("#allow").inner_text()
        show(page,actual="unavailable",valid=False,reason="<img src=x onerror=alert(1)>")
        assert h.get_attribute("data-heat")=="0.000"
        assert card.locator("#reason").inner_text().startswith("<img")
        assert card.locator("#reason img").count()==0
        assert card.bounding_box()["width"] <= 414
        page.set_viewport_size({"width":850,"height":800})
        show(page,actual=2200,target_w=2400)
        assert card.locator(".main").evaluate("e=>getComputedStyle(e).gridTemplateColumns").count("px")==2
        page.set_viewport_size({"width":414,"height":720})
        assert card.locator(".main").evaluate("e=>getComputedStyle(e).gridTemplateColumns").count("px")<=1

        if media_dir := os.environ.get("ELWA_MEDIA_DIR"):
            out=Path(media_dir); out.mkdir(parents=True,exist_ok=True)
            page.wait_for_timeout(600)
            # Fixed 414px mobile canvas; capture the genuinely rendered card.
            height=math.ceil(card.bounding_box()["height"])+16
            height += height%2
            page.set_viewport_size({"width":414,"height":height})
            keyframes=[
                (0,0,1800,-1400,2400,500,500,"Auf stabilen Überschuss warten"),
                (1,450,1800,-1050,2500,500,500,"Freien Überschuss langsam übernehmen"),
                (2,1250,2200,-600,3000,350,400,"Freien Überschuss langsam übernehmen"),
                (3,2300,2800,-320,3500,200,200,"Freien Überschuss langsam übernehmen"),
                (4,2800,2800,-25,3650,150,150,"Sollwert stabil"),
                (5,2800,295,2500,600,0,0,"Sofort reduziert: weniger freier Überschuss"),
                (6,1900,295,1580,600,0,0,"Sofort reduziert: weniger freier Überschuss"),
                (7,295,295,-25,600,0,0,"Sollwert stabil"),
                (8,0,0,0,220,0,0,"Überschuss reicht nicht zum Heizen"),
            ]
            show(page,actual=0,target_w=1800,grid=-1400)
            for i in range(108):
                now=min(8,i/12)
                ix=min(len(keyframes)-2,int(now))
                a,b=keyframes[ix],keyframes[ix+1]
                f=now-a[0]; step=b if f>=1 else a
                def mix(j): return a[j] if ix==4 and j in {3,4,5,6} else round(a[j]+(b[j]-a[j])*f)
                if now>=8:step=keyframes[-1]
                show(page,actual=mix(1),target_w=step[2],grid=mix(3),pv=mix(4),b1=mix(5),b3=mix(6),reason=step[7])
                page.wait_for_timeout(40)
                page.screenshot(path=str(out/f"frame-{i:04d}.png"))
        assert not errors,errors
        print("Chromium: mobile/desktop, Istwert direkt im Gerätedisplay, Glühen, Bläschen, Netzrichtung, mehrere Akkus, SOC/Pufferanzeige, Quellenfehler, Text-Escaping: PASS")
        browser.close()
if __name__=="__main__":
    main()
