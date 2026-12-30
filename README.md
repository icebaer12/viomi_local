# Viomi Vacuum (Local)

[![Release](https://img.shields.io/github/v/release/icebaer12/viomi_local?include_prereleases)](https://github.com/icebaer12/viomi_local/releases)
[![Validate](https://github.com/icebaer12/viomi_local/actions/workflows/validate.yaml/badge.svg)](https://github.com/icebaer12/viomi_local/actions/workflows/validate.yaml)
[![Tests](https://github.com/icebaer12/viomi_local/actions/workflows/tests.yaml/badge.svg)](https://github.com/icebaer12/viomi_local/actions/workflows/tests.yaml)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.3%2B-41BDF5)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Local Home Assistant integration for the **Mi Robot Vacuum-Mop P** (STYTJ02YM / STYJ02YM, model `viomi.vacuum.v8`).
It talks to the robot directly on your network over the miIO protocol, without the Xiaomi cloud: room
and zone cleaning, spot cleaning, a live map with rooms and trail, dashboard cards, consumables and dust bin
reminders. Set it up in the UI, configure the map in the card – no YAML or code needed.
The `viomi.vacuum.v7` (STY02YM) has been confirmed by a user. Other Viomi models with the same commands
(`viomi.vacuum.v6`, `v10`, `v13`) can be set up too, but are not tested yet (see
[Supported devices](#supported-devices)).

> **Testers wanted!** So far **two** models are confirmed: the `v8` by myself (firmware 3.5.3_0017) and the
> `v7` by a user (firmware 3.5.3_0047). If you own one of these or one of the untested models, you are very welcome to try it – and
> please tell me how it works for you with a short
> [test report](https://github.com/icebaer12/viomi_local/issues/new/choose) ("works" or "does not work",
> type code, firmware, what you noticed). Bug reports and ideas are just as welcome.

**Do you like this integration?** Then I'd be happy about a ⭐ on [GitHub](https://github.com/icebaer12/viomi_local). It also helps other owners of this robot to find it.

| Viomi Map while cleaning | Selecting rooms on the map | Viomi Remote (joystick) |
|:---:|:---:|:---:|
| ![Viomi Map card while cleaning](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/map-card-cleaning.png) | ![Viomi Map card with two rooms selected](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/map-card-rooms.png) | ![Viomi Remote card](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/remote-card.png) |

*All screenshots use an invented demo flat.*

## See it in action

| Set up the map (once) | Clean a zone | Save a zone as a button |
|:---:|:---:|:---:|
| ![Animation: calibrate the map with three points and assign the rooms](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/map-setup.gif) | ![Animation: draw a zone on the map, start it and follow the robot](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/zone-cleaning.gif) | ![Animation: save a zone with a name and start it with the new button](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/save-zone.gif) |

*Recorded with the real card, an invented demo flat and a simulated robot. Measuring and cleaning are shown in
time-lapse. The name dialog looks different depending on your browser or app.*

## Contents

[See it in action](#see-it-in-action) · [Why this integration](#why-this-integration) · [Features](#features) · [Use cases](#use-cases) ·
[Supported devices](#supported-devices) ·
[Requirements](#requirements) · [Installation](#installation) · [Configuration](#configuration) ·
[Entities](#entities) · [Actions](#actions) · [Map](#map) · [Cards](#cards) · [Examples](#examples) ·
[Data updates](#data-updates) · [Updating](#updating) · [Troubleshooting](#troubleshooting) ·
[Privacy](#privacy) · [Known limitations](#known-limitations) · [Removal](#removal) · [Support](#support)

## Why this integration

> **This repository is Viomi Vacuum (Local)** (domain `viomi_local`) – the integration you install from here.
> It controls the robot and draws its map locally, without a Xiaomi login and without rooting.

| | Integration | Works with this robot? |
|---|---|---|
| ✅ | **Viomi Vacuum (Local) – this repository** | **Yes, locally over miIO with the token; answers within a fraction of a second; no cloud account needed after you have the token** |
| ☁️ | Xiaomi Home (cloud) | Yes, but through the Xiaomi cloud; the connection can drop without notice |
| ⚠️ | Xiaomi Miot Auto (`xiaomi_miot`) | Partly: basic control also works locally; no selection of rooms, zones or cleaning mode for this model |
| ❌ | Xiaomi Miio (Home Assistant core) | No, its vacuum support covers Roborock models |
| ❌ | Valetudo | Requires rooting the robot (community tools exist, at your own risk) |

**What you get with Viomi Vacuum (Local):**

- **A live map without a cloud login:** robot and trail are drawn on a screenshot of your app map, which stays in
  your Home Assistant.
- **A ready-made card:** tap rooms, draw zones with 1–3 passes or tap a spot. The card loads by itself; no other
  card and no YAML needed.
- **Saved zones and spots as buttons** for automations, voice assistants and any dashboard.
- **Helpful reminders:** dust bin full, water tank and mop pad still attached, robot not charging in the dock.
- **A joystick card** to drive the robot by hand.
- **Tested before every release:** automated tests with a simulated robot, following the rules of the Home Assistant
  quality scale (self-assessed).

Other community projects for this robot:
[raidenlal/home-assistant-viomi-vacuum-v8](https://github.com/raidenlal/home-assistant-viomi-vacuum-v8),
[DominikWrobel/viomise](https://github.com/DominikWrobel/viomise),
[nqkdev/home-assistant-vacuum-styj02ym](https://github.com/nqkdev/home-assistant-vacuum-styj02ym),
[nergal/homeassistant-vacuum-viomi](https://github.com/nergal/homeassistant-vacuum-viomi) and
[tsunglung/viomi_vacuum](https://github.com/tsunglung/viomi_vacuum).

## Features

- Vacuum entity: start, pause, stop, return to dock, locate, fan speed; room cleaning and
  area cleaning with Home Assistant areas (`vacuum.clean_area`).
- **Zone cleaning** (up to 3 passes) and **spot cleaning** (about 1.5 × 1.5 m around a point): draw a rectangle or tap a
  point on the map. Saved zones and spots become buttons ("Clean zone: Kitchen counter", "Clean spot: Dining table") for
  automations, voice assistants and other dashboards – without YAML.
- Settings as entities: cleaning mode, suction level, water level, repeat cleaning, do not disturb,
  voice prompts and volume, "mute when docked".
- Sensors: battery, activity, error, cleaned area and time, consumables (wear and operating hours),
  cleanings today, area since the dust bin was emptied, current room; binary sensors for charging,
  "dust bin full", "remove water tank and mop pad" and "not charging in the dock".
- Event entity "cleaning finished" with area and duration, for notifications.
- Map image entity: your app screenshot with the live trail and the robot, calibrated by you;
  room regions detected from the screenshot colours.
- Two dashboard cards that load automatically: **Viomi Map** (map, rooms, zones, points, controls) and
  **Viomi Remote** (joystick).
- Diagnostics without personal data; IP address changes are picked up via DHCP.

## Use cases

- **Clean while nobody is home:** start when the last person leaves and skip the run when the dust bin is
  still full (see [Examples](#examples)).
- **Single rooms on demand:** clean the kitchen after cooking or the hallway on rainy days, with a room
  button, a voice assistant or `vacuum.clean_area` with your Home Assistant areas.
- **Reminders that fit the robot:** dust bin full after a run, water tank and mop pad still attached,
  worn consumables, the robot not charging in the dock, a notification when a cleaning has finished.
- **Quiet at night:** do not disturb and voice prompts muted while the robot is docked.
- **Wall tablet:** live map with trail, room selection on the map and a joystick for moving the robot by hand.

## Supported devices

| Device | Model ID | Status |
|---|---|---|
| Mi Robot Vacuum-Mop P (STYTJ02YM / STYJ02YM) | `viomi.vacuum.v8` | **Verified**, tested with firmware 3.5.3_0017 |
| Mi Robot Vacuum-Mop P, China version (STY02YM) | `viomi.vacuum.v7` | **Confirmed by a user** with firmware 3.5.3_0047 |
| Viomi V2 / V2 Pro (V-RVCLM21B) | `viomi.vacuum.v6` | Not tested yet – testers wanted |
| Viomi (model ID `viomi.vacuum.v10`) | `viomi.vacuum.v10` | Not tested yet – testers wanted |
| Viomi (model ID `viomi.vacuum.v13`) | `viomi.vacuum.v13` | Not tested yet – testers wanted |
| Newer Viomi models that only speak MIoT (e.g. S9, SE: `v18`, `v19`, `v23`) | – | Not supported; setup stops with "unsupported model" |

The untested models use the same miIO commands as the verified ones (the same command set as in
python-miio), so they are expected to work. The setup shows a short note for them. A
[test report](https://github.com/icebaer12/viomi_local/issues/new/choose) ("works" / "does not work",
type code, firmware) marks a model as verified – thank you!

The type code is printed on the label under the robot; STYTJ02YM and STYJ02YM are the same model. You
find the model ID in the output of the token extractor (see below).

## Requirements

- Home Assistant 2026.3 or newer.
- The robot's IP address, ideally fixed (DHCP reservation in your router). Address changes are
  picked up automatically via DHCP discovery or by reconfiguring the entry. Home Assistant and the
  robot must reach each other on UDP port 54321 (same network, or routing and firewall allow it).
- The robot's 32-character **token**. You can read it from your Xiaomi account, for example with the
  [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor):
  run it, sign in with your Xiaomi account, choose your server region, and copy the token of the robot
  (model `viomi.vacuum.v8`). The token changes when the robot is reset or paired again.
  Keep it secret: anyone with the token can control the robot.
- For room cleaning: the robot reports its rooms only through schedules. In the Xiaomi Home or Mi Home
  app create **inactive schedules set to exactly 00:00** that together contain every room once.
  Schedules at any other time, and active ones, are ignored. Never select "all rooms" in one schedule,
  and keep the schedules. The integration reads them at startup and every 6 hours.

## Installation

### Marketplace (recommended)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=icebaer12&repository=viomi_local&category=integration)

1. Use the button above, or go to **Settings → Marketplace → Add from link** and enter
   `icebaer12/viomi_local`. The Marketplace asks you to connect GitHub if you have not done so yet.
2. Install **Viomi Vacuum (Local)** and restart Home Assistant when the repair issue asks for it.
3. **Settings → Devices & services → Add integration → Viomi Vacuum (Local)**.

### Manual

1. Download the latest [release](https://github.com/icebaer12/viomi_local/releases) and copy the folder
   `custom_components/viomi_local` to `/config/custom_components/viomi_local`.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → Viomi Vacuum (Local)**.

### Setup fields

| Field | Description |
|---|---|
| IP address | IP address or host name of the robot, ideally reserved in your router |
| Token | The 32 hex characters (0–9, a–f) from the token extractor |

The integration checks that the robot answers and that the token and model are correct before it
creates the entry. The device is called "Viomi V8"; you can rename it afterwards. To change the IP
address or the token later: integration entry → ⋮ → **Reconfigure** (leave the token empty to keep it).

## Configuration

**Options** (*Configure* on the integration entry) → **Settings**:

| Option | Default | Description |
|---|---|---|
| Minimum cleaning duration | 5 min | Shorter runs (e.g. repositioning on the dock) do not count as a cleaning (cleanings today, event). Their area still counts for the dust bin. |
| Dust bin full from (dust bin) | 50 m² | "Dust bin full" turns on once this much area was cleaned since the last emptying, with the dust bin installed. |
| Dust bin full from (combo bin) | 30 m² | The same with the combo bin, whose dust compartment is about half the size. With the water tank alone no area is counted. |
| Mute when docked: delay | 15 s | Time after docking before "Voice: mute when docked" turns voice prompts off; the docking announcement still plays. 0 = immediately. |
| Charging watch in dock | on | Turns on "Not charging in dock" when the robot has been docked for more than 10 min and the battery is below 95 % and not charging or dropping (dirty or shifted contacts). Off removes the sensor. |
| Return to dock after remote control | on | Returns to the dock when the joystick has not been used for the delay below. Starting a cleaning or sending it home cancels the return. |
| Delay before returning | 60 s | Counted from the last joystick movement. |
| Recommended lifetime main brush / side brush / filter / mop pad | 360 / 180 / 180 / 180 h | Basis for the wear sensors in %. |

**Options → Map image:** upload, replace or remove the app screenshot; *Hide grey areas*; *Keep
calibration* (only if the new screenshot shows exactly the same view). See [Map](#map).

**Area cleaning:** open the vacuum entity → cog → *Map vacuum segments to areas* and assign the
robot's rooms to your Home Assistant areas. Afterwards:

```yaml
action: vacuum.clean_area
target:
  entity_id: vacuum.viomi_v8
data:
  cleaning_area_id: [kitchen]
```

## Entities

Entity IDs below assume the device name "Viomi V8" and English; yours may differ.

| Entity | Example ID | Notes |
|---|---|---|
| Vacuum | `vacuum.viomi_v8` | Start, pause, stop, return to dock, locate, fan speed, room and area cleaning. Attributes: `status` (detailed), `connection_outages_today` |
| Activity | `sensor.viomi_v8_activity` | Docked and charging, docked and full, docked, cleaning, zone cleaning, spot cleaning, self check, returning, paused, idle |
| Battery | `sensor.viomi_v8_battery` | % |
| Cleaning area / Cleaning time | `sensor.viomi_v8_cleaning_area` | Of the current or last run |
| Cleanings today | `sensor.viomi_v8_cleanings_today` | Runs longer than the minimum cleaning duration |
| Dust bin: area since emptied | `sensor.viomi_v8_dust_bin_area_since_emptied` | m², counts up while cleaning |
| Current room | `sensor.viomi_v8_current_room` | Needs a calibrated map with assigned rooms |
| Wear / Operating hours (main brush, side brush, filter, mop pad) | `sensor.viomi_v8_wear_filter` | Wear in % of the recommended lifetime |
| Error, Installed bin | `sensor.viomi_v8_error` | Diagnostic |
| Voice prompts: current | `sensor.viomi_v8_voice_prompts_current` | On, off, muted in dock |
| Battery charging | `binary_sensor.viomi_v8_battery_charging` | |
| Dust bin full | `binary_sensor.viomi_v8_dust_bin_full` | Until you confirm with the button below or remove the bin |
| Water tank: remove with mop pad | `binary_sensor.viomi_v8_water_tank_remove_with_mop_pad` | After mopping |
| Not charging in dock | `binary_sensor.viomi_v8_not_charging_in_dock` | Problem sensor, see options |
| Mop pad attached | `binary_sensor.viomi_v8_mop_pad_attached` | Diagnostic |
| Cleaning mode, Suction level, Water level | `select.viomi_v8_suction_level` | |
| Repeat cleaning, Do not disturb, Voice prompts, Voice: mute when docked | `switch.viomi_v8_do_not_disturb` | Configuration |
| Voice prompts: volume | `number.viomi_v8_voice_prompts_volume` | Configuration |
| Locate | `button.viomi_v8_locate` | The robot says where it is |
| Dust bin: confirm emptied | `button.viomi_v8_dust_bin_confirm_emptied` | Resets the area since emptied |
| Clean room: *room* | `button.viomi_v8_clean_room_kitchen` | One per room, **disabled by default** |
| Clean zone: *name* / Clean spot: *name* | `button.viomi_v8_clean_zone_kitchen_counter` | One per saved zone or point; created when you save it in the card, removed when you delete it |
| Cleaning finished | `event.viomi_v8_cleaning_finished` | Event data: `area`, `duration_min`, `wall_minutes`, `started`, `ended` |
| Map | `image.viomi_v8_map` | Screenshot with trail, robot and dock |

## Actions

| Action | Purpose |
|---|---|
| `viomi_local.clean_rooms` | Clean rooms by name or ID |
| `viomi_local.remote_control` | Drive the robot: `forward`, `backward`, `left`, `right`, `stop`, `exit` (repeat every 0.25–0.5 s, the robot stops otherwise) |
| `viomi_local.measure_position` | Determine the robot's position for map calibration (starts briefly, turns on the spot, pauses) |
| `viomi_local.calibrate_map` | Manage calibration points: `add_point` (with `x`, `y` in image pixels), `undo`, `redo`, `remove_point` (with `index`), `reset`, `set_dock`, `clear_dock` |
| `viomi_local.map_room` | Assign the room region at `x`, `y` (image pixels) to a room; empty `room` removes the assignment |
| `viomi_local.clean_zone` | Clean rectangles `zones: [[x1, y1, x2, y2], …]` with `repeats` 1–3, or passes per zone as a fifth value `[x1, y1, x2, y2, passes]`; at least 60 × 60 cm, at most 10 rectangles including passes |
| `viomi_local.clean_spot_at` | Spot cleaning: the robot drives a square of about 1.5 × 1.5 m around `x`, `y` and cleans inside |
| `viomi_local.save_target` | Save `zones` (+ `repeats`) or a point `x`, `y` under a `name`; creates a button, the same name overwrites |
| `viomi_local.delete_target` | Delete a saved zone or point by `name`, together with its button |

You normally do not need the zone and point actions: draw and save zones in the **Viomi Map** card and
use the buttons. The actions are for advanced use, for example zones computed in an automation.
Coordinates are metres in the robot's coordinate system (`coordinates: robot`, default; the vacuum's
`position` attribute shows them while cleaning), millimetres in the same system (`coordinates: robot_mm`,
used by the Xiaomi Vacuum Map Card) or pixels of the map image (`coordinates: map`, needs a calibrated map).
With a calibrated map, zones and spots that lie completely outside the rooms are refused.
All actions target the vacuum entity. Invalid input (unknown room, no map image, position unknown)
raises an error with a translated message.

```yaml
action: viomi_local.clean_rooms
target:
  entity_id: vacuum.viomi_v8
data:
  rooms: ["Kitchen", 11]
```

```yaml
action: viomi_local.clean_zone
target:
  entity_id: vacuum.viomi_v8
data:
  zones:
    - [-1.2, 0.5, 0.8, 2.0]      # repeats: 2 passes
    - [1.5, -2.0, 2.4, -1.1, 1]  # own value: 1 pass
  repeats: 2
```

```yaml
action: viomi_local.calibrate_map
target:
  entity_id: vacuum.viomi_v8
data:
  action: add_point
  x: 120
  y: 80
```

## Map

The steps are shown in the first animation under [See it in action](#see-it-in-action).

1. In the Xiaomi Home or Mi Home app open the map in the **area editor** (it shows no robot, dock or
   no-go zones) and take a screenshot (example below, with an invented flat).
2. Upload it under *Configure → Map image*. The map area is cropped automatically; *Hide grey areas*
   (default on) removes what the app draws in grey outside the rooms.
3. Card **Viomi Map** → pencil → *Calibrate*, 2–4 times: pick the robot up and put it down at a spot
   you can recognise on the map (corner, door frame) → *Measure position* → tap the robot's spot in the
   image. Spread the points far apart. From the third point on, every point shows its deviation.
4. Rooms: tap an open region → choose the room → *Done*. When exactly one room is cleaned, the map also
   learns the assignment by itself.

The robot reports its position only while it is really cleaning (not during remote control or when
idle). While driving, the integration polls the position every 1.5 s.

![Example of an app screenshot to upload, invented flat](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/app-screenshot-example.png)

## Cards

Both cards load automatically with the integration; there is nothing to add under *Resources*.

```yaml
type: custom:viomi-map-card
entity: vacuum.viomi_v8
title: Vacuum
show_controls: true
max_height: 60vh   # optional; without it the map fills the card width
```

```yaml
type: custom:viomi-remote-card
entity: vacuum.viomi_v8
title: Vacuum
haptic: heavy   # off | light | medium | heavy
```

In **Viomi Map**, switch between **Rooms**, **Zone** and **Spot** below the map (Zone and Spot need a
calibrated map):

- *Rooms*: tap rooms to select them, then *Clean n rooms*.
- *Zone*: drag one or more rectangles (at least 60 × 60 cm, at most 10 per run). Each zone gets a chip
  "Zone n · 1×"; tap the chip to switch between 1, 2 and 3 passes for this zone. Then *Clean zone*.
- *Spot*: tap a point, then *Clean here* (the robot cleans about 1.5 × 1.5 m around it).
- *Repeat cleaning* below the map is the robot's own setting: it cleans everything once more, so in
  zone mode it doubles all passes. The robot switches it off by itself after docking.

**Kept on the map vs. saved.** Drawn zones, the spot and the selected rooms stay in the card while you
switch modes and during and after a cleaning, so you can start the same run again. They are only kept
in this browser and are gone after reloading the page. *Save* asks for a name and stores the zones or
the spot in Home Assistant: they appear dashed on the map and as chips (✕ = delete), on
every device, and as a button entity ("Clean zone: …", "Clean spot: …") for automations, voice
assistants and other dashboards. After saving, the drawn zones are cleared from the card. *Remove all*
clears the drawn zones or the spot of the current mode; saved targets stay.

**Clean a saved zone or spot.** Tap its chip: it is only selected and highlighted on the map. The start button
then shows its name, e.g. *Clean 'Kitchen counter'*, and starts the robot; the selection is cleared
after the start. Tap the chip again to deselect it without starting. The button entities start right away.

**What to expect from zones and spots:**

- The trail shows the centre of the robot. It runs about 15 cm inside the zone; the robot (about 35 cm
  wide) still cleans up to the edge.
- A zone that is drawn red lies completely outside the rooms; it cannot be started or saved. A zone the
  robot cannot reach makes it wander around without an error, a partly reachable zone is cleaned partly.
- No-go zones and virtual walls from the app still apply; the robot respects them by itself. The card
  does not show them.
- Suction level, water level, mode and repeat cleaning are kept: the integration restores them after the
  robot resets them for a zone or spot run.

| Zone: drag a rectangle | Spot: tap a point to clean around it |
|:---:|:---:|
| ![Animation: draw a zone on the map, start it and follow the robot](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/zone-cleaning.gif) | ![Animation: tap a spot, the robot drives a square around it and cleans inside](https://raw.githubusercontent.com/icebaer12/viomi_local/main/docs/images/spot-cleaning.gif) |

*Invented demo flat, simulated robot, time-lapse.*

The pencil opens calibration, room assignment and *Map Card (YAML)*.

**Already using the Xiaomi Vacuum Map Card?** You do not need it – Viomi Map does everything. If you
want to keep the [Xiaomi Vacuum Map Card](https://github.com/PiotrMachowski/lovelace-xiaomi-vacuum-map-card),
*Map Card (YAML)* creates a complete configuration for it: rooms, zones with 1–3 passes, spots and your
saved zones and spots, calibrated from the map image. Copy it into a new manual card – done.
It contains your floor plan, room names and saved zones and spots: do not share it publicly.

## Examples

Adjust the entity IDs to your installation. For notifications, replace `notify.mobile_app_your_phone`
with your own notify action.

**Reminder when the dust bin is full** (after the robot is back in the dock):

```yaml
alias: Vacuum - empty dust bin
triggers:
  - trigger: state
    entity_id: sensor.viomi_v8_activity
    to:
      - docked_charging
      - docked_full
conditions:
  - condition: state
    entity_id: binary_sensor.viomi_v8_dust_bin_full
    state: "on"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Vacuum
      message: Please empty the dust bin.
mode: single
```

**Summary when a cleaning has finished:**

```yaml
alias: Vacuum - cleaning finished
triggers:
  - trigger: state
    entity_id: event.viomi_v8_cleaning_finished
    not_from: unavailable
    not_to: unavailable
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Vacuum
      message: >-
        Cleaned {{ trigger.to_state.attributes.area }} m² in
        {{ trigger.to_state.attributes.duration_min }} min.
mode: queued
```

**Clean the kitchen and the hallway when everybody has left** (weekdays, once a day):

```yaml
alias: Vacuum - clean when away
triggers:
  - trigger: numeric_state
    entity_id: zone.home
    below: 1
    for:
      minutes: 10
conditions:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
    after: "08:00:00"
    before: "18:00:00"
  - condition: state
    entity_id: sensor.viomi_v8_cleanings_today
    state: "0"
  - condition: state
    entity_id: binary_sensor.viomi_v8_dust_bin_full
    state: "off"
  - condition: state
    entity_id: vacuum.viomi_v8
    state: docked
actions:
  - action: viomi_local.clean_rooms
    target:
      entity_id: vacuum.viomi_v8
    data:
      rooms: ["Kitchen", "Hallway"]
mode: single
```

**Warning when the robot does not charge in the dock:**

```yaml
alias: Vacuum - not charging
triggers:
  - trigger: state
    entity_id: binary_sensor.viomi_v8_not_charging_in_dock
    to: "on"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Vacuum
      message: >-
        The robot is not charging in the dock ({{ states('sensor.viomi_v8_battery') }} %).
        Check the charging contacts.
mode: single
```

**Dashboard:** map, joystick and a button for one room:

```yaml
type: vertical-stack
cards:
  - type: custom:viomi-map-card
    entity: vacuum.viomi_v8
    title: Vacuum
  - type: custom:viomi-remote-card
    entity: vacuum.viomi_v8
    title: Remote control
  - type: button
    name: Clean kitchen
    icon: mdi:silverware-fork-knife
    tap_action:
      action: perform-action
      perform_action: viomi_local.clean_rooms
      target:
        entity_id: vacuum.viomi_v8
      data:
        rooms: ["Kitchen"]
```

## Data updates

The integration polls the robot locally: every 5 s while cleaning, returning or under remote control and
every 30 s in the dock. In the dock it polls every 5 s while "Dust bin full" or the water tank hint is on, and
during the first 30 minutes after docking when there is area to empty, so that the removal of the bin is
noticed. If you empty the bin outside these times, press *Dust bin: confirm emptied*. To update more often, call `homeassistant.update_entity` from an automation. Short
Wi-Fi dropouts are tolerated: the last values stay for up to 1 minute (5 minutes in the dock) before
entities become unavailable. If the robot reports an unknown status for a moment, the last values stay for up
to 1 minute and the integration looks again after 5 s.

## Updating

After an update from the Marketplace, Home Assistant shows a repair issue to restart. After a manual
update (replacing the folder), restart Home Assistant yourself. Then clear the browser cache (Ctrl+F5)
or, in the companion app, *Settings → Companion app → Troubleshooting → Reset frontend cache*;
otherwise the old cards keep running. The browser console shows `VIOMI-CARDS` with the card version.
Changes per version: [CHANGELOG](custom_components/viomi_local/CHANGELOG.md).

## Troubleshooting

| Problem | What to check |
|---|---|
| Setup says "No response from the robot" | IP address correct and the robot online in the app; Home Assistant can reach UDP port 54321 (no VLAN or firewall in between, no guest Wi-Fi with client isolation). |
| Home Assistant asks for a new token (repair / "Reconfigure required") | The robot was reachable but answered no request for 10 minutes (3 hours if it was last seen cleaning). After a reset or pairing it again in the app, read the token again with the extractor and enter it. If the token has not changed, just wait: the integration keeps trying, and the request disappears when the robot answers again. |
| Setup says "The robot is reachable but does not answer requests with this token" | Token freshly from the extractor; it changes after a reset or new pairing. 32 characters, 0–9 and a–f only. |
| Entities become unavailable now and then | The robot drops off Wi-Fi in the dock for a few minutes; the vacuum attribute `connection_outages_today` counts this. Short dropouts are bridged automatically. |
| No rooms for room cleaning | The schedules in the app are missing, active, or not set to exactly 00:00, or one of them contains "all rooms" (see Requirements). After changes in the app, wait up to 6 hours or reload the entry. |
| Room cleaning asks to map the areas again | Rooms were changed in the app, which creates new room IDs. Assign the areas again (vacuum entity → cog). |
| Rooms on the map are not detected | Use a screenshot of the **area editor** from Xiaomi Home or Mi Home; see [Known limitations](#known-limitations). |
| No trail or current room | Positions only exist while the robot is really cleaning; calibrate the map first. |
| Cards show an old version or new buttons are missing | Clear the browser or app cache (see Updating). |
| "Not charging in dock" turns on | Clean the charging contacts of robot and dock and check that the dock stands firmly against the wall. |

For a bug report, enable debug logging (integration entry → ⋮ → *Enable debug logging*), reproduce the
problem and attach the log and the diagnostics (see [Privacy](#privacy)).

## Privacy

- Everything stays on your network: the integration talks only to the robot (UDP 54321), never to a
  cloud, and has no telemetry or update check. Answers from other senders are ignored.
- **Download diagnostics:** the integration's part (`data`) contains no IP or MAC address, token, Wi-Fi
  data, device or map ID, room names or IDs, coordinates, trails or times of day. Home Assistant adds its
  own blocks to the file: `home_assistant` (version, installation type, **time zone**), `custom_components`
  (**all custom integrations you have installed**) and `setup_times`; the file name and `setup_times`
  contain the entry ID, which encodes when the entry was created. For a bug report, `data` and
  `integration_manifest` are enough: remove the other blocks and rename the file before you share it.
- The integration's log messages contain no IP addresses, tokens, file paths, room names or positions.
- Times of day (start and end of the last cleaning, do-not-disturb period, start and end in the
  "cleaning finished" event) are not written to the recorder database. Like for every entity, Home
  Assistant still records the state history, e.g. when the vacuum was cleaning or which room the
  *Current room* sensor showed. To keep a sensor out of the history:

  ```yaml
  recorder:
    exclude:
      entities:
        - sensor.viomi_v8_current_room
  ```

- Trails, the map image (stored without metadata), calibration, room assignments and saved zones and
  spots (names and coordinates) are stored in your Home Assistant configuration, so they are part of your Home Assistant backups. They are deleted when
  you remove the integration.
- *Map Card (YAML)* contains your floor plan, room names and saved zones and spots (names and
  coordinates): do not share it publicly.

## Known limitations

- Only `viomi.vacuum.v8` (my own robot) and `v7` (confirmed by a user) are verified; `v6`, `v10` and `v13` are
  expected to work but not tested yet.
- If you block the robot's internet access in your router: a `v8` (firmware 3.5.3_0017) cleaned normally in a
  20-minute test. A user reported that a `v7` (firmware 3.5.3_0047) starts cleaning but stops answering Home
  Assistant after about 30 seconds. If you see this, allow the robot to access the internet.
- Positions are only available while cleaning.
- Room detection is tuned to the colours of the Xiaomi Home/Mi Home app. Pastel colours of the newer
  Viomi app and adjacent rooms with the same colour are not separated.
- Room IDs come from the app schedules (see Requirements). Changing rooms in the app creates new IDs;
  a repair issue then asks you to map the areas again.
- The robot has no "suction off": remote control always runs the fan at the selected suction level.
- Zone and spot runs report no error when a zone cannot be reached; check the trail.
- No-go zones and virtual walls cannot be read locally, so the card cannot show them (the robot still
  respects them).
- Zones are rectangles in the robot's axes. On a rotated map a drawn rectangle is cleaned as its
  bounding box, which can be slightly larger.

## Removal

1. **Settings → Devices & services → Viomi Vacuum (Local) → ⋮ → Delete.** This also deletes the stored
   counters, trails, calibration, room assignments and the map image.
2. Remove the integration in the Marketplace (⋮ → *Remove*), or delete the folder
   `/config/custom_components/viomi_local` after a manual installation.
3. Remove the Viomi cards from your dashboards and restart Home Assistant.

## Support

- Questions, bugs and feature requests: [issues](https://github.com/icebaer12/viomi_local/issues).
  Please use the templates; never post your token or IP address.
- Security problems: report them privately, see [SECURITY.md](SECURITY.md).
- Happy with it? A ⭐ on [GitHub](https://github.com/icebaer12/viomi_local) or a short
  [test report](https://github.com/icebaer12/viomi_local/issues/new/choose) is a great way to say thanks.

## License and disclaimer

Released under the [MIT License](LICENSE).
This project is not affiliated with or endorsed by Xiaomi, Viomi or Home Assistant. Product names are
used only to describe compatibility.
