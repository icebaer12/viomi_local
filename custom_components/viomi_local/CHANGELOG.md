# Changelog – Viomi Vacuum (Local)

## 0.6.1 (2026-12-30) – Fixes for the connection and the map card

- Fixed: when the robot was reachable but answered no request for 10 minutes, the integration asked for a new
  token and stopped polling, even if the token was right. It now keeps polling and withdraws the request as soon
  as the robot answers. If the robot was last seen away from the dock, it asks only after 3 hours of silence.
- Fixed: an unanswered request for consumables, do-not-disturb times or rooms made the whole poll fail. The old
  values stay now, and the status is still updated.
- Fixed: when the robot reported an unknown status for a moment, e.g. shortly after the start, the vacuum became
  "unknown" and neither status nor position were updated for 30 s. The last values now stay for up to 1 minute
  and the next poll follows after 5 s.
- Changed: a tap on a saved zone or spot in the Viomi Map card only selects it; the start button, which then shows
  its name, starts the robot and clears the selection. Before, the tap started the robot at once. The button
  entities work as before.
- The messages about the token explain that the robot may just not be responding.
- The model `viomi.vacuum.v7` (STY02YM) is confirmed by a user and set up without the "not tested yet" note.
- Fixed: card descriptions in the card picker and the "no vacuum configured" message were always in German.
- README: notes on blocked internet access.

## 0.6.0 (2026-12-21) – Zones and spot cleaning

0.6.0 includes 0.5.0, which had no release of its own.

- New: zone cleaning (rectangles of at least 60 × 60 cm, up to 10 per run, 1–3 passes per zone) and spot cleaning (about 1.5 × 1.5 m around a point), in the
  Viomi Map card (switch Rooms / Zone / Spot below the map) and as actions `viomi_local.clean_zone` and
  `viomi_local.clean_spot_at`. Suction, water level, cleaning mode and repeat stay as set (the robot resets
  them when it switches to zone or spot mode; they are restored).
- New: saved zones and points with a name; each one gets a button ("Clean zone: …", "Clean spot: …") for
  automations, voice assistants and dashboards. Actions `viomi_local.save_target` and
  `viomi_local.delete_target`. Pause, resume and stop work for zones and points, also after a restart.
- New: activity states "zone cleaning" and "spot cleaning".
- Viomi Map card: drawn zones, the spot and the room selection stay while switching modes and after a run;
  tap a zone chip to set its passes; "Repeat cleaning" switch below the map; zones and spots completely
  outside the rooms are marked red and refused (also by the actions).
- Viomi Map card: the map fills the card width; the new option `max_height` limits its height.
- Map Card (YAML) export: also zone and spot modes and your saved zones and spots (`coordinates: robot_mm`).
- Actions: passes per zone as a fifth value, `coordinates: robot_mm`.
- Changed: default dust bin reminder 50 m² (dust bin) and 30 m² (combined bin); your own values stay.
- New: the models `viomi.vacuum.v6`, `v7`, `v10` and `v13` (same miIO commands) can be set up after a note
  that they are not tested yet; test reports mark them as verified. Device name and model follow the robot.
- Diagnostics: number of saved zones and points (no names or coordinates), whether the model is verified.
- Fixed: when the flat filled most of the map area of the screenshot, the largest room colour was taken as the
  background and the hidden grey areas were painted in that colour. The background now comes from the whole
  screenshot. Upload the map image again to apply it.
- Cards: buttons in a row have the same width and height (36 px), labels and chips sit on one line, the
  Rooms / Zone / Spot switch has the height of the buttons. The card name keeps up to half of the header; a long
  status wraps to a second line instead of being cut (full text as tooltip).
- Checks: every pull request and push now tests the card layout in a real browser (English, German, 40 % longer
  texts; widths 320–460 px) and that all translations have the same keys and placeholders as English.
- README: new demo screenshots in the look of the app and of Home Assistant, zone and spot mode, kept vs. saved
  zones, what to expect from zones, Map Card export as an option.

## 0.5.0 (included in 0.6.0) – Silver

- New: when the robot stays reachable but rejects every request for 10 minutes (changed token, e.g. after a
  reset), Home Assistant asks for the new token (reauthentication). A wrong token during setup is retried
  first and also leads to the token query after 10 minutes.
- Changed: polling in the dock every 5 s only while "Dust bin full" or the water tank hint is on, or during
  the first 30 minutes after docking with area to empty; otherwise every 30 s (before: 5 s whenever there was
  area to empty).
- Faster setup: the map image is prepared in the background after the setup.
- Each platform sets the number of parallel updates (read-only 0, controls 1).
- Fixed: room lookup on a map image without room colours no longer fails (found by the new tests).
- Rooms without a name in the app are called "Room <id>" instead of the German "Raum <id>".
- README: testers wanted, type code STYJ02YM, other community projects, use cases, polling, token
  troubleshooting.
