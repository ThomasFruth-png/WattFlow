"""Both browser cards: popup is inert, guarded actions explicit; no HA connection."""
from pathlib import Path
import os

from playwright.sync_api import sync_playwright

base=Path(__file__).resolve().parents[1]
out=Path(os.environ.get("ELWA_PREVIEW_OUTPUT","/tmp/elwa-manual-preview"))
out.mkdir(parents=True,exist_ok=True)
mock="""arg => {
  const card=document.querySelector(arg.card);
  const measured=arg.actual===null?"unavailable":String(arg.actual);
  const report=new Date().toISOString();
  card.hass={
    user:{is_admin:arg.admin},
    states:{
      "sensor.demo":{state:String(arg.target),last_reported:report,attributes:{mode:arg.mode,
        unit_of_measurement:"W",fault:arg.fault, stop_status:arg.stop, data_valid:true,reason:arg.reason,grid_sensor:"sensor.grid",
        heater_sensor:"sensor.heat",temperature_sensor:"sensor.tank",house_power_w:arg.house,
        manual_entry_id:"fake-ha-entry",manual_available:true,
        manual_min_w:100,manual_cap_w:500,manual_max_min:30,
        manual_remaining_s:arg.mode==="manual"?745:null,manual_target_w:375}},
      "sensor.grid":{state:String(arg.grid),last_reported:report,attributes:{unit_of_measurement:"W"}},
      "sensor.tank":{state:"52.3",last_reported:report,attributes:{unit_of_measurement:"°C"}},
      "sensor.heat":{state:measured,last_reported:report,attributes:{unit_of_measurement:"W"}},
    },
    callService:async(...a)=>{window.calls.push(a);}
  };
}"""

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),
                               args=["--no-sandbox","--disable-gpu"])
    for kind in ("elwa-energie-seite","elwa-ueberschuss-card"):
        page=browser.new_page(viewport={"width":375,"height":920},device_scale_factor=2)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.set_content('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'
                        f'<style>html{{color-scheme:dark;background:#0d141a}}</style><{kind}></{kind}>')
        page.add_script_tag(path=str(base/"www"/(kind+".js")))
        card=page.locator(kind)
        card.evaluate("(e)=>e.setConfig({entity:'sensor.demo'})")
        page.evaluate("window.calls=[]")

        def display(mode="shadow",actual=1.3,fault=False,admin=True,house=800,grid=0,target=300,reason="Test",stop=None):
            page.evaluate(mock,dict(card=kind,mode=mode,actual=actual,fault=fault,admin=admin,house=house,grid=grid,target=target,reason=reason,stop=stop))

        def lamp(label):
            assert card.locator("#rod-led").get_attribute("data-state")==label

        display()
        lamp("idle")
        if kind=="elwa-energie-seite":
            assert card.locator("#house").inner_text()=="≈ 800 W"
            display(house=None)
            assert card.locator("#house").inner_text()=="–"
        display(actual=424)
        lamp("heating")
        display(mode="manual")
        lamp("waiting")
        display(mode="manual",actual=None,fault=True)
        lamp("fault")
        display(actual=None)
        lamp("unknown")

        display()
        card.get_by_role("button",name="ELWA öffnen").click()
        dialog=card.get_by_role("region",name="AC ELWA 2")
        assert dialog.is_visible()
        assert not card.locator("#device-overview").is_visible()
        assert dialog.locator("#rod-temperature").text_content()=="52,3 °C"
        assert dialog.locator("#detail-mode-text").text_content()=="Aus · Vorschau"
        assert dialog.locator("#detail-auto-state").text_content()=="Aus"
        assert dialog.locator("svg.rod").count()==1
        assert dialog.locator("svg.rod").evaluate("""svg => {
            const lamp = svg.querySelector('#rod-led');
            const b = lamp.getBBox(), brand = svg.querySelector('#rod-brand').getBBox();
            const face = svg.querySelector('#rod-lcd').getBBox();
            return b.x > brand.x + brand.width + 5 && b.y + b.height < face.y
              && Math.abs(b.x + b.width/2 - (face.x+face.width)) <= 3;
        }""")
        assert card.locator("svg.rod").count()==1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("window.calls")==[]
        assert dialog.get_by_label("Wunschleistung (W)").input_value()=="500"
        dialog.get_by_label("Wunschleistung (W)").fill("700")
        dialog.get_by_role("button",name="Manuell starten").click()
        assert page.evaluate("window.calls")==[]
        dialog.get_by_label("Wunschleistung (W)").fill("375")
        dialog.get_by_label("Laufzeit (min)").fill("15")
        if kind=="elwa-energie-seite":
            dialog.screenshot(path=str(out/"ELWA-Untermenue-Einstellen.png"))
        dialog.get_by_role("button",name="Manuell starten").click()
        assert page.evaluate("window.calls")==[["elwa_ueberschuss","manual_start",{"entry_id":"fake-ha-entry","power_w":375,"duration_min":15}]]
        display(mode="manual",actual=275)
        lamp("heating")
        assert dialog.locator("#detail-mode-text").text_content()=="Manuell aktiv"
        assert dialog.locator("#rod-actual").text_content()=="275 W"
        assert dialog.locator(".bubble-rise").first.evaluate("n => getComputedStyle(n).visibility")=="visible"
        if kind=="elwa-energie-seite":
            dialog.screenshot(path=str(out/"ELWA-Untermenue-Manuell-aktiv.png"))
        assert "12:25" in dialog.locator("#manual-state").inner_text()
        assert "375 W" in dialog.locator("#manual-state").inner_text()
        dialog.get_by_role("button",name="Steuerung ausschalten").click()
        assert page.evaluate("window.calls")[1]==["elwa_ueberschuss","stop_control",{"entry_id":"fake-ha-entry"}]
        display(mode="shadow",stop="pending",target=0)
        assert dialog.get_by_role("button",name="Steuerung ausschalten").is_disabled()
        assert "Rückmeldung steht noch aus" in dialog.locator("#control-device-state").inner_text()
        display(mode="shadow",stop="confirmed",target=0)
        assert "0 W Sollwert" in dialog.locator("#control-device-state").inner_text()
        dialog.get_by_role("button",name="Zurück zur Übersicht").click()
        assert not dialog.is_visible()
        assert card.locator("#device-overview").is_visible()
        assert card.locator("#device-overview svg.rod").count()==1
        assert card.locator("#rod-open").evaluate("e => e.getRootNode().activeElement === e")
        display(mode="active")
        card.get_by_role("button",name="ELWA öffnen").click()
        assert not dialog.get_by_role("button",name="Manuell starten").is_visible()
        assert "Schalte die Automatik aus" in dialog.locator("#manual-state").inner_text()
        assert dialog.locator("#detail-mode-text").text_content()=="Automatik aktiv"
        assert dialog.locator("#detail-auto-state").text_content()=="Aktiv"
        display(mode="active",grid=-428,target=0,reason="Startüberschuss wird bestätigt")
        assert "428 W" in dialog.locator("#detail-notice-title").inner_text()
        assert "Startüberschuss stabil" in dialog.locator("#detail-notice-reason").inner_text()
        if kind=="elwa-energie-seite":
            dialog.screenshot(path=str(out/"ELWA-Aus-und-Wartegrund.png"))
        dialog.get_by_role("button",name="Steuerung ausschalten").click()
        assert page.evaluate("window.calls")[2]==["elwa_ueberschuss","stop_control",{"entry_id":"fake-ha-entry"}]
        display(mode="shadow",stop="confirmed",grid=-428,target=0)
        assert dialog.get_by_role("button",name="Steuerung ausschalten").is_disabled()
        assert "Vorschau sendet keine Heizbefehle" in dialog.locator("#detail-notice-reason").inner_text()
        if kind=="elwa-energie-seite":
            display(mode="active",actual=1620)
            dialog.screenshot(path=str(out/"ELWA-Untermenue-Auto-aktiv.png"))
        dialog.get_by_role("button",name="Zurück zur Übersicht").click()
        display(admin=False)
        card.get_by_role("button",name="ELWA öffnen").click()
        assert "Administrator" in dialog.locator("#manual-state").inner_text()
        assert not dialog.get_by_role("button",name="Manuell starten").is_visible()
        assert len(page.evaluate("window.calls"))==3
        dialog.get_by_role("button",name="Zurück zur Übersicht").click()
        display(fault=True,actual=None)
        card.get_by_role("button",name="ELWA öffnen").click()
        assert dialog.locator("#detail-mode-text").text_content()=="Störung · Steuerung aus"
        assert not dialog.get_by_role("button",name="Manuell starten").is_visible()
        assert len(page.evaluate("window.calls"))==3
        display(fault=True,stop="unconfirmed",grid=0,target=0)
        assert "Stopp nicht bestätigt" in dialog.locator("#detail-notice-title").inner_text()
        assert "Timeout" in dialog.locator("#detail-notice-reason").inner_text()
        if kind=="elwa-energie-seite":
            dialog.screenshot(path=str(out/"ELWA-Stoerungsanzeige.png"))
        display(mode="active",grid=-428,actual=None)
        assert "Istleistung fehlt" in dialog.locator("#detail-notice-reason").inner_text()
        display(mode="active",grid=-428,admin=False)
        assert dialog.get_by_role("button",name="Steuerung ausschalten").is_disabled()
        display(mode="active",grid=-428,actual=600)
        assert not dialog.locator("#detail-notice").is_visible()
        assert len(page.evaluate("window.calls"))==3
        assert not errors,errors
    browser.close()
    print("Chromium: beide Karten: ELWA-Geräteansicht, Watt und Temperatur im animierten Display, Modusstatus, Zurück mit Fokus, Start/Stopp, Grenzen, Countdown sowie Auto- und Admin-Sperre: PASS")
