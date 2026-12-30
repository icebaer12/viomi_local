"""Layout check of the dashboard cards in a real browser (Chromium via Playwright).

Renders Viomi Map and Viomi Remote with invented demo data in English, German and "pseudo"
(every German text 40 % longer, as a stand-in for longer languages), at several card widths,
in every state and mode. Fails when a text is cut, an element sticks out of the card or a
JavaScript error occurs.

Run: python tests/frontend/check_layout.py   (needs: pip install playwright; playwright install chromium)
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import sys
import tempfile
import struct
import threading
import zlib
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CARDS = ROOT / "custom_components/viomi_local/frontend/viomi-cards.js"
WIDTHS = (320, 376, 460)  # px; 320 is the narrowest supported card (smaller ones hide texts by design)
STATUS = {
    "en": {"cleaning": "Cleaning", "paused": "Paused", "docked": "Docked, fully charged", "returning": "Returning to dock"},
    "de": {"cleaning": "Reinigt", "paused": "Pausiert", "docked": "Im Dock, voll geladen", "returning": "Kehrt zum Dock zurück"},
}

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<style>
 body{background:#111;color:#e1e1e1;font-family:Roboto,Arial,sans-serif;font-size:14px;margin:12px;
  --secondary-background-color:#282828;--primary-text-color:#e1e1e1;--secondary-text-color:#9b9b9b;--primary-color:#03a9f4;
  --text-primary-color:#fff;--error-color:#db4437;--card-background-color:#1c1c1c}
 .slot{width:__W__px}
</style>
<script>
customElements.define("ha-card", class extends HTMLElement{connectedCallback(){Object.assign(this.style,{background:"#1c1c1c",borderRadius:"12px"});}});
customElements.define("ha-icon", class extends HTMLElement{connectedCallback(){const s=getComputedStyle(this).getPropertyValue("--mdc-icon-size").trim()||"24px";
  Object.assign(this.style,{display:"inline-flex",width:s,height:s,verticalAlign:"middle"});}});
</script>
<script src="cards.js"></script></head><body>
<div class="slot" id="slot"></div><div class="slot" id="slot2" style="margin-top:12px"></div>
<script>
const STATUS=__STATUS__;
const map={state:"2026-12-20T10:00:00+00:00",attributes:Object.assign(__ATTRS__,{entity_picture:"/map.png?token=x"})};
window.hass={language:"__LANG__",
 states:{"vacuum.v":{state:"cleaning",attributes:{friendly_name:"Viomi V8"}},"image.v_map":map,
   "sensor.v_battery":{state:"78",attributes:{device_class:"battery"}},"sensor.v_room":{state:"Living room",attributes:{room_id:11}},
   "switch.v_repeat":{state:"on",attributes:{}}},
 entities:{"vacuum.v":{platform:"viomi_local",device_id:"d"},"image.v_map":{platform:"viomi_local",device_id:"d"},
   "sensor.v_battery":{platform:"viomi_local",device_id:"d"},"sensor.v_room":{platform:"viomi_local",device_id:"d",translation_key:"current_room"},
   "switch.v_repeat":{platform:"viomi_local",device_id:"d",translation_key:"repeat_cleaning"}},
 formatEntityState:(s)=>STATUS[s.state]||s.state, callService:(d,s,data)=>{window.calls.push([s,data]);return Promise.resolve();}};window.calls=[];
function setVac(state){window.hass.states["vacuum.v"]={state,attributes:{friendly_name:"Viomi V8"}};
 window.hass.states["sensor.v_room"]=state==="docked"?{state:"unknown",attributes:{}}:{state:"Living room",attributes:{room_id:11}};push();}
function push(){window.hass={...window.hass,states:{...window.hass.states}};card.hass=window.hass;remote.hass=window.hass;}
const card=document.createElement("viomi-map-card");card.setConfig({entity:"vacuum.v",title:"Vacuum"});
document.getElementById("slot").appendChild(card);card.hass=window.hass;
const remote=document.createElement("viomi-remote-card");remote.setConfig({entity:"vacuum.v",title:"Remote control"});
document.getElementById("slot2").appendChild(remote);remote.hass=window.hass;
</script></body></html>"""

