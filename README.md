# Home Assistant Integration - ShutterControl

Automatic control for shutters, blinds and awnings by time, sun position, temperature, brightness, window contacts and alarms.

[![Static Badge](https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge&logo=homeassistantcommunitystore&logoColor=white)](https://github.com/hacs/integration)
![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/simatec/ha-shuttercontrol/total?style=for-the-badge)
![GitHub Issues or Pull Requests](https://img.shields.io/github/issues/simatec/ha-shuttercontrol?style=for-the-badge)

![GitHub Release Date](https://img.shields.io/github/release-date-pre/simatec/ha-shuttercontrol?style=for-the-badge&label=Latest%20Beta%20Release) [![GitHub Release](https://img.shields.io/github/v/release/simatec/ha-shuttercontrol?include_prereleases&style=for-the-badge)](https://github.com/simatec/ha-shuttercontrol/releases)

![GitHub Release Date](https://img.shields.io/github/release-date/simatec/ha-shuttercontrol?style=for-the-badge&label=Latest%20Release) [![GitHub Release](https://img.shields.io/github/v/release/simatec/ha-shuttercontrol?style=for-the-badge)](https://github.com/simatec/ha-shuttercontrol/releases)

---

## Description

ShutterControl is the Home Assistant version of the ioBroker adapter [ioBroker.shuttercontrol](https://github.com/simatec/ioBroker.shuttercontrol). The control logic was ported function by function from version 3.0.3, so it works with the same settings and in the same way as the adapter.

After the installation there is a new entry **ShutterControl** in the sidebar of Home Assistant. It contains the complete configuration and an overview of all shutters.

### Features

- 🕒 Areas with their own times for the working week and the weekend: living, sleep and children are built in, they can be renamed and up to 20 own areas can be added
- 🌅 Drives at sunrise, sunset, golden hour or a given elevation of the sun, each with an offset
- ☀️ Sun protection by direction, inside and outside temperature and light sensor, with hysteresis and heat protection
- 💡 Opening and closing with a brightness sensor, with separate values per shutter
- 🪟 Window and door contacts: lock-out protection, ventilation position for tilted windows, delayed drive after closing
- 🚨 Alarms for wind (2x), rain, frost and fire
- 🎄 Christmas position, intermediate position, "not down in summer" and a late drive for all shutters
- 📅 Public holidays, school holidays and vacation use the times of the weekend
- ✋ Manual drives are detected and respected
- 📊 Overview and complete configuration in the sidebar
- 🏠 All functions as entities for dashboards and automations

---

## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=simatec&repository=ha-shuttercontrol&category=Integration)

1. Open HACS in Home Assistant
2. Click **Custom Repositories**
3. Enter `https://github.com/simatec/ha-shuttercontrol` as the repository, Category: **Integration**
4. Search for and install the **ShutterControl** integration
5. Restart Home Assistant

### Manual Installation

1. Download the `custom_components/shuttercontrol` folder from this repository
2. Copy it to the `custom_components` directory in your Home Assistant configuration
3. Restart Home Assistant

Home Assistant 2025.9.0 or newer is required.

---

## Configuration

After installation, set up the integration via the user interface:

1. **Settings** → **Devices & Services** → **Add Integration**
2. Search for **ShutterControl**
3. Optionally select the entity for public holidays:

| Field | Description |
|------|-------------|
| **Public holidays** | A calendar with public holidays or a binary sensor that is on on public holidays |
| **The entity is a workday sensor** | Turn this on for the binary sensor of the Workday integration (on = working day) |

### Sidebar

Everything else is configured in the sidebar under **ShutterControl** (administrators only):

1. **Times:** set when the shutters of the areas go up and down, rename areas or add own ones
2. **Shutters:** add a shutter, select its entity and open its settings. Choose what moves it up and down; window contact, sun protection and alarms are optional
3. **Extra settings:** astro offsets, holidays, brightness sensor, christmas time, alarms and more
4. **Save:** the configuration is checked and the control restarts with the new settings

The meaning of all settings is described in the [documentation of the adapter](https://github.com/simatec/ioBroker.shuttercontrol/blob/master/docs/en/shuttercontrol.md) ([German](https://github.com/simatec/ioBroker.shuttercontrol/blob/master/docs/de/shuttercontrol.md)).

### Areas

The areas living, sleep and children are always there. In the time settings every area can be renamed, and own areas (e.g. office or attic) can be added, sorted and deleted.

- An own area has the same functions as a base area: times for the week and the weekend, astro with earliest and latest time, holidays, school holidays, delay between the shutters, automatic mode with a trigger entity, and buttons
- In the settings of a shutter the area is selected for up and down. **-auto** means that the shutter only drives while the automatic mode of the area is on
- When areas drive at the same time, they follow one after the other: living, sleep, children, then the own areas in the configured order
- When an area is renamed, the ids of its entities stay the same. When an own area is deleted, its entities are removed

### Export and import

The menu of the page (three dots) has the entries **Export configuration** and **Import configuration**. The export is a JSON file with the complete configuration, e.g. as a backup or for another Home Assistant.

The export of an ioBroker instance of Shuttercontrol can be imported as well:

1. Select the file or paste the JSON. It replaces the configuration shown in the sidebar, nothing is saved yet
2. The object IDs of ioBroker (e.g. `hm-rpc.0.ABC.LEVEL`) do not exist in Home Assistant. Select the matching entity for every marked field: shutters, window contacts, sensors, alarms and holidays
3. Click **Save**. The configuration cannot be saved as long as object IDs are left

### Changing general settings

A few general settings (holidays, coordinates, rounding and check of the position) are also available under **Settings** → **Devices & Services** → **ShutterControl** → **Configure** (gear icon). They are the same settings as in the sidebar.

---

## What is different in Home Assistant

The logic is the same as in ioBroker. Where the adapter uses data points, you select entities:

| Setting | Entity in Home Assistant |
|------|-------------|
| **Shutter** | `cover`, `number` or `input_number`. The level is the position: 100 = open, 0 = closed. The levels of a `cover` are 0-100. For `number` and `input_number` every level from 0 is possible, e.g. for actuators with 0-255 |
| **Window contact** | Any entity. `on` is `true` and `off` is `false`: a `binary_sensor` of a window is `true` when the window is **open**. Numbers are compared as numbers, other texts (e.g. `tilted`) as they are |
| **Alarms, holiday and automatic triggers** | Any entity with `on`/`off`, e.g. `binary_sensor` or `input_boolean` |
| **Temperature, brightness** | Any entity with a number as its state |
| **Public holidays** | A calendar (e.g. of the Holiday integration), the binary sensor of the Workday integration (inverted) or any `on`/`off` entity |
| **School holidays** | A calendar or any `on`/`off` entity |
| **Coordinates** | Empty: the location of Home Assistant is used |

- **Closed state of a window contact:** the setting *trigger state* is the value of the **closed** window. For a `binary_sensor` this is `false`.
- **Tomorrow:** the times for closing on the evening before a holiday need the information about the next day. A calendar and the Workday integration provide it. For other entities a second entity for tomorrow can be selected.
- **Moving covers:** while a cover is `opening` or `closing`, its positions are ignored until it stops (at the latest after 180 seconds). So the drives of the automation are not mistaken for manual drives. This also works when Home Assistant is restarted during a drive.
- **Slow covers:** a cover that reports its new position later than 180 seconds after the command is set to manual mode (`Manu_Mode`). This also happens when a cover does not report `opening`/`closing` and stays at the same intermediate position for more than 10 seconds.
- **Covers without a position:** they only know open and closed. They are driven to the nearest end, e.g. to closed for a sun protection height of 30 %.
- **Unavailable entities** keep their last value. After a restart only values that have really changed cause a reaction.

---

## Entities

The device **ShutterControl** has the general entities:

| Entity | Type | Description |
|----------|------|-------------|
| Holiday | `switch` | Vacation: the times of the weekend are used |
| School holidays | `switch` | The times of the weekend are used for the selected areas |
| Christmas mode | `switch` | Follows the configured period, can be switched manually |
| Automatic mode living / sleep / children area, automatic mode of every own area | `switch` | Shutters of the type "living-auto", "sleep-auto", "children-auto" or the "-auto" type of an own area only drive when it is on |
| Open / close all shutters, open / close shutters of an area | `button` | Drives the shutters |
| Sun protection for all shutters / of an area | `button` | Drives the shutters to their sun protection height |
| Set all shutters to automatic mode | `button` | Ends the manual mode of all shutters |
| Up time / down time of the areas | `sensor` | Calculated times of today (HH:MM) |
| Sunrise, sunset, golden hour, end of golden hour | `sensor` | Times of today (HH:MM) |
| Current sun elevation / azimuth | `sensor` | Position of the sun, updated every 5 minutes |
| Christmas period active | `binary_sensor` | The configured period is active |

The entities of an area exist for every own area as well, with the name of the area (e.g. "Open shutters Office"). A renamed base area is shown with its new name.

Every shutter is a device of its own:

| Entity | Type | Description |
|----------|------|-------------|
| Automatic up / Automatic down | `switch` | Allows the automatic drives of this shutter |
| Automatic sun protection | `switch` | Allows the sun protection of this shutter |
| Last automatic action | `sensor` | e.g. `up`, `down`, `sunProtect`, `triggered`, `Manu_Mode`, `none` |
| Current position | `sensor` | Level in % |

---

## License

The MIT License (MIT)

Copyright (c) 2026 simatec

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
