/*
 * Cards for viomi_local (loaded automatically by the integration).
 *
 * Card "Viomi Map" - the main card:
 *   type: custom:viomi-map-card
 *   entity: vacuum.viomi_v8
 *   title: Vacuum          (optional)
 *   map_entity: image.…    (optional, otherwise the map of the same device is found automatically)
 *   show_controls: true    (optional, clean/pause/dock below the map)
 *   max_height: 60vh       (optional, limits the map height; default: the map fills the card width)
 *   Tap rooms and clean them, live trail and robot, assign rooms, calibrate,
 *   ready-made configuration for the Xiaomi Vacuum Map Card.
 *
 * Card "Viomi Remote" - joystick:
 *   type: custom:viomi-remote-card
 *   entity: vacuum.viomi_v8
 *   title / show_hint / show_actions / haptic (off | light | medium | heavy)
 *   Touch and drag: up = forward, down = backward, left/right = turn; release = stop.
 *   The gamepad icon lights up in remote control mode; tapping it ends the mode.
 */
const CARD_VERSION = "0.6.1";
const MAX_RECTS = 10; // rectangles per zone cleaning, passes included (as in the integration)
const HAPTICS = ["off", "light", "medium", "heavy"];
const DEADZONE = 0.25; // share of the radius without a drive command
const HYSTERESIS = 12; // degrees: a direction stays until 45° + 12° outside its sector
const HEARTBEAT_MS = 250; // the integration stops after 600 ms without a heartbeat

const TEXT = {
  de: {
    exit: "Fernsteuerung beenden", dock: "Zum Dock", hint: "Ziehen zum Fahren", missing: "Entität fehlt",
    no_entity: "Bitte einen Saugroboter angeben (entity: vacuum.…)",
    about_map: "Karte mit Räumen, Fahrspur und Kalibrierung (viomi_local)", about_remote: "Joystick zur Fernsteuerung (viomi_local)",
    entity: "Saugroboter", title: "Titel (optional)", show_hint: "Hinweistext anzeigen", show_actions: "Button „Zum Dock“ anzeigen",
    haptic: "Vibration beim Richtungswechsel", off: "Aus", light: "Leicht", medium: "Mittel", heavy: "Stark",
    map_entity: "Karten-Entität (optional, sonst automatisch)", show_controls: "Reinigen, Pause und Zum Dock unter der Karte",
    max_height: "Maximale Kartenhöhe (optional, z. B. 60vh; sonst volle Breite)",
    start_all: "Alles reinigen", pause: "Pause", resume: "Fortsetzen", menu: "Karte bearbeiten",
    rooms_assign: "Räume zuordnen", clean_sel: (n) => `${n} ${n === 1 ? "Raum" : "Räume"} reinigen`, clear_sel: "Auswahl aufheben",
    step_assign: "Auf eine Fläche tippen, dann den Raum wählen. Grün = zugeordnet, rot = noch offen. Wird ein einzelner Raum gereinigt, lernt die Karte die Zuordnung auch selbst.",
    assign_to: "Fläche zuordnen:", no_room: "Keiner",
    rooms_hint: "Tippe auf eine Fläche der Karte, um sie einem Raum zuzuordnen. Danach wählt ein Tipp den Raum zum Reinigen aus.",
    calibrate: "Kalibrieren", done: "Fertig", measure: "Position bestimmen", undo: "Rückgängig", redo: "Wiederholen", reset: "Alle löschen",
    set_dock: "Dock setzen", no_map: "Keine Karten-Entität gefunden.",
    no_bg: "Für den Hintergrund einen Screenshot der Karte hochladen: Einstellungen → Geräte & Dienste → Viomi Vacuum (Local) → Konfigurieren → Kartenbild.",
    step_drive: "1. Den Roboter hochnehmen und an eine gut erkennbare Stelle setzen (Ecke, Türrahmen, Möbelkante), alternativ mit dem Joystick hinfahren. 2. „Position bestimmen“: Der Roboter startet kurz, dreht sich auf der Stelle und pausiert. 3. Im Bild auf den Roboter tippen.",
    joystick_show: "Joystick",
    step_measuring: "Der Roboter bestimmt seine Position … (Selbstprüfung und Drehung, ca. 15–30 s)",
    step_tap: "Jetzt im Bild genau auf die Stelle tippen, an der der Roboter steht. Hat er sich dabei von der Stelle bewegt: zurückfahren und erneut „Position bestimmen“.",
    step_dock: "Im Bild auf das Dock tippen.",
    cal_none: "Noch keine Punkte.", cal_one: "1 Punkt – noch einen an einer entfernten Stelle setzen.",
    cal_two: "2 Punkte: Die Karte liegt, ist aber noch nicht geprüft. Liegt die Spur in Fluren und Türen? Ein 3. Punkt weit weg prüft die Kalibrierung.",
    cal_ok: (n, cm) => `Kalibriert mit ${n} Punkten, Abweichung ${cm} cm.`,
    cal_bad: (n, cm) => `Die ${n} Punkte passen nicht zusammen (Abweichung ${cm} cm). Mindestens ein Punkt ist falsch: einen Punkt mit ✕ entfernen und prüfen, ob die Spur dann in Fluren und Türen liegt. Ab 4 Punkten fällt ein falscher Punkt deutlicher auf.`,
    remove: "Punkt entfernen",
    confirm_reset: "Alle Kalibrierpunkte löschen? (Mit „Wiederholen“ zurückholbar.)",
    mapcard: "Map Card (YAML)", copy: "Kopieren", copied: "Kopiert", close: "Schließen", rooms_mode: "Räume",
    mapcard_info: "Komplette Konfiguration für die Xiaomi Vacuum Map Card mit den zugeordneten Räumen. Karte hinzufügen → manuell → alles ersetzen. Nach neuen Zuordnungen hier neu kopieren.",
    mapcard_empty: "Noch keine Räume zugeordnet – die Map Card hätte nichts zum Antippen. Erst Räume zuordnen.",
    mapcard_private: "Enthält deinen Grundriss, deine Raumnamen und deine gespeicherten Zonen und Spots – nicht öffentlich teilen.",
    tool_rooms: "Räume", tool_zone: "Zone", tool_point: "Punkt",
    step_zone: "Rechteck auf der Karte aufziehen. Mehrere Zonen sind möglich.",
    step_point: "Auf die Karte tippen: Der Roboter reinigt etwa 1,5 × 1,5 m um den Punkt.",
    clean_zones: (n) => `${n === 1 ? "Zone" : `${n} Zonen`} reinigen`, go_here: "Hier reinigen", clean_named: (n) => `„${n}“ reinigen`,
    save: "Speichern", discard: "Alle entfernen", saved: "Gespeichert:",
    rects: (n, max) => `Rechtecke: ${n} / ${max}`, passes_hint: "Tippen auf eine Zone ändert ihre Durchgänge.",
    zone_small: "Zone zu klein: mindestens 60 cm je Seite.", rect_limit: (max) => `Höchstens ${max} Rechtecke (Zonen × Durchgänge).`,
    outside: "Rot markiert: liegt außerhalb der Räume, der Roboter kann es nicht erreichen.",
    nogo: "Sperrbereiche und virtuelle Wände aus der App gelten weiter.",
    twice: "Zweitreinigung", twice_zone: "Zweitreinigung verdoppelt alle Durchgänge.",
    save_name_zone: "Name für die Zone (z. B. „Küchenzeile“). Dafür entsteht eine Taste.",
    save_name_point: "Name für den Punkt (z. B. „Esstisch“). Dafür entsteht eine Taste.",
    confirm_delete: (n) => `„${n}“ löschen? Die zugehörige Taste wird ebenfalls entfernt.`,
    zone_n: (n) => `Zone ${n}`, delete: "Löschen",
  },
  en: {
    exit: "Exit remote control", dock: "Dock", hint: "Drag to drive", missing: "Entity missing",
    no_entity: "Please specify a vacuum (entity: vacuum.…)",
    about_map: "Map with rooms, trail and calibration (viomi_local)", about_remote: "Joystick for remote control (viomi_local)",
    entity: "Vacuum", title: "Title (optional)", show_hint: "Show hint", show_actions: "Show 'Dock' button",
    haptic: "Vibration on direction change", off: "Off", light: "Light", medium: "Medium", heavy: "Strong",
    map_entity: "Map entity (optional, otherwise automatic)", show_controls: "Clean, pause and dock below the map",
    max_height: "Maximum map height (optional, e.g. 60vh; otherwise full width)",
    start_all: "Clean everything", pause: "Pause", resume: "Resume", menu: "Edit map",
    rooms_assign: "Assign rooms", clean_sel: (n) => `Clean ${n} ${n === 1 ? "room" : "rooms"}`, clear_sel: "Clear selection",
    step_assign: "Tap an area, then choose the room. Green = assigned, red = still open. When a single room is cleaned, the map also learns the assignment by itself.",
    assign_to: "Assign area to:", no_room: "None",
    rooms_hint: "Tap an area of the map to assign it to a room. After that, a tap selects the room for cleaning.",
    calibrate: "Calibrate", done: "Done", measure: "Determine position", undo: "Undo", redo: "Redo", reset: "Clear all",
    set_dock: "Set dock", no_map: "No map entity found.",
    no_bg: "For a background, upload a screenshot of the map: Settings → Devices & services → Viomi Vacuum (Local) → Configure → Map image.",
    step_drive: "1. Pick the robot up and put it down at an easily recognisable spot (corner, door frame, furniture edge), or drive it there with the joystick. 2. 'Determine position': the robot starts briefly, spins in place and pauses. 3. Tap the robot in the image.",
    joystick_show: "Joystick",
    step_measuring: "The robot is determining its position … (self-check and spin, about 15–30 s)",
    step_tap: "Now tap exactly where the robot is standing in the image. If it moved away while measuring: drive it back and press 'Determine position' again.",
    step_dock: "Tap the dock in the image.",
    cal_none: "No points yet.", cal_one: "1 point – add another one far away from it.",
    cal_two: "2 points: the map is placed but not verified yet. Does the trail follow corridors and doors? A 3rd point far away verifies the calibration.",
    cal_ok: (n, cm) => `Calibrated with ${n} points, deviation ${cm} cm.`,
    cal_bad: (n, cm) => `The ${n} points do not fit together (deviation ${cm} cm). At least one point is wrong: remove one with ✕ and check whether the trail then follows corridors and doors. With 4 points a wrong one stands out more clearly.`,
    remove: "Remove point",
    confirm_reset: "Delete all calibration points? (Can be restored with 'Redo'.)",
    mapcard: "Map Card (YAML)", copy: "Copy", copied: "Copied", close: "Close", rooms_mode: "Rooms",
    mapcard_info: "Complete configuration for the Xiaomi Vacuum Map Card with the assigned rooms. Add card → manual → replace everything. Copy again after new assignments.",
    mapcard_empty: "No rooms assigned yet – the Map Card would have nothing to tap. Assign rooms first.",
    mapcard_private: "Contains your floor plan, room names and saved zones and spots – do not share publicly.",
    tool_rooms: "Rooms", tool_zone: "Zone", tool_point: "Spot",
    step_zone: "Drag a rectangle on the map. Several zones are possible.",
    step_point: "Tap the map: the robot cleans about 1.5 × 1.5 m around the spot.",
    clean_zones: (n) => `Clean ${n === 1 ? "zone" : `${n} zones`}`, go_here: "Clean here", clean_named: (n) => `Clean '${n}'`,
    save: "Save", discard: "Remove all", saved: "Saved:",
    rects: (n, max) => `Rectangles: ${n} / ${max}`, passes_hint: "Tap a zone to change its passes.",
    zone_small: "Zone too small: at least 60 cm per side.", rect_limit: (max) => `At most ${max} rectangles (zones × passes).`,
    outside: "Marked red: outside the rooms, the robot cannot reach it.",
    nogo: "No-go zones and virtual walls from the app still apply.",
    twice: "Clean twice", twice_zone: "Clean twice doubles all passes.",
    save_name_zone: "Name for the zone (e.g. 'Kitchen counter'). A button is created for it.",
    save_name_point: "Name for the spot (e.g. 'Dining table'). A button is created for it.",
    confirm_delete: (n) => `Delete '${n}'? Its button is removed as well.`,
    zone_n: (n) => `Zone ${n}`, delete: "Delete",
  },
};
const lang = (hass) => (((hass && hass.language) || "en").startsWith("de") ? TEXT.de : TEXT.en);
// texts outside of a card (card picker, configuration errors): there is no hass object yet
const pageLang = () => lang((document.querySelector("home-assistant") || {}).hass
  || { language: document.documentElement.lang || navigator.language });