# every visible element: inside the card, and no text cut (ellipsis or line clamp)
CHECK = r"""(sel) => {
  const host = document.querySelector(sel).shadowRoot;
  const card = host.querySelector('ha-card').getBoundingClientRect();
  const out = [];
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('.hidden'); };
  host.querySelectorAll('*').forEach((e) => {
    if (!vis(e) || e.closest('svg') || e.closest('.mapwrap')) return;
    const r = e.getBoundingClientRect();
    const txt = (e.textContent || '').trim().slice(0, 40);
    if (r.right > card.right + 0.5 || r.left < card.left - 0.5) out.push(`outside the card: ${e.className || e.tagName} "${txt}"`);
    const cs = getComputedStyle(e);
    if (e.children.length === 0 && txt) {
      if (cs.textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 1) out.push(`text cut: "${txt}"`);
      if (cs.webkitLineClamp !== 'none' && e.scrollHeight > e.clientHeight + 1) out.push(`text cut (lines): "${txt}"`);
    }
  });
  return out;
}"""


def demo_map() -> tuple[dict, bytes]:
    """Synthetic map (no stored map data): six rectangular rooms on a tall 600 x 1100 image (portrait flats)."""
    w, h = 600, 1100
    rooms = [(11, "Living room", (20, 20, 380, 360)), (12, "Kitchen", (400, 20, 580, 240)),
             (13, "Bedroom", (20, 380, 260, 780)), (14, "Hallway", (280, 380, 380, 780)),
             (15, "Bathroom", (400, 260, 580, 480)), (16, "Office", (400, 500, 580, 780))]
    regions = [{"index": i, "room_id": rid, "name": name, "learned": False,
                "point": [(x0 + x1) / 2, (y0 + y1) / 2],
                "outline": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}
               for i, (rid, name, (x0, y0, x1, y1)) in enumerate(rooms)]
    attrs = {
        "map_mode": "screenshot", "width": w, "height": h, "trail_points": 0, "position_valid": False, "measuring": False,
        "calibration": {"points": [[60, 60], [540, 740], [540, 60]], "redo": 0, "residuals_cm": [2, 3, 1],
                        "error_px": 1.0, "error_cm": 2.0, "scale_px_per_m": 80, "rotation": 0, "mirrored": True},
        "calibration_points": [], "regions": regions, "room_names": {str(r[0]): r[1] for r in rooms},
        "zones_available": True,
        "targets": [{"id": "a", "name": "Kitchen counter", "kind": "zone", "repeats": 2,
                     "zones": [[[420, 40], [420, 120], [560, 120], [560, 40]]], "zones_m": [[1, 1, 2, 2]]},
                    {"id": "c", "name": "Carpet in front of the sofa and the reading chair by the window", "kind": "zone", "repeats": 1,
                     "zones": [[[40, 400], [40, 560], [200, 560], [200, 400]]], "zones_m": [[1, 3, 3, 5]]},
                    {"id": "b", "name": "Dining table", "kind": "point", "point": [200, 200], "point_m": [1, 1]}],
    }
    raw = b"".join(b"\x00" + bytes((230, 234, 238)) * w for _ in range(h))
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))  # noqa: E731
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return attrs, png


def stretch(js: str) -> str:
    """Pseudo language: every German text 40 % longer."""
    hook = ("const __long = (s) => `${s} ${'x'.repeat(Math.ceil(String(s).length * 0.4))}`;\n"
            "for (const k in TEXT.de) { const v = TEXT.de[k]; TEXT.de[k] = typeof v === 'function' ? (...a) => __long(v(...a)) : __long(v); }\n")
    marker = "const lang = (hass) =>"
    assert marker in js, "card language selector not found"
    return js.replace(marker, hook + marker, 1)


