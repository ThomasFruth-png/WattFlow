"""Check date filters, layout, and rendering frozen costs independent of price label."""
from pathlib import Path
import os
from playwright.sync_api import expect, sync_playwright
base=Path(__file__).resolve().parents[1]
out=Path(os.environ.get("ELWA_PREVIEW_OUTPUT","/tmp/elwa-v041-preview"))
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/tmp/chromium"),args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1100,"height":700},device_scale_factor=1.5)
    errors=[]; rem=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("request",lambda r: rem.append(r.url) if r.url.startswith(("http:","https:")) else None)
    page.goto(Path(os.environ.get("ELWA_ARCHIVE_DEMO_PATH",str(base/"Demo-Zwei-Reiter.html"))).resolve().as_uri())
    page.get_by_role("button",name="Archiv",exact=True).click()
    card=page.locator("elwa-archiv")
    assert "0,38" in card.locator(".cost b").inner_text()
    assert "28,00" in card.locator("#body").inner_text()
    assert "33,00" in card.locator("#body").inner_text()
    assert "0,16 kWh" in card.locator("#notice").inner_text()
    page.screenshot(path=str(out/"ELWA-Archiv-Heute.png"),full_page=True)
    card.get_by_role("button",name="Monat",exact=True).click()
    assert card.locator("#body tr").count()==3
    assert "3,09" in card.locator(".cost b").inner_text()
    card.get_by_role("button",name="Jahr",exact=True).click()
    assert card.locator("#body tr").count()==4
    card.locator("#date").fill("2026-11-30")
    card.get_by_role("button",name="Tag",exact=True).click()
    assert "0,59" in card.locator(".cost b").inner_text()
    card.get_by_role("button",name="Heute",exact=True).click()
    assert "0,38" in card.locator(".cost b").inner_text()
    page.evaluate("()=>{mock.rate=.49;hist.refresh(true)}")
    assert "0,38" in card.locator(".cost b").inner_text() and "49,00" in card.locator("#rate").inner_text()
    compare=card.get_by_role("button",name="Mit Vorjahr vergleichen")
    comparison=card.locator("#comparison")
    assert compare.get_attribute("aria-pressed")=="false"
    assert not comparison.is_visible()
    assert page.evaluate("()=>archiveQueries.some(q=>q.year===2025)") is False
    compare.click()
    expect(comparison.locator("#active-period")).to_have_text("11.12.2026")
    expect(comparison.locator("#prior-period")).to_have_text("11.12.2025")
    costs=comparison.get_by_role("row",name="Netzkosten")
    expect(costs).to_contain_text("0,38")
    expect(costs).to_contain_text("1,21")
    expect(costs).to_contain_text("Teilwert")
    assert costs.locator("td").last.inner_text()=="–"  # unfinished today isn't compared as a completed day
    expect(comparison.locator("#compare-status")).to_contain_text("Heute ist noch nicht abgeschlossen")
    assert page.evaluate("()=>archiveQueries.some(q=>q.year===2025)") is True

    card.get_by_role("button",name="Monat",exact=True).click()
    expect(comparison.locator("#active-period")).to_have_text("01.12.2026 bis 11.12.2026")
    expect(comparison.locator("#prior-period")).to_have_text("01.12.2025 bis 11.12.2025")
    expect(comparison.locator("#prior-coverage")).to_contain_text("2 von 11")
    expect(costs).to_contain_text("3,13")  # Dec 12 (10,92 EUR) is NOT summed
    assert "14,05" not in costs.inner_text()
    expect(comparison.locator("#compare-status")).to_contain_text("Teilwerte")
    cost_cells=costs.locator("td")
    assert cost_cells.last.inner_text()=="–"

    card.get_by_role("button",name="Jahr",exact=True).click()
    expect(comparison.locator("#active-period")).to_have_text("01.01.2026 bis 11.12.2026")
    expect(comparison.locator("#prior-period")).to_have_text("01.01.2025 bis 11.12.2025")
    expect(costs).to_contain_text("3,73")

    card.locator("#date").fill("2026-11-30")
    card.get_by_role("button",name="Tag",exact=True).click()
    expect(comparison.locator("#active-period")).to_have_text("30.11.2026")
    expect(comparison.locator("#prior-period")).to_have_text("30.11.2025")
    expect(cost_cells.last).to_contain_text("0,01")  # complete days; difference uses frozen archived costs
    expect(cost_cells.last).to_contain_text("-")

    card.locator("#date").fill("2026-12-10")
    expect(comparison.locator("#prior-coverage")).to_have_text("Keine Archivdaten")
    assert cost_cells.nth(1).inner_text()=="–"  # no invented prior-year zero

    # Leap day: roll back to February's end and make it explicit.
    page.evaluate("()=>{mock.today='2028-02-29';hist.refresh(true)}")
    card.get_by_role("button",name="Heute",exact=True).click()
    expect(comparison.locator("#prior-period")).to_have_text("28.02.2027")
    expect(comparison.locator("#compare-status")).to_contain_text("Den 29. Februar gibt es im Vorjahr nicht")

    page.evaluate("()=>{mock.today='2026-12-11';hist.refresh(true)}")
    expect(comparison.locator("#prior-period")).to_have_text("11.12.2025")
    expect(costs).to_contain_text("1,21")
    page.screenshot(path=str(out/"ELWA-Archiv-Vorjahr.png"),full_page=True)

    page.set_viewport_size({"width":360,"height":680})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(comparison).to_be_visible()
    compare.click()
    assert not comparison.is_visible()
    page.set_viewport_size({"width":360,"height":680})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors and not rem,(errors,rem)
    print("Archiv mobil/desktop: Heute, Datum, Monat, Jahr, alter Betrag stabil, Vorjahresoption (Datumsgrenze, Lücken, Schaltjahr), kein Onlinezugriff: PASS.")