- Tests: about 150 tests with a simulated robot (miIO protocol, map, cleaning sessions, remote control,
  calibration); every module above 95 % coverage, checked in CI.

## 0.4.2 (2026-12-20)

- Fixed: "Updating state for image.…_map took 0.7 seconds". The map image entity no longer computes its
  attributes in the event loop and never waits for the map; they are computed in the background and the
  state follows as soon as they are ready.
- Debug log for slow map steps (attributes incl. waiting for the map, rendering, position updates).

## 0.4.1 (2026-12-20)

Documentation and repository only; no functional changes.

- README for the Marketplace: screenshots (invented demo flat), installation from the Marketplace,
  setup fields and options with defaults, all entities, examples, troubleshooting.
- MIT license, contributing guide, issue and pull request templates, security policy.
- Dependabot keeps the GitHub Actions up to date.

## 0.4.0 (2026-12-20) – Bronze

Home Assistant quality scale: all Bronze rules.

- Actions are registered when the integration loads (`async_setup`), not per entry, so they exist even
  while the robot is not set up. Names and fields are unchanged.
- The dashboard cards are registered once when the integration loads.
- Fixed polling intervals (5 s while active, 30 s in the dock); the two interval options are removed.
  Existing entries are migrated (config entry version 1.2). To update more often, use
  `homeassistant.update_entity`.
- The setup form no longer asks for a name; rename the device afterwards if needed.
- The integration no longer creates its own "restart required" repair issue. After an update from the
  Marketplace, Home Assistant asks for the restart itself.