// everything from attributes that goes into HTML strings is escaped (room names come from the robot)
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (v) => (Number.isFinite(Number(v)) ? Number(v) : 0);

// -- shared helpers ---------------------------------------------------------------------------
const haptic = (type) => {
  if (!HAPTICS.includes(type) || type === "off") return;
  // like HA's own cards: the frontend forwards the event to the companion app or vibrates itself
  window.dispatchEvent(new CustomEvent("haptic", { detail: type }));
};
const toast = (el, err) => el.dispatchEvent(new CustomEvent("hass-notification", {
  detail: { message: (err && err.message) || String(err) }, bubbles: true, composed: true }));
const stateText = (hass, st) => {
  if (!st) return lang(hass).missing;
  // detailed status of the integration (e.g. "docked, fully charged"), otherwise the entity state
  return st.attributes.status && hass.formatEntityAttributeValue
    ? hass.formatEntityAttributeValue(st, "status")
    : (hass.formatEntityState ? hass.formatEntityState(st) : st.state);
};
// another entity of the same device (map, battery, current room)
const sibling = (hass, vacuumId, test) => {
  const ents = hass.entities || {};
  const vac = ents[vacuumId];
  return Object.keys(ents).find((e) => ents[e].platform === "viomi_local" &&
    (!vac || !vac.device_id || ents[e].device_id === vac.device_id) && test(e, ents[e])) || null;
};
const batteryIcon = (v) => (v >= 95 ? "mdi:battery" : v < 5 ? "mdi:battery-outline" : `mdi:battery-${Math.round(v / 10) * 10}`);

const BASE_STYLE = `
  :host { display: block; }
  ha-card { height: 100%; box-sizing: border-box; padding: 12px; display: flex; flex-direction: column;
            gap: 10px; overflow: hidden; container-type: inline-size; user-select: none; -webkit-user-select: none; }
  .head { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .title { display: flex; align-items: center; gap: 6px; min-width: min(max-content, 50cqi); flex: 1 1 auto; }
  .name { font-size: 1.05em; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  /* the name keeps its full width up to half of the row; a long status wraps to a second line instead of being cut */
  .state { color: var(--secondary-text-color); font-size: 0.85em; line-height: 1.25; overflow: hidden; flex: 0 1 auto;
           min-width: 0; text-align: right; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
           overflow-wrap: break-word; }
  .ibtn { flex: 0 0 auto; width: 30px; height: 30px; padding: 0; border: none; border-radius: 50%; display: flex;
          align-items: center; justify-content: center; background: transparent; color: var(--secondary-text-color);
          cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .ibtn ha-icon { --mdc-icon-size: 20px; pointer-events: none; }
  .ibtn.on { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 18%, transparent); }
  .stick { position: relative; width: 100%; max-width: 240px; aspect-ratio: 1 / 1; margin: 0 auto; border-radius: 50%;
           background: var(--secondary-background-color); touch-action: none; cursor: grab; box-sizing: border-box;
           box-shadow: inset 0 0 0 2px var(--divider-color, rgba(127,127,127,.25)); -webkit-tap-highlight-color: transparent; }
  .stick.dragging { cursor: grabbing; }
  .mark { position: absolute; display: flex; color: var(--secondary-text-color); opacity: .6; pointer-events: none;
          transition: color .08s, opacity .08s; }
  .mark ha-icon { --mdc-icon-size: clamp(16px, 9cqi, 28px); }
  .mark.top { top: 7%; left: 50%; transform: translateX(-50%); }
  .mark.bottom { bottom: 7%; left: 50%; transform: translateX(-50%); }
  .mark.left { left: 7%; top: 50%; transform: translateY(-50%); }
  .mark.right { right: 7%; top: 50%; transform: translateY(-50%); }
  .mark.on { color: var(--primary-color); opacity: 1; }
  .knob { position: absolute; left: 50%; top: 50%; width: 38%; aspect-ratio: 1 / 1; border-radius: 50%; pointer-events: none;
          background: var(--card-background-color, #444); box-shadow: 0 2px 6px rgba(0,0,0,.45), inset 0 0 0 2px var(--divider-color, rgba(127,127,127,.35));
          transform: translate(-50%, -50%); transition: transform .15s ease-out, background .08s; }
  .stick.dragging .knob { transition: background .08s; }
  .knob.on { background: var(--primary-color); }
  .hint { text-align: center; color: var(--secondary-text-color); font-size: 0.78em; line-height: 1.2; }
  .acts { display: flex; flex-wrap: wrap; gap: 8px; min-width: 0; }
  .act { flex: 1 1 0; min-width: 0; min-height: 36px; display: flex; align-items: center; justify-content: center; gap: 6px;
         padding: 6px 8px; border-radius: 16px; border: none; background: var(--secondary-background-color);
         color: var(--primary-text-color); cursor: pointer; font: inherit; font-size: 0.85em; box-sizing: border-box; }
  .acts .act { flex: 1 1 0; min-width: max-content; } /* equal widths; wraps instead of squeezing */
  .act ha-icon { --mdc-icon-size: 18px; flex-shrink: 0; pointer-events: none; }
  .act span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .act.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .act[disabled] { opacity: .45; cursor: default; }
  .hidden { display: none !important; }
`;

const MARKS = [
  { dir: "forward", icon: "mdi:arrow-up-bold", pos: "top" },
  { dir: "left", icon: "mdi:rotate-left", pos: "left" },
  { dir: "right", icon: "mdi:rotate-right", pos: "right" },
  { dir: "backward", icon: "mdi:arrow-down-bold", pos: "bottom" },
];
const SECTORS = { forward: 90, left: 180, backward: 270, right: 0 }; // centre angle in degrees (0 = right, counterclockwise)
const STICK_HTML = `<div class="stick" role="application" aria-label="Joystick">
  ${MARKS.map((m) => `<div class="mark ${m.pos}" data-dir="${m.dir}"><ha-icon icon="${m.icon}"></ha-icon></div>`).join("")}
  <div class="knob"></div></div>`;

