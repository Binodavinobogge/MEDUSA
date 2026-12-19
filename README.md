<div align="center">

# 🪼 MEDUSA

### Your network, within reach.

**A desktop network observer for Windows.**  
See your connections. Understand your traffic. Take action.

Windows · Python · PySide6 · psutil

**v0.4.2 · In development**

</div>

---

What is MEDUSA?

**MEDUSA** puts your PC’s network activity within easy reach.

Keep it on your desktop to quickly check which applications are connected, where they are connecting, and which ports are listening. Inspect a connection, close a supported session, or terminate its process directly from the interface.

A deep teal-to-slate theme, an interactive radar, and an animated jellyfish give MEDUSA its own identity. When you only need a quick glance, turn it into a small, movable desktop widget.

> **A clearer view of what moves beneath your network.**

## ✨ What you can do

| | Feature | What it gives you |
| --- | --- | --- |
| 🔌 | Service monitoring | Dedicated views for HTTPS, DNS, SMB, RDP, and SSH. |
| 🔎 | Complete socket inventory | Browse the TCP/UDP IPv4/IPv6 sockets visible to MEDUSA, beyond the five monitored services. |
| 🧩 | Process details | Identify process names, PIDs, connection states, and local/remote endpoints. |
| 📡 | Live traffic | Follow your PC’s download and upload rates. |
| 🕒 | Recent activity | See newly observed connections on the monitored services over the last 60 seconds. |
| 🌐 | Public and local IP | Check your local address and the public IP observed by an external service. |
| 🎯 | Interactive radar | Select an endpoint to inspect its associated connection. |
| 🗺️ | Network map | The router in the centre and the devices of your local network around it, grouped by type, with new devices flagged. |
| 🛑 | Connection controls | Close supported connections or terminate selected processes after confirmation. |
| 🪼 | Desktop widget | Keep only active monitored services visible in a compact panel. |

### Monitored services

| Service | Port |
| --- | --- |
| HTTPS | `443` |
| DNS | `53` |
| SMB | `445` |
| RDP | `3389` |
| SSH | `22` |

Need more detail? Open **Tutte le porte** to explore other ports, filter by protocol or IP family, and search by process, PID, port, or address.

## Small when you need it

Click **Diventa widget** to switch to a compact desktop panel.

- 📍 Starts at the bottom-right of the available screen area.
- 🖱️ Drag the MEDUSA header to place it wherever you prefer.
- 🟢 Shows only active monitored services, with ports and connection counts.
- ↗️ Click **Apri** to return to the full window.
- 📌 Use **PIN** in the full interface to keep MEDUSA on top.

The widget covers the five monitored services; the full socket inventory remains available in the main window. Monitoring continues while hidden radar and traffic animations are suspended.

## A radar you can interact with

Click a radar point to open its connection details. Hover over the central jellyfish to see public and local IP information, or click it for quick actions:

- **Copy public IP** when available.
-  **Refresh public IP** after a network or VPN change.
-  **Become a widget** without returning to the sidebar.

With the radar focused, press **Enter** or **Space** to open the mascot menu. Use the left/right arrow keys to select endpoints.

The radar arranges observed endpoints visually. It is not a geographical map and does not perform active network scans.

## Network map

The **Mappa** tab shows the devices found by the Detect collector as a 3D scene (WebGL, shown with QtWebEngine) next to a column of cards. Each device is a small 3D model of its kind (monitor, phone, TV, printer, speaker...) in sober materials, standing on a dark platform; the router sits on top and the devices are laid out below it in tidy rows, grouped by kind. Each label shows the state with a dot: green online, grey not seen, red to check. Floating panels show the real numbers: devices, how many are online, and how many of each kind. Each card says in plain words what the device is and why it is marked that way; click a card or a device to see its address, MAC, vendor and first/last sighting. Tabs filter the list (all, to check, not seen). Drag to orbit, scroll to zoom. If WebGL or QtWebEngine is not available, MEDUSA falls back to a simpler 2D drawing of the same map (set `MEDUSA_MAP=classic` to force it). The scene source is in `ui/web/src/map3d.js`; the bundled `ui/web/map3d.bundle.js` is committed, and Node is needed only to rebuild it (`cd ui/web && npm install && npm run build`).

![Network map](preview/mappa-rete.png)

The map only shows who is on the network, not what each device does. The device type is an estimate based on the host name and manufacturer, and the map says so. It reads the Detect archive read-only; the collector must be running to fill it. If it is not running, the map says so and shows an **Avvia Detect** button that starts it in the background (for starting at every Windows logon see `windows/README.md`).

## DNS filter integration (AdGuard Home and Pi-hole)

If you already run a DNS filter at home, MEDUSA can read it to add *browsing* context to what it sees on your network. It works with **AdGuard Home** and **Pi-hole v6**, and it is strictly **read-only**: MEDUSA never changes anything on the filter.

- **Device names**: the clients the filter knows fill in devices that have no name on the map.
- **Query log**: which sites a device asked for, and which requests were blocked.
- **Statistics**: total requests, percentage blocked, most requested and most blocked domains.

It only sees DNS requests, so a device using a different DNS server will not appear. HTTPS certificates are always verified; plain `http` is accepted only for local addresses, and the password is never written to the settings file (system keyring, or the `MEDUSA_DNS_PASSWORD` variable).

Try it from the command line:

