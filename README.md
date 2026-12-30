# JMRI Web Touch Panel

A self-contained, touch-friendly web throttle and interactive track layout panel hosted directly by JMRI's built-in Web Server.

## Features
- **Interactive SVG Layout:** Auto-discovers your Layout Editor XML panel and renders tracks, turnouts, and turntables with multi-touch pinch-to-zoom and drag-to-pan.
- **Live Turnout & Switchboard Control:** Color-coded turnout pills (`Closed` = green, `Thrown` = red) synced in real time via JMRI's JSON WebSocket, plus pop-out Switchboard overlays and an All Turnouts list.
- **Multi-Throttle Touch Docking:** Dock multiple vertical touch throttles onto the left and/or right edges of the screen with `Fwd`/`Rev`/`Stop`, emergency stop (`E-STOP`), track power toggle, and dynamic function buttons (`F0`–`F28`) loaded from your JMRI Roster.
- **Physical LocoNet Throttle Sync (Optional):** Includes `SlotBridge.py` to mirror speed and direction changes from Digitrax handheld cabs in real time.

## Screenshots

<img src="Screenshots/Throttles.png" alt="Throttle" width="100%">

| Lights | Roster | Switchboard | Turnouts |
| --- | --- | --- | --- |
| <img src="Screenshots/Lights.png" alt="Lights" width="200"> | <img src="Screenshots/Roster.png" alt="Roster" width="200"> | <img src="Screenshots/Switchboard.png" alt="Switchboard" width="200"> | <img src="Screenshots/Turnouts.png" alt="Turnouts" width="200"> |

## Installation
1. Locate your JMRI **User Files Location** (in JMRI: **Help → File Locations → Open User Files Location**).
2. Copy the `jmri-web-touch-panel` folder into that directory.
3. In JMRI, go to **Edit → Preferences → Start Up** and add:
   - **Perform Action → Start JMRI Web Server**
   - *(Optional, for Digitrax/LocoNet physical cabs)* **Run script... → `preference:jmri-web-touch-panel/SlotBridge.py`**
4. Restart JMRI and open `http://<jmri-host-ip>:12080/prefs/jmri-web-touch-panel/index.html` on any phone, tablet, or PC.

### Optional URL Parameters
- `?panel=MyLayout.xml` — Load a specific panel XML file if you have multiple panel files in your profile directory.