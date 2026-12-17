# H.A.L.O. · MT Studio · 0.2.0

An iPhone-first desk display for a Windows PC. Android Chrome uses the same interface. Orbit is the default theme. The Windows app includes the built web client and runs in the signed-in user's session.

[Download H.A.L.O. for Windows x64](https://github.com/MT-Studio-dev/H.A.L.O./releases/download/v0.2.0/HALO-0.2.0-Windows-x64.zip) · [Release notes and checksum](https://github.com/MT-Studio-dev/H.A.L.O./releases/tag/v0.2.0)

![Orbit dashboard in landscape with a clock, weather, PC metrics and controls](docs/preview/orbit-landscape.png)

[Portrait layout](docs/preview/orbit-portrait.png) · [Weather details](docs/preview/weather.png) · Previews use sample data.

## First start

1. Extract the Windows x64 ZIP and open **HALO.exe** inside the **HALO** folder. If you built from source, open **release/HALO.exe**. This is an unsigned Windows x64 app. It starts in **This PC only** mode on port 8765. Run a single copy at a time.
2. For a quick check, select **Open dashboard**. Choose the permissions for this browser, select **New pairing code** and enter the eight digits in the browser. Each code works once and expires after three minutes. If you create another code, it replaces the previous code.
3. The window's close button hides it to the system tray. Double-click the ring to bring it back. **Stop & quit** shuts down the agent. Your PC must be awake with the agent running for live control.

**Optional install.** Exit the portable copy, then run **Install.cmd** in the release folder. It copies the app to your user profile and creates a Start menu shortcut. It asks whether to launch at sign-in. To remove the installed copy and shortcuts, quit the app and run **Uninstall.cmd**. Files, settings and certificates in the data folder are preserved. Remove the H.A.L.O. certificate from your phone if you retire this host.

## Connect an iPhone or Android phone

1. Use a trusted home network. Ethernet on the PC and Wi-Fi on the phone are fine when they share the same LAN and client isolation is off. Choose your PC's active LAN address from **Connection** and press **Connect**. Avoid virtual adapters unless intentionally using a private VPN. Changing the address ends existing connections. If you want the same adapter and IP at startup, select **Remember this connection** before pressing **Connect**. This is optional. Leave it off on a travelling PC.
2. The app makes no Windows firewall or network profile changes. If Windows blocks access, check the [Windows network profile](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows). Only use Private on your own trusted network. If needed, allow inbound TCP 8765 for this app only on that Private network, restricted to the local subnet. Never forward this port from the router or expose the agent to the public internet.
3. Click **Export certificate**. Transfer only **HALO-Root.cer** directly to the phone through a trusted channel. Keep the entire **tls** folder private. Only install the certificate you just generated yourself. A trusted root can affect the entire phone. The app creates one root per address, discards the root signing key after issuing one server certificate and keeps that server's key on the PC. The certificate is valid for a year. A changed IP or expired certificate requires exporting the new root and removing the old one.
4. On **iPhone**, install the certificate profile in Settings and enable trust for the matching H.A.L.O. address under **General → About → Certificate Trust Settings**. See [Apple's certificate guide](https://support.apple.com/en-ca/102390). On **Android**, use the security settings for installing a CA certificate. Menu names depend on the phone. See [Google's certificate guide](https://support.google.com/googlepixeltablet/answer/2844832?hl=en).
5. Scan the QR with the phone or type the exact HTTPS address shown. The QR contains only the address. If a certificate warning appears, stop and verify the certificate, address and date. Do not bypass the warning. For iPhone, use [Safari → Share → Add to Home Screen → Open as Web App](https://support.apple.com/en-ie/guide/iphone/iphea86e5236/27/ios/27). For Android use [Chrome's install or Add to Home screen option](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=en).
6. **Open from the phone's Home Screen before pairing** so the code is redeemed in the intended browser session. On the PC check your permissions, generate a new code and enter it on the phone. Repeat for each device. Reserve the PC's IP in your router if it changes often.

## Reconnect or upgrade

- **Waiting for network** means the selected adapter and IP are unavailable. H.A.L.O. checks every five seconds and resumes when both return. It leaves other adapters alone. To change networks, choose a trusted address and press **Connect**. A different IP requires a new certificate and pairing. Each address has its own browser settings.
- To go back to local-only startup, select **This PC only** and press **Connect**. For a single launch you can also pass `HALO.exe --ip 192.168.1.20 --adapter Ethernet` with your own address and adapter. A previously used adapter with its saved certificate can wait for the network at startup.
- Tap the PC name or **Offline** on the phone. The Devices panel shows the PC address, app version, pairing expiry and current display size. **Check connection** measures a single request and checks whether the latest PC reading is under six seconds old. **Reconnect now** retries the current address. The dock never queues commands while disconnected.
- The Windows title bar shows the last active dock's orientation, viewport size, whether the main controls fit, and whether current weather is visible. The paired page sends these details to its own PC when visible. They stay in memory and disappear from the title after 75 seconds of inactivity.
- To upgrade manually, use **Stop & quit** first. Replace the portable executable or rerun **Install.cmd** for an installed copy. Reopen the same address and reload once on each phone. Pairings, certificates and configuration live outside the executable.

## Weather on your desk

With **Connected services** enabled for the phone, open **Tools → Weather** and choose a city, or use the PC default. Tap the temperature on the dock for current conditions, the next six hours of rain chances, a five-day forecast, sunrise, sunset, humidity, wind and feels-like temperature. Times use the selected location's time zone. Tap the unit to switch between Celsius and Fahrenheit. Tap the location to override it on this phone or return to the PC location. The standby clock shows a compact reading.

The PC sends the search text and selected coordinates to [Open-Meteo](https://open-meteo.com/en/docs). No phone GPS permission is needed. The [CAMS air-quality forecast via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) shows **US AQI** and PM2.5 when available. The PC caches forecasts in memory for 15 minutes. During a failed refresh the app labels saved readings and hides them after an hour. PC monitoring continues if a forecast is unavailable.

## Use the dock

- Disable the phone's rotation lock. Rotate the stand to switch between the wide and upright layouts. The installed display uses the full available height and reserves safe areas.
- The top right profile selector switches among **Overview**, **Gaming**, **Developer**, **Focus** and **Standby**. Tap anywhere on the standby clock to return. Select **Settings** to choose **Orbit**, **Pulse**, **Daylight**, **Ember** or **AMOLED Black**, a wallpaper, accent, night schedule, 24-hour clock, idle timer and slight clock movement.
- Under **Settings → Dashboard**, edit the current orientation in Overview or Gaming. Hide a metric to free a space, widen another one, or add a new reading. Settings, shortcuts, macros and tasks are local to that phone and host address. Clearing site data removes them.
- **Keep screen awake** requests a [screen wake lock](https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API) while the display is visible. The OS can release it. Use comfortable brightness, good ventilation and standby during long sessions.
- **Monitor** shows up to six minutes of history held in RAM. The default sample interval is two seconds. Tap a tile to see its graph. A dash means a reading is unavailable. After a connection loss the clock keeps running, readings are marked offline and commands are disabled. Reconnection does not replay old actions.
- **Control** includes audio, media playback, brightness, approved apps, macros, sharing and power actions. Only supported displays accept brightness changes. Media title, artwork and playback position depend on the active Windows media session. A macro runs up to eight approved steps and stops at the first failure. Earlier steps are not undone.
- **Tools** opens the workspace with a focus timer, local task calendar, reminders, service status and optional integrations. Reminders are foreground prompts. They do not sync to the phone's calendar. The Wi-Fi QR generator is under **Settings → Connections** and keeps entered credentials on the current screen.
- **PCs & permissions** saves links to other HTTPS hosts. Each PC runs its own agent and pairs separately. For remote access, use an existing private VPN, select its supported IPv4 address in the agent and restrict inbound access to your own peers. H.A.L.O. does not set up or operate a VPN.

## Device access

Every paired device can view PC metrics, process names and media metadata. Leave all boxes clear to create a monitoring-only display. The extra permissions apply when the code is issued.

| Access | What the phone can do |
| --- | --- |
| PC controls & apps | Lock, adjust sound and brightness, switch outputs, control media and launch approved applications |
| Sleep, restart & off | Request power changes after an extra confirmation that expires in 20 seconds |
| Files, clipboard & screenshots | Send or read text, capture displays and exchange files |
| Connected services | Read configured integrations and trigger their approved controls |

Share access only with a phone you trust. The clipboard and screenshots may include sensitive information. The app asks before copying PC text, replacing the clipboard, taking a screenshot or changing power. To revoke a phone, select its row on Windows and choose **Revoke selected**. Re-pair to change grants. Device sessions expire after 90 days. The agent keeps the most recent 1,000 action records in SQLite.

## Local files and optional integrations

Select **Data folder** to open `%LOCALAPPDATA%\MT Studio\HALO`. The configuration, session hashes, action log, **Inbox**, **Outbox**, current logs and local TLS keys live there. Only put files intended for paired devices in **Outbox**. Phone uploads arrive in **Inbox** with a 32 MiB per-file limit and a 1 GiB inbox threshold. Existing names are preserved. Review files before opening them.

To enable an integration, quit the agent, edit **config.json** in that folder, then restart and select the connection again. Keep secrets out of the source project and the phone. The following examples illustrate individual keys. Use only the ones you need, with your own addresses and credentials. All external services start disabled.

```json
{
  "name": "Studio PC",
  "apps": {
    "Editor": "C:\\Tools\\Editor\\Editor.exe",
    "Calculator": null
  },
  "services": {
    "Local site": "http://127.0.0.1:3000/",
    "Kitna": "http://127.0.0.1:8080/health"
  },
  "ping_host": ["192.168.1.1", 443],
  "hardware_url": "http://127.0.0.1:8085/data.json",
  "fps_file": "C:\\Tools\\fps.json",
  "weather": [12.97, 77.59],
  "weather_name": "Bengaluru",
  "weather_region": "Karnataka, India",
  "github": "owner/repository",
  "github_token": "",
  "wake": {
    "Office PC": {"mac": "00:11:22:33:44:55", "broadcast": "192.168.1.255"}
  },
  "obs": {"host": "127.0.0.1", "port": 4455, "password": "replace-me"},
  "home_assistant": {
    "url": "https://home.example.net",
    "token": "replace-me",
    "entities": {"Desk lamp": "light.desk", "Room": "sensor.room_temperature"}
  },
  "mqtt": {
    "host": "broker.example.net",
    "port": 8883,
    "tls": true,
    "user": "desk",
    "password": "replace-me",
    "sensors": {"ESP32": "desk/temperature"},
    "actions": {"Lamp on": {"topic": "desk/lamp/set", "payload": "ON"}}
  }
}
```

- The app discovers common Windows executables. Add absolute paths for missing launchers. A null value removes a built-in shortcut. The phone cannot pass command lines or choose arbitrary executables.
- NVIDIA metrics use NVML. CPU temperatures, additional GPU readings and fan RPM can come from a local LibreHardwareMonitor-compatible JSON endpoint. Keep it local. For FPS, supply a compatible frame rate sensor or a telemetry exporter that refreshes a JSON file containing `{"fps": 120}` every few seconds. Data older than eight seconds is ignored. No game overlay is installed.
- TCP latency is measured to the configured host and port. Use an endpoint that accepts connections. Service probes run every 15 seconds. GitHub uses repository stats and recent events. Weather sends the configured latitude and longitude to [Open-Meteo](https://open-meteo.com/). These remote integrations require internet.
- Wake-on-LAN needs another awake agent on a network that can reach the target's broadcast address. A sleeping PC cannot wake itself using its own agent.
- OBS requires its WebSocket server. Home Assistant toggles configured lights, switches, fans and input booleans. MQTT subscribes to exact sensor topics and publishes fixed actions. Backend URLs and secrets never come from the phone. Use trusted endpoints and dedicated credentials.

## Build and verify from source

Use Windows x64 with Python 3.12 and a recent Node.js installation. The packaged executable already includes the frontend and Python dependencies.

```powershell
py -3.12 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r requirements.txt -r requirements-dev.txt
npm.cmd ci
npm.cmd run build
& $python -m agent.desktop
```

For a console-only run, use `python -m agent.host` from the environment. It prints a short-lived code. The development Vite server by itself has no Windows backend.

```powershell
& $python -m pytest -q tests
$env:HALO_PYTHON = $python
npx.cmd playwright install webkit
npm.cmd test
.\tools\package.ps1 -Python $python
.\tools\verify-release.ps1 -Python $python
```

The browser tests use WebKit and locally installed Google Chrome. They start an isolated loopback server with simulated Windows actions and temporary pairing data. The transport check creates its own temporary trust store. Never run the test server as a regular agent.

The release verifier needs port 8765 free on loopback. It compares the bundled web assets and example configuration with the current build, starts the Windows executable with temporary data, tests pairing, telemetry and revocation, and generates **SHA256SUMS.txt**. **halo-check.json** records local test results. Leave that report out of release archives. To stage a build while a portable copy is open, give both scripts the same alternate **-OutputDir**.

## Physical phone checks

After pairing each phone, rotate with the dashboard open and confirm the notch and gesture area stay clear. Verify volume with a small change and restore it. Turn off phone Wi-Fi briefly, confirm the buttons disable and reconnect, then return from standby. Test extended sessions at your desk before relying on continuous wake. Power commands, screenshots, the clipboard and external services should be tested only when you intend their real effects.