```
python -m core.dns_sinkhole --kind adguard --url http://192.168.1.2:3000 --user admin --queries 20
python -m core.dns_sinkhole --kind pihole  --url http://192.168.1.3
```

## From your phone

**MEDUSA Remote** is a small read-only web page served by your PC. From your phone you see the PC (CPU, memory, disk,
traffic, connections), the devices on your network and the latest events. It cannot close connections or stop
processes: it only reads.

1. Start it on the PC: double-click `AVVIA_REMOTE.bat` (or `python -m core.remote`). It prints an access **token**
   and stores it in `~/.medusa/remote_token`. Keep the collector (`core.detect`) running to have devices and events.
2. By default it listens **only on the PC itself**. To reach it from the phone, choose one way:
   - **Away from home (recommended):** install [Tailscale](https://tailscale.com) on the PC and the phone, then run
     `python -m core.remote --host <PC Tailscale address>`. The traffic is encrypted end to end and no port is opened
     on your router.
   - **Same home Wi-Fi only:** `python -m core.remote --host 0.0.0.0`, then open `http://<PC address>:8765/`.
     On plain Wi-Fi the connection is not encrypted: do not use this on shared networks.
3. Open the address on the phone, paste the token once, and add the page to the Home Screen if you like.

Never forward the port on your router to the Internet, and never share the token.

## Get started

### Requirements

- **Windows**
- **Python 3.10 or later, 64-bit**

### Quick launch

Download and extract the project, or clone this repository. Open PowerShell in the folder containing `main.py`, then run:

```powershell
.\AVVIA_MEDUSA.bat
```

You can also double-click the launcher. On first launch, it creates a local `.venv` and installs the dependencies. Subsequent launches reuse that environment.

<details>
<summary>🛠️ Manual installation</summary>

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

To launch again:

```powershell
.\.venv\Scripts\python.exe main.py
```

</details>

The interface currently uses Italian labels. Close older copies before launching an update; the sidebar and terminal identify the running version.

## Connection and process controls

### Close one connection

Select a supported connection and choose **Chiudi connessione**. Review its process and endpoints before confirming.

Windows only lets an elevated process delete a TCP connection. Start MEDUSA with `AVVIA_MEDUSA_ADMIN.bat` (it asks for administrator rights) to use **Chiudi connessione**; in a normal session the button is disabled and its tooltip says why. **Termina processo** does not need elevation for your own processes.

This currently supports **established TCP IPv4 connections on Windows** and requires administrator privileges. It interrupts the session without terminating the application or adding a firewall rule. The application may reconnect immediately. UDP, IPv6, and listening sockets are not supported by this action.

### Stop a process

Select a row and choose **Termina processo**. Review the process name and PID before confirming.

On Windows, this terminates the process and closes its connections. **Unsaved work may be lost.** MEDUSA verifies process identity, excludes itself and PIDs 0–4, and reports permission errors. These exclusions do not cover every critical system process. Child processes are not automatically terminated, and services may restart independently.

## Public IP and privacy

MEDUSA checks its public IP through **ipify** at startup and every **60 seconds**. You can also request an update manually. Failed lookups display **Non disponibile**.

The provider sees the lookup request’s source IP. MEDUSA does not send it process lists, socket inventories, or connection history.

With VPN split tunneling, proxies, or application-specific routing, other applications may use a different public IP. This lookup reflects the route of MEDUSA’s request; it does not verify VPN coverage or list every public address simultaneously.

Window preferences are stored locally. Connection history is not saved as a persistent log.

## Reading the activity

| Indicator | Meaning |
| --- | --- |
| 🟢 Green | Active connections on the service. |
| 🟡 Yellow | Listening sockets without active remote connections. |
| 🔵 Muted blue | Inactive service. |
| 🔴 Red | Monitoring error or outdated data—not a threat verdict. |

**Active connections** counts established TCP connections across the PC. **New / 60 s** covers the five monitored services and initially includes connections already present at launch. These totals need not match the sum of the service rows.

**Download/upload** are aggregate PC interface rates, potentially including virtual interfaces—not per-process or per-connection measurements. Collection normally runs every second, so very short connections may be missed.

A listening port is **not necessarily reachable from the Internet**. Visibility depends on operating-system permissions; external reachability also depends on firewalls, routing, and NAT. UDP sockets may not expose a remote destination.

## 🛠️ Built with

**Python** powers the application, **PySide6** provides the native interface, and **psutil** supplies system and network observations. Network collection runs separately from the GUI to keep the interface responsive.

<details>
<summary>🧪 Run the tests</summary>

From the project folder:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Offline tests cover monitoring, socket inventories, identity checks, action handling, widget transitions, public-IP parsing, and mascot interactions. Native Windows operations, DPI rendering, and live public-IP lookup still require validation on the target PC.

</details>

## Project status

MEDUSA is actively being developed as an approachable **network visibility and control tool**—useful for quick desktop checks and for learning how a PC communicates.

It is not an antivirus, firewall, or intrusion detection system. Animations and status indicators describe activity and monitoring conditions; they do not classify connections as malicious.

💬 Found a bug or have an idea? Open an issue with the steps to reproduce it, your Windows/Python versions, and a screenshot if useful. Redact addresses or other sensitive details before sharing.

---

<div align="center">

### Observe. Understand. React.

*Something is always moving beneath the surface.*

</div>
