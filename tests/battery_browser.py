"""Drive per-battery details and motion through the delivered offline dashboard."""
from pathlib import Path
import os

from playwright.sync_api import expect, sync_playwright

base=Path(__file__).resolve().parents[1]
out=Path(os.environ.get("ELWA_PREVIEW_OUTPUT","/tmp/elwa-v044-preview"))
out.mkdir(parents=True,exist_ok=True)

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/tmp/chromium"),
                               args=["--no-sandbox","--disable-gpu"])
    for width in (360,1280):
        page=browser.new_page(viewport={"width":width,"height":920},device_scale_factor=1.5)
        errors=[]; requests=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.on("request",lambda r: requests.append(r.url) if r.url.startswith(("http:","https:")) else None)
        page.goto((base/"Demo-Zwei-Reiter.html").as_uri())
        card=page.locator("elwa-energie-seite")
        l1=card.get_by_role("button",name="Marstek L1 öffnen")
        l3=card.get_by_role("button",name="Marstek L3 öffnen")
        expect(l1).to_be_visible()
        for w in [width]:
            dimensions=card.locator(".stage").evaluate("""e => {
                const dims=el=>{const r=el.getBoundingClientRect();return [r.width,r.height]};
                return [dims(e.querySelector('.thermal')),dims(e.querySelector('.storage-panel'))];
            }""")
            assert abs(dimensions[0][0]-dimensions[1][0])<1.5, (w,dimensions)
            assert abs(dimensions[0][1]-dimensions[1][1])<1.5, (w,dimensions)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.get_by_role("button",name="Akkus im Wechsel").click()
        expect(l1).to_have_attribute("data-dir","in")
        expect(l3).to_have_attribute("data-dir","out")
        current=lambda n,k:n.locator(".pack-flow-particle").first.evaluate(f"el=>getComputedStyle(el).{k}")
        assert current(l1,"animationDirection")=="normal"
        assert current(l3,"animationDirection")=="reverse"
        assert current(l1,"animationName")==current(l3,"animationName")=="ac-flow"
        if width==1280:
            card.locator(".stage").screenshot(path=str(out/"ELWA-und-Marstek-gleichgross.png"),animations="allow")
        page.evaluate("""() => {
          window.packCommands=[];
          document.querySelector('elwa-energie-seite').lastHass.callService=(...args)=>window.packCommands.push(args);
        }""")
        l1.click()
        view=card.get_by_role("region",name="Marstek L1",exact=True)
        expect(view.locator("#battery-badge")).to_have_attribute("data-mode","in")
        field=lambda name:card.locator("#battery-view dl div").filter(has=page.locator("dt",has_text=name)).locator("dd")
        assert view.locator("svg.pack-art #pack-front-detail").count()==1
        assert view.locator("svg.pack-art rect[fill='url(#pack-front-detail)']").count()==1
        assert card.locator("svg.pack-art #pack-front-0").count()==1
        expect(field("Akkutemperatur")).to_have_text("26,4 °C")
        expect(field("Heute geladen")).to_have_text("2,31 kWh")
        expect(field("Handbetrieb")).to_have_text("Aus")
        expect(field("Kapazität")).to_have_text("2,56 kWh")
        expect(view.locator("#battery-portrait .pack-power")).to_have_text("+270 W")
        view.get_by_text("Akku und Zellen",exact=True).click()
        expect(field("Kleinste Zellspannung")).to_have_text("3,319 V")
        view.get_by_role("button",name="Zurück zur Übersicht").click()
        assert l1.evaluate("e=>e.getRootNode().activeElement===e")

        l3.click()
        view=card.get_by_role("region",name="Marstek L3",exact=True)
        expect(view.locator("#battery-badge")).to_have_attribute("data-mode","out")
        expect(field("Akkutemperatur")).to_have_text("24,8 °C")
        expect(field("Heute geladen")).to_have_text("1,88 kWh")
        expect(view.locator("#battery-portrait .pack-power")).to_have_text("−110 W")
        assert page.evaluate("window.packCommands")==[]
        if width==1280:
            view.screenshot(path=str(out/"Marstek-L3-OmniBattery-Details.png"),animations="allow")
        else:
            view.screenshot(path=str(out/"Marstek-L3-OmniBattery-Mobil.png"),animations="allow")

        # Lost, stale, and not mapped are distinct from a measured zero.
        page.evaluate("""() => {
          const c=document.querySelector('elwa-energie-seite'),h=c.lastHass,s=h.states;
          s['sensor.omni_demo_3_temp'].state='unavailable';
          s['sensor.ac3'].last_reported='2000-01-01T00:00:00Z';
          c.hass=h;
        }""")
        expect(view.locator("#battery-badge-label")).to_have_text("Kein Messwert")
        expect(field("Akkutemperatur")).to_have_text("–")
        expect(view.locator("#battery-portrait .pack-power")).to_have_text("–")
        assert current(view.locator("#battery-portrait"),"display")=="none"
        page.evaluate("""() => {
          const c=document.querySelector('elwa-energie-seite'),h=c.lastHass;
          delete h.states[c.config.entity].attributes.battery_sources[1].omni;
          c.hass=h;
        }""")
        expect(view.locator("#battery-source-note")).to_contain_text("Keine OmniBattery-Zusatzwerte")
        expect(field("Akkutemperatur")).to_have_count(0)
        expect(card.locator("#battery-diagnostics")).not_to_be_visible()
        view.get_by_role("button",name="Zurück zur Übersicht").click()
        page.get_by_role("button",name="Wolke",exact=True).click()
        expect(l1).to_have_attribute("data-dir","idle")
        assert current(l1,"display")=="none"
        page.get_by_role("button",name="Akkus im Wechsel").click()
        page.emulate_media(reduced_motion="reduce")
        assert current(l1,"animationName")==current(l3,"animationName")=="none"
        assert not errors and not requests,(errors,requests)
        page.close()
    browser.close()
    print("Gleich große ELWA-/Speicherfenster mobil und Desktop; animierte Richtungen, Leerlauf, reduzierte Bewegung, korrekte OmniBattery-Trennung, fehlende Werte und keine Befehle: PASS.")
