# Viomi Vacuum (Local)

Local Home Assistant integration for the **Mi Robot Vacuum-Mop P** (STYTJ02YM, model `viomi.vacuum.v8`).
It talks to the robot directly on your network over the miIO protocol (UDP port 54321), without the
Xiaomi cloud. Requires Home Assistant 2026.3 or newer.

> **Status:** pre-release. Tested with one robot (firmware 3.5.3_0017). Other Viomi models are not supported.

## Features

- Vacuum entity: start, pause, stop, return to dock, locate, fan speed; room cleaning and
  area cleaning with Home Assistant areas (`vacuum.clean_area`).
- Settings as entities: cleaning mode, suction level, water level, repeat cleaning, do not disturb,
  voice prompts and volume, "mute when docked".
- Sensors: battery, activity, error, cleaned area and time, consumables (wear and operating hours),
  cleanings today, area since the dust bin was emptied, current room; binary sensors for charging,
  "empty dust bin", "remove water tank and mop pad" and "not charging in the dock".
- Event entity "cleaning finished".
- Map image entity: your app screenshot with the live trail and the robot, calibrated by you;
  room regions detected from the screenshot colours.
- Two dashboard cards that load automatically: **Viomi Map** (map, rooms, controls) and
  **Viomi Remote** (joystick).

## Requirements

- The robot's IP address, ideally fixed (DHCP reservation in your router). Address changes are
  picked up automatically via DHCP discovery or by reconfiguring the entry.
- The robot's 32-character **token**. You can read it from your Xiaomi account, for example with the
  [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor).
  Keep it secret: anyone with the token can control the robot.
- For room cleaning: the robot reports its rooms only through schedules. In the Xiaomi Home or Mi Home
  app create inactive schedules (for example at 00:00) that together contain every room once.
  Never select "all rooms" in one schedule, and keep the schedules. The integration reads them at
  startup and every 6 hours.

## Installation

1. Copy the folder `custom_components/viomi_local` to `/config/custom_components/viomi_local`.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → Viomi Vacuum (Local)**.
4. Enter the IP address and the token. The integration checks that the robot answers and that the
   token is correct before creating the entry. You can rename the device afterwards.

## Configuration

**Options** (*Configure* on the integration entry):

- **Settings:** minimum duration of a cleaning, dust bin thresholds (m²) for the dust
  bin and the combo bin, mute when docked and its delay, automatic return after remote control,
  charge watch in the dock, recommended lifetimes of main brush, side brush, filter and mop pad.
- **Map image:** upload, replace or remove the app screenshot; hide grey areas.

**Area cleaning:** open the vacuum entity → cog → *Map vacuum segments to areas* and assign the
robot's rooms to your Home Assistant areas. Afterwards:

```yaml
action: vacuum.clean_area
target:
  entity_id: vacuum.viomi_v8
data:
  cleaning_area_id: [kitchen]
```

## Actions

| Action | Purpose |
|---|---|
| `viomi_local.clean_rooms` | Clean rooms by name or ID |
| `viomi_local.remote_control` | Drive the robot: `forward`, `backward`, `left`, `right`, `stop`, `exit` (repeat every 0.25–0.5 s, the robot stops otherwise) |
| `viomi_local.measure_position` | Determine the robot's position for map calibration (starts briefly, turns on the spot, pauses) |
| `viomi_local.calibrate_map` | Manage calibration points: `add_point` (with `x`, `y` in image pixels), `undo`, `redo`, `remove_point` (with `index`), `reset`, `set_dock`, `clear_dock` |
| `viomi_local.map_room` | Assign the room region at `x`, `y` (image pixels) to a room; empty `room` removes the assignment |

```yaml
action: viomi_local.clean_rooms
target:
  entity_id: vacuum.viomi_v8
data:
  rooms: ["Kitchen", 11]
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

1. In the Xiaomi Home or Mi Home app open the map in the **area editor** (it shows no robot, dock or
   no-go zones) and take a screenshot.
2. Upload it under *Configure → Map image*. The map area is cropped automatically; *Hide grey areas*
   (default on) removes what the app draws in grey outside the rooms.
3. Card **Viomi Map** → pencil → *Calibrate*, 2–4 times: pick the robot up and put it down at a spot
   you can recognise on the map (corner, door frame) → *Measure position* → tap the robot's spot in the
   image. Spread the points far apart. From the third point on, every point shows its deviation.
4. Rooms: tap an open region → choose the room → *Done*. When exactly one room is cleaned, the map also
   learns the assignment by itself.

The robot reports its position only while it is really cleaning (not during remote control or when
idle). While driving, the integration polls the position every 1.5 s.

## Cards

```yaml
type: custom:viomi-map-card
entity: vacuum.viomi_v8
title: Vacuum
show_controls: true
```

```yaml
type: custom:viomi-remote-card
entity: vacuum.viomi_v8
title: Vacuum
haptic: heavy   # off | light | medium | heavy
```

*Map Card (YAML)* in the Viomi Map card creates a complete configuration for the
[Xiaomi Vacuum Map Card](https://github.com/PiotrMachowski/lovelace-xiaomi-vacuum-map-card).
It contains your floor plan and room names: do not share it publicly.

## Data updates

The integration polls the robot locally: every 5 s while cleaning, returning or under remote control,
every 30 s in the dock, and every 5 s in the dock while there is area to empty (to notice the removal
of the dust bin). To update more often, call `homeassistant.update_entity` from an automation. Short
Wi-Fi dropouts are tolerated: the last values stay for up to 1 minute (5 minutes in the dock) before
entities become unavailable.

## Updating

After an update from the Marketplace, Home Assistant shows a repair issue to restart. After a manual
update (replacing the folder), restart Home Assistant yourself. Then clear the browser cache (Ctrl+F5)
or, in the companion app, *Settings → Companion app → Troubleshooting → Reset frontend cache*;
otherwise the old cards keep running. The browser console shows `VIOMI-CARDS` with the card version.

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

- Trails, the map image (stored without metadata), calibration and room assignments are stored in your
  Home Assistant configuration, so they are part of your Home Assistant backups. They are deleted when
  you remove the integration.
- *Map Card (YAML)* contains your floor plan and room names: do not share it publicly.

## Known limitations

- Only `viomi.vacuum.v8` is supported and tested.
- Positions are only available while cleaning.
- Room detection is tuned to the colours of the Xiaomi Home/Mi Home app. Pastel colours of the newer
  Viomi app and adjacent rooms with the same colour are not separated.
- Room IDs come from the app schedules (see Requirements). Changing rooms in the app creates new IDs;
  a repair issue then asks you to map the areas again.
- The robot has no "suction off": remote control always runs the fan at the selected suction level.

## Removal

1. **Settings → Devices & services → Viomi Vacuum (Local) → ⋮ → Delete.** This also deletes the stored
   counters, trails, calibration, room assignments and the map image.
2. Delete the folder `/config/custom_components/viomi_local`.
3. Remove the Viomi cards from your dashboards and restart Home Assistant.