- Every option has a description.
- Fixed: "area since emptied" could drop at the end of a short run (recorder warning "not strictly
  increasing"). Every run with real area growth now counts for the dust bin, also one shorter than the
  minimum cleaning duration (which still decides what counts as a cleaning); the live value never drops.
- Fixed: the map image entity no longer waits for the map in the event loop; its attributes are computed
  once per map state. Debug log with the duration of the map image preparation.
- Manifest: documentation, issue tracker, code owner, category (`appliances_cleaning.cleaning`) and
  connectivity (`network`).
- Repository: `hacs.json`, tests with `pytest-homeassistant` (config flow 100 %), hassfest, HACS and
  gitleaks checks on GitHub.

## 0.3.8 (2026-12-20) – privacy and security review

- **Security:** room names are escaped in the Viomi Map card, so a room name can no longer inject HTML or
  script into the dashboard; numeric values in the card are forced to numbers.
- The miIO client ignores UDP packets that do not come from the robot's address.
- *Do not disturb*: without known times from the robot, switching raises an error instead of writing
  fixed default times to the robot.
- The error "unknown room" no longer lists all room names (it ends up in the log when an automation
  calls the action).
- Times of day (start and end of the last cleaning, do-not-disturb period, start and end in the event
  "cleaning finished") are no longer written to the recorder database. The attributes stay available.
- Uploaded screenshots are stored without metadata (EXIF/GPS, text, colour profile). Images without a
  recognisable map are rejected ("no map found") instead of being shown in full.
- Diagnostics: options only from an allow list, room count without IDs, "cleanings today" is 0 when the
  stored count is from an earlier day.
- Logs: the DHCP message no longer shows the entry title; "could not load the map image" no longer shows
  the file path.
- *Map Card (YAML)* shows the privacy note also as visible text.
- README: privacy section (what Home Assistant adds to diagnostics, recorder, backups).

## 0.3.7 (2026-12-19) – privacy cleanup

- **Diagnostics without personal data:** only allow-listed values. No IP or MAC address, token, Wi-Fi
  data, device or map ID, room names, positions, coordinates, trails, calibration pixels or times of day
  (cleaning start/end, schedules, do-not-disturb times). Map, rooms and calibration appear as counts and
  quality figures (points, deviation, scale).
- **Logs and error messages without IP addresses or positions:** "robot not reachable" no longer names
  the address; the DHCP log entry no longer shows old and new IP; debug messages no longer contain
  coordinates or room assignments.
- The configuration exported by *Map Card (YAML)* starts with a note that it contains the floor plan
  and room names and should not be shared publicly.
- German texts use neutral wording.
- Code comments, docstrings and log messages in English; README rewritten in English with neutral
  examples. No functional changes.

## 0.3.6 (2026-12-19) – own card for the map

- New card **Viomi Map** (`custom:viomi-map-card`): map with rooms, trail and robot; header with
  status, current room and battery; *Clean all* / *Clean n rooms*, *Pause*/*Resume*, *Return to dock*
  (`show_controls: false` hides them). Pencil: *Calibrate*, *Assign rooms*, *Map Card (YAML)*.
- *Map Card (YAML)*: complete configuration for the Xiaomi Vacuum Map Card with all assigned rooms.
- **Viomi Remote** (`custom:viomi-remote-card`) is the joystick only; `show_map`, `default_view` and
  `map_entity` are ignored. Both cards are in `viomi-cards.js` (console: `VIOMI-CARDS`).

## 0.3.5 (2026-12-19)

- Room regions: room names no longer split a region (one region per room).
- Tapping an open region opens the room selection directly.
- Charge watch in the dock: binary sensor *Not charging in the dock* (problem) after 10 min in the dock
  if the battery is below 95 % and not charging, or dropped 3 points since docking. Can be turned off.

## 0.3.4 (2026-12-19) – rooms

- Room regions from the screenshot colours; manual assignment (`viomi_local.map_room`) and learning
  after cleaning exactly one room; a room may have several regions.
- Tap rooms on the map to select and clean them; sensor *Current room*.
- Map attributes `regions`, `room_names` and `rooms` (Xiaomi Vacuum Map Card format).
- Fixed: seven calibration error messages were not shown as text.

## 0.3.3 (2026-12-19)

- Map image: *Hide grey areas* (default on), tighter crop; calibration stays valid.
- Wider trail with a darker border.
- Calibration guide recommends picking the robot up; the joystick is collapsed in calibration mode.

## 0.3.2 (2026-12-14)

- Fixed: calibration points could get the position (0, 0). After a start away from the dock the robot
  reports about (0, 0) once; *Measure position* now waits for the turn on the spot.
- The origin point at startup is no longer added to the trail.
- Calibration is always mirrored like in the app; deviation per point, removal of single points
  (`remove_point`).
- The map image is refreshed every 2 s while driving.

## 0.3.1 (2026-12-14)

- *Measure position* always measures again; `redo` for undone calibration points.

## 0.3.0 (2026-12-14) – map

- Image entity **Map**: trail of the current or last cleaning, robot, dock; app screenshot as background.
- Position polling every 1.5 s while cleaning, paused or returning.
- Last cleaning and learned floor area are stored and survive restarts.
- Actions `viomi_local.measure_position` and `viomi_local.calibrate_map`; similarity transform from
  measured points.
- Options as a menu: *Settings* and *Map image*. Removing the integration deletes all stored data.

## 0.2.15 (2026-12-14)

- Dropouts are tolerated by time: up to 5 min in the dock, 1 min while away.
- Attribute "connection dropouts today".
- DHCP discovery uses the new device registry API (`async_get_device_by_connection`, HA 2026.12) with a
  fallback for older versions.

## 0.2.14 (2026-11-26)

- Short dropouts (up to 3 failed polls) keep the last values without errors in the log.

## 0.2.13 (2026-11-22)

- Separate "empty dust bin" thresholds for the dust bin (25 m²) and the combo bin (15 m²).
- Binary sensor *Remove water tank and mop pad* after mopping.

## 0.2.12 (2026-11-21)

- Sensor *Voice output (current)* (on / off / muted in the dock).
- *Mute when docked* with a configurable delay (default 15 s), so the docking announcement still plays.
- English entity names that sort like the German ones.

## 0.2.11 (2026-11-21)

- *Area since emptied* counts live during cleaning; default threshold 25 m².
- Selectable vibration strength for the joystick card.

## 0.2.10 (2026-11-21)

- Repair issue *Restart required* when a new version was copied into the integration folder.

## 0.2.9 (2026-11-21)

- Change the IP address via *Reconfigure*; automatic IP update via DHCP discovery.
- Reload after options changes via `OptionsFlowWithReload`.

## 0.2.0–0.2.8 (2026-11-20/21) – control

- New domain `viomi_local` (before: `viomi_v8_local`; remove the old entry and folder, then set up again).
- Start, pause, stop, dock, locate, raw commands; start check for mopping (water tank, mop pad).
- Room cleaning (`viomi_local.clean_rooms`, buttons per room), area cleaning with HA areas
  (`vacuum.clean_area`, HA 2026.3).
- Selects, switches and number for cleaning mode, suction, water level, repeat cleaning,
  do not disturb, voice output and volume, mute when docked.
- Cleanings today, area since emptied, "empty dust bin", event "cleaning finished".
- Consumables in % with operating hours.
- Remote control with joystick card and automatic return to the dock.

## 0.1.0 (2026-11-20) – read only (domain `viomi_v8_local`)

- Setup with IP and token, own miIO client, state, sensors, consumables, room list, position, diagnostics.
