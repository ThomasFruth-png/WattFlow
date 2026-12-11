"""Use the delivered offline HTML with real button clicks and no network."""
from pathlib import Path
import os

from playwright.sync_api import sync_playwright

base=Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/tmp/chromium"),
                               args=["--no-sandbox","--disable-gpu"])
    for width in (360,1280):
        page=browser.new_page(viewport={"width":width,"height":920},device_scale_factor=1)
        requests=[]
        errors=[]
        page.on("request",lambda r: requests.append(r.url) if r.url.startswith(("http:","https:")) else None)
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.goto((base/"Demo-Zwei-Reiter.html").as_uri())
        card=page.locator("elwa-energie-seite")
        menu=card.get_by_role("region",name="AC ELWA 2")
        page.get_by_role("button",name="Akkus im Wechsel").click()
        card.get_by_role("button",name="ELWA öffnen").click()
        assert menu.locator("#detail-mode-text").inner_text()=="Automatik aktiv"
        assert not menu.get_by_role("button",name="Manuell starten").is_visible()
        menu.get_by_role("button",name="Zurück zur Übersicht").click()
        page.get_by_role("button",name="Sonne",exact=True).click()
        card.get_by_role("button",name="ELWA öffnen").click()
        menu.get_by_label("Wunschleistung (W)").fill("375")
        menu.get_by_label("Laufzeit (min)").fill("15")
        assert menu.locator("#detail-mode-text").inner_text()=="Aus · Vorschau"
        menu.get_by_role("button",name="Manuell starten").click()
        assert menu.locator("#detail-mode-text").inner_text()=="Manuell aktiv"
        assert menu.locator("#rod-actual").text_content()=="375 W"
        assert menu.locator("#rod-temperature").text_content()=="52,3 °C"
        assert menu.locator("#manual-state").inner_text()=="Läuft noch 15:00 min · Limit 375 W"
        assert menu.locator(".bubble-rise").first.evaluate("n => getComputedStyle(n).visibility")=="visible"
        if width==1280:
            out=Path(os.environ.get("ELWA_PREVIEW_OUTPUT","/tmp/elwa-v042-preview"))
            out.mkdir(parents=True,exist_ok=True)
            menu.screenshot(path=str(out/"ELWA-Untermenue-Desktop.png"))
        menu.get_by_role("button",name="Steuerung ausschalten").click()
        assert menu.locator("#detail-mode-text").inner_text()=="Aus · Vorschau"
        menu.get_by_role("button",name="Zurück zur Übersicht").click()
        assert card.locator("#device-overview").is_visible()
        assert not menu.is_visible()
        page.get_by_role("button",name="ELWA wartet",exact=True).click()
        assert "428 W" in card.locator("#run-title").inner_text()
        assert "Startüberschuss stabil" in card.locator("#run-reason").inner_text()
        card.get_by_role("button",name="ELWA öffnen").click()
        menu.get_by_role("button",name="Steuerung ausschalten").click()
        assert menu.locator("#detail-mode-text").inner_text()=="Aus · Vorschau"
        assert "0 W Sollwert" in menu.locator("#control-device-state").inner_text()
        assert menu.get_by_role("button",name="Steuerung ausschalten").is_disabled()
        menu.get_by_role("button",name="Zurück zur Übersicht").click()
        page.get_by_role("button",name="Störung",exact=True).click()
        assert "Störung" in card.locator("#run-title").inner_text()
        page.get_by_role("button",name="Archiv",exact=True).click()
        assert page.locator("elwa-archiv").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
        assert not requests,requests
        page.close()
    browser.close()
    print("Zwei-Reiter-Offline-Demo auf Telefon und Desktop: ELWA öffnen, Automatikstatus, Manuell starten/stoppen, animiertes Display, zurück, Archiv; kein Netz: PASS.")
