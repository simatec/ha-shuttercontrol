'use strict';
/** node make_defaults.js > ../defaults.json - default configuration used by both sides, taken from the original */
const fs = require('node:fs');
const path = require('node:path');
const pack = JSON.parse(fs.readFileSync(path.join(process.env.SHUTTERCONTROL_SRC, 'io-package.json'), 'utf8'));
// the example entries of the original (example shutter and trigger ids) are removed
const native = { ...pack.native, events: [], triggerAutoLiving: '', triggerAutoSleep: '', triggerAutoChildren: '' };
const states = {};
for (const o of pack.instanceObjects) {
    if (o.type === 'state' && o.common.def !== undefined) {
        states[o._id] = o.common.def;
    }
}
// a new shutter as the admin page creates it (getNewShutter() of src-admin/src/Components/shutterDefaults.ts)
const row = {
    enabled: true, shutterName: '', name: '', triggerID: '', triggerState: 'none', triggerStateTilted: 'none',
    typeUp: 'sunrise', typeDown: 'sunset', heightUp: '100', heightDown: '0', triggerDrive: '100',
    triggerDriveTildet: '50', triggerChange: 'off', elevation: '8', type: 'in- & outside temperature and direction',
    heightDownSun: '30', direction: '120', directionRange: '50', tempInside: '23', tempSensor: '',
    outsideTempSensor: '', tempOutside: '23', lightSensor: '', valueLight: '15', autoDrive: 'off',
    hysteresisOutside: '5', hysteresisInside: '5', hysteresisLight: '5', XmasLevel: '0', betweenPositionLevel: '50',
    trigDelyUp: '0', trigDelyDown: '0', sunProtectEndDely: '0', tempHeatProtection: '30', LateDown: true,
    inSummerNotDown: false, KeepSunProtect: true, heatProtection: false, driveAfterClose: true, useXmasLevel: true,
    betweenPosition: false, useOpenWindowLevel: false, enableAlarmWind1: false, enableAlarmWind2: false,
    enableAlarmRain: false, enableAlarmFrost: false, enableAlarmFire: false, ignoreTriggerAutoState: false,
    lightValueDown: '', lightValueUp: '',
};
for (const field of ['currentAction', 'currentHeight', 'oldHeight', 'firstCompleteUp', 'triggerHeight', 'triggerAction',
    'sunProtectEndtimerid', 'alarmTriggerAction', 'alarmTriggerLevel', 'lastAutoAction']) {
    row[field] = '';
}
process.stdout.write(`${JSON.stringify({ native, row, states }, null, 1)}\n`);