// joystick: drag = direction, a heartbeat every 250 ms, release = stop
class Joystick {
  constructor(stick, send, hapticType) {
    this.stick = stick;
    this.knob = stick.querySelector(".knob");
    this.send = send;
    this.hapticType = hapticType;
    this.dir = null;
    this.timer = null;
    this.pointer = null;
    stick.addEventListener("contextmenu", (e) => e.preventDefault());
    stick.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      stick.setPointerCapture(e.pointerId);
      this.pointer = e.pointerId;
      stick.classList.add("dragging");
      this._move(e);
    });
    stick.addEventListener("pointermove", (e) => { if (e.pointerId === this.pointer) this._move(e); });
    const release = (e) => {
      if (e.pointerId !== this.pointer) return;
      this.pointer = null;
      stick.classList.remove("dragging");
      this.knob.style.transform = "translate(-50%, -50%)";
      this.setDir(null);
    };
    stick.addEventListener("pointerup", release);
    stick.addEventListener("pointercancel", release);
    stick.addEventListener("lostpointercapture", release);
  }

  _move(e) {
    const rect = this.stick.getBoundingClientRect();
    const r = rect.width / 2;
    let dx = e.clientX - (rect.left + r);
    let dy = e.clientY - (rect.top + r);
    const dist = Math.hypot(dx, dy);
    const maxR = r * 0.62; // knob stays inside the area
    if (dist > maxR) { dx = (dx / dist) * maxR; dy = (dy / dist) * maxR; }
    this.knob.style.transform = `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px))`;
    if (dist < r * DEADZONE) { this.setDir(null); return; }
    const angle = (Math.atan2(-dy, dx) * 180 / Math.PI + 360) % 360;
    const off = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
    if (this.dir && off(angle, SECTORS[this.dir]) <= 45 + HYSTERESIS) return;
    this.setDir(Object.keys(SECTORS).reduce((best, d) => (off(angle, SECTORS[d]) < off(angle, SECTORS[best]) ? d : best), "forward"));
  }

  setDir(dir) {
    if (dir === this.dir) return;
    const was = this.dir;
    this.dir = dir;
    clearInterval(this.timer);
    this.timer = null;
    this.stick.querySelectorAll(".mark").forEach((m) => m.classList.toggle("on", m.dataset.dir === dir));
    this.knob.classList.toggle("on", !!dir);
    if (dir) {
      haptic(this.hapticType());
      this.send(dir);
      this.timer = setInterval(() => this.send(dir), HEARTBEAT_MS);
    } else if (was) {
      this.send("stop");
    }
  }
}

