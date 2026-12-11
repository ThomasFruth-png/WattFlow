"""Check the real packaged view and offline scenario controls."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

base=Path(__file__).resolve().parents[1]
out=Path(os.environ.get("ELWA_PREVIEW_OUTPUT",str(base)))
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),args=["--no-sandbox","--disable-gpu"])
    page=browser.new_page(viewport={"width":428,"height":920},device_scale_factor=2)
    errors=[]
    network=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("request",lambda r: network.append(r.url) if r.url.startswith(("http:","https:")) else None)
    page.goto((base/"Demo-offline.html").as_uri())
    p=page.locator("elwa-energie-seite")
    page.wait_for_timeout(650)
    energy=lambda field:p.locator("#energy_"+field+" strong").text_content()
    assert p.locator("#daily-title").text_content()=="Heute"
    assert energy("import")=="1,24" and energy("export")=="2,85" and energy("heater")=="3,26"
    assert energy("battery_charge")=="4,59" and energy("battery_discharge")=="0,93"
    assert p.locator(".daily-tile:visible").count()==7
    assert p.locator(".daily").evaluate("e => !!e.previousElementSibling.matches('.bus-panel')")
    assert p.locator("#rod-actual").text_content()=="2.800 W"
    assert p.locator("#rod-temperature").text_content()=="52,3 °C"
    assert "52,3" not in p.locator(".thermal-foot").text_content()
    assert p.locator("svg.rod").evaluate("""svg=>{
        const lcd=svg.querySelector('#rod-lcd').getBBox();
        const text=['#lcd-power','#rod-actual','#lcd-temperature','#rod-temperature'].map(id=>svg.querySelector(id));
        return text.every((e,i)=>{
            const b=e.getBBox(), baseline=e.y.baseVal.getItem(0).value;
            return b.x>=lcd.x && b.x+b.width<=lcd.x+lcd.width && b.y>=lcd.y && b.y+b.height<=lcd.y+lcd.height &&
              (!i||baseline>text[i-1].y.baseVal.getItem(0).value);
        });
    }""")
    p.locator(".thermal").screenshot(path=str(out/"ELWA-Display-Temperatur.png"),animations="allow")
    assert p.locator("#grid-wire").evaluate("el=>el.classList.contains('active')&&!el.classList.contains('reverse')")
    assert p.locator(".pack").count()==2
    assert p.locator(".pack-title").all_text_contents()==["Marstek L1","Marstek L3"]
    assert p.locator(".pack-soc").all_text_contents()==["82 %","76 %"]
    assert p.locator(".pack-state").all_text_contents()==["Haus → Akku · Lädt","Haus → Akku · Lädt"]
    assert p.locator("#devices").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(out/"ELWA-Energieansicht-iPhone.png"),full_page=True)

    page.get_by_role("button",name="Akkus im Wechsel").click()
    assert p.locator(".pack-state").all_text_contents()==["Haus → Akku · Lädt","Akku → Haus · Entlädt"]
    assert p.locator("#rod-actual").text_content()=="1.190 W"
    assert p.locator("#rod-temperature").text_content()=="52,7 °C"
    page.get_by_role("button",name="Wolke").click()
    assert p.locator("#grid-wire").evaluate("el=>el.classList.contains('reverse')")
    assert energy("import")=="1,29" and energy("export")=="2,85" and energy("heater")=="3,31"
    assert p.locator("#rod-actual").text_content()=="2.360 W"
    assert p.locator("#proposal").text_content()=="295 W"
    page.get_by_role("button",name="Nacht").click()
    assert p.locator(".thermal").get_attribute("data-heating")=="false"
    assert p.locator("#rod-temperature").text_content()=="48,2 °C"
    assert p.locator(".bubble-rise").first.evaluate("n=>getComputedStyle(n).visibility")=="hidden"
    assert p.locator(".pack-state").all_text_contents()==["Akku → Haus · Entlädt","Akku → Haus · Entlädt"]
    p.locator("#device-overview summary").click()
    assert p.locator("#device-overview details").get_attribute("open") is not None
    p.locator("#device-overview summary").click()

    for sensor, expected in [
        (None,"– °C"),
        ({"state":"unavailable","attributes":{"unit_of_measurement":"°C"}},"– °C"),
        ({"state":" ","attributes":{"unit_of_measurement":"°C"}},"– °C"),
        ({"state":"52.3","attributes":{"unit_of_measurement":"°F"}},"– °C"),
        ({"state":"52.3","attributes":{"unit_of_measurement":"°C"},"last_updated":"2025-01-01T00:00:00Z"},"– °C"),
        ({"state":"0","attributes":{"unit_of_measurement":"°C"}},"0 °C"),
    ]:
        p.evaluate("""(card,sensor)=>{
            const states={...card.lastHass.states};
            if (sensor===null) delete states["sensor.temp"]; else states["sensor.temp"]=sensor;
            card.hass={...card.lastHass,states};
        }""",sensor)
        assert p.locator("#rod-temperature").text_content()==expected
    page.set_viewport_size({"width":320,"height":740})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # Optional mapping, zero vs missing, correct conversion and live-independent counters.
    p.evaluate("""(card)=>{
        const states={...card.lastHass.states};
        const sh=Object.values(states).find(s=>s.attributes?.mode==="shadow");
        const data=(state,u)=>({state,attributes:{unit_of_measurement:u}});
        sh.attributes.data_valid=false;
        states["sensor.day_import"]=data("620","Wh");
        states["sensor.day_export"]=data("0.0016","MWh");
        states["sensor.day_heater"]=data("0","kWh");
        states["sensor.day_house"]=data("-3","kWh");
        states["sensor.day_pv"]=data("1200","W");
        states["sensor.day_charge"]=data("unavailable","kWh");
        delete states["sensor.day_discharge"];
        card.hass={...card.lastHass,states};
    }""")
    assert energy("import")=="0,62" and energy("export")=="1,60" and energy("heater")=="0,00"
    for field in ("pv","house","battery_charge","battery_discharge"):
        assert energy(field)=="–"
        assert p.locator("#energy_"+field+" .daily-hint").text_content()=="Kein Messwert"
    p.evaluate("""(card)=>{
        const states={...card.lastHass.states};
        const sh=Object.values(states).find(s=>s.attributes?.mode==="shadow");
        delete sh.attributes.daily_energy_sources;
        card.hass={...card.lastHass,states};
    }""")
    assert p.locator(".daily-tile:visible").count()==0
    assert p.locator("#daily-empty").is_visible()
    page.set_viewport_size({"width":1080,"height":770})
    page.get_by_role("button",name="Sonne").click()
    page.wait_for_timeout(630)
    assert p.locator(".stage").evaluate("e=>getComputedStyle(e).gridTemplateColumns").count("px")==2
    page.screenshot(path=str(out/"ELWA-Energieansicht-Desktop.png"),full_page=True)
    page.set_viewport_size({"width":428,"height":940})
    page.screenshot(path=str(out/"ELWA-Tagesbilanz-iPhone.png"),full_page=True)
    assert not errors,errors
    assert not network,network
    browser.close()
    print("Chromium: iPhone/Desktop, vier bedienbare Demofälle, Watt und Puffertemperatur im selben Display, Temperatur fehlt/veraltet, Tagesenergie korrekt in kWh (Wh/MWh, Null, unbekannt, falsche Einheit), getrennte Akku-Richtung, SOC, Heizpause, keine externen Requests: PASS")
