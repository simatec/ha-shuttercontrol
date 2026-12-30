[Deutsche Version](../de/README.md)

# ShutterControl for Home Assistant – Documentation

ShutterControl moves shutters, blinds and awnings automatically: by time, by the position of the sun, by temperature and brightness, and with regard to open windows and weather alarms. Everything is configured on its own page in the sidebar of Home Assistant.

Names in **bold** are the names used in the interface.

![Overview page with a summary, the next moves of today and the areas with their devices](../img/en/overview.png)

## Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Set-up](#set-up)
- [Quick start: the first shutter in 5 minutes](#quick-start-the-first-shutter-in-5-minutes)
- [The page Shutter control](#the-page-shutter-control)
- [Settings of a device](#settings-of-a-device)
- [Areas](#areas)
- [Settings](#settings)
- [How the automation decides](#how-the-automation-decides)
- [Sun protection](#sun-protection)
- [Windows and doors](#windows-and-doors)
- [Venetian blinds](#venetian-blinds)
- [Awnings](#awnings)
- [Holidays, school holidays and vacation](#holidays-school-holidays-and-vacation)
- [Alarms](#alarms-1)
- [Manual mode](#manual-mode)
- [Pause, sleep and restart](#pause-sleep-and-restart)
- [Entities](#entities)
- [Reason of a movement, event and logbook](#reason-of-a-movement-event-and-logbook)
- [Examples for automations and dashboards](#examples-for-automations-and-dashboards)
- [Export, import and backup](#export-import-and-backup)
- [Troubleshooting and FAQ](#troubleshooting-and-faq)
- [Help](#help)

## Requirements

- Home Assistant 2025.9.0 or newer. The installation through the Marketplace needs Home Assistant 2026.11 or newer, use HACS with older versions
- Shutters, venetian blinds or awnings that are available in Home Assistant as an entity of the type `cover`, `number` or `input_number`
- Administrator rights. Other users do not see the page in the sidebar

Everything else is optional: window contacts, temperature sensors, brightness sensors, a calendar with public holidays, and sensors for wind, rain, frost or fire. They can come from any integration, as long as they are entities in Home Assistant.

## Installation

### Installation with the Marketplace

The Marketplace is part of Home Assistant 2026.11 and newer. ShutterControl is officially listed there: [open ShutterControl in the Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration).

1. Go to **Settings** > **Marketplace**. Read the warning about community content and accept it when you open the Marketplace for the first time
2. Search for **ShutterControl** and select **Install**
3. The setup of the integration opens after the installation. If a repair asks you to restart Home Assistant first, do that and continue with [Set-up](#set-up)

### Installation with HACS

Use this way with Home Assistant older than 2026.11: [open ShutterControl in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration).

1. Open **HACS** in Home Assistant
2. Search for **ShutterControl** and select **Download**
3. Restart Home Assistant and continue with [Set-up](#set-up)

### Manual installation

Use this way if you use neither the Marketplace nor HACS.

1. Download `shuttercontrol.zip` from the [latest release](https://github.com/simatec/ha-shuttercontrol/releases/latest)
2. Create the folder `custom_components/shuttercontrol` in the configuration folder of Home Assistant (the folder with `configuration.yaml`)
3. Unpack the zip file into this folder. The file `manifest.json` must be at `config/custom_components/shuttercontrol/manifest.json`
4. Restart Home Assistant

### Update

- **Marketplace and HACS:** new versions appear under **Settings** > **Updates**. Install the update and restart Home Assistant
- **Manual:** delete the content of the folder `custom_components/shuttercontrol`, unpack the new zip file into it and restart Home Assistant

The configuration is kept in both cases. Reload the page in the browser if it still looks like before.

### After the update to 0.8.0

All new functions are turned off. Some errors are fixed, so an existing set-up behaves differently in these places:

- Drives that still wait (pause between devices, delay at the window, ventilation position) no longer override an alarm, a button or a manual drive
- If a window opens or closes during a wind, rain or fire alarm, the device stays at the position of the alarm
- The buttons for closing and for sun protection no longer close while a window is open and the **lock-out protection** does not allow it. No button moves a device during a wind or rain alarm that is turned on for it. Both are made up for, see [What has priority](#what-has-priority)
- A morning opening that an open window prevented is made up for when the window is closed, if **Drive to the position after the window has been closed** is on in the device (the default)
- After an alarm the device moves to what was decided last, before or during the alarm
- An **Allowed deviation of the position** of 2 % applies to the reported position. It does not count as manual operation
- There are new **Pause** switches, for ShutterControl and for every device. They are off

### Uninstall

1. Export the configuration if you may need it again, see [Export, import and backup](#export-import-and-backup)
2. Go to **Settings** > **Devices & services** > **ShutterControl** and delete the entry with the three-dots menu. This removes the configuration and all entities of ShutterControl
3. Uninstall it in the Marketplace or in HACS (page of the repository, three-dots menu, **Uninstall**), or delete the folder `custom_components/shuttercontrol`
4. Restart Home Assistant

## Set-up

1. Go to **Settings** > **Devices & services** > **Add integration** and search for **ShutterControl**
2. Fill in the two fields or leave them as they are. Both can be changed later

| Field | Meaning |
|---|---|
| **Public holidays** | Calendar with public holidays, or an entity that is on on public holidays |
| **The entity is a workday sensor** | Turn it on if you selected the sensor of the Workday integration (on = working day) |

The entry **Shutter control** now appears in the sidebar. ShutterControl can only be set up once.

A few general settings are also available under **Settings** > **Devices & services** > **ShutterControl** > **Configure**: public holidays, location, Saturday, manual mode, position check and rounding. They are the same settings as on the page [Settings](#settings), some with a slightly different name.

## Quick start: the first shutter in 5 minutes

This example opens the kitchen shutter at 07:00 on working days and at 08:30 at the weekend, and closes it at sunset.

1. Open **Shutter control** in the sidebar and select **Areas**
2. Open the **Living area**. Set **Type of automatic control** to **Sunrise and sunset**
3. Set both **Open at the earliest** and **Open at the latest** to `07:00` for the working week and to `08:30` for the weekend. Set **Close at the latest** to `22:00`
4. Select **Save**, then **Devices** and **Add device**. Select **With the assistant**
5. Select the shutter. The name is taken over and can be changed. Select **Continue**
6. In each of the next two steps select **Living area** and then **Continue**. In all other steps you can keep the suggestions and just select **Continue**
7. Check the summary and select **Save**
8. Select **Go to the overview**. The living area shows the times of today, for example ↑ 07:00 ↓ 21:15. Move the shutter once with **Open**, so that ShutterControl knows its position

The shutter now follows the living area. It closes 30 minutes after sunset, because the default of **Close delay** is 30 minutes.

## The page Shutter control

At the top there are the four pages **Overview**, **Devices**, **Areas** and **Settings**, and a menu with three dots.

![Menu with export, import and documentation](../img/en/menu.png)

**Saving:** changes only become active when you select **Save**. The button appears in the lower right corner as soon as something has changed. The icon next to it discards the changes. If a value is not allowed, saving is not possible and the page jumps to the field. A hint such as "Recommended maximum" is only a warning.

Saving restarts the control. The state of the devices is kept.

### Overview

The card at the top is a summary:

| Part | Meaning |
|---|---|
| Large text | How many devices are open, closed, in sun protection, unavailable or disabled |
| **Next** | The next moves of today, at most two times. When all are done: "All scheduled moves for today are done" |
| Line of the day | The course of today with sunrise, sunset and the current time. Yellow is the daylight, the circle is the current time. An arrow up is a move for opening, an arrow down one for closing. Point at a part of the line with the mouse to see its description. Select the line to see the whole course of the day as a list and the other values of the sun: golden hour, elevation and azimuth |
| **Open**, **Close**, **Sun protection**, **Automatic mode** | Actions for all devices |
| **Holiday**, **School holidays**, **Christmas time** | Switches for the day types, see [Holidays and vacation](#holidays-school-holidays-and-vacation) and [Christmas](#christmas-1) |
| **Pause** | Stops the automatic of all devices, see [Pause](#pause) |
| Red labels | Alarms that are active now |
| Note on the pause | For example "Automatic paused", or which devices are paused |

The line and **Next** only show moves with a fixed time: areas, sunrise, sunset and golden hour. Moves by light sensor are only shown if [**Open at the latest**](#light-sensor) is set. Moves by elevation of the sun, sun protection, late closing and the second step of the intermediate position are not shown. An open window, an alarm or the setting **Open only if the last move was this long ago** can still prevent a shown move.

Below, there is one card for each area with at least one device:

- Below the name are the opening and closing time of today. An [area without drive times](#area-without-drive-times) shows **Only sun protection** there and has no button for the automatic
- The first button switches the automatic of the area on and off. The arrows and the sun open the devices, move them into the sun protection and close them
- Select the name of the area to see the times and an explanation. For example, "Devices: 1 of 3" means that the automatic only switches one of three devices, see [Area or area (automatic)](#area-or-area-automatic)
- **Other devices** contains the devices that do not belong to an area. Areas that no device uses are not shown in the overview, you find them on the page **Areas**

![Dialog of the living area with the times of today and the switch for the automatic](../img/en/area-dialog.png)

Every device has its own row with a small picture of the window, its state and a slider. Devices without positions have two buttons instead. While a device moves, a button to stop appears, if the device supports it. Moving and stopping here count as [manual drives](#manual-mode). A small clock with a line through it next to the name means that an automatic of this device is switched off. Other marks show **Paused**, that somebody is sleeping and that the closing is locked.

Select the name of a device to see its details. There you can switch its automatic opening, closing, sun protection and **Pause** on and off. For venetian blinds and awnings with a tilt there is also a slider for it:

![Dialog of a shutter with the switches for automatic opening, closing and sun protection](../img/en/shutter-dialog.png)

### Devices

![List of the devices with the type of control for opening and closing](../img/en/shutters.png)

- **Add device** sets up a new shutter, venetian blind or awning, with the [assistant](#assistant-for-new-devices) or manually
- Select the name of a device to open its settings
- The switch in the column **Active** excludes a device from the control completely
- The three-dots menu of a row copies, moves or deletes the device. A copy takes over all settings, only the entity and the name have to be changed
- The order of the list is the order in which the devices drive. Drag a row by the handle to change it

### Assistant for new devices

After **Add device** you choose how you want to set up the device:

- **With the assistant** leads you step by step through all settings
- **Manually** opens all [settings of a device](#settings-of-a-device) at once

![Assistant asking when the shutter should open](../img/en/wizard-open.png)

| Step | What you define |
|---|---|
| **Device** | The entity to be controlled and the name of the device. Devices that are not set up yet are suggested directly. For an [awning](#awnings) the device type changes by itself, otherwise you choose it here, for example **Venetian blind** |
| **Open** and **Close** | An area, the position of the sun, a light sensor, only manually or not at all, and the position |
| **Window contact** | Whether there is a contact. **Window** and **Door** set a suitable behavior, which you can change |
| **Sun protection** | When the device protects from the sun. You choose the direction of the window or the awning on a compass. Only the sensors that are needed are shown |
| **More settings** | Late closing, summer, intermediate position and Christmas |
| **Alarms** | The alarms the device reacts to |
| **Summary** | All settings at a glance. Select a line to change it |

![Selection of the direction on the compass](../img/en/wizard-sun.png)

Good to know:

- The device is only added when you select **Save** in the summary. Other unsaved changes are saved too. If you cancel before that, everything stays as it was
- Without your choice the sun protection stays off. With **Manually** the default is **Inside / outside temperature / light sensor & compass direction** as before
- **Door** means: the shutter opens with the door, the automatic may only open while the door is open, and the shutter waits 30 seconds after the door was closed
- On the compass the marked range ends in the north: the sun protection calculates with values from 0° to 360° and not beyond
- The positions adapt: if you change **Position when open** or **Position when closed**, all other positions follow as long as you have not changed them yourself. So they are also right for devices that work the other way round
- For an awning the questions adapt: "Open" and "Close" retract it, the sun protection extends it. The tilt is under **More settings**. If the device works the other way round, only change the retracted position, the others follow
- For a [venetian blind](#venetian-blinds) whose slats can be tilted, the assistant suggests the closed position with half open slats as sun protection
- If you select a light sensor with the unit lux, the assistant suggests 20000 lux as setpoint for the sun protection

## Settings of a device

The settings of a device have three tabs: **General**, **Sun protection** and **More settings**.

### Tab General

![Settings of the kitchen shutter, tab General](../img/en/shutter-general.png)

**Device**

| Setting | Default | Meaning |
|---|---|---|
| **Shutter entity** | – | The `cover`, `number` or `input_number` that moves the shutter |
| **Name** | name of the entity, with its area in Home Assistant if the name does not contain it | Must be unique. The names of the entities are based on it. If you change the name or the entity later, the device in Home Assistant, its entity ids, the history and the switches stay |
| **Device type** | Shutter | **Shutter**, **Venetian blind** (see [Venetian blinds](#venetian-blinds)) or **Awning** (see [Awnings](#awnings)). Between shutter and venetian blind all settings are kept, the awning changes the positions |
| **Active** | on | Off: the device is not controlled at all, not even by alarms |

**Automatic**

| Setting | Default | Meaning |
|---|---|---|
| **Open by** | Sunrise | What opens the shutter, see [Types of control](#types-of-control) |
| **Close by** | Sunset | What closes the shutter |
| **Area** | Without an area | Only if **Open by** or **Close by** is not an area: assigns the device to an area, see [Assigning a device to an area](#assigning-a-device-to-an-area) |
| **Brightness value for opening with light sensor** | global value | Only with the type **Light sensor**. Empty: the value of the page Settings is used |
| **Brightness value for closing with light sensor** | global value | Only with the type **Light sensor**. Empty: the value of the page Settings is used |
| **Position when open** | 100 % | Position of the open shutter |
| **Position when closed** | 0 % | Position of the closed shutter |
| **Elevation of the sun** | 8° | Only used if **Close by** is **Elevation of the sun**: height of the sun at which the shutter closes in the afternoon |

If your device works the other way round (0 = open, 100 = closed), swap the two positions: open 0, closed 100. All other positions are then values of the device as well.

For a [venetian blind](#venetian-blinds) the card **Slats** follows here.

**Window contact** – see also [Windows and doors](#windows-and-doors)

| Setting | Default | Meaning |
|---|---|---|
| **Entity of the window / door contact** | – | Contact or handle sensor of the window or door. Empty: windows are ignored |
| **State when the window is closed** | closed, if clear | Required. Only visible with a contact. See [Set up a contact](#set-up-a-contact) |
| **State when the window is tilted** | Not used | Only visible if the contact can have more than two states and no second contact is selected |
| **Second contact for "tilted"** | – | Only needed if a separate contact reports the tilted window, see [Second contact](#second-contact-for-tilted) |
| **State when the window is tilted** (for the second contact) | on, if it fits | Required, only visible with the second contact: the state that means "tilted" |
| **Shutters move when the window / door status changes**, for awnings **Awning moves when the window / door status changes** | Off | Whether the shutter moves when the window is opened or closed |
| **Use automatic control even when the window / door is open (lock-out protection)** | Off | What the automatic may do while the window is open: nothing (**Off**), only open, only close, or both |
| **Entity that locks the closing** | – | For example a garage door or a door lock. While it is on (lock: not locked), the automatic does not close, see [Lock the closing](#lock-the-closing) |
| **Position when opening the window or door** | 100 % | Position for the open window |
| **Position when the window or door is tilted** | 50 % | Position for the tilted window. Only visible if a state for the tilted window is selected |
| **Also use these positions when an automatic closes with an open or tilted window** | off | Ventilation position in the evening, see [Ventilation](#ventilation) |

### Tab Sun protection

![Settings of the living room shutter, tab Sun protection](../img/en/shutter-sun.png)

How the values work together is explained with an example under [Sun protection](#sun-protection).

The setpoints are compared with the plain number of the sensor. The field shows the unit of the selected sensor. If you select a sensor with another unit, adjust the value. For new shutters, the temperatures are already converted if Home Assistant uses °F.

| Setting | Default | Meaning |
|---|---|---|
| **Type of sun protection control** | Inside / outside temperature / light sensor & compass direction (with the assistant: Off) | Which conditions have to be met, see [Types of sun protection](#types-of-sun-protection) |
| **Position for sun protection** | 30 % | Position during the sun protection |
| **Compass direction of the window** | 120° | Direction the window faces: 90 = east, 180 = south, 270 = west |
| **Range around the direction (+/-)** | 50° | The sun protection is possible while the sun is within this range to both sides |
| **Setpoint outside temperature** | 23 °C | It must be warmer than this outside. The value is in the unit of the selected sensor, for example °F |
| **Outside temperature hysteresis** | 5 % | The end value is this much lower than the setpoint |
| **Entity of the outside temperature sensor** | – | Required for all types with outside temperature |
| **Setpoint of the sun protection light sensor** | 15 lux | It must be brighter than this. The default is very low. Set a value that fits your sensor, for example 20000 lux. The value is in the unit of the sensor |
| **Light sensor hysteresis** | 5 % | The end value is this much lower than the setpoint. Use 20 to 40 % with changing clouds |
| **Entity of the sun protection light sensor** | – | Empty: the brightness is ignored |
| **Setpoint inside temperature** | 23 °C | It must be warmer than this inside. The value is in the unit of the selected sensor |
| **Inside temperature hysteresis** | 5 % | The end value is this much lower than the setpoint |
| **Entity of the inside temperature sensor** | – | Required for all types with inside temperature |

The tab **Sun protection** also contains the two elevations of the sun and the card **More conditions**:

| Setting | Default | Meaning |
|---|---|---|
| **Lowest elevation of the sun** | empty (**End the sun protection with the height of the sun**) | Own value of this device. If the sun is lower, the sun protection does not start. In the evening it ends then |
| **Highest elevation of the sun** | empty (no limit) | If the sun is higher, no sun protection is needed, for example because a balcony gives shade. Must be higher than the lowest one |
| **Entity for an additional condition** | – | The sun protection only starts while it is on, for example "somebody is at home" or "midsummer" |
| **Waiting time before the start** | 0 min | All conditions must be met without interruption for this long |

How they work is described under [Additional conditions](#additional-conditions).

### Tab More settings

![Settings of the living room shutter, tab More settings](../img/en/shutter-more.png)

**Behavior**

| Setting | Default | Meaning |
|---|---|---|
| **Close shutters late** | on | The shutter takes part in the [late closing](#late-closing), if this is turned on on the page Settings |
| **Do not close shutters in summer** | off | No automatic closing during the summer period |
| **Drive to the position after the window has been closed** | on | A drive that was not possible because of an open window is made up for when the window is closed, see [Windows and doors](#windows-and-doors) |
| **Never move up when closing automatically** | off | If the device is already lower than the position for closing, it stays there. Not for awnings |

With **Never move up** the mode still changes: everything that comes later (for example the end of the frost or of an alarm) works as if the device had been closed. The frost position, the ventilation position and alarms may still move it up. The slats of a venetian blind are tilted anyway. It also works for devices that work the other way round.

**Christmas** – see [Christmas](#christmas-1)

| Setting | Default | Meaning |
|---|---|---|
| **Use a separate position at Christmas time** | on | During Christmas time, the automatic closes to the following position |
| **Position at Christmas time** | 0 % | For example 20 %, so that window decorations stay visible |

**Sun protection**

| Setting | Default | Meaning |
|---|---|---|
| **Keep shutter in sun protection**, for awnings **Keep the awning extended until it closes** | on, off for awnings | On: the sun protection does **not** end by itself. The shutter stays in this position until it closes in the evening. Off: it opens again when the conditions are no longer met |
| **Heat protection (completely close the roller shutter in the heat)** | off | Closes completely in great heat instead of using the sun protection position |
| **End sun protection only after it has been darker for this time** | 0 min | Waiting time before the sun protection ends because of clouds. Only applies to the light sensor |
| **Outdoor temperature upper limit for activating thermal protection** | 30 °C | Only visible with heat protection. In the unit of the outside sensor |

**More settings**

| Setting | Default | Meaning |
|---|---|---|
| **Also move when the window changes while the automatic is switched off** | off | Applies to opening and to closing the window: the shutter then also moves if its switches for automatic opening or closing are off |
| **First move to an intermediate position and close later** | off | Closes in two steps, see [Intermediate position](#intermediate-position) |
| **Position in the intermediate position** | 50 % | Position of the first step |
| **Delay when the window is opened** | 0 s | Waiting time before the shutter reacts to the opened window |
| **Delay when the window is closed** | 0 s | Waiting time before the shutter reacts to the closed window |

| **Allowed deviation of the position** | 2 %, venetian blinds 3 % | If the device stops slightly off the requested position after a drive of ShutterControl, this counts as arrived and not as manual operation. 0: off. Not for awnings |

The deviation only applies to the end of a drive that ShutterControl started, never to manual operation. A requested end position (0 or 100 %) that is reported as, for example, 2 % counts as reached. Movements within the deviation are therefore not recognised as manual. It works together with **Rounding up or down the current positions**.

**Manual mode** – see [Manual mode](#manual-mode)

| Setting | Default | Meaning |
|---|---|---|
| **No automatic opening in manual mode** | off | The automatic does not open a device that was operated by hand. For awnings "open" means retract; alarms retract them anyway |
| **No automatic closing in manual mode** | off | The automatic does not close it. The late closing and alarms still apply |
| **End manual mode after** | 0 min | This long after the last movement by hand the manual mode ends. 0: off |

**Pause and sleep** – see [Pause, sleep and restart](#pause-sleep-and-restart). For awnings the card is called **Pause** and there is no field for sleep.

| Setting | Default | Meaning |
|---|---|---|
| **Entity for the pause** | – | While it is on, the automatic does not move this device. Alarms and manual operation still work |
| **Entity for "somebody is sleeping"** | – | While it is on, the automatic does not open |

**Alarms** – all off by default. Turn on the alarms this shutter reacts to, see [Alarms](#alarms-1).

| Setting | Meaning |
|---|---|
| **Wind alarm 1** | Reacts to the first wind alarm |
| **Wind alarm 2** | Reacts to the second wind alarm, for example with another limit for awnings |
| **Rain alarm** | Reacts to the rain alarm |
| **Frost alarm** | Does not close completely in frost |
| **Fire alarm** | Opens on a fire alarm |

## Areas

An area is a group of devices with common times or [without drive times](#area-without-drive-times). The living area, the sleeping area and the children's area are built in. A device belongs to an area if you select the area under **Open by** or **Close by** or [assign it](#assigning-a-device-to-an-area). It can use one area for opening and another one for closing.

![Page Areas with the settings of the living area](../img/en/areas.png)

| Setting | Default | Meaning |
|---|---|---|
| **Name** | – | Built-in areas: empty = default name. At most 50 characters |
| **Icon** | – | Shown next to the area on the pages **Overview** and **Areas**. Search all icons of Home Assistant, for example "sofa" or "desk" (in English), or enter the name of an icon from another icon set. The cross brings back the default icon |
| **Type of automatic control** | Sunrise and sunset | **Fixed times**, **Sunrise and sunset**, **Golden hour** or **Only sun protection (no drive times)**, see [Area without drive times](#area-without-drive-times) |
| **Open at the earliest** | see below | Not with **Fixed times**. If the sun rises earlier, the area waits until this time |
| **Open at the latest** | see below | The area opens at this time at the latest. With **Fixed times** the field is called **Open** and is the opening time |
| **Close at the earliest** | empty | Not with **Fixed times**. If the sun sets earlier, the area still closes only at this time. Empty: no limit |
| **Close at the latest** | see below | The area closes at this time at the latest. With **Fixed times** the field is called **Close** and is the closing time |
| **Pause between the individual devices** | 10 s | Time between two devices. 0: practically all at the same time |
| **Use school holidays** | children's area on, others off | The times of the weekend also apply during school holidays |
| **Entity that turns the automatic on and off (e.g. presence)** | – | An entity with on / off, not a person. Switches the automatic of the area when the entity changes, see [Area or area (automatic)](#area-or-area-automatic) |

There is one column of times for the **Working week** and one for the **Weekend**. Which one applies on which day is described under [Holidays and vacation](#holidays-school-holidays-and-vacation).

| Default times | Working week | Weekend |
|---|---|---|
| Living area | opens 05:00–06:00, closes 22:00 | opens 05:00–06:00, closes 22:00 |
| Sleeping area, children's area, own areas | opens 06:00–06:30, closes 20:00 | opens 06:00–06:30, closes 21:00 |

**Example:** **Open at the earliest** is 06:30, **Open at the latest** is 07:30 and **Open delay** is 30 minutes.

| Sunrise | Sunrise + 30 min | The area opens at |
|---|---|---|
| 05:10 | 05:40 | 06:30 |
| 06:20 | 06:50 | 06:50 |
| 08:00 | 08:30 | 07:30 |

**Close at the earliest** must not be later than **Close at the latest**. If the earliest time comes later nevertheless, **Close at the latest** wins. The overview and the sensors of the down time show the time that really applies.

### Own areas

- **Add area** creates an own area, for example "Office". Up to 20 are possible. An own area has the same functions, buttons and entities as a built-in one. Like every area, it appears in the overview once a device uses it
- The three-dots menu of an own area moves it up or down or deletes it
- If devices use the area you delete, you select the area they belong to from now on
- Built-in areas can be renamed and get their own icon, but not be deleted
- If you rename an area, the ids of its entities stay the same. If you delete it, its entities are removed

If several areas drive at the same time, they do this one after the other: living area, sleeping area, children's area, then the own areas in their order. Within an area the devices with the addition **(automatic)** drive last.

### Assigning a device to an area

A device can belong to an area even if it does not follow its times, for example with **Light sensor**, **Elevation of the sun**, **Sunrise** or **Off**. Select the **Area** in the settings of the device under **Automatic**.

- The overview shows the device in this area
- The buttons of the area move it as well. Exception: a direction with **Manual only** is not driven
- This does not change when it opens and closes. The switch **Automatic** of the area has no effect on these drives either
- If only one direction follows an area, the assignment applies to the other one. The overview shows the device in the area that opens it
- If no device follows the times of the area, the overview shows no times and no button for the automatic there

### Area without drive times

With the type **Only sun protection (no drive times)** an area is just a group. Its devices do not open or close by time. Sun protection, the buttons of the area, windows and alarms work as always. The settings for the times are hidden, stored times are kept. Only the living area still shows **Pause between the individual devices**, because it also applies to the buttons of all areas and to the late closing.

**Example:** An awning on the terrace is meant to do the sun protection only. Create the own area "Terrace" and set **Type of automatic control** to **Only sun protection (no drive times)**. In the settings of the awning select "Terrace" under **Open by** (retracting) and **Close by** (extending) and set up the [sun protection](#sun-protection).

### Area or area (automatic)

Every area appears twice in the list of the types of control:

| Selection | Behaviour |
|---|---|
| **Living area** | The shutter always follows the times of the area |
| **Living area (automatic)** | The shutter only follows the times while the switch **Automatic** of the area is on. **The switch is off at first** |

You can use this for shutters that should only drive when you are away, for example. Select an entity under **Entity that turns the automatic on and off (e.g. presence)**, and the switch follows it. This happens every time the entity changes. If you select an entity for the first time, its current state is not taken over yet. You can still use the switch by hand, until the entity changes the next time.

## Settings

![Page Settings with all cards](../img/en/settings.png)

### Sunrise and sunset

| Setting | Default | Meaning |
|---|---|---|
| **Open delay** | 30 min | Added to sunrise or the end of the golden hour. Negative values: earlier. Also applies to areas |
| **Close delay** | 30 min | Added to sunset or the golden hour. Negative values: earlier. Also applies to areas |
| **Pause between the individual devices** | 10 s | Time between two devices for all drives without an area: sunrise, sunset, golden hour, elevation, light sensor, sun protection and alarms |
| **End the sun protection with the height of the sun (elevation)** | 10° | Below this height of the sun the sun protection ends. It does not start below it either, also not in the morning |

### Light sensor

For shutters with the type of control **Light sensor**. The light sensor for the sun protection is selected in the shutter.

| Setting | Default | Meaning |
|---|---|---|
| **Brightness value for closing with light sensor** | 400 lux | Closes at this value or below it. In the unit of the sensor |
| **Brightness value for opening with light sensor** | 500 lux | Opens above this value. In the unit of the sensor |
| **Open at the earliest** | 05:00 | No opening before this time |
| **Open at the latest** | empty | If it has not become bright enough by then, devices that are still in the night position open anyway. All usual checks (window, pause, sleep, alarms) apply. Must be later than **Open at the earliest**. Empty: they wait for the light |
| **Close at the earliest** | 16:00 | No closing before this time. No opening after it |
| **Entity of the light sensor** | – | Any entity with a number as its state. If you do not select one, shutters with this type do not move |

The button **Apply to all devices** writes both brightness values into all devices. Own values of the devices are overwritten.

### Vacation and public holidays

| Setting | Default | Meaning |
|---|---|---|
| **Use public holidays** | on | The times of the weekend apply on public holidays |
| **Entity for public holidays (today)** | – | Calendar, workday sensor or another entity with on / off |
| **Entity for public holidays (tomorrow, optional)** | – | Only needed if tomorrow cannot be found out automatically. A calendar and the Workday integration do not need it |
| **The entity is a workday sensor (on = working day)** | off | Turn it on for the sensor of the Workday integration |
| **Entity for setting the vacation** | – | Switches the vacation on and off, for example an `input_boolean` |

### School holidays

| Setting | Default | Meaning |
|---|---|---|
| **Use an entity for school holidays (e.g. a calendar)** | off | On: school holidays are read from a calendar or another entity. Off: the switch **School holidays** is used |
| **Entity for school holidays (today)** | – | Only if turned on: calendar or entity with on / off |
| **Entity for school holidays (tomorrow, optional)** | – | Only if turned on: not needed for a calendar |
| **Entity to activate / deactivate the school holidays** | – | Only if turned off: this entity sets the switch **School holidays** |

### Special times

| Setting | Default | Meaning |
|---|---|---|
| **Close certain devices later (activate it in the settings of the device)** | off | Turns on the [late closing](#late-closing) |
| **Time for closing late** | 22:15 | Time of the late closing |
| **Time to completely close the shutters from the intermediate position** | 22:00 | See [Intermediate position](#intermediate-position) |
| **Open only if the last move was this long ago** | 0 min | An area does not open a shutter that was moved within this time. Example: with 60 minutes, a shutter you closed again at 06:30 does not open at 07:00. The opening is skipped, not made up for. Only applies to areas |
| **Saturday is working week** | off | See [Holidays and vacation](#holidays-school-holidays-and-vacation) |

### Summer

| Setting | Default | Meaning |
|---|---|---|
| **Beginning of summer** | 01.03. | First day of the period for **Do not close shutters in summer** |
| **End of the summer** | 30.09. | Last day of the period |

Both dates are written as day.month., with a dot at the end. The period may go beyond the end of the year.

### Christmas

| Setting | Default | Meaning |
|---|---|---|
| **Beginning of Christmas time** | 01.12. | On this day the switch **Christmas time** is turned on |
| **End of Christmas time** | 06.01. | After this day the switch is turned off |

### Alarms

The entity turns the alarm on and off. It must report on or off, see [Which entities can be selected](#which-entities-can-be-selected). The position is the position for all shutters that react to this alarm. Awnings have their own **Position during an alarm**, see [Awnings](#awnings).

| Setting | Default | Meaning |
|---|---|---|
| **Entity to activate / deactivate wind 1 alarm** | – | Entity with on / off |
| **Alarm wind 1 position** | 100 % | Position during the alarm |
| **Entity to activate / deactivate wind 2 alarm** | – | Entity with on / off |
| **Alarm wind 2 position** | 100 % | Position during the alarm |
| **Entity to activate / deactivate rain alarm** | – | Entity with on / off |
| **Alarm rain position** | 100 % | Position during the alarm |
| **Entity to activate / deactivate frost alarm** | – | Entity with on / off |
| **Alarm frost position** | 80 % | Position instead of completely closed |
| **Entity to activate / deactivate fire alarm** | – | Entity with on / off |
| **Alarm fire position** | 100 % | Position during the alarm |

### Pause and restart

See [Pause, sleep and restart](#pause-sleep-and-restart).

| Setting | Default | Meaning |
|---|---|---|
| **Entity for the pause** | – | While it is on, the automatic does not move any device. Alarms and manual operation still work |
| **Make up for missed moves after the pause** | off | Off: after the pause the devices stay where they are until the next move is due. Only the sun protection continues at once |
| **Make up for missed moves after a restart** | off | See [After a restart](#after-a-restart) |

### More settings

| Setting | Default | Meaning |
|---|---|---|
| **Check the position after a drive** | off | Waits before the position is judged after a movement. For devices that report their position late |
| **Waiting time before the check** | 60 s | Must be longer than the slowest device needs for a complete drive. Only visible while the check is on. [Ventilation](#ventilation) always uses this time |
| **Blocking the Manu mode for known positions** | off | If you move a shutter exactly to its open, closed or sun protection position, it stays in automatic mode |
| **Rounding up or down the current positions** | Off | Rounds the reported position to 5 or 10. Helps if a shutter stops at 29 instead of 30, for example |
| **Write moves to the logbook** | off | See [Reason of a movement](#reason-of-a-movement-event-and-logbook) |

### Location

| Setting | Default | Meaning |
|---|---|---|
| **Latitude** | empty | Empty: the location of Home Assistant is used |
| **Longitude** | empty | Empty: the location of Home Assistant is used |

The buttons **Use position of Home Assistant** and **Use position of the browser** fill in both fields. All times of the sun are calculated from the location.

## How the automation decides

### Types of control

| Type | Opens | Closes |
|---|---|---|
| **Off** | not by schedule | not by schedule |
| **Area** | at the time of the area | at the time of the area |
| **Area (automatic)** | like the area, but only while the switch **Automatic** of the area is on | the same |
| **Sunrise** / **Sunset** | at sunrise + **Open delay** | at sunset + **Close delay** |
| **End of golden hour** / **Golden hour** | when the sun is higher than about 6° in the morning, + delay | when the sun drops below about 6° in the evening, + delay |
| **Elevation of the sun** | – | when the sun has dropped to the value of the shutter in the afternoon |
| **Light sensor** | when it is brighter than the value, from **Open at the earliest** on | when it is darker than the value, from **Close at the earliest** on |
| **Manual only** | not by schedule, also not with the button "Open" for all devices or an area | not by schedule, also not with the button "Close" for all devices or an area |

Please note:

- **Off** and **Manual only** only turn off the scheduled opening and closing. Sun protection, alarms and the late closing still work. Set **Type of sun protection control** to **Off** and turn off **Close shutters late** if you do not want them. To exclude a shutter completely, turn off **Active**
- **Sunrise**, **Sunset** and **Golden hour** have no earliest or latest time. Use an area for that
- **Elevation of the sun:** the check runs every 5 minutes. If the value is higher than the sun gets on that day, the shutter does not close. In winter this happens quickly: in Berlin the sun only reaches 14° at the end of December
- **Light sensor:** there is no latest time for closing. Use the late closing as a safeguard. The sensor only opens shutters that are closed, once a day
- If a shutter has already reached the position, it does not move. Only its mode changes

### What has priority

From the highest to the lowest priority:

1. **Fire alarm.** Moves to its position, usually open. While it is active, no button closes
2. **Wind and rain alarm.** No button and no automatic moves an affected device. Frost only changes the closing position. For awnings every alarm counts
3. **Open window or door.** While the **lock-out protection** does not allow closing, neither the automatic nor the collective buttons (all or an area) close
4. **Manual operation.** The slider or command for a single device, the remote control, the dashboard and the buttons. A single slider is never blocked for shutters
5. **Pause.** The automatic moves nothing
6. **Manual mode** with the settings **no automatic opening** or **closing**. The late closing still applies
7. **Sleep** and **Entity that locks the closing.** Sleep only prevents opening, the lock only prevents closing
8. **Window.** Drives caused by opening and closing the window, and the ventilation position
9. **Schedule.** Areas, sunrise and sunset, golden hour, elevation, light sensor, intermediate position and late closing. Whichever comes last applies. **Summer**, **Christmas position** and **intermediate position** change whether and where closing goes. The late closing ignores the switch for automatic closing, summer and Christmas
10. **Sun protection.** Only starts from the open position and not in manual mode

A drive that is already decided but still waiting (pause between devices, delay at the window, ventilation position, waiting time of the sun protection) is checked again right before the command. A newer drive, manual operation, an alarm or a pause discards it.

About the buttons:

- They ignore the automatic switches, summer, Christmas, pause, sleep and manual mode. When closing, they respect frost
- The buttons for opening ignore the window. The buttons for closing and for sun protection do not close while a window is open. If **Drive to the position after the window has been closed** is on, the closing is made up for, otherwise it is skipped (with an entry in the log)
- During a wind or rain alarm that is turned on for the device they do not move it. The requested position is approached after the alarm. During a fire alarm opening still works

> **Warning:** the slider of a single device, the remote control and your own commands move the shutter even while a door is open or an alarm is active. Before you close, make sure that nobody is outside on the terrace.

### Times during the day

- The times of the day are calculated at the start, every night at 02:30, and when a holiday or vacation changes
- At 02:30 all devices are also set back: manual mode ends
- If Home Assistant is not running at the time of a drive, this drive is only made up for if [**Make up for missed moves after a restart**](#after-a-restart) is on

### Intermediate position

With **First move to an intermediate position and close later** the shutter closes in two steps. Example: it closes at sunset at 18:00 to 50 %, and at 22:00 completely.

- The time for the second step is **Time to completely close the shutters from the intermediate position**. It applies to all shutters
- If the shutter only closes after this time, it closes completely at once
- If the Christmas position is active, there is no intermediate position

### Late closing

The late closing closes shutters that are still open at a certain time, for example because the light sensor did not react. Turn it on on the page Settings under **Special times**. It is already turned on in every new shutter (**Close shutters late**).

The late closing always closes to **Position when closed**. It also closes shutters with the type **Off** or **Manual only**, and those that should not close in summer or that are in the Christmas position. Turn off **Close shutters late** for them. It respects open windows and alarms.

### Christmas

The switch **Christmas time** turns on at the beginning of the period and off at its end. You can also use it by hand. Your choice then applies until the next beginning or end.

While it is on, all scheduled closings of shutters with **Use a separate position at Christmas time** go to **Position at Christmas time** instead of **Position when closed**. Buttons and the late closing are not affected.

During a frost alarm the **Alarm frost position** also applies at Christmas time. Afterwards the shutter moves to the Christmas position.

## Sun protection

### Types of sun protection

All conditions of a type have to be met at the same time.

| Type | Direction of the sun | Outside temperature | Brightness | Inside temperature |
|---|---|---|---|---|
| **Off** | – | – | – | – |
| **Inside & outside temperature / light sensor** | – | yes | if selected | yes |
| **Only cardinal direction (sun position)** | yes | – | – | – |
| **Inside / outside temperature / light sensor & compass direction** | yes | yes | if selected | yes |
| **Outside temperature / light sensor & compass direction** | yes | yes | if selected | – |
| **Outside temperature / light sensor** | – | yes | if selected | – |
| **Inside temperature** | – | – | – | yes |

- "yes" with a temperature means: **the sensor must be selected**. Without it the sun protection never starts
- "if selected" means: the brightness only counts if a light sensor is selected
- To work with brightness only, select a type with outside temperature, a temperature sensor and a very low setpoint

### Example: living room facing south

| Setting | Value |
|---|---|
| **Type of sun protection control** | Outside temperature / light sensor & compass direction |
| **Position for sun protection** | 30 % |
| **Compass direction of the window** | 180° |
| **Range around the direction (+/-)** | 60° |
| **Setpoint outside temperature** / hysteresis | 23 °C / 5 % |
| **Setpoint of the sun protection light sensor** / hysteresis | 20000 lux / 30 % |
| **End sun protection only after it has been darker for this time** | 20 min |
| **Keep shutter in sun protection** | off |

**Start:** the shutter moves to 30 % when all of this is true:

- the sun is between 120° and 240° (180 − 60 and 180 + 60)
- it is warmer than 23 °C outside
- it is brighter than 20000 lux
- the sun is higher than 10° (**End the sun protection with the height of the sun (elevation)** or the **Lowest elevation of the sun** of the device), and if set not higher than the **Highest elevation of the sun**
- the additional condition is on, if one is selected
- the shutter is completely open and not in manual mode
- the window is closed, or automatic closing is allowed with an open window
- the switch **Automatic sun protection** of the shutter is on

**End:** the shutter opens again as soon as one of these is true:

- the sun has passed 240°
- the outside temperature is below 21.85 °C (23 °C minus 5 %)
- it has been darker than 14000 lux for 20 minutes (20000 lux minus 30 %). If it gets brighter than 20000 lux in between, the time starts again
- the sun is lower than 10° (or lower than the **Lowest elevation of the sun**)
- the sun is higher than the **Highest elevation of the sun**
- the additional condition has turned off

The conditions are checked every 5 minutes and when a sensor changes. A small cloud therefore does not move the shutter.

### Additional conditions

**Entity for an additional condition**

- It must be on for the **start**. If it turns off while the device is in sun protection, the protection ends as with the other conditions (so not with **Keep shutter in sun protection**)
- Changes are evaluated at once
- If it is not available, its last value applies. If it was never known, the condition is ignored

**Lowest and highest elevation of the sun**

- **Lowest:** replaces **End the sun protection with the height of the sun** for this device. Reaching it in the morning never ends anything, in the evening the sun protection ends when the sun drops below it
- **Highest:** when the sun rises above it, the sun protection ends (not with **Keep shutter in sun protection**). When it falls below it again in the afternoon, it can start again

**Waiting time before the start**

- All conditions must be met without interruption for this long. If one is lost, the time starts again
- It is also cancelled by the window (if it counts), closing, the reset at night, manual mode and saving the settings
- The heat protection uses the same waiting time

### Good to know

- **Keep shutter in sun protection** is **on** by default. Then none of the end conditions applies, and the shutter stays in the sun protection until the evening
- The range of the direction cannot go beyond north (0°/360°)
- If the shutter is still closed when the sun protection starts, for example at the weekend, the next automatic opening goes directly to the sun protection position
- A new shutter first has to be moved once by ShutterControl, or a night has to pass. Before that, ShutterControl does not know its position and the sun protection does not start
- If you turn off the switch **Automatic sun protection**, the shutter stays where it is. It does not start and it does not end
- The button for the sun protection moves the shutter regardless of the conditions. The mode is then "Sun protection (manual)". It ends with the next drive, or in the evening when the sun is lower than **End the sun protection with the height of the sun (elevation)** and **Keep shutter in sun protection** is off

### Heat protection

If **Heat protection (completely close the roller shutter in the heat)** is on and it is hotter outside than **Outdoor temperature upper limit for activating thermal protection**, the shutter closes completely.

- The conditions of the sun protection must also be met
- When it cools down again, the shutter does not go back to the sun protection position. It opens when the sun protection ends
- There is no heat protection with the types **Only cardinal direction (sun position)** and **Inside temperature**

## Windows and doors

### Set up a contact

1. Select the contact under **Entity of the window / door contact**
2. Check **State when the window is closed**. The list contains the states of the contact as Home Assistant shows them. The state it has right now is marked with "(current)"
3. If the contact also reports a tilted window, select this state under **State when the window is tilted**

![Settings of the bedroom shutter with a window handle that reports closed, tilted and open](../img/en/shutter-window.png)

| Contact | State when closed | State when tilted |
|---|---|---|
| `binary_sensor` (window, door) | **Closed** (`off`), already selected | not offered, it only has two states |
| Handle sensor with text | for example `closed`, already selected if the sensor lists its states and one of them is `closed` | for example `tilted` |
| Handle sensor with numbers | for example `0`, please select | for example `1` |
| `cover` for a window, for example a roof window | **Closed**, already selected. Closed only means position 0. Every other position means open | not offered |

- If your sensor does not tell which states it has, only the current one is in the list. Close the window and select the state marked with "(current)", or select **Other state** and enter it. Upper and lower case matter
- Every state that is neither "closed" nor "tilted" means "open"
- The state for the closed window is required. **Without it the window is always treated as open**
- If the hint "The selected entity does not have this state" appears, select the state again

**After an update from version 0.3 or older:** existing settings keep working. There is one exception: if you had selected 0, 1 or 2 for a `binary_sensor`, select the state again. These values never matched, so the window was always treated as open.

### Second contact for "tilted"

If a separate sensor reports the tilted window, select it under **Second contact for "tilted"** together with the state that means "tilted" (usually on for a `binary_sensor`). It must not be the same as the first contact.

| First contact | Second contact | ShutterControl sees |
|---|---|---|
| not closed | any | open |
| closed | in the state "tilted" | tilted |
| closed | other state | closed |

- You can also use only the second contact. Then there is "tilted" and "closed"
- If both change within one second, this counts as one change
- If a contact is not available, its last value applies

### Protection against being locked out

**Use automatic control even when the window / door is open (lock-out protection)** defines what the automatic may do while the window is open:

| Selection | Automatic opening | Automatic closing and sun protection |
|---|---|---|
| **Off** | no | no |
| **Only up** | yes | no |
| **Only down** | no | yes |
| **Open and close** | yes | yes |

**Off** or **Only up** are right for a patio door. Please note:

- A **tilted** window counts as closed here. The automatic drives normally
- Wind, rain and fire alarms move the shutter even if the window is open
- The collective buttons for closing and for sun protection are blocked like the automatic. The slider or command for a single device and the remote control are not

### Make up for a drive after closing

With **Drive to the position after the window has been closed** (default) the device makes up for the last blocked drive as soon as the window is closed: a missed closing in the evening as well as a missed opening in the morning. This applies to every setting of **Shutters move when the window / door status changes**. For **Off** a tilted window counts as closed here.

- The switches **Automatic opening** and **Automatic closing** are respected
- While the pause is on, somebody is sleeping (opening only) or an alarm is active, the drive waits, see [Pause, sleep and restart](#pause-sleep-and-restart) and [Alarms](#alarms-1)
- A newer drive, a button or manual operation replaces the remembered drive. If the day has begun and the shutter is open, a closing of the evening before is dropped
- If the option is off, nothing is made up for. If the window has moved the shutter, it still goes back with **Only down** and **Open and close**

### Move the shutter with the window

**Shutters move when the window / door status changes** moves the shutter when somebody opens or closes the window:

| Selection | Window is opened or tilted | Window is closed |
|---|---|---|
| **Off** | nothing | nothing, except for a missed drive |
| **Only up** | moves up to the position for the open or tilted window | stays there |
| **Only down** | nothing | moves to the position that applies at this time |
| **Open and close** | moves up to the position for the open or tilted window | moves back, or to the position that applies by now |

- When opening, the shutter only moves if it is more closed than the position for the window
- If the switch **Automatic opening** of the shutter is off, it does not move up. If **Automatic closing** is off, it does not move back. **Also move when the window changes while the automatic is switched off** changes this
- **Delay when the window is opened** and **Delay when the window is closed** prevent movements if the window is only open for a moment. The window is checked again after the delay

### Ventilation

With **Also use these positions when an automatic closes with an open or tilted window** an automatic closing with a tilted window works like this: the shutter closes completely first, waits, and then moves up to **Position when the window or door is tilted**. The slats are then open a little.

- The waiting time is **Waiting time before the check**, 60 seconds by default
- It works the same way with an open window and **Position when opening the window or door**, if **Use automatic control even when the window / door is open (lock-out protection)** allows closing
- It does not apply to buttons and not during a frost alarm

### Lock the closing

Under **Entity that locks the closing** select something that can be open independently of the window contact of the shutter, for example the garage door through which somebody still comes into the house. While it is on, neither the schedule, elevation and light sensor nor the late closing, intermediate position, closing the window or the end of an alarm closes.

- When it turns off and a closing was due in the meantime (and no opening after it), it is done now
- Opening, sun protection, buttons, manual operation and alarms still work
- A lock (`lock`) counts as on in every state except "locked"
- If the entity is not available, its last value applies. If it was never known, it counts as off
- Awnings do not have the field

### Example: patio door

The shutter should not close while the door is open. If it is closed and somebody opens the door, it should open, and close again afterwards.

| Setting | Value |
|---|---|
| **State when the window is closed** | Closed |
| **Shutters move when the window / door status changes** | Open and close |
| **Use automatic control even when the window / door is open (lock-out protection)** | Only up |
| **Position when opening the window or door** | 100 % |
| **Drive to the position after the window has been closed** | on |
| **Delay when the window is closed** | 30 s |

## Venetian blinds

A venetian blind (device type **Venetian blind**) behaves like a shutter in every respect: positions, window, lock-out protection, alarms, pause, sleep, manual mode, making up for drives and allowed deviation. In addition ShutterControl tilts its slats. Existing devices stay shutters until you change the type, even if their entity has slats.

### Requirement

The slats must be able to move to a position: the tilt of the blind entity itself, or an entity of its own (`cover`, `number` or `input_number`). If an entity can only open or close the slats completely, the blind counts as having no slats. It then drives like a shutter. There is one warning in the log, and the page shows a hint.

### Settings of the slats

Card **Slats** in the tab General. The values are 0 to 100 %, for `number` and `input_number` the range of the entity. Empty: the slats stay as they are.

![Slats card of a venetian blind](../img/en/blind-slats.png)

| Setting | Default | Meaning |
|---|---|---|
| **Slats entity** | empty | Only if the slats have an entity of their own. Empty: slats of the blind entity |
| **Slats after opening** | empty | Also applies if an alarm opens the blind |
| **Slats after closing** | 0 % | Schedule, late closing, intermediate position, Christmas, frost, button for closing |
| **Slats in sun protection** | 50 % | During the sun protection |
| **Slats with an open or tilted window** | empty | Ventilation position and drives by the window |
| **Longest wait for the end of the travel** | 60 s | Only matters if the blind does not report its movement. The time must then be longer than a complete travel |

### How a venetian blind drives

1. It moves to the position first, because a travel changes the slats of most motors
2. The slats are tilted when the blind stands still. If the device still reports a movement at the end of the **Longest wait**, ShutterControl goes on waiting until it stops, at most five times as long. If it does not report any movement, this time decides. If it is then shorter than the travel, the command comes too early
3. A new command replaces the sequence. A stop or manual operation during the travel discards the tilting

The same position with other slats is common: closed in the evening with closed slats, and sun protection with half open slats. Start and end of the sun protection, closing in the evening and the end of an alarm then only tilt the slats.

- Tilting often changes the reported position by a few percent. This does not count as manual operation. The same therefore applies if you move the blind by 10 % or less and the slats turn along. The **Allowed deviation** of new venetian blinds is 3 %
- You can tilt the slats in the dialog of the blind in the overview. This does not start the manual mode and lasts until the next automatic drive
- If Home Assistant restarts during a sequence, ShutterControl still tilts the slats if the blind is at the position and the stored data is at most 15 minutes old

![Dialog of a venetian blind with the slider for the slats](../img/en/blind-dialog.png)

## Awnings

An awning is set up like a shutter. Choose **Awning** as **Device type** in the tab General; if you add an entity with the device class awning, this happens by itself. The type changes the positions and some options at the same time, because the values of a shutter would extend an awning at night or in a storm.

### Retracted and extended

Home Assistant only knows open and closed, and the devices do not agree on what that means for an awning. For most of them 0 % (closed) is retracted and 100 % (open) is extended, for some it is the other way round. Move the awning once in Home Assistant and look at its position, then adjust the positions if necessary:

| Setting | Default | Meaning | Reversed device |
|---|---|---|---|
| **Position when retracted (open)** | 0 % | "Open" retracts the awning: in the morning, with the buttons, at the end of the sun protection | 100 % |
| **Position when closing in the evening** | 0 % | "Close" in the evening, with the buttons and when closing late. Leave the retracted position here, otherwise the awning is outside at night | 100 % |
| **Position when extended for sun protection** (tab Sun protection) | 100 % | Only the sun protection and its buttons extend the awning | e.g. 0 % |
| **Position when opening the window or door** and **Position when the window or door is tilted** | 0 % | Position with an open window, if the awning is to move with the window | 100 % |
| **Position during an alarm** | empty | Position for all alarms. Empty: the retracted position | empty |
| **Waiting time after an alarm** | 15 min | For this time the sun protection does not extend the awning again after an alarm. This spares it in gusty wind | 15 min |

"Open" and "Close" both retract the awning by default. To use an awning, set up the [sun protection](#sun-protection).

### Tilt

If the awning can be tilted, it only travels with the **middle tilt**. Every travel that ShutterControl starts – schedule, sun protection, window, alarm, buttons, slider in the overview – has the same steps:

1. Tilt into the middle position. If it is reported already, the awning starts at once
2. Wait until the device reports the middle position
3. Travel to the position and wait until the awning has stopped there
4. Tilt to the value for the situation

If only the tilt is different, the awning does not travel. A new command replaces the old one immediately: during a wind alarm the awning does not extend first.

| Setting | Default | Meaning |
|---|---|---|
| **Entity for the tilt** | empty | Only if the tilt has an entity of its own (cover, number or input_number). Empty: the tilt of the awning entity, if it has one |
| **Middle tilt** | 50 % | The only tilt the awning travels with |
| **Tilt when retracted (after opening)** | empty | Empty: middle tilt |
| **Tilt after closing in the evening** | empty | Empty: middle tilt |
| **Tilt in sun protection** | empty | Empty: middle tilt. Values on both sides of the middle are possible |
| **Maximum time for tilting** | 30 s | Longest time to wait for the middle position. If the device does not report its tilt, this time passes before each travel. The same applies to number and input_number, because they only show the requested value |
| **Maximum time for a complete travel** | 120 s | If the device does not report its position, this time passes before the awning is tilted. If it has not arrived after this time, the tilt stays in the middle |

If the entity can only be tilted completely and not to a position, ShutterControl cannot set the middle. The awning then only travels if its tilt is in the middle already; only wind, rain and fire retract it in any case. If such an entity does not report its tilt at all, ShutterControl cannot check the middle.

With an entity number or input_number the values have the range and the unit of this entity, e.g. -45 to 45.

During an alarm, with an open window and after a travel with the slider the awning has the middle tilt. In the overview you can tilt the awning in the dialog of the awning (tap on its name). While it travels, the tilt follows at the end. Tilting does not start the manual mode, and the automatic keeps your tilt until the next travel.

**If the tilt does not reach the middle position**, ShutterControl tries it a second time. After that:

- **Normal travels are skipped** and there is a warning in the log. The awning stays where it is, the automatic tries it again on the next occasion
- **Wind, rain and fire alarms retract the awning nevertheless**, with a warning in the log. An extended awning in a storm is the greater danger. This takes up to two times the **maximum time for tilting**, so do not set it longer than necessary
- **The frost alarm does not force anything**, because the awning can be frozen

> **Important:** ShutterControl can only take care of the middle tilt for its own travels. If you move the awning with a remote control, with the app of the manufacturer, with the more-info dialog of Home Assistant or with an automation of your own, the device moves as it is. Use the slider in the overview instead.

### Alarms and other differences

- **All alarms retract the awning** to its **Position during an alarm**. The alarm positions on the page Settings only apply to shutters. The alarms for wind, rain and frost are turned on when you choose the type, but you still have to select their entities on the page [Settings](#alarms)
- **The awning stays retracted when the alarm ends.** It is extended again by the sun protection, if its conditions are still met after the **Waiting time after an alarm**, or by you at any time. If the **Position during an alarm** is not the retracted position, the sun protection starts again after the next opening. After a fire alarm the automatic pauses like for a shutter, see [Alarms](#alarms-1)
- **During an alarm nothing extends the awning**, no button and no slider either. If the command to retract gets lost, it is repeated. An alarm that is active when Home Assistant starts retracts the awning, too
- If the entity is not available during a wind, rain or fire alarm, the awning is retracted as soon as it is available again
- **Stop** in the overview also ends the rest of the steps. If Home Assistant restarts or you save settings during a travel, the awning keeps the middle tilt until the next travel. During an alarm the awning is retracted again after five minutes at the latest
- The sun protection of a newly added awning starts after the first opening. Press "Open" once in the overview if it should work immediately
- After closing in the evening the sun protection does not extend the awning until it is opened again in the morning
- Heat protection, the position at Christmas time, **Do not close shutters in summer**, the ventilation position and the intermediate position are not available for awnings: they would leave the awning extended or make no sense for it
- **Keep the awning extended until it closes** is off by default. If you turn it on, the awning stays extended until it is closed

> **Warning:** ShutterControl does not replace a wind sensor on the awning itself. If Home Assistant, the network or the sensor fails, the awning is not retracted.

## Holidays, school holidays and vacation

On public holidays, in the vacation and in the school holidays the times of the weekend apply. The evening depends on the **next** day: if you can sleep in tomorrow, the times of the weekend already apply when closing today.

| Day | Opening | Closing |
|---|---|---|
| Monday to Thursday | Working week | Working week |
| Friday | Working week | Weekend |
| Saturday | Weekend | Weekend |
| Sunday | Weekend | Working week |
| Day before a public holiday | as usual on this day | Weekend |
| Public holiday | Weekend | depends on the next day |
| Vacation switch is on | Weekend | Weekend |
| **Saturday is working week**: Friday | Working week | Working week |
| **Saturday is working week**: Saturday | Working week | Weekend |

This only matters for areas. Sunrise, sunset, golden hour, elevation and light sensor are the same every day.

### Public holidays

| Source | What to do |
|---|---|
| Calendar, for example from the Holiday integration | Select the calendar for today. Tomorrow is read from the same calendar |
| Workday integration | Select its `binary_sensor` and turn on **The entity is a workday sensor (on = working day)**. Tomorrow is asked for automatically |
| Other entity with on / off | Select it for today. For the evening before, a second entity for tomorrow is needed |

With a calendar every event of the day counts. Use a calendar that only contains public holidays. The entities are read every hour and when they change.

### School holidays

Turn on **Use an entity for school holidays (e.g. a calendar)** and select a calendar with the school holidays, or use the switch **School holidays**. In addition, **Use school holidays** must be on in the area.

### Vacation

Turn on the switch **Holiday** on the page Overview. All areas then use the times of the weekend. To do this automatically, select an entity under **Entity for setting the vacation**, for example an `input_boolean` or a calendar.

## Alarms

An alarm needs three things:

1. An entity with on / off on the page Settings under **Alarms**
2. The position for this alarm. For an awning you set it in its own settings
3. The switch for this alarm in every device that should react

If your weather station only reports a wind speed, create a helper of the type **Threshold Sensor** under **Settings** > **Devices & services** > **Helpers** and select it here. A wind speed itself is not suitable as an alarm.

| Alarm | At the start | At the end |
|---|---|---|
| Wind 1, wind 2, rain | Moves to the position of the alarm, even with an open window or in manual mode | Moves to the position that applies by now |
| Frost | Moves a completely closed shutter with a closed window to the frost position, so that it does not freeze to the sill. Closings during the frost also only go to this position | Closes completely or to the Christmas position if it should be closed |
| Fire | Moves to the position of the alarm. Has priority over all other alarms and automatic drives | **Stays there.** The automatic of the shutter pauses until you use a button or move it by hand, or until 02:30 |

- An alarm reacts when the entity **changes**
- If wind and rain are active together, the alarm that started last applies. If one of them ends, the shutter moves to the position of the one that is still active
- Automatic drives and buttons during an alarm are not lost. At the end the shutter moves to what was decided last. Exceptions: after a fire alarm only a button that you pressed during the alarm is made up for, and opening with the light sensor follows with the next brightness value
- If a window opens or closes during a wind, rain or fire alarm, the shutter stays at the position of the alarm. The window is taken into account when it ends
- If the window is still open when a wind or rain alarm ends, the shutter moves to **Position when opening the window or door** and makes up for the rest when the window is closed. If **Drive to the position after the window has been closed** is off, it stays at the position of the alarm until the next drive
- An alarm only moves shutters for which it is turned on
- During a fire alarm no button closes a shutter or moves it to the sun protection. This applies to all shutters, even if the fire alarm is not turned on for them. Shutters with the fire alarm turned on make up for the button after the alarm. You can still use the slider of a single shutter

> **Warning:** ShutterControl is not a safety system. Do not rely on it alone for fire protection or for the protection of awnings against wind.

## Manual mode

If a shutter is moved by the wall switch, the remote control, the app or the slider, ShutterControl notices that its position is different from the expected one. The shutter is then in **manual mode**.

| In manual mode | |
|---|---|
| Sun protection | paused, it neither starts nor ends |
| Scheduled opening and closing | continue, except with **No automatic opening** or **closing in manual mode** |
| Late closing, window, alarms | continue |

Manual mode ends

- with the next automatic drive
- with every button of ShutterControl for this shutter
- at 02:30 at night
- after the time of **End manual mode after**, if set

### Stopping the automatic in manual mode

With **No automatic opening** or **closing** the drives of the schedule (also light sensor, elevation, golden hour, intermediate position) do not take place while the device is in manual mode. The late closing, drives by the window and alarms still apply.

### Ending the manual mode

If **End manual mode after** is greater than 0, it ends this long after the last movement by hand. The device then moves to the position that applies now, including the sun protection. If that is not known, it stays, but the automatic works again. The time keeps running over a restart. The reset at 02:30 stays. A device that drives automatically in one direction only (the other one **Off** or **Manual only**) only moves if the schedule wanted something in the meantime.

Please note:

- If you open a shutter completely by hand in the morning, before the automatic does, it does not go into manual mode. The sun protection remains possible
- A deviation within the **Allowed deviation of the position** after an own drive does not count as manual
- With **Blocking the Manu mode for known positions** a drive to exactly the open, closed or sun protection position does not count as manual
- The button **Automatic mode** for all devices ends manual mode. **Attention:** a shutter that is neither open nor closed nor in the sun protection position is opened by it
- If you want to stop a shutter from being moved by the schedule, turn off its switches **Automatic opening** and **Automatic closing**

## Pause, sleep and restart

### Pause

A pause stops the automatic without turning anything off. It applies as soon as one of these is on:

| Way | Applies to |
|---|---|
| Switch **Pause** of the device ShutterControl (also on the Overview) | all devices |
| **Entity for the pause** on the page Settings | all devices |
| Switch **Pause** of the device (also in its dialog) | this device |
| **Entity for the pause** in the settings of the device | this device |

- During the pause neither the schedule nor the late closing, light sensor, elevation, sun protection, window, ventilation position or making up moves the device. Waiting drives are discarded
- Alarms still move it, and at their end it returns to the position before the alarm
- Buttons, panel and remote control work
- At the end of the pause nothing happens until the next drive without **Make up for missed moves after the pause**. Only the sun protection starts and ends normally again. With the option every device for which a drive was missed moves to the position that applies now. A device that you moved yourself during the pause stays

### Sleep

Select **Entity for "somebody is sleeping"** in a device, for example a sleep mode. While it is on, neither the schedule nor the light sensor, the end of the sun protection, closing the window or making up opens. Closing, alarms, buttons and opening the window work.

- When it turns off and an opening was due in the meantime (and no closing after it), it is done now, with sun protection to its position. Getting up before the opening time does nothing
- If the entity is not available, its last value applies. If it was never known, it counts as off
- Awnings do not have the field: opening retracts them

### After a restart

With **Make up for missed moves after a restart**, ShutterControl makes up for the **last** missed drive of every device after a restart of Home Assistant, a reload or saving the settings, also one that had not had its turn yet because of the pauses between devices. This applies to areas, sunrise, sunset, golden hour, late closing, the intermediate position and **Open at the latest** of the light sensor. An alarm that ended in the meantime is taken into account too.

- **Closings by elevation of the sun or by light sensor are not made up for**
- ShutterControl waits up to 5 minutes until shutter, window and alarms have values
- If somebody has moved the device in the meantime, it stays and counts as manual
- Pause, sleep, window, alarms and **Open only if the last move was this long ago** are respected
- If nothing was missed, nothing is sent. An executed drive is never repeated

## Entities

ShutterControl creates the device **ShutterControl** and one device for each shutter and each awning. The ids are created from the names in the language of Home Assistant. The ids here are from an English system. You find yours under **Settings** > **Devices & services** > **ShutterControl**. Since version 0.7.1 the buttons have shorter names. If ShutterControl was set up before, they keep their old ids, for example `button.shuttercontrol_open_all_shutters`.

### Device ShutterControl

| Entity | Example of an id | Meaning |
|---|---|---|
| Pause | `switch.shuttercontrol_pause` | Stops the automatic of all devices, see [Pause](#pause) |
| Holiday | `switch.shuttercontrol_holiday` | Vacation, see [Holidays](#holidays-school-holidays-and-vacation) |
| School holidays | `switch.shuttercontrol_school_holidays` | School holidays |
| Christmas mode | `switch.shuttercontrol_christmas_mode` | The switch **Christmas time** of the overview |
| Automatic mode of an area | `switch.shuttercontrol_automatic_mode_living_area` | The switch **Automatic** of the area |
| Open all / Close all | `button.shuttercontrol_open_all` `button.shuttercontrol_close_all` | Drives all devices, except those with **Manual only** |
| Open / close an area, for example "Open living area" | `button.shuttercontrol_open_living_area` `button.shuttercontrol_close_living_area` | Drives the devices of the area |
| Sun protection for all / of an area | `button.shuttercontrol_sun_protection_for_all` `button.shuttercontrol_sun_protection_living_area` | Moves to the sun protection position |
| Set all to automatic mode | `button.shuttercontrol_set_all_to_automatic_mode` | Ends manual mode, see [Manual mode](#manual-mode) |
| Up time / down time of an area | `sensor.shuttercontrol_up_time_living_area` `sensor.shuttercontrol_down_time_living_area` | Times of today, for example `06:30` |
| Sunrise, sunset | `sensor.shuttercontrol_sunrise` `sensor.shuttercontrol_sunset` | Times of today without delay |
| Golden hour, end of golden hour | `sensor.shuttercontrol_golden_hour` `sensor.shuttercontrol_end_of_golden_hour` | Evening and morning |
| Current sun elevation / azimuth | `sensor.shuttercontrol_current_sun_elevation` `sensor.shuttercontrol_current_sun_azimuth` | In degrees, every 5 minutes |
| Christmas period active | `binary_sensor.shuttercontrol_christmas_period_active` | Today is within the configured period |

The ids of an own area contain its name, for example `button.shuttercontrol_open_office`.

### Device of a shutter, venetian blind or awning

| Entity | Example of an id | Meaning |
|---|---|---|
| Automatic up | `switch.kitchen_automatic_up` | Allows the automatic opening |
| Automatic down | `switch.kitchen_automatic_down` | Allows the automatic closing, except for the late closing |
| Automatic sun protection | `switch.kitchen_automatic_sun_protection` | Allows the sun protection |
| Pause | `switch.kitchen_pause` | Stops the automatic of this device, but not the alarms |
| Last automatic action | `sensor.kitchen_last_automatic_action` | Mode of the shutter, see the next table. The attribute **Reason** tells the [reason of the last movement](#reason-of-a-movement-event-and-logbook) |
| Current position | `sensor.kitchen_current_position` | Position in % as ShutterControl sees it |

### States of "Last automatic action"

| State | Shown as | Meaning |
|---|---|---|
| `none` | No action | No drive since 02:30 |
| `up` | Open | Opened |
| `down` | Closed | Closed |
| `middle` | Intermediate position | First step of closing |
| `Xmas` | Christmas level | Closed to the Christmas position |
| `sunProtect` | Sun protection | Sun protection by the automatic |
| `manu_sunProtect` | Sun protection (manual) | Sun protection by a button |
| `OpenInSunProtect` | Open during sun protection | The next automatic opening goes to the sun protection position |
| `Manu_Mode` | Manual mode | Moved by hand |
| `triggered` | Window/door open | Moved because of the window |
| `wind1` `wind2` `rain` `frost` `fire` | Name of the alarm | Moved because of an alarm |

### Which entities can be selected

| Setting | Suitable entities |
|---|---|
| Shutter, venetian blind, awning | `cover`, `number`, `input_number`. A `cover` uses positions from 0 (closed) to 100 (open). A `number` may use other values, for example 0 to 255 |
| Window contact | An entity with fixed states: `binary_sensor`, a handle sensor, `input_select`, `select`, `input_boolean`, `switch`, or a `cover` for a window or door. Numbers are compared as numbers (`0` and `0.0` are the same), texts exactly as they are |
| Slats | `cover` with a tilt that can be set (or its position), `number` or `input_number` |
| Alarms, vacation, automatic of an area, pause, sleep, lock of the closing (also `lock`), additional condition | Only entities with the states on / off: `binary_sensor`, `input_boolean`, `switch`, `calendar` or `schedule` |
| Temperature, brightness | Any entity with a number as its state |
| Public holidays, school holidays | `calendar` or an entity with the states on / off |

The list first shows suitable entities only. **Show all entities** shows the others as well. If the selected entity does not report the right kind of value, a hint appears below the field.

Entities with other states, for example a `person` (`home` / `not_home`) or a sensor with a wind speed, do not work reliably as an on / off entity. Create a helper under **Settings** > **Devices & services** > **Helpers** and select it instead:

| You have | Helper |
|---|---|
| A number, for example wind speed or rain | **Threshold Sensor**: on above or below a limit |
| A person or a text | **Template** > **Binary sensor** with a template such as `{{ is_state('person.anna', 'home') }}` |

If an entity is not available, its last state still applies. After a restart only real changes cause a drive.

## Reason of a movement, event and logbook

For every drive that ShutterControl sends it fires the event `shuttercontrol_moved`. The event means that the command was sent, not that the device has arrived. If ShutterControl only tilts the slats, there is an event too.

| Field | Meaning |
|---|---|
| `entity_id` | Entity of the device |
| `name` | Name in ShutterControl |
| `device_id` | Device in Home Assistant, if known |
| `position` | Requested position |
| `tilt` | Slats or tilt, only if there is one |
| `reason` | Reason, see below |
| `action` | Mode, for example `up` or `sunProtect` |

| `reason` | Meaning |
|---|---|
| `schedule` | Schedule (area, sunrise, sunset, golden hour) |
| `light_sensor` / `elevation` | Light sensor / elevation of the sun |
| `intermediate_position` / `late_closing` | End of the intermediate position / late closing |
| `sun_protection_start` / `sun_protection_end` / `heat_protection` | Sun protection and heat protection |
| `window_open` / `window_closed` / `ventilation` | Window and ventilation position |
| `alarm_wind` / `alarm_rain` / `alarm_frost` / `alarm_fire` / `alarm_end` | Alarms |
| `button` / `panel` | Button / slider in the panel |
| `catch_up` / `pause_end` / `sleep_end` / `lock_end` / `manual_end` | Made up / end of pause, sleep, lock of the closing, manual mode |

The sensor **Last automatic action** shows the same reason in the attribute **Reason**, there also `manual` (moved by hand).

With **Write moves to the logbook** (page Settings) the logbook shows for every device why it moved, for example "moves to 0 % (Schedule)". The texts exist in English and German, other languages get English.

## Examples for automations and dashboards

Replace the ids with your own ones.

### Close the living area when the TV is turned on

```yaml
alias: Close the living area for the TV
triggers:
  - trigger: state
    entity_id: media_player.tv
    from: "off"
    to: "on"
conditions:
  - condition: sun
    after: sunset
actions:
  - action: button.press
    target:
      entity_id: button.shuttercontrol_close_living_area
mode: single
```

### Message when a shutter reacts to a wind or rain alarm

```yaml
alias: Message on a weather alarm
triggers:
  - trigger: state
    entity_id:
      - sensor.kitchen_last_automatic_action
      - sensor.living_room_last_automatic_action
    to:
      - wind1
      - wind2
      - rain
actions:
  - action: persistent_notification.create
    data:
      title: Shutters
      message: "{{ trigger.to_state.name }}: {{ trigger.to_state.state }}"
mode: queued
```

### No sun protection while a room is used for video calls

The shutter stays in its position while the switch is off. The button opens the whole area first.

```yaml
alias: No sun protection during video calls
triggers:
  - trigger: state
    entity_id: input_boolean.video_call
    to:
      - "on"
      - "off"
actions:
  - if:
      - condition: state
        entity_id: input_boolean.video_call
        state: "on"
    then:
      - action: switch.turn_off
        target:
          entity_id: switch.office_automatic_sun_protection
      - action: button.press
        target:
          entity_id: button.shuttercontrol_open_office
    else:
      - action: switch.turn_on
        target:
          entity_id: switch.office_automatic_sun_protection
mode: single
```

### Dashboard

Add a card, select **Manual** and paste this code:

```yaml
type: vertical-stack
cards:
  - type: tile
    entity: cover.kitchen
    name: Kitchen
    features:
      - type: cover-open-close
      - type: cover-position
  - type: entities
    title: Shutters
    show_header_toggle: false
    entities:
      - entity: switch.shuttercontrol_holiday
      - entity: switch.shuttercontrol_automatic_mode_living_area
      - entity: sensor.shuttercontrol_up_time_living_area
      - entity: sensor.shuttercontrol_down_time_living_area
      - entity: sensor.kitchen_last_automatic_action
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.shuttercontrol_open_all
        name: Open
        icon: mdi:window-shutter-open
        tap_action:
          action: perform-action
          perform_action: button.press
          target:
            entity_id: button.shuttercontrol_open_all
      - type: button
        entity: button.shuttercontrol_close_all
        name: Close
        icon: mdi:window-shutter
        tap_action:
          action: perform-action
          perform_action: button.press
          target:
            entity_id: button.shuttercontrol_close_all
```

## Export, import and backup

**Backup:** the configuration is part of every backup of Home Assistant. In addition, you can export it to a file.

**Export:** select **Export configuration** in the three-dots menu. The configuration is shown as JSON. You can copy it or download it as `shuttercontrol-YYYY-MM-DD.json`. Changes that are not saved yet are included.

**Import:** you can only import files that were created with **Export configuration**, also from an older version.

1. Select **Import configuration** in the three-dots menu
2. Select the file or paste its content, and select **Import**
3. The imported configuration replaces the one that is shown. Nothing is saved yet
4. If an entity no longer exists, for example because you moved to a new system, a message names the fields. Select an existing entity there
5. Check everything and select **Save**. To cancel, discard the changes

## Troubleshooting and FAQ

### A shutter does not move

Check in this order:

1. Does the shutter move if you operate its entity directly in Home Assistant? If not, the problem is not ShutterControl
2. Is the shutter **Active**, and are the changes saved?
3. Are the switches **Automatic opening**, **Automatic closing** and **Automatic sun protection** on? Select the name of the shutter on the page Overview
4. Is an area with the addition **(automatic)** selected? Then the switch **Automatic** of the area must be on
5. Is there a window contact, and is **State when the window is closed** right? With a wrong state the window is always open for ShutterControl
6. Do the times of the area on the page Overview match your expectations? Keep in mind that closing on Friday uses the times of the weekend
7. Is it summer and **Do not close shutters in summer** on?
8. Was the shutter moved shortly before? See **Open only if the last move was this long ago**
9. Is a fire alarm active, or was one active today?
10. Is a [pause](#pause) active, is somebody sleeping according to the entity (opening only), is the [closing locked](#lock-the-closing), or is the device in manual mode with **no automatic opening** or **closing**?

### The sun protection does not start

- Is a sensor selected for every temperature the type needs?
- Is the shutter completely open, exactly at **Position when open**? If it reports 99 instead of 100, use **Rounding up or down the current positions**
- Is it in manual mode? This is shown on the page Overview
- Is an additional condition off, the sun higher than the **Highest elevation of the sun**, or the **Waiting time before the start** not over yet?
- Compare the azimuth and the elevation with the range of the shutter and with **End the sun protection with the height of the sun (elevation)**. You see both on the page Overview when you select the line of the day
- Is the setpoint in the unit of the sensor? 23 is far too low for a sensor in °F
- Is the shutter new? Move it once with a button of ShutterControl

### The sun protection does not end

Turn off **Keep shutter in sun protection**. It is on by default.

### The shutter goes into manual mode although nobody moved it

The shutter reports a different position than the one ShutterControl requested.

- **It stops next to the target**, for example at 27 instead of 30: increase the **Allowed deviation of the position** of the device, or set **Rounding up or down the current positions** to 5 or 10. With rounding, use positions that can be divided by this number
- **It reports its position late or in steps:** turn on **Check the position after a drive** and set a waiting time that is longer than a complete drive

While a `cover` reports `opening` or `closing`, ShutterControl waits until it stops, at most 180 seconds. A shutter that takes longer goes into manual mode. The same happens if a device does not report the movement and stays at the same intermediate position for more than 10 seconds.

### My shutter has no position, only open and closed

It can still be used. ShutterControl moves it to the nearest end: positions from 50 % on open it, lower ones close it. A sun protection position of 30 % therefore closes it completely.

### Open and closed are swapped

Set **Position when open** to 0 and **Position when closed** to 100. Adjust the positions for sun protection, window, Christmas and intermediate position as well. The positions of the alarms apply to all shutters and cannot be swapped for a single one. If your device has a setting to swap the direction, that is the better way.

### The shutters do not all drive at the same time

This is intended, because many motors at once are a high load. The time in between is **Pause between the individual devices**. It exists in every area and on the page Settings. All buttons and the late closing use the value of the living area.

### The page is missing in the sidebar

The page is only visible for administrators. If it is missing for them as well, check under **Settings** > **Devices & services** whether ShutterControl is set up and running. Reload the page in the browser after an update.

### Debug log

Go to **Settings** > **Devices & services** > **ShutterControl** and select **Enable debug logging** in the three-dots menu. When you disable it again, the log is downloaded.

For a longer time, add this to `configuration.yaml` and restart Home Assistant:

```yaml
logger:
  default: warning
  logs:
    custom_components.shuttercontrol: debug
```

The log is under **Settings** > **System** > **Logs**. It contains the drives and the reason for them.

## Help

Report errors and ideas under [Issues on GitHub](https://github.com/simatec/ha-shuttercontrol/issues). Please include:

- the version of ShutterControl and of Home Assistant
- what you expected and what happened, with the time
- the debug log of this time
- the exported configuration. Remove your latitude and longitude from it first