def run() -> list[str]:
    attrs, png = demo_map()
    js = CARDS.read_text(encoding="utf-8")
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        (site / "map.png").write_bytes(png)
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args) -> None:  # no request log
                pass

        handler = functools.partial(Quiet, directory=tmp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
                for lang in ("en", "de", "pseudo"):
                    (site / "cards.js").write_text(stretch(js) if lang == "pseudo" else js, encoding="utf-8")
                    hass_lang = "en" if lang == "en" else "de"
                    for width in WIDTHS:
                        page_html = (PAGE.replace("__W__", str(width)).replace("__LANG__", hass_lang)
                                     .replace("__STATUS__", json.dumps(STATUS[hass_lang], ensure_ascii=False))
                                     .replace("__ATTRS__", json.dumps(attrs, ensure_ascii=False)))
                        (site / "index.html").write_text(page_html, encoding="utf-8")
                        problems += check_page(browser, base, lang, width)
                browser.close()
        finally:
            server.shutdown()
    return problems


def check_page(browser, base: str, lang: str, width: int) -> list[str]:
    page = browser.new_page(viewport={"width": width + 40, "height": 1800})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(f"JavaScript error: {e}"))
    page.goto(f"{base}/index.html")
    page.wait_for_timeout(500)
    root = "document.querySelector('viomi-map-card').shadowRoot"
    found: set[str] = set()

    def check(view: str) -> None:
        for sel in ("viomi-map-card", "viomi-remote-card"):
            for item in page.evaluate(CHECK, sel):
                found.add(f"[{lang}, {width} px, {view}] {sel}: {item}")

    def click(selector: str) -> None:
        page.evaluate(f"{root}.querySelector('{selector}').click()")
        page.wait_for_timeout(80)

    def img_box() -> list[float]:
        return page.evaluate(f"(() => {{ const r = {root}.querySelector('.mapwrap img').getBoundingClientRect(); return [r.left, r.top]; }})()")

    def saved_target(target: str, service: str, view: str) -> None:
        """A tap on a saved target only selects it; the start button (with its name) starts and deselects, a second tap, too."""
        chip = f'[data-pick-saved="{target}"]'
        name = next(t["name"] for t in demo_map()[0]["targets"] if t["id"] == target)
        run_text = f"{root}.querySelector('.runtxt').textContent"
        before, calls = page.evaluate(run_text), page.evaluate("window.calls.length")
        click(chip)
        check(f"{view}, saved target selected")
        if page.evaluate("window.calls.length") != calls:
            found.add(f"[{lang}, {width} px, {view}] a tap on a saved target starts the robot")
        if name not in page.evaluate(run_text) or not page.evaluate(f"!!{root}.querySelector('.saved.on')"):
            found.add(f"[{lang}, {width} px, {view}] the selected target is not shown")
        click("[data-tgt=run]")
        sent = page.evaluate("window.calls")[calls:]
        if [c[0] for c in sent] != [service] or sent[0][1].get("coordinates") != "robot":
            found.add(f"[{lang}, {width} px, {view}] the start button does not clean the saved target: {sent}")
        click("[data-tgt=run]")  # double tap: something is drawn, too, and must not be started
        if page.evaluate("window.calls.length") != calls + 1:
            found.add(f"[{lang}, {width} px, {view}] a double tap starts the drawn target as well")
        for way in ("start", "second tap"):
            if way == "second tap":
                click(chip)
                click(chip)
            if page.evaluate(run_text) != before or page.evaluate(f"!!{root}.querySelector('.saved.on')"):
                found.add(f"[{lang}, {width} px, {view}] the saved target is still selected after the {way}")

    # without max_height the map fills the card width (up to the 1 px card border)
    gap = page.evaluate(f"(() => {{ const c = {root}.querySelector('ha-card'); const i = {root}.querySelector('.mapwrap img'); "
                        "return c.getBoundingClientRect().width - i.getBoundingClientRect().width; })()")
    if gap > 3:
        found.add(f"[{lang}, {width} px] map does not fill the card width ({gap:.0f} px narrower)")
    for state in ("cleaning", "paused", "returning", "docked"):
        page.evaluate(f"setVac('{state}')")
        page.wait_for_timeout(80)
        check(state)
    x, y = img_box()
    page.mouse.click(x + 60, y + 100)  # select a room
    page.wait_for_timeout(80)
    check("room selected")
    click("[data-pick=zone]")
    page.mouse.move(x + 30, y + 200)
    page.mouse.down()
    page.mouse.move(x + 120, y + 300, steps=4)
    page.mouse.up()
    page.evaluate(f"{root}.querySelector('[data-pass=\"0\"]').click()")
    page.evaluate(f"{root}.querySelector('[data-pass=\"0\"]').click()")
    page.wait_for_timeout(80)
    check("zone")
    saved_target("a", "clean_zone", "zone")
    saved_target("c", "clean_zone", "zone, long name")
    click("[data-pick=point]")
    page.mouse.click(x + 60, y + 100)
    page.wait_for_timeout(80)
    check("point")
    saved_target("b", "clean_spot_at", "point")
    click("[data-pick=rooms]")
    click(".menu")
    check("menu")
    for tool in ("calib", "assign", "yaml"):
        click(f"[data-tool={tool}]")
        if tool == "assign":
            page.mouse.click(x + 60, y + 100)
            page.wait_for_timeout(80)
        check(tool)
        click("[data-tool=done]")
        click(".menu")
    page.close()
    return sorted(found) + errors


if __name__ == "__main__":
    result = run()
    for line in result:
        print(line)
    print(f"{len(result)} layout problem(s)" if result else "Layout OK: no cut text, nothing outside the cards")
    sys.exit(1 if result else 0)
