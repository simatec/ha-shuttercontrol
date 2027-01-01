# Home Assistant Integration - ShutterControl

Automatic control for shutters, blinds and awnings by time, sun position, temperature, brightness, window contacts and alarms.

[![Marketplace](https://img.shields.io/badge/Marketplace-HACS%20Default-41BDF5?style=for-the-badge&logo=homeassistantcommunitystore&logoColor=white)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration)
![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/simatec/ha-shuttercontrol/total?style=for-the-badge)
![GitHub Issues or Pull Requests](https://img.shields.io/github/issues/simatec/ha-shuttercontrol?style=for-the-badge)

![GitHub Release Date](https://img.shields.io/github/release-date-pre/simatec/ha-shuttercontrol?style=for-the-badge&label=Latest%20Beta%20Release) [![GitHub Release](https://img.shields.io/github/v/release/simatec/ha-shuttercontrol?include_prereleases&style=for-the-badge)](https://github.com/simatec/ha-shuttercontrol/releases)

![GitHub Release Date](https://img.shields.io/github/release-date/simatec/ha-shuttercontrol?style=for-the-badge&label=Latest%20Release) [![GitHub Release](https://img.shields.io/github/v/release/simatec/ha-shuttercontrol?style=for-the-badge)](https://github.com/simatec/ha-shuttercontrol/releases)

**If you like this integration, please consider supporting its development:**

[![Donate](https://img.shields.io/badge/paypal-donate%20|%20spenden-blue.svg?style=for-the-badge&logo=paypal)](https://paypal.me/mk1676)
[![GitHub Sponsors](https://img.shields.io/static/v1?label=Sponsor&message=%E2%9D%A4&logo=GitHub&color=%23fe8e86&style=for-the-badge)](https://github.com/sponsors/simatec)

---

## Description

ShutterControl controls shutters, blinds and awnings in Home Assistant automatically: by time, by the position of the sun, by temperature and light, and with regard to open windows and weather alarms.

After the installation there is a new entry **Shutter control** in the sidebar of Home Assistant (translated, e.g. "Rollladensteuerung"). It contains the complete configuration and an overview of all devices.

### Features

- 🕒 Areas with their own times for the working week and the weekend: living, sleep and children are built in, they can be renamed, get their own icons and up to 20 own areas can be added
- 🌅 Drives at sunrise, sunset, golden hour or a given elevation of the sun, each with an offset
- ☀️ Sun protection by direction, inside and outside temperature and light sensor, with hysteresis and heat protection
- 💡 Opening and closing with a brightness sensor, with separate values per shutter
- 🪟 Window and door contacts: lock-out protection, ventilation position for tilted windows, delayed drive after closing
- 🪟 Venetian blinds: the slats are tilted for closing, sun protection and ventilation
- ⏸️ Pause and sleep, manual mode with its own rules, making up for missed moves after a restart
- 📝 Reason of every movement as event, sensor attribute and optional logbook entry
- ⛱️ Awnings with tilt: they only travel with the middle tilt and are retracted by every alarm
- 🚨 Alarms for wind (2x), rain, frost and fire
- 🎄 Christmas position, intermediate position and "not down in summer" for shutters, late closing for all devices
- 📅 Public holidays, school holidays and vacation use the times of the weekend
- ✋ Manual drives are detected and respected
- 📊 Overview and complete configuration in the sidebar
- 🪄 Assistant that leads step by step through the setup of a shutter, a venetian blind or an awning
- 🏠 All functions as entities for dashboards and automations

---

## Documentation

- 🇬🇧 [Documentation in English](docs/en/README.md)
- 🇩🇪 [Dokumentation auf Deutsch](docs/de/README.md)

The documentation describes all settings, the logic of the automation, the entities and what to do when something does not work.

---

## Installation

### Marketplace (recommended, Home Assistant 2026.11 or newer)

ShutterControl is officially listed in the Marketplace, no custom repository is needed.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration)

1. Open **Settings** → **Marketplace** in Home Assistant
2. Search for **ShutterControl** and select **Install**
3. The setup of the integration opens after the installation. Restart Home Assistant first if you are asked to

### HACS (Home Assistant 2026.10 or older)

[![Open your Home Assistant instance and open this repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration)

1. Open **HACS** in Home Assistant
2. Search for **ShutterControl** and select **Download**
3. Restart Home Assistant

### Manual Installation

1. Download `shuttercontrol.zip` from the [latest release](https://github.com/simatec/ha-shuttercontrol/releases/latest)
2. Unpack it into the folder `custom_components/shuttercontrol` of your Home Assistant configuration
3. Restart Home Assistant

Home Assistant 2025.9.0 or newer is required.

---

## Getting started

1. Go to **Settings** → **Devices & services** → **Add integration** and search for **ShutterControl**
2. Open **Shutter control** in the sidebar (administrators only)
3. **Areas:** set when the areas open and close, rename areas, choose their icons or add your own ones, then select **Save**
4. **Devices:** add a shutter, a venetian blind or an awning, the assistant leads you through the setup and saves it at the end
5. The control starts with the new settings immediately

---

## License

The MIT License (MIT)

Copyright (c) 2026-2027 simatec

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
