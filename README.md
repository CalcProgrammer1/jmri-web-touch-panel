# JMRI Web Touch Panel

A self-contained, touch-friendly web throttle and interactive track layout panel hosted directly by JMRI's built-in Web Server.

## Features
- **Interactive SVG Layout:** Auto-discovers your Layout Editor XML panel and renders tracks, turnouts, and turntables with multi-touch pinch-to-zoom and drag-to-pan.
- **Live Turnout, Light & Switchboard Control:** Color-coded turnout pills (`Closed` = green, `Thrown` = red) and layout lights synced in real time via JMRI's JSON WebSocket, plus pop-out Switchboard overlays and an All Turnouts list.
- **Multi-Throttle Touch Docking:** Dock multiple vertical touch throttles onto the left and/or right edges of the screen with `Fwd`/`Rev`/`Stop`, global emergency stop (`E-STOP`), track power toggle, and dynamic function buttons (`F0`–`F28`) loaded from your JMRI Roster.
- **Consist Management:** Create and manage multi-unit (MU) consists directly from the touch panel, synced with JMRI's Consist Tool (`consist.xml`) and Engine Driver RC+ consists.
- **Fast Clock Viewer:** Displays JMRI's live layout fast clock directly in the interface, keeping operating sessions synchronized across all connected touch panels.
- **Universal DCC Bridge & LocoNet Throttle Sync:** Requires `WebTouchPanelBridge.py` for core layout integration, including system-wide `E-STOP` broadcasts (LocoNet `OPC_IDLE` and NMRA DCC broadcast packets for DCC-EX and other command stations), live track power state synchronization, consist management, and real-time speed/direction mirroring from physical Digitrax/LocoNet throttles.

## Screenshots

<img src="Screenshots/Throttles.png" alt="Throttle" width="100%">

| Lights | Roster | Switchboard | Turnouts |
| --- | --- | --- | --- |
| <img src="Screenshots/Lights.png" alt="Lights" width="200"> | <img src="Screenshots/Roster.png" alt="Roster" width="200"> | <img src="Screenshots/Switchboard.png" alt="Switchboard" width="200"> | <img src="Screenshots/Turnouts.png" alt="Turnouts" width="200"> |

## Installation
1. Locate your JMRI **User Files Location** (in JMRI: **Help → File Locations → Open User Files Location**).
2. Copy the `jmri-web-touch-panel` folder into that directory.
3. In JMRI, go to **Edit → Preferences → Start Up** and add both required actions:
   - **Perform Action → Start JMRI Web Server**
   - **Run script... → `preference:jmri-web-touch-panel/WebTouchPanelBridge.py`** *(Required for E-STOP, consist management, power state sync, and LocoNet physical throttle mirroring)*
4. Restart JMRI and open `http://<jmri-host-ip>:12080/prefs/jmri-web-touch-panel/index.html` on any phone, tablet, or PC.

### Optional URL Parameters
- `?panel=MyLayout.xml` — Load a specific panel XML file if you have multiple panel files in your profile directory.
