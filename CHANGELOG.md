## Changelog
### 1.0.1 (2026-12-30)
* (simatec) ShutterControl is officially listed in the Marketplace: links to open it in the Marketplace and in HACS
* (simatec) documentation: installation, updates and removal with the Marketplace and HACS

### 1.0.0 (2026-12-29)
* (simatec) devices that drive by light sensor, elevation, sunrise or not at all can be assigned to an area: overview and buttons of the area
* (simatec) areas without drive times, e.g. for an awning that only does the sun protection: new type of the automatic "Only sun protection"

### 0.9.1 (2026-12-29)
* (simatec) devices have a permanent id: after changing the name or the entity all entities, their history and the switches stay, existing installations are converted
* (simatec) full license text of SunCalc

### 0.9.0 (2026-12-29)
* (simatec) entity that locks the closing, e.g. a garage door or a door lock, the closing is made up for afterwards
* (simatec) lists, menus and dialogs are opaque with themes that have translucent cards
* (simatec) the name of a new device contains its area, the list of the entities shows and finds it too
* (simatec) clearer name and help for moving at the window while the automatic is switched off

### 0.8.0 (2026-12-28)
* (simatec) venetian blinds as device type, their slats are tilted for closing, sun protection and windows
* (simatec) sun protection with an additional condition, lowest and highest elevation and a waiting time before the start
* (simatec) earliest closing for areas, latest opening with the light sensor, never move up when closing
* (simatec) allowed deviation of the reported position, it is not taken as manual operation
* (simatec) pause by switches and entities, sleep, second window contact for tilted
* (simatec) manual mode can block the schedule and ends after a set time
* (simatec) missed drives can be made up for after a pause or a restart
* (simatec) reason of every movement as event, sensor attribute and logbook entry
* (simatec) waiting drives no longer override alarms, buttons or manual operation
* (simatec) windows no longer move shutters away from the position of an alarm
* (simatec) buttons respect open windows and wind and rain alarms
* (simatec) a missed morning opening is made up for after closing the window
* (simatec) after an alarm the shutter moves to the latest decision
* (simatec) a new shutter that was never moved returns to its position after the first alarm
* (simatec) a closing that waits for the window is also carried out if the window only opens the shutter

### 0.7.1 (2026-12-28)
* (simatec) neutral texts for everything that applies to shutters and awnings, the page "Shutters" is now called "Devices"
* (simatec) own texts for awnings in the settings, in the assistant and in the overview
* (simatec) shorter names of the buttons in Home Assistant, the ids of existing entities stay the same

### 0.7.0 (2026-12-28)
* (simatec) awnings as device type, existing awnings can be changed in the settings of the shutter
* (simatec) tilt of awnings, they only travel with the middle tilt
* (simatec) awnings are retracted by all alarms and stay retracted afterwards
* (simatec) adjustable waiting time of the sun protection after an alarm for awnings
* (simatec) assistant for the setup of awnings

### 0.6.0 (2026-12-27)
* (simatec) assistant for the setup of a shutter
* (simatec) color of the buttons under the mouse pointer corrected

### 0.5.2 (2026-12-26)
* (simatec) descriptions for the arrows and all other parts of the line of the day
* (simatec) list with the course of the day

### 0.5.1 (2026-12-26)
* (simatec) the overview only shows areas that have shutters
* (simatec) layout of the overview with only one area corrected

### 0.5.0 (2026-12-26)
* (simatec) own icons for the areas

### 0.4.0 (2026-12-26)
* (simatec) new design of the overview
* (simatec) states of Home Assistant for window contacts, existing settings keep working
* (simatec) units of the selected sensors for temperature and light
* (simatec) hints for unsuitable entities
* (simatec) error fixed when saving the general settings with a switch for public holidays
* (simatec) no button closes the shutters during a fire alarm
* (simatec) frost position also applies at christmas time
* (simatec) alarms only move shutters for which they are enabled
* (simatec) opening at the end of the golden hour is made up for after an alarm
* (simatec) import only for backups of the integration
* (simatec) documentation in English and German

### 0.3.0 (2026-12-26)
* (simatec) new design of the sidebar panel in the style of Home Assistant
* (simatec) title in the sidebar translated

### 0.2.0 (2026-12-26)
* (simatec) base areas can be renamed and own areas can be added

### 0.1.0 (2026-12-25)
* (simatec) first version