// =================================================================================================
// Viomi Remote – Joystick
// =================================================================================================
class ViomiRemoteCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error(pageLang().no_entity);
    // show_map/default_view/map_entity from 0.3.x are ignored: the map has its own card since 0.3.6
    this._config = { show_hint: true, show_actions: true, haptic: "heavy", ...config };
    if (this._built) this._applyConfig();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._update();
  }

  _build() {
    this._built = true;
    const t = lang(this._hass);
    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .exit { opacity: .45; cursor: default; transition: background .1s, color .1s, opacity .1s; }
        .exit.on { opacity: 1; color: var(--primary-color); cursor: pointer; background: color-mix(in srgb, var(--primary-color) 18%, transparent); }
        @container (max-width: 180px) { ha-card { padding: 8px; gap: 6px; } .act span, .hint, .state { display: none; } }
      </style>
      <ha-card>
        <div class="head">
          <div class="title">
            <button class="ibtn exit" title="${t.exit}" aria-label="${t.exit}" disabled><ha-icon icon="mdi:gamepad-variant-outline"></ha-icon></button>
            <span class="name"></span>
          </div>
          <span class="state"></span>
        </div>
        ${STICK_HTML}
        <div class="hint">${t.hint}</div>
        <div class="acts actions">
          <button class="act" data-act="dock" title="${t.dock}"><ha-icon icon="mdi:home-import-outline"></ha-icon><span>${t.dock}</span></button>
        </div>
      </ha-card>`;
    const root = this.shadowRoot;
    this._joy = new Joystick(root.querySelector(".stick"), (d) => this._send(d), () => this._config.haptic);
    root.querySelector(".exit").addEventListener("click", () => { if (this._remote) this._send("exit"); });
    root.querySelector('[data-act="dock"]').addEventListener("click", () =>
      this._hass.callService("vacuum", "return_to_base", { entity_id: this._config.entity }).catch((e) => toast(this, e)));
    this._applyConfig();
  }

  _applyConfig() {
    const root = this.shadowRoot;
    root.querySelector(".hint").classList.toggle("hidden", this._config.show_hint === false);
    root.querySelector(".actions").classList.toggle("hidden", this._config.show_actions === false);
  }

  _update() {
    const st = this._hass.states[this._config.entity];
    const root = this.shadowRoot;
    root.querySelector(".name").textContent = this._config.title || (st && st.attributes.friendly_name) || this._config.entity; root.querySelector(".name").title = root.querySelector(".name").textContent;
    this._remote = !!(st && st.attributes.status === "remote_control");
    const ex = root.querySelector(".exit");
    ex.classList.toggle("on", this._remote);
    ex.disabled = !this._remote;
    root.querySelector(".state").textContent = stateText(this._hass, st); root.querySelector(".state").title = root.querySelector(".state").textContent;
  }

  _send(direction) {
    return this._hass.callService("viomi_local", "remote_control", { entity_id: this._config.entity, direction })
      .catch((e) => toast(this, e));
  }

  disconnectedCallback() { if (this._joy) this._joy.setDir(null); }
  getCardSize() { return 5; }
  getGridOptions() { return { columns: 6, min_columns: 3 }; } // height follows the content
  static getConfigElement() { return document.createElement("viomi-remote-card-editor"); }
  static getStubConfig(hass) { return { entity: stubEntity(hass) }; }
}

// =================================================================================================
// Viomi Map - map with rooms, trail and calibration
// =================================================================================================
const MAP_STYLE = `
  .battery { display: flex; align-items: center; gap: 2px; color: var(--secondary-text-color); font-size: 0.85em; flex: 0 0 auto; }
  .battery ha-icon { --mdc-icon-size: 18px; }
  .battery.low { color: var(--error-color, #db4437); }
  .tools { display: flex; flex-wrap: wrap; gap: 6px; }
  /* the map reaches the left and right edge of the card (like the Xiaomi Vacuum Map Card) */
  .mapbox { line-height: 0; margin: 0 -12px; }
  .mapwrap { position: relative; display: block; margin: 0 auto; touch-action: manipulation;
             width: min(100%, calc(var(--viomi-map-max-height, 100000px) * var(--ar, 1))); }
  .mapwrap img { display: block; width: 100%; height: auto; user-select: none; -webkit-user-drag: none; }
  .mapwrap.tap img { cursor: crosshair; outline: 2px dashed var(--primary-color); outline-offset: 2px; }
  .pin { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border-radius: 50%; pointer-events: none;
         background: var(--primary-color); color: var(--text-primary-color, #fff); font-size: 11px; line-height: 18px;
         text-align: center; font-weight: 600; box-shadow: 0 0 0 2px #fff, 0 1px 4px rgba(0,0,0,.5); }
  .pin.dock { background: #3fbf5f; }
  .pin.bad { background: var(--error-color, #db4437); }
  svg.rooms { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
  svg.rooms polygon { fill: transparent; stroke: none; }
  svg.rooms polygon.sel { fill: color-mix(in srgb, var(--primary-color) 30%, transparent); stroke: var(--primary-color); stroke-width: 5; }
  svg.rooms polygon.dim { fill: rgba(255, 255, 255, .5); }
  svg.rooms.assign polygon { stroke-width: 2; stroke-dasharray: 6 4; }
  svg.rooms.assign polygon.ok { fill: rgba(63, 191, 95, .28); stroke: #2e9e4c; }
  svg.rooms.assign polygon.open { fill: rgba(219, 68, 55, .28); stroke: var(--error-color, #db4437); }
  svg.rooms.assign polygon.cur { stroke-width: 4; stroke-dasharray: none; stroke: var(--primary-color); }
  svg.targets { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
  svg.targets polygon, svg.targets rect { fill: color-mix(in srgb, var(--primary-color) 22%, transparent);
                                          stroke: var(--primary-color); stroke-width: 3; vector-effect: non-scaling-stroke; }
  svg.targets .saved { fill: transparent; stroke-dasharray: 6 4; stroke-width: 2; opacity: .8; }
  svg.targets polygon.saved.on { fill: color-mix(in srgb, var(--primary-color) 35%, transparent); stroke-dasharray: none; stroke-width: 3; opacity: 1; }
  svg.targets .idle, .pin.idle { opacity: .35; } /* drawn, but a saved target is selected */
  svg.targets text { fill: #fff; font-weight: 700; paint-order: stroke; stroke: var(--primary-color); stroke-width: 4px;
                     vector-effect: non-scaling-stroke; }
  .mapwrap.draw { touch-action: none; }
  .mapwrap.draw img, .mapwrap.pointtap img { cursor: crosshair; }
  .pin.target { background: #e5a50a; }
  .pin.target.bad { background: var(--error-color, #db4437); }
  svg.targets .bad { fill: color-mix(in srgb, var(--error-color, #db4437) 25%, transparent); stroke: var(--error-color, #db4437); }
  svg.targets text.bad { fill: #fff; stroke: var(--error-color, #db4437); }
  .chip.bad { box-shadow: inset 0 0 0 1px var(--error-color, #db4437); }
  .extras { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .tgtnote { font-size: 0.8em; color: var(--secondary-text-color); line-height: 1.3; }
  .tgtnote.warn { color: var(--error-color, #db4437); }
  .pin.saved { background: transparent; color: #e5a50a; box-shadow: 0 0 0 2px #e5a50a; }
  .pin.saved.on { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: 0 0 0 2px #fff, 0 0 0 4px var(--primary-color); }
  .chip.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .chip.idle { opacity: .5; }
  .acts.named .act[data-tgt="run"] { flex-basis: 100%; min-width: 0; } /* own line: names can be long */
  .acts.named .runtxt { white-space: normal; overflow-wrap: anywhere; }
  .chip button.runsaved { border-radius: 10px; padding: 2px 4px; font-weight: 500; }
  .seg { display: flex; gap: 4px; }
  .seg .chip.choice { flex: 1 1 0; justify-content: center; min-height: 36px; border-radius: 18px; } /* same height as the buttons */
  .chips { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .chips > .note { display: inline-flex; align-items: center; min-height: 28px; line-height: normal; font-size: 0.85em; }
  .chip { display: inline-flex; align-items: center; gap: 4px; min-height: 28px; box-sizing: border-box; padding: 2px 4px 2px 10px; border-radius: 14px; font-size: 0.85em;
          background: var(--secondary-background-color); color: var(--primary-text-color); }
  .chip.bad { background: color-mix(in srgb, var(--error-color, #db4437) 25%, transparent); }
  .chip button { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 1em; padding: 2px 6px; border-radius: 50%; }
  .chip.choice { padding: 4px 12px; cursor: pointer; border: none; font: inherit; font-size: 0.85em; }
  .chip.choice.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .note { color: var(--secondary-text-color); font-size: 0.85em; line-height: 1.3; }
  .panel { display: flex; flex-direction: column; gap: 8px; }
  .step { font-size: 0.9em; line-height: 1.35; }
  .step.busy::before { content: ""; display: inline-block; width: 10px; height: 10px; margin-right: 6px; border-radius: 50%;
                       border: 2px solid var(--primary-color); border-right-color: transparent; animation: spin .8s linear infinite;
                       vertical-align: -1px; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .acts .act[data-cal="measure"] { flex-basis: 100%; }
  .acts .act[data-cal="undo"], .acts .act[data-cal="redo"], .acts .act[data-cal="dock"], .acts .act[data-cal="reset"] { flex: 1 1 40%; }
  .act[data-cal="joy"].on { color: var(--primary-color); }
  .stick { max-width: 140px; }
  ha-card.calib .mapwrap { width: min(100%, calc(var(--viomi-map-max-height-calibrate, 60vh) * var(--ar, 1))); }
  textarea { width: 100%; box-sizing: border-box; min-height: 160px; font-family: monospace; font-size: 11px; line-height: 1.3;
             background: var(--secondary-background-color); color: var(--primary-text-color); border: none; border-radius: 8px;
             padding: 8px; resize: vertical; user-select: text; -webkit-user-select: text; }
  @container (max-width: 220px) { ha-card { padding: 8px; gap: 6px; } .mapbox { margin: 0 -8px; } .act span, .state { display: none; } }
`;

class ViomiMapCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._sel = [];
    this._mode = null; // null | "calib" | "assign" | "yaml"
    this._assignIdx = null;
    this._tapMode = null;
    this._menu = false;
    this._tool = "rooms"; // rooms | zone | point (normal view)
    this._zones = []; // drawn rectangles [x1, y1, x2, y2, passes] in image pixels
    this._drag = null;
    this._point = null;
    this._saved = { zone: null, point: null }; // selected saved target (id), cleaned with the start button
    this._savedRunAt = 0; // ms, last start of a saved target (0 again after any other input)
    this._warn = ""; // short note after a rejected drawing
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error(pageLang().no_entity);
    this._config = { show_controls: true, ...config };
    const mh = String(this._config.max_height || "").trim();
    this._maxHeight = /^\d+(\.\d+)?(px|vh|%|em|rem)$/.test(mh) ? mh : "";
    if (this._built) this._update();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._update();
  }

  _build() {
    this._built = true;
    const t = lang(this._hass);
    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}${MAP_STYLE}</style>
      <ha-card>
        <div class="head">
          <div class="title"><span class="name"></span></div>
          <span class="state"></span>
          <span class="battery hidden"><ha-icon></ha-icon><span class="bval"></span></span>
          <button class="ibtn menu" title="${t.menu}" aria-label="${t.menu}"><ha-icon icon="mdi:pencil-outline"></ha-icon></button>
        </div>
        <div class="acts tools hidden">
          <button class="act" data-tool="calib"><ha-icon icon="mdi:map-marker-path"></ha-icon><span>${t.calibrate}</span></button>
          <button class="act" data-tool="assign"><ha-icon icon="mdi:floor-plan"></ha-icon><span>${t.rooms_assign}</span></button>
          <button class="act" data-tool="yaml"><ha-icon icon="mdi:code-braces"></ha-icon><span>${t.mapcard}</span></button>
        </div>
        <div class="mapbox"><div class="mapwrap"><img alt="" draggable="false"><svg class="rooms" preserveAspectRatio="none"></svg><svg class="targets" preserveAspectRatio="none"></svg><div class="pins"></div></div></div>
        <div class="seg toolseg hidden">
          <button class="chip choice" data-pick="rooms">${t.tool_rooms}</button>
          <button class="chip choice" data-pick="zone">${t.tool_zone}</button>
          <button class="chip choice" data-pick="point">${t.tool_point}</button>
        </div>
        <div class="extras hidden"><button class="chip choice twice"></button><span class="tgtnote twicenote"></span></div>
        <div class="panel targetbar hidden">
          <div class="step targetstep"></div>
          <div class="chips drawn"></div>
          <div class="tgtnote rectinfo"></div>
          <div class="chips savedlist"></div>
          <div class="tgtnote warnnote"></div>
          <div class="acts">
            <button class="act primary" data-tgt="run"><ha-icon icon="mdi:play"></ha-icon><span class="runtxt"></span></button>
            <button class="act" data-tgt="save"><ha-icon icon="mdi:content-save-outline"></ha-icon><span>${t.save}</span></button>
            <button class="act" data-tgt="discard"><ha-icon icon="mdi:close"></ha-icon><span>${t.discard}</span></button>
          </div>
        </div>
        <div class="note nomap hidden"></div>
        <div class="panel calbar hidden">
          <div class="step calstep"></div>
          <div class="note calinfo"></div>
          <div class="chips calchips"></div>
          <div class="acts">
            <button class="act primary" data-cal="measure"><ha-icon icon="mdi:crosshairs-gps"></ha-icon><span>${t.measure}</span></button>
            <button class="act" data-cal="undo"><ha-icon icon="mdi:undo"></ha-icon><span>${t.undo}</span></button>
            <button class="act" data-cal="redo"><ha-icon icon="mdi:redo"></ha-icon><span>${t.redo}</span></button>
            <button class="act" data-cal="dock"><ha-icon icon="mdi:ev-station"></ha-icon><span>${t.set_dock}</span></button>
            <button class="act" data-cal="reset"><ha-icon icon="mdi:delete-outline"></ha-icon><span>${t.reset}</span></button>
            <button class="act" data-cal="joy"><ha-icon icon="mdi:arrow-all"></ha-icon><span>${t.joystick_show}</span></button>
          </div>
          <div class="joywrap hidden">${STICK_HTML}</div>
        </div>
        <div class="panel roombar hidden">
          <div class="step assignstep"></div>
          <div class="chips roomchoice"></div>
        </div>
        <div class="panel yamlbar hidden">
          <div class="note yamlinfo"></div>
          <textarea readonly spellcheck="false"></textarea>
          <div class="acts"><button class="act primary" data-yaml="copy"><ha-icon icon="mdi:content-copy"></ha-icon><span>${t.copy}</span></button></div>
        </div>
        <div class="note roomhint hidden"></div>
        <div class="acts controls">
          <button class="act primary" data-ctl="rooms"><ha-icon icon="mdi:play"></ha-icon><span class="cleantxt"></span></button>
          <button class="act" data-ctl="clear"><ha-icon icon="mdi:close"></ha-icon><span>${t.clear_sel}</span></button>
          <button class="act primary" data-ctl="start"><ha-icon icon="mdi:play"></ha-icon><span>${t.start_all}</span></button>
          <button class="act primary" data-ctl="resume"><ha-icon icon="mdi:play"></ha-icon><span>${t.resume}</span></button>
          <button class="act" data-ctl="pause"><ha-icon icon="mdi:pause"></ha-icon><span>${t.pause}</span></button>
          <button class="act" data-ctl="dock"><ha-icon icon="mdi:home-import-outline"></ha-icon><span>${t.dock}</span></button>
        </div>
        <div class="acts donebar hidden">
          <button class="act" data-tool="done"><ha-icon icon="mdi:check"></ha-icon><span>${t.done}</span></button>
        </div>
      </ha-card>`;
    const root = this.shadowRoot;
    this._img = root.querySelector(".mapwrap img");
    this._img.addEventListener("click", (e) => this._mapTap(e));
    this._img.addEventListener("load", () => {
      if (this._img.naturalHeight) this.shadowRoot.querySelector(".mapwrap").style.setProperty("--ar", this._img.naturalWidth / this._img.naturalHeight);
      this._update();
    });
    root.querySelector(".twice").addEventListener("click", () => this._toggleTwice());
    root.querySelector(".menu").addEventListener("click", () => {
      if (this._mode) { this._setMode(null); return; }
      this._menu = !this._menu; this._update();
    });
    root.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => this._setMode(b.dataset.tool === "done" ? null : b.dataset.tool)));
    root.querySelectorAll("[data-cal]").forEach((b) => b.addEventListener("click", () => this._calAction(b.dataset.cal)));
    root.querySelectorAll("[data-ctl]").forEach((b) => b.addEventListener("click", () => this._control(b.dataset.ctl)));
    root.querySelector('[data-yaml="copy"]').addEventListener("click", () => this._copyYaml());
    root.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => this._pickTool(b.dataset.pick)));
    root.querySelectorAll("[data-tgt]").forEach((b) => b.addEventListener("click", () => this._targetAction(b.dataset.tgt)));
    this._img.addEventListener("pointerdown", (e) => this._dragStart(e));
    this._img.addEventListener("pointermove", (e) => this._dragMove(e));
    this._img.addEventListener("pointerup", (e) => this._dragEnd(e));
    this._img.addEventListener("pointercancel", () => { this._drag = null; this._update(); });
    this._joy = new Joystick(root.querySelector(".joywrap .stick"),
      (d) => this._hass.callService("viomi_local", "remote_control", { entity_id: this._config.entity, direction: d }).catch((e) => toast(this, e)),
      () => "medium");
  }

  _setMode(mode) {
    this._mode = mode;
    this._menu = false;
    this._tapMode = null;
    this._assignIdx = null;
    this._sel = [];
    if (mode !== "calib") {
      this.shadowRoot.querySelector(".joywrap").classList.add("hidden");
      this.shadowRoot.querySelector('[data-cal="joy"]').classList.remove("on");
      if (this._joy) this._joy.setDir(null);
    }
    if (mode === "yaml") this._yaml = null;
    this._update();
  }

  // -- Entities ----------------------------------------------------------------------------------
  _mapEntityId() {
    return this._config.map_entity || sibling(this._hass, this._config.entity, (e) => e.startsWith("image."));
  }

  _mapAttrs() {
    const id = this._mapEntityId();
    const st = id && this._hass.states[id];
    return (st && st.attributes) || {};
  }

  // -- Display ------------------------------------------------------------------------------------
  _update() {
    const wrap = this.shadowRoot.querySelector(".mapwrap");
    if (wrap && wrap.dataset.mh !== this._maxHeight) {
      wrap.dataset.mh = this._maxHeight;
      if (this._maxHeight) wrap.style.setProperty("--viomi-map-max-height", this._maxHeight);
      else wrap.style.removeProperty("--viomi-map-max-height");
    }
    if (!this._hass || !this._built) return;
    const t = lang(this._hass);
    const root = this.shadowRoot;
    const hass = this._hass;
    const vac = hass.states[this._config.entity];
    root.querySelector(".name").textContent = this._config.title || (vac && vac.attributes.friendly_name) || this._config.entity; root.querySelector(".name").title = root.querySelector(".name").textContent;
    // status, with the current room while cleaning
    let text = stateText(hass, vac);
    const roomId = sibling(hass, this._config.entity, (e, r) => e.startsWith("sensor.") &&
      (r.translation_key === "current_room" || (hass.states[e] && "room_id" in hass.states[e].attributes)));
    const room = roomId && hass.states[roomId];
    if (room && room.state && !["unknown", "unavailable", ""].includes(room.state)) text += ` · ${room.state}`;
    root.querySelector(".state").textContent = text; root.querySelector(".state").title = root.querySelector(".state").textContent;
    // battery
    const batId = sibling(hass, this._config.entity, (e) => e.startsWith("sensor.") && hass.states[e] &&
      hass.states[e].attributes.device_class === "battery");
    const bat = batId && Number(hass.states[batId].state);
    const bEl = root.querySelector(".battery");
    bEl.classList.toggle("hidden", !batId || Number.isNaN(bat));
    if (batId && !Number.isNaN(bat)) {
      bEl.querySelector("ha-icon").setAttribute("icon", batteryIcon(bat));
      bEl.querySelector(".bval").textContent = `${Math.round(bat)} %`;
      bEl.classList.toggle("low", bat < 20);
    }
    // map
    const id = this._mapEntityId();
    const st = id && hass.states[id];
    const a = (st && st.attributes) || {};
    const hasBg = a.map_mode === "screenshot" || a.map_mode === "screenshot_uncalibrated";
    const nomap = root.querySelector(".nomap");
    nomap.textContent = !st ? t.no_map : hasBg ? "" : t.no_bg;
    nomap.classList.toggle("hidden", !!st && hasBg);
    if (!hasBg && (this._mode === "calib" || this._mode === "assign")) this._mode = null;
    if (st && st.attributes.entity_picture) {
      // swap the image only for a new version (preload to avoid flicker)
      const url = `${st.attributes.entity_picture}&v=${encodeURIComponent(st.state)}`;
      if (url !== this._wantUrl) {
        this._wantUrl = url;
        const pre = new Image();
        pre.onload = () => { if (this._wantUrl === url) this._img.src = url; };
        pre.src = url;
      }
    }
    const w = a.width || this._img.naturalWidth || 1;
    const h = a.height || this._img.naturalHeight || 1;
    const regions = a.regions || [];
    const assigned = regions.some((r) => r.room_id !== null);
    // header, tools, done
    root.querySelector("ha-card").classList.toggle("calib", this._mode === "calib");
    root.querySelector(".menu").classList.toggle("on", this._menu || !!this._mode);
    root.querySelector(".tools").classList.toggle("hidden", !this._menu || !!this._mode);
    root.querySelector('[data-tool="calib"]').classList.toggle("hidden", !hasBg);
    root.querySelector('[data-tool="assign"]').classList.toggle("hidden", !hasBg || !regions.length);
    root.querySelector('[data-tool="yaml"]').classList.toggle("hidden", !st);
    root.querySelector(".donebar").classList.toggle("hidden", !this._mode);
    root.querySelector(".calbar").classList.toggle("hidden", this._mode !== "calib");
    root.querySelector(".roombar").classList.toggle("hidden", this._mode !== "assign");
    root.querySelector(".yamlbar").classList.toggle("hidden", this._mode !== "yaml");
    // rooms, calibration points
    this._drawRooms(a, w, h, t);
    this._drawPins(a, w, h);
    // hint while there are regions but none is assigned yet
    const hint = root.querySelector(".roomhint");
    const showHint = !this._mode && this._tool === "rooms" && hasBg && regions.length > 0 && !assigned;
    hint.textContent = showHint ? t.rooms_hint : "";
    hint.classList.toggle("hidden", !showHint);
    const zonesOk = !!a.zones_available && !!vac && vac.state !== "unavailable";
    if (!zonesOk || this._mode) this._tool = zonesOk ? this._tool : "rooms";
    root.querySelector(".toolseg").classList.toggle("hidden", !zonesOk || !!this._mode);
    root.querySelectorAll("[data-pick]").forEach((b) => b.classList.toggle("on", b.dataset.pick === this._tool));
    root.querySelector(".targetbar").classList.toggle("hidden", !!this._mode || this._tool === "rooms");
    this._drawTargets(a, w, h);
    if (!this._mode && this._tool !== "rooms") this._updateTargets(a, t);
    this._updateTwice(t);
    this._updateControls(vac, t);
    if (this._mode === "calib") this._updateCalib(a, t);
    if (this._mode === "assign") this._updateAssign(a, t);
    if (this._mode === "yaml") this._updateYaml(a, t, id);
    root.querySelector(".mapwrap").classList.toggle("tap", this._mode === "assign" || (this._mode === "calib" && !!this._tapMode));
    root.querySelector(".mapwrap").classList.toggle("draw", !this._mode && this._tool === "zone");
    root.querySelector(".mapwrap").classList.toggle("pointtap", !this._mode && this._tool === "point");
  }

  _updateControls(vac, t) {
    const root = this.shadowRoot;
    const s = vac ? vac.state : "unavailable";
    const show = this._config.show_controls !== false && !this._mode && !!vac && s !== "unavailable";
    root.querySelector(".controls").classList.toggle("hidden", !show && !(this._sel.length && !this._mode));
    const sel = this._sel.length > 0;
    const vis = {
      rooms: sel, clear: sel,
      start: !sel && show && this._tool === "rooms" && !["cleaning", "paused", "returning"].includes(s),
      resume: !sel && show && s === "paused",
      pause: !sel && show && (s === "cleaning" || s === "returning"),
      dock: !sel && show && s !== "docked" && s !== "returning",
    };
    Object.entries(vis).forEach(([k, v]) => root.querySelector(`[data-ctl="${k}"]`).classList.toggle("hidden", !v));
    if (sel) root.querySelector(".cleantxt").textContent = t.clean_sel(this._sel.length);
  }

  _control(action) {
    const ent = { entity_id: this._config.entity };
    const call = (d, s, data) => this._hass.callService(d, s, data).catch((e) => toast(this, e));
    haptic("light");
    if (action === "clear") { this._sel = []; this._update(); return; }
    if (action === "rooms") {
      const rooms = this._sel.map(String);
      this._sel = [];
      call("viomi_local", "clean_rooms", { ...ent, rooms });
      this._update();
      return;
    }
    if (action === "start" || action === "resume") call("vacuum", "start", ent);
    if (action === "pause") call("vacuum", "pause", ent);
    if (action === "dock") call("vacuum", "return_to_base", ent);
  }

  _drawPins(a, w, h) {
    if (!this._mode && this._tool === "point") return; // the point tool draws its own pins
    const cal = a.calibration || {};
    const res = cal.residuals_cm || [];
    const checked = (cal.points || []).length >= 3;
    const bad = (i) => checked && res[i] !== undefined && res[i] > 30;
    const pins = (cal.points || []).map((p, i) =>
      `<div class="pin${bad(i) ? " bad" : ""}" style="left:${(num(p[0]) / w) * 100}%;top:${(num(p[1]) / h) * 100}%">${i + 1}</div>`);
    if (a.dock_px) pins.push(`<div class="pin dock" style="left:${(num(a.dock_px[0]) / w) * 100}%;top:${(num(a.dock_px[1]) / h) * 100}%">⚡</div>`);
    const html = this._mode === "calib" ? pins.join("") : "";
    if (this._pinsHtml !== html) { this._pinsHtml = html; this.shadowRoot.querySelector(".pins").innerHTML = html; }
  }

  _drawRooms(a, w, h) {
    const svg = this.shadowRoot.querySelector("svg.rooms");
    const regions = a.regions || [];
    const assign = this._mode === "assign";
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.classList.toggle("assign", assign);
    // keep selected rooms only while they are assigned
    const ids = new Set(regions.filter((r) => r.room_id !== null).map((r) => r.room_id));
    this._sel = this._sel.filter((rid) => ids.has(rid));
    const poly = regions.map((r) => {
      const cls = assign ? (r.index === this._assignIdx ? "cur " : "") + (r.room_id !== null ? "ok" : "open")
        : (this._sel.includes(r.room_id) ? "sel" : this._sel.length ? "dim" : "");
      return `<polygon class="${cls}" points="${(r.outline || []).map((p) => `${num(p[0])},${num(p[1])}`).join(" ")}"></polygon>`;
    }).join("");
    const html = this._mode === "calib" ? "" : poly;
    if (this._roomsHtml !== html) { this._roomsHtml = html; svg.innerHTML = html; }
  }

  // -- Assign rooms --------------------------------------------------------------------------------
  _updateAssign(a, t) {
    const root = this.shadowRoot;
    const names = a.room_names || {};
    const cur = (a.regions || []).find((r) => r.index === this._assignIdx);
    root.querySelector(".assignstep").textContent = cur ? t.assign_to : t.step_assign;
    const choice = cur ? Object.entries(names).map(([rid, name]) =>
      `<button class="chip choice${cur.room_id === Number(rid) ? " on" : ""}" data-assign="${esc(rid)}">${esc(name)}</button>`).join("") +
      `<button class="chip choice" data-assign="">${t.no_room}</button>` : "";
    if (this._choiceHtml !== choice) {
      this._choiceHtml = choice;
      const box = root.querySelector(".roomchoice");
      box.innerHTML = choice;
      box.querySelectorAll("[data-assign]").forEach((b) => b.addEventListener("click", () => this._assignTo(b.dataset.assign)));
    }
  }

  _assignTo(room) {
    const r = (this._mapAttrs().regions || []).find((x) => x.index === this._assignIdx);
    if (!r) return;
    haptic("light");
    this._assignIdx = null;
    this._hass.callService("viomi_local", "map_room",
      { entity_id: this._config.entity, x: r.point[0], y: r.point[1], room: room || "" }).catch((e) => toast(this, e));
    this._update();
  }

  _regionAt(x, y) {
    const inPoly = (pts) => {
      let c = false;
      for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
        const [xi, yi] = pts[i], [xj, yj] = pts[j];
        if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
      }
      return c;
    };
    return (this._mapAttrs().regions || []).find((r) => r.outline && r.outline.length > 2 && inPoly(r.outline)) || null;
  }

  _mapTap(e) {
    const img = this._img;
    const r = img.getBoundingClientRect();
    if (!r.width || !img.naturalWidth) return;
    const x = Math.round(((e.clientX - r.left) * img.naturalWidth / r.width) * 10) / 10;
    const y = Math.round(((e.clientY - r.top) * img.naturalHeight / r.height) * 10) / 10;
    if (this._mode === "calib") {
      if (!this._tapMode) return;
      haptic("medium");
      if (this._tapMode === "dock") { this._tapMode = null; this._calibrate({ action: "set_dock", x, y }); }
      else this._calibrate({ action: "add_point", x, y });
      return;
    }
    if (this._mode === "yaml") return;
    if (!this._mode && this._tool === "zone") return; // rectangles are drawn with the pointer events
    if (!this._mode && this._tool === "point") { haptic("light"); this._point = [x, y]; this._saved.point = null; this._savedRunAt = 0; this._update(); return; }
    const reg = this._regionAt(x, y);
    if (!reg) return;
    haptic("light");
    if (this._mode === "assign") { this._assignIdx = reg.index; this._update(); return; }
    // open region: assign directly (room selection appears, "done" ends it)
    if (reg.room_id === null) { this._setMode("assign"); this._assignIdx = reg.index; this._update(); return; }
    const i = this._sel.indexOf(reg.room_id);
    if (i >= 0) this._sel.splice(i, 1); else this._sel.push(reg.room_id);
    this._update();
  }

  // -- Zones and points ----------------------------------------------------------------------------
  _pickTool(tool) {
    haptic("light");
    this._tool = tool; this._savedRunAt = 0; // drawn zones, the spot and the room selection stay until removed
    this._drag = null;
    this._warn = "";
    this._update();
  }

  _imgXY(e) {
    const r = this._img.getBoundingClientRect();
    if (!r.width || !this._img.naturalWidth) return null;
    const cl = (v, max) => Math.max(0, Math.min(max, v));
    return [Math.round(cl((e.clientX - r.left) * this._img.naturalWidth / r.width, this._img.naturalWidth) * 10) / 10,
      Math.round(cl((e.clientY - r.top) * this._img.naturalHeight / r.height, this._img.naturalHeight) * 10) / 10];
  }

  _dragStart(e) {
    if (this._mode || this._tool !== "zone") return;
    const p = this._imgXY(e);
    if (!p) return;
    e.preventDefault();
    this._img.setPointerCapture(e.pointerId);
    this._drag = [p[0], p[1], p[0], p[1]];
  }

  _dragMove(e) {
    if (!this._drag) return;
    const p = this._imgXY(e);
    if (!p) return;
    this._drag[2] = p[0];
    this._drag[3] = p[1];
    this._drawTargets(this._mapAttrs(), this._img.naturalWidth || 1, this._img.naturalHeight || 1);
  }

  _dragEnd(e) {
    if (!this._drag) return;
    const [x1, y1, x2, y2] = this._drag;
    this._drag = null;
    const t = lang(this._hass);
    const tap = Math.max(8, (this._img.naturalWidth || 400) / 60); // shorter drags are taps, no message
    const min = this._metresPx(0.6) || tap;
    const dx = Math.abs(x2 - x1), dy = Math.abs(y2 - y1);
    this._warn = "";
    if (dx >= tap || dy >= tap) {
      if (dx < min || dy < min) this._warn = t.zone_small;
      else if (this._rectCount() + 1 > MAX_RECTS) this._warn = t.rect_limit(MAX_RECTS);
      else {
        haptic("light");
        this._zones.push([Math.min(x1, x2), Math.min(y1, y2), Math.max(x1, x2), Math.max(y1, y2), 1]);
        this._saved.zone = null;
        this._savedRunAt = 0;
      }
    }
    this._update();
  }

  _metresPx(m) {
    const cal = this._mapAttrs().calibration;
    return cal && cal.scale_px_per_m ? m * cal.scale_px_per_m : null;
  }

  _rectCount() {
    return this._zones.reduce((n, z) => n + (z[4] || 1), 0);
  }

  /** Does the rectangle (image pixels) touch a room region? Without regions (no screenshot) everything is allowed. */
  _touchesRooms(x1, y1, x2, y2) {
    if (!(this._mapAttrs().regions || []).length) return true;
    const n = 12;
    for (let i = 0; i <= n; i++) {
      for (let j = 0; j <= n; j++) {
        if (this._regionAt(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * j / n)) return true;
      }
    }
    return false;
  }

  _zoneOk(z) { return this._touchesRooms(z[0], z[1], z[2], z[3]); }

  _pointOk(p) {
    const r = this._metresPx(0.3) || 6;
    return this._touchesRooms(p[0] - r, p[1] - r, p[0] + r, p[1] + r);
  }

  _drawTargets(a, w, h) {
    const svg = this.shadowRoot.querySelector("svg.targets");
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    let html = "";
    const sel = this._selected(a);
    const idle = sel ? " idle" : "";
    if (!this._mode && this._tool === "zone") {
      (a.targets || []).filter((x) => x.kind === "zone").forEach((x) => (x.zones || []).forEach((poly) => {
        html += `<polygon class="saved${sel === x ? " on" : ""}" points="${poly.map((p) => `${num(p[0])},${num(p[1])}`).join(" ")}"></polygon>`;
      }));
      const rects = [...this._zones, ...(this._drag ? [this._drag] : [])];
      rects.forEach((z, i) => {
        const x = Math.min(z[0], z[2]), y = Math.min(z[1], z[3]);
        const bad = i < this._zones.length && !this._zoneOk(z) ? ` class="bad${idle}"` : idle ? ' class="idle"' : "";
        html += `<rect${bad} x="${x}" y="${y}" width="${Math.abs(z[2] - z[0])}" height="${Math.abs(z[3] - z[1])}"></rect>`;
        const fs = Math.max(14, w / 22);
        if (i < this._zones.length) html += `<text${bad} x="${x + fs * 0.3}" y="${y + fs}" font-size="${fs}">${i + 1}</text>`;
      });
    }
    if (this._targetsHtml !== html) { this._targetsHtml = html; svg.innerHTML = html; }
    // points as pins (the pins layer is shared with the calibration points)
    if (!this._mode && this._tool === "point") {
      const pins = (a.targets || []).filter((x) => x.kind === "point" && x.point).map((x) =>
        `<div class="pin saved${sel === x ? " on" : ""}" style="left:${(num(x.point[0]) / w) * 100}%;top:${(num(x.point[1]) / h) * 100}%" title="${esc(x.name)}">●</div>`);
      if (this._point) pins.push(`<div class="pin target${this._pointOk(this._point) ? "" : " bad"}${idle}" style="left:${(num(this._point[0]) / w) * 100}%;top:${(num(this._point[1]) / h) * 100}%">➜</div>`);
      const p = pins.join("");
      if (this._pinsHtml !== p) { this._pinsHtml = p; this.shadowRoot.querySelector(".pins").innerHTML = p; }
    }
  }

  _updateTargets(a, t) {
    const root = this.shadowRoot;
    const zone = this._tool === "zone";
    const sel = this._selected(a);
    root.querySelector(".targetstep").textContent = `${zone ? t.step_zone : t.step_point} ${t.nogo}`;
    const drawn = zone ? this._zones.map((z, i) =>
      `<span class="chip${this._zoneOk(z) ? "" : " bad"}${sel ? " idle" : ""}"><button class="runsaved" data-pass="${i}">${esc(t.zone_n(i + 1))} · ${z[4] || 1}×</button>` +
      `<button data-unzone="${i}" title="${t.delete}">✕</button></span>`).join("") : "";
    const saved = (a.targets || []).filter((x) => x.kind === this._tool);
    const list = saved.length ? `<span class="note">${t.saved}</span>` + saved.map((x) =>
      `<span class="chip${sel === x ? " on" : ""}"><button class="runsaved" data-pick-saved="${esc(x.id)}" aria-pressed="${sel === x}">${esc(x.name)}${x.kind === "zone" && x.repeats > 1 ? ` · ${x.repeats}×` : ""}</button>` +
      `<button data-del="${esc(x.id)}" title="${t.delete}">✕</button></span>`).join("") : "";
    const html = drawn + "|" + list;
    if (this._tgtHtml !== html) {
      this._tgtHtml = html;
      const set = (sel, inner) => { const el = root.querySelector(sel); el.innerHTML = inner; el.classList.toggle("hidden", !inner); return el; };
      const box0 = set(".drawn", drawn);
      box0.querySelectorAll("[data-unzone]").forEach((b) => b.addEventListener("click", () => {
        this._zones.splice(Number(b.dataset.unzone), 1); this._saved.zone = null; this._warn = ""; this._update();
      }));
      box0.querySelectorAll("[data-pass]").forEach((b) => b.addEventListener("click", () => this._cyclePasses(Number(b.dataset.pass))));
      const box = set(".savedlist", list);
      box.querySelectorAll("[data-pick-saved]").forEach((b) => b.addEventListener("click", () => this._pickSaved(b.dataset.pickSaved)));
      box.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => this._deleteSaved(b.dataset.del)));
    }
    const allOk = zone ? this._zones.every((z) => this._zoneOk(z)) : !!this._point && this._pointOk(this._point);
    const ready = zone ? this._zones.length > 0 : !!this._point;
    root.querySelector(".targetbar .acts").classList.toggle("named", !!sel);
    root.querySelector(".runtxt").textContent = sel ? t.clean_named(sel.name) : zone ? t.clean_zones(Math.max(1, this._zones.length)) : t.go_here;
    root.querySelector('[data-tgt="run"]').disabled = !sel && (!ready || !allOk);
    root.querySelector('[data-tgt="save"]').disabled = !!sel || !ready || !allOk;
    root.querySelector('[data-tgt="discard"]').disabled = !sel && !ready;
    const info = root.querySelector(".rectinfo");
    info.textContent = zone && !sel && this._zones.length ? `${t.rects(this._rectCount(), MAX_RECTS)} · ${t.passes_hint}` : "";
    info.classList.toggle("hidden", !info.textContent);
    const warn = root.querySelector(".warnnote");
    warn.textContent = this._warn || (ready && !allOk && !sel ? t.outside : "");
    warn.classList.toggle("warn", !!warn.textContent);
    warn.classList.toggle("hidden", !warn.textContent);
  }

  _cyclePasses(i) {
    const z = this._zones[i];
    if (!z) return;
    if (this._saved.zone) { this._saved.zone = null; this._update(); return; } // back to the drawn zones first
    const cur = z[4] || 1;
    let next = (cur % 3) + 1;
    if (this._rectCount() - cur + next > MAX_RECTS) next = 1; // over the limit: back to one pass
    if (next !== cur) haptic("light");
    z[4] = next;
    this._warn = next === 1 && cur !== 3 ? lang(this._hass).rect_limit(MAX_RECTS) : "";
    this._update();
  }

  _twiceId() {
    return sibling(this._hass, this._config.entity, (e, r) => e.startsWith("switch.") && r.translation_key === "repeat_cleaning");
  }

  _updateTwice(t) {
    const root = this.shadowRoot;
    const id = this._twiceId();
    const st = id && this._hass.states[id];
    const show = !!st && !this._mode && st.state !== "unavailable";
    root.querySelector(".extras").classList.toggle("hidden", !show);
    if (!show) return;
    const on = st.state === "on";
    const btn = root.querySelector(".twice");
    btn.textContent = `${on ? "✓ " : ""}${t.twice}`;
    btn.classList.toggle("on", on);
    root.querySelector(".twicenote").textContent = on && this._tool === "zone" ? t.twice_zone : "";
  }

  _toggleTwice() {
    const id = this._twiceId();
    const st = id && this._hass.states[id];
    if (!st) return;
    haptic("light");
    this._hass.callService("switch", st.state === "on" ? "turn_off" : "turn_on", { entity_id: id }).catch((e) => toast(this, e));
  }

  _call(service, data) {
    return this._hass.callService("viomi_local", service, { entity_id: this._config.entity, ...data }).catch((e) => toast(this, e));
  }

  _targetAction(action) {
    const t = lang(this._hass);
    const zone = this._tool === "zone";
    if (action === "discard") { if (zone) this._zones = []; else this._point = null; this._saved[this._tool] = null; this._warn = ""; this._update(); return; }
    const sel = this._selected(this._mapAttrs());
    if (sel) { if (action === "run") this._runSaved(sel); return; }
    // a double tap on the start button of a saved target must not start the drawn zones or spot as well
    if (action === "run" && Date.now() - this._savedRunAt < 1500) return;
    if (zone && !this._zones.length) return;
    if (!zone && !this._point) return;
    haptic("light");
    const data = zone ? { zones: this._zones.map((z) => [z[0], z[1], z[2], z[3], z[4] || 1]), coordinates: "map" }
      : { x: this._point[0], y: this._point[1], coordinates: "map" };
    if (action === "run") {
      this._call(zone ? "clean_zone" : "clean_spot_at", data); // zones and spot stay for another start
    }
    if (action === "save") {
      const name = (window.prompt(zone ? t.save_name_zone : t.save_name_point) || "").trim();
      if (!name) return;
      // saved ones are shown dashed and as chips, so the drawn ones are removed
      this._call("save_target", { name, ...data }).then(() => { if (zone) this._zones = []; else this._point = null; this._update(); });
    }
    this._update();
  }

  // the selected saved target of the current mode (null: none, or deleted in the meantime)
  _selected(a) {
    const id = this._mode ? null : this._saved[this._tool];
    return (id && (a.targets || []).find((x) => x.id === id && x.kind === this._tool)) || null;
  }

  // a tap on a saved target only selects it (again: deselects); the start button cleans it
  _pickSaved(id) {
    haptic("light");
    this._saved[this._tool] = this._saved[this._tool] === id ? null : id;
    this._savedRunAt = 0;
    this._warn = "";
    this._update();
  }

  _runSaved(x) {
    haptic("light");
    this._saved[this._tool] = null; // started: the selection is done
    this._savedRunAt = Date.now();
    if (x.kind === "zone") this._call("clean_zone", { zones: x.zones_m, coordinates: "robot" });
    else this._call("clean_spot_at", { x: x.point_m[0], y: x.point_m[1], coordinates: "robot" });
    this._update();
  }

  _deleteSaved(id) {
    const x = (this._mapAttrs().targets || []).find((v) => v.id === id);
    if (!x || !window.confirm(lang(this._hass).confirm_delete(x.name))) return;
    this._call("delete_target", { name: x.name });
  }

  // -- Calibrate ----------------------------------------------------------------------------------
  _updateCalib(a, t) {
    const root = this.shadowRoot;
    const cal = a.calibration || {};
    const res = cal.residuals_cm || [];
    const n = (cal.points || []).length;
    const checked = n >= 3;
    const bad = (i) => checked && res[i] !== undefined && res[i] > 30;
    const measuring = !!a.measuring;
    const valid = !!a.position_valid;
    if (this._tapMode !== "dock") this._tapMode = valid && !measuring ? "point" : null;
    const step = root.querySelector(".calstep");
    step.textContent = this._tapMode === "dock" ? t.step_dock : measuring ? t.step_measuring : valid ? t.step_tap : t.step_drive;
    step.classList.toggle("busy", measuring);
    root.querySelector(".calinfo").textContent =
      n >= 3 ? (cal.error_cm > 30 ? t.cal_bad(n, cal.error_cm) : t.cal_ok(n, cal.error_cm))
        : n === 2 ? t.cal_two : n === 1 ? t.cal_one : t.cal_none;
    // per point: number, deviation (from 3 points) and ✕ to remove it
    const chips = (cal.points || []).map((p, i) =>
      `<span class="chip${bad(i) ? " bad" : ""}">${i + 1}${checked && res[i] !== undefined ? ` · ${num(res[i])} cm` : ""}` +
      `<button data-remove="${i + 1}" title="${t.remove} ${i + 1}" aria-label="${t.remove} ${i + 1}">✕</button></span>`).join("");
    if (this._chipsHtml !== chips) {
      this._chipsHtml = chips;
      const box = root.querySelector(".calchips");
      box.innerHTML = chips;
      box.querySelectorAll("[data-remove]").forEach((b) =>
        b.addEventListener("click", () => this._calibrate({ action: "remove_point", index: Number(b.dataset.remove) })));
    }
    root.querySelector('[data-cal="measure"]').disabled = measuring;
    root.querySelector('[data-cal="undo"]').disabled = n === 0;
    root.querySelector('[data-cal="redo"]').disabled = !cal.redo;
    root.querySelector('[data-cal="reset"]').disabled = n === 0;
    root.querySelector('[data-cal="dock"]').classList.toggle("primary", this._tapMode === "dock");
  }

  _calAction(action) {
    const t = lang(this._hass);
    if (action === "joy") {
      // joystick in calibration mode only on demand (default: pick up the robot and put it down)
      const wrap = this.shadowRoot.querySelector(".joywrap");
      const open = wrap.classList.contains("hidden");
      wrap.classList.toggle("hidden", !open);
      this.shadowRoot.querySelector('[data-cal="joy"]').classList.toggle("on", open);
      if (!open) this._joy.setDir(null);
      return;
    }
    if (action === "dock") { this._tapMode = this._tapMode === "dock" ? null : "dock"; this._update(); return; }
    if (action === "reset" && !window.confirm(t.confirm_reset)) return;
    if (action === "measure") {
      haptic("light");
      this._hass.callService("viomi_local", "measure_position", { entity_id: this._config.entity }).catch((e) => toast(this, e));
      return;
    }
    this._calibrate({ action });
  }

  _calibrate(data) {
    return this._hass.callService("viomi_local", "calibrate_map", { entity_id: this._config.entity, ...data })
      .catch((e) => toast(this, e));
  }

  // -- Configuration for the Xiaomi Vacuum Map Card ----------------------------------------------
  _mapCardYaml(a, t, mapId) {
    const rooms = Object.values(a.rooms || {});
    const q = (s) => JSON.stringify(String(s));
    const lines = [
      `# ${t.mapcard_private}`,
      "type: custom:xiaomi-vacuum-map-card",
      `entity: ${this._config.entity}`,
      "vacuum_platform: default",
      "map_source:",
      `  camera: ${mapId}`,
      "calibration_source:",
      "  camera: true",
      "map_locked: true",
      "map_modes:",
      `  - name: ${q(t.rooms_mode)}`,
      "    icon: mdi:floor-plan",
      "    selection_type: ROOM",
      `    max_selections: ${Math.max(1, rooms.length)}`,
      "    repeats_type: NONE",
      "    run_immediately: false",
      "    service_call_schema:",
      "      service: viomi_local.clean_rooms",
      "      service_data:",
      "        entity_id: \"[[entity_id]]\"",
      "        rooms: \"[[selection]]\"",
      "    predefined_selections:",
    ];
    rooms.forEach((r) => {
      lines.push(`      - id: ${q(r.room_id)}`);
      lines.push(`        outline: ${JSON.stringify(r.outline || [[r.x0, r.y0], [r.x1, r.y0], [r.x1, r.y1], [r.x0, r.y1]])}`);
      if (r.name) {
        lines.push("        label:");
        lines.push(`          text: ${q(r.name)}`);
        lines.push(`          x: ${Math.round(r.x)}`);
        lines.push(`          "y": ${Math.round(r.y)}`);
      }
    });
    if (!rooms.length) lines[lines.length - 1] += " []";
    // zones and spots: the map card works in millimetres (calibration from the map image)
    const mm = (v) => Math.round(Number(v) * 1000);
    const targets = a.targets || [];
    const zones = targets.filter((x) => x.kind === "zone" && (x.zones_m || []).length);
    const spots = targets.filter((x) => x.kind === "point" && x.point_m);
    const zoneCall = [
      "    service_call_schema:",
      "      service: viomi_local.clean_zone",
      "      service_data:",
      "        entity_id: \"[[entity_id]]\"",
      "        zones: \"[[selection]]\"",
      "        repeats: \"[[repeats]]\"",
      "        coordinates: robot_mm",
    ];
    lines.push(
      `  - name: ${q(t.tool_zone)}`,
      "    icon: mdi:select-drag",
      "    selection_type: MANUAL_RECTANGLE",
      "    coordinates_rounding: true",
      "    max_selections: 5",
      "    repeats_type: INTERNAL",
      "    max_repeats: 3",
      "    run_immediately: false",
      ...zoneCall,
    );
    if (zones.length) {
      lines.push(
        `  - name: ${q(`${t.tool_zone} (${t.saved.replace(":", "")})`)}`,
        "    icon: mdi:texture-box",
        "    selection_type: PREDEFINED_RECTANGLE",
        "    max_selections: 5",
        "    repeats_type: INTERNAL",
        "    max_repeats: 3",
        "    run_immediately: false",
        ...zoneCall,
        "    predefined_selections:",
      );
      zones.forEach((x) => {
        const rects = x.zones_m.map((z) => [mm(z[0]), mm(z[1]), mm(z[2]), mm(z[3])]);
        const cx = Math.round(rects.reduce((s, r) => s + r[0] + r[2], 0) / (2 * rects.length));
        const cy = Math.round(rects.reduce((s, r) => s + r[1] + r[3], 0) / (2 * rects.length));
        lines.push(`      - zones: ${JSON.stringify(rects)}`, "        label:", `          text: ${q(x.name)}`,
          `          x: ${cx}`, `          "y": ${cy}`);
      });
    }
    const spotCall = [
      "    service_call_schema:",
      "      service: viomi_local.clean_spot_at",
      "      service_data:",
      "        entity_id: \"[[entity_id]]\"",
      "        x: \"[[point_x]]\"",
      "        \"y\": \"[[point_y]]\"",
      "        coordinates: robot_mm",
    ];
    lines.push(
      `  - name: ${q(t.tool_point)}`,
      "    icon: mdi:map-marker-plus",
      "    selection_type: MANUAL_POINT",
      "    coordinates_rounding: true",
      "    max_selections: 1",
      "    repeats_type: NONE",
      "    run_immediately: false",
      ...spotCall,
    );
    if (spots.length) {
      lines.push(
        `  - name: ${q(`${t.tool_point} (${t.saved.replace(":", "")})`)}`,
        "    icon: mdi:map-marker",
        "    selection_type: PREDEFINED_POINT",
        "    max_selections: 1",
        "    repeats_type: NONE",
        "    run_immediately: false",
        ...spotCall,
        "    predefined_selections:",
      );
      spots.forEach((x) => {
        const px = mm(x.point_m[0]), py = mm(x.point_m[1]);
        lines.push(`      - position: [${px}, ${py}]`, "        label:", `          text: ${q(x.name)}`,
          `          x: ${px}`, `          "y": ${py}`, "          offset_y: 35");
      });
    }
    return lines.join("\n") + "\n";
  }

  _updateYaml(a, t, mapId) {
    const root = this.shadowRoot;
    const yaml = this._mapCardYaml(a, t, mapId);
    root.querySelector(".yamlinfo").textContent = Object.keys(a.rooms || {}).length ? `${t.mapcard_info} ${t.mapcard_private}` : t.mapcard_empty;
    if (this._yaml !== yaml) { this._yaml = yaml; root.querySelector("textarea").value = yaml; }
  }

  async _copyYaml() {
    const t = lang(this._hass);
    const ta = this.shadowRoot.querySelector("textarea");
    let ok = false;
    try { await navigator.clipboard.writeText(ta.value); ok = true; } catch (e) { /* without HTTPS: select + execCommand */ }
    if (!ok) { ta.focus(); ta.select(); try { ok = document.execCommand("copy"); } catch (e) { ok = false; } }
    const span = this.shadowRoot.querySelector('[data-yaml="copy"] span');
    span.textContent = ok ? t.copied : t.copy;
    if (!ok) { ta.focus(); ta.select(); } // then at least selected for copying by hand
    setTimeout(() => { span.textContent = t.copy; }, 2000);
  }

  disconnectedCallback() { if (this._joy) this._joy.setDir(null); }
  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }
  static getConfigElement() { return document.createElement("viomi-map-card-editor"); }
  static getStubConfig(hass) { return { entity: stubEntity(hass) }; }
}

// =================================================================================================
// Editors
// =================================================================================================
const stubEntity = (hass) => Object.keys(hass.states).find((e) => e.startsWith("vacuum.") &&
  hass.entities && hass.entities[e] && hass.entities[e].platform === "viomi_local") || "vacuum.viomi_v8";
const ENTITY_FIELD = { name: "entity", required: true, selector: { entity: { filter: { domain: "vacuum", integration: "viomi_local" } } } };
const SCHEMAS = {
  remote: {
    defaults: { show_hint: true, show_actions: true, haptic: "heavy" },
    schema: (t) => [
      ENTITY_FIELD,
      { name: "title", selector: { text: {} } },
      { name: "show_hint", selector: { boolean: {} } },
      { name: "show_actions", selector: { boolean: {} } },
      { name: "haptic", selector: { select: { mode: "dropdown", options: HAPTICS.map((v) => ({ value: v, label: t[v] })) } } },
    ],
  },
  map: {
    defaults: { show_controls: true },
    schema: () => [
      ENTITY_FIELD,
      { name: "title", selector: { text: {} } },
      { name: "show_controls", selector: { boolean: {} } },
      { name: "max_height", selector: { text: {} } },
      { name: "map_entity", selector: { entity: { filter: { domain: "image", integration: "viomi_local" } } } },
    ],
  },
};

const makeEditor = (kind) => class extends HTMLElement {
  setConfig(config) {
    this._config = { ...SCHEMAS[kind].defaults, ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => lang(this._hass)[s.name] || s.name;
      this._form.addEventListener("value-changed", (e) => {
        this._config = { ...this._config, ...e.detail.value };
        ["title", "map_entity"].forEach((k) => { if (!this._config[k]) delete this._config[k]; });
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = SCHEMAS[kind].schema(lang(this._hass));
  }
};

const define = (name, cls) => { if (!customElements.get(name)) customElements.define(name, cls); };
define("viomi-remote-card-editor", makeEditor("remote"));
define("viomi-map-card-editor", makeEditor("map"));
if (!customElements.get("viomi-map-card")) {
  define("viomi-remote-card", ViomiRemoteCard);
  define("viomi-map-card", ViomiMapCard);
  window.customCards = window.customCards || [];
  window.customCards.push(
    { type: "viomi-map-card", name: "Viomi Map", get description() { return pageLang().about_map; }, preview: false },
    { type: "viomi-remote-card", name: "Viomi Remote", get description() { return pageLang().about_remote; }, preview: false },
  );
  console.info(`%c VIOMI-CARDS %c ${CARD_VERSION} `, "background:#3b6fd8;color:#fff", "background:#2fc6b8;color:#fff");
}
