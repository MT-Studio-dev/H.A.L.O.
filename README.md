# H.A.L.O. · MT Studio · 0.3.0-dev.6

An iPhone-first desk display for a Windows PC. Android Chrome uses the same interface. Orbit is the default theme. The Windows app includes the built web client and runs in the signed-in user's session.

[Previous published build for Windows x64 (0.2.0)](https://github.com/MT-Studio-dev/H.A.L.O./releases/download/v0.2.0/HALO-0.2.0-Windows-x64.zip) · [Release notes and checksum](https://github.com/MT-Studio-dev/H.A.L.O./releases/tag/v0.2.0)

![Orbit dashboard in landscape with a clock, weather, PC metrics and controls](docs/preview/orbit-landscape.png)

[Portrait layout](docs/preview/orbit-portrait.png) · [Monitor](docs/preview/monitor.png) · [Weather details](docs/preview/weather.png) · Previews use sample data.

New here? Follow the short [setup guide](docs/SETUP.md).

## First start

1. Extract the Windows x64 ZIP and open **HALO.exe** inside the **HALO** folder. If you built from source, open **release/HALO.exe**. This is an unsigned Windows x64 app. It starts in **This PC only** mode on port 8765. Opening it again shows the window that is already running.
2. For a quick check, select **Open dashboard**. Choose the permissions for this browser, select **New pairing code** and enter the eight digits in the browser. Each code works once and expires after three minutes. If you create another code, it replaces the previous code.
3. The window's close button hides it to the system tray. Double-click the ring to bring it back. **Stop & quit** shuts down the agent. Your PC must be awake with the agent running for live control.

**Optional install.** Exit the portable copy, then run **Install.cmd** in the release folder. It copies the app to your user profile and creates a Start menu shortcut. It asks whether to launch at sign-in. Run a newer **Install.cmd** to update. Pressing Enter keeps your earlier sign-in choice. To remove the installed copy and shortcuts, quit the app and run **Uninstall.cmd**. Files, settings and certificates in the data folder are preserved. Remove the H.A.L.O. certificate from your phone if you retire this host.

**If New pairing code is disabled**, check the status above it. If port 8765 is busy, the message names the program using it. For an older H.A.L.O., check the Windows system tray. Use **Stop & quit** in that copy. Closing the window with X only hides it. Leave the intended copy open. It retries on the same adapter within a few seconds. In earlier builds, press **Connect** again. Wait until the address appears before generating a code. You can reuse the same certificate for the same address if it is still valid and unchanged.

## Connect an iPhone or Android phone

### Private HTTPS without installing a certificate on your phone

[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) manages HTTPS for you. This option requires Tailscale on the PC and phone, a private tailnet with HTTPS enabled, and access to the PC. The device's DNS name will appear in public [certificate transparency logs](https://tailscale.com/docs/how-to/set-up-https-certificates). Use a nonsensitive device name. H.A.L.O. never enables a public tunnel.

1. Sign both devices into the same private Tailscale network. Use **Serve** only. Do not use Funnel. Pick an unused service port. For H.A.L.O. the command below uses 8765.
2. On the PC, run `tailscale serve --bg --https=8765 http://127.0.0.1:8765` once in PowerShell. Follow Tailscale's instructions for HTTPS if prompted.
3. In H.A.L.O. on Windows choose **Tailscale Serve · Managed HTTPS** in Connection, then **Connect**. Enter the private HTTPS origin printed by Serve, including the port. Check **Remember this connection at startup** before connecting to reuse it. H.A.L.O. checks the exact hostname and browser origin and binds only to loopback in this mode. Keep Tailscale running on both devices.
4. Open the QR in the Windows app on your phone. Save it to your Home Screen and open the new icon. Choose the desired permissions in Windows and use **New pairing code** once. The dashboard has the same controls, automatic weather and screen wake support as local HTTPS, subject to browser permissions.
5. If you stop using Serve, remove this route using `tailscale serve --https=8765 off` before reusing the backend port for another app. See the [Serve commands](https://tailscale.com/docs/reference/tailscale-cli/serve).

### Home Wi-Fi with a stable local link

1. On a trusted network, select the PC's Ethernet or Wi-Fi address. Keep **Stable phone link (.local)** checked and press **Connect**. The Windows app shows a unique address such as `https://halo-1234abcd.local:8765`. Use the name on your PC. **Remember this connection at startup** is optional and saves the selected adapter and Windows network identity. H.A.L.O. then connects by itself, and moves between the networks you confirmed this way, for example from the cable to Wi-Fi. The agent still needs to be running.
2. If Windows asks whether HALO.exe may accept connections, allow it on your trusted private network. The app makes no Windows firewall or network profile changes itself. It reads the current rules and shows **Fix firewall…** when they would keep a phone out. That window gives you a command to review and run as administrator. Allow this copy of **HALO.exe** as a program, not only TCP 8765: the .local name also needs inbound UDP 5353, and phone setup uses TCP 8766. A new or moved copy of HALO.exe needs its own rule. Check the [Windows network profile](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows). Only use Private on your own trusted network. Keep the rule limited to that Private network and the local subnet. Never forward these ports from the router or expose the agent to the public internet.
3. Click **Set up phone** and scan the temporary QR on the phone. **On iPhone, open this link in Safari**, because other browsers save the certificate without offering to install it. The link serves only the public certificate for up to three minutes. If the phone already trusts this PC's earlier address certificate, use the default HTTPS download. For first-time setup, choose **New phone** if shown. That option uses a temporary HTTP download on the selected trusted LAN, so the comparison in the next step matters. If you cannot compare the certificate, use **Export certificate** and a trusted transfer method instead. Never copy the **tls** folder. The Windows app discards the root signing key after issuing a one-year server certificate. When it expires, trust the replacement root and remove the retired one.
4. On **iPhone**, open Settings and tap **Profile Downloaded** within eight minutes. Open the certificate's details and compare the name and SHA-256 fingerprint with the PC. Install it only if they match, then turn on trust under **General → About → Certificate Trust Settings**. If the profile is gone, press **Refresh QR** and scan again. See [Apple's certificate guide](https://support.apple.com/en-ca/102390). On **Android**, tap **Close** if Chrome says to install CA certificates in Settings. In Settings search for **CA certificate**, or open **Security & privacy → More security settings → Encryption & credentials → Install a certificate → CA certificate**. Choose **Install anyway** and pick the downloaded .cer file. Do not choose **Wi-Fi certificate**. Then compare it under **Trusted credentials → User**, and remove it if it differs. Menu names depend on the phone.
5. Close the setup window and scan the main dock QR or enter the exact HTTPS address shown. The QR contains only the address. If a certificate warning appears, stop and verify the certificate, address and date. Do not bypass the warning. For iPhone, use [Safari → Share → Add to Home Screen → Open as Web App](https://support.apple.com/en-ie/guide/iphone/iphea86e5236/27/ios/27). For Android use [Chrome's install or Add to Home screen option](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=en).
6. **Open from the phone's Home Screen before pairing** so the code is redeemed in the intended browser session. On the PC check your permissions, generate a new code and enter it on the phone. Repeat for each device. Keep using the same .local link in the same browser or installed app.

### If the phone does not connect

Match what the phone shows. The Windows app adds a hint when it can tell which step failed.

| On the phone | Likely cause | What to do |
| --- | --- | --- |
| The setup QR times out | Network access | Use **Fix firewall…** if shown, and check other firewall or security apps on the PC. Put both devices on the same network, not guest Wi-Fi. Switch off any VPN on the phone. In Connection, choose your real Ethernet or Wi-Fi adapter, not one named VMware or vEthernet. On Android 17, let Chrome use nearby devices when it asks, or later under **Settings → Apps → Chrome → Permissions → Nearby devices**. |
| The setup QR shows a certificate or privacy warning | Older certificate | Choose **New phone** in the setup window and scan again. |
| The dock QR shows "This site can't be reached" in Chrome, or Safari can't find the server | Address lookup | See [When the .local link is not found](#when-the-local-link-is-not-found). |
| The dock QR shows a certificate or privacy warning | Certificate | Do not bypass it. Each link has its own certificate. Choose **Set up phone**, do both steps, and check the phone's date. For another link than the one on screen, first switch to it with the **Stable phone link** box and **Connect**. |
| The dock works, but the Windows app says that a phone opened it **past a certificate warning** | Certificate | Somebody chose to proceed past the browser's warning. The dock then works, but nothing proves that the phone talks to your PC, and Chrome does not save the page for offline use. Choose **Set up phone** for that link and do both steps. |
| The dock opens and asks for a code | None | Create a **New pairing code** on the PC. |
| The dock opens and says **PC offline** | The PC sleeps, H.A.L.O. is closed, or the lookup fails | Wake the PC. The page reconnects by itself within seconds. If the PC is awake, open another link that the page shows, if you set up this phone for it. Otherwise see [When the .local link is not found](#when-the-local-link-is-not-found). |

### When the .local link is not found

- On iPhone, open the address in **Safari**. If it works there but not in Chrome, switch Chrome on under **Settings → Privacy & Security → Local Network**. [Apple requires that permission to look up .local names](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy). On Android 17, allow **Nearby devices** for Chrome.
- Phones find a .local name with multicast DNS. Guest Wi-Fi and some VPNs block it, and **some routers do not pass a phone's question from Wi-Fi to a PC on a cable**. H.A.L.O. therefore repeats its name every ten seconds while it serves. That helps iPhones, which remember what they hear. Android phones always ask, so on such a network they need the address link. A router setting named IGMP snooping, multicast filtering or wireless isolation can be the cause.
- To use the address link, clear **Stable phone link**, press **Connect** and set up the phone for the address shown. That link has its own certificate and its own pairing. Reserve the address for this PC in your router's settings, because the link stops working when the address changes.
- **Both links work at the same time** once each has been set up. One phone can use the .local link while another uses the address. The box only decides which link the Windows app shows.

## Reconnect or upgrade

- **Moving to another link** requires a one-time setup on that phone. Open the new link using the steps above, including the certificate and code. Replace any old Home Screen shortcut. The browser keeps cookies, location permission and layout settings separately for each link. Existing pairings are preserved on the PC. Revoke an old device entry only after confirming the new pairing works.
- **Automatic reconnect** follows address changes and moves between the networks you confirmed with **Connect** while **Remember this connection at startup** was checked. The first time you switch from the cable to Wi-Fi, choose the new adapter and press **Connect**. After that, H.A.L.O. moves by itself. It returns to the network you chose last as soon as that one is back. Pressing **Connect** while that box is clear forgets these networks. H.A.L.O. never starts on a network you did not confirm. The one exception is an address link on a network that Windows cannot identify, or one saved by an earlier version. H.A.L.O. recognizes such a link only by adapter and address, so press **Connect** once more to save the network as well. The agent checks every five seconds, starts afresh when the PC wakes, and tries again if Windows is not ready yet. If it finds none of your networks for half a minute, Windows shows a message, because no phone can connect until then. Click the message to open H.A.L.O. and choose the network you are on. The .local link stays the same everywhere. An address link belongs to one address. If Windows cannot identify the network, select the active adapter manually after an address change.
- **A PC that goes to sleep cuts off every phone.** Check **Keep PC awake for the dock** to stop Windows from sleeping by itself while a phone shows the dock. It is off at first. On battery it ends at 30 %, or on a laptop with [Modern Standby](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-powersetrequest) five minutes after the sleep time set in Windows. The screen still turns off. Two minutes after the last phone was locked, left the dock or switched to **Standby**, the PC may sleep again.
- **The lid and the power button still put the PC to sleep**, and no app can change that. To keep a laptop running with its lid closed, open **Control Panel → Power Options → Choose what closing the lid does** and select **Do nothing** where you want it. H.A.L.O. offers to open that page when you check the box. Give a closed laptop enough air.
- For local-only startup, select **This PC only** and press **Connect**. For one launch you can pass `HALO.exe --ip 192.168.1.20 --adapter Ethernet` with your own address and adapter. H.A.L.O. advertises the stable name only while serving on that selected adapter.
- Tap the PC name or **Offline** on the phone. The Devices panel shows the PC address, app version, pairing expiry and current display size. While offline it also offers the PC's other links. **Check connection** measures a single request and checks whether the latest PC reading is under six seconds old. **Reconnect now** retries the current address. The dock never queues commands while disconnected.
- The Windows title bar shows the last active dock's orientation, viewport size, whether the main controls fit, and whether current weather is visible. The paired page sends these details to its own PC when visible. They stay in memory and disappear from the title after 75 seconds of inactivity.
- To upgrade manually, use **Stop & quit** first. Replace the portable executable or rerun **Install.cmd** for an installed copy. Reopen the same address and reload once on each phone. Pairings, certificates and configuration live outside the executable.
- If a phone could not return, **agent.log** in the data folder lists when H.A.L.O. started, when the PC woke, and when each dock connected and left.

## Hardware and desk use

- On the phone, tap a dock tile to view its history. **Monitor → Sensors** adds PC battery, VRAM usage, GPU power, fastest fan and CPU/GPU clock speeds. The line above the graph shows the low, average and peak. Tap **6 min** to switch to the last minute and back. The graph leaves gaps when readings drop out. In a temperature graph, the dashed line is your alert limit. The battery belongs to the Windows PC.
- In **Settings → Dashboard**, choose **Overview** or **Gaming**. Edit the current orientation and check the preview. Use **Copy from portrait** or **Copy from landscape** to start from the other layout. Changes stay separate after copying. Clock tiles on the dock and the rings on **Monitor** show GHz, the readings on **Monitor** show MHz.
- Open **Sensors** in the Windows agent to see the source for each reading. On the phone choose **Monitor → Performance → CPU temp** or **FPS**. Choose **Monitor → Sensors → Fan** for the fastest reported fan. The hardware section lists individual fans. The CPU clock is the average of all cores, as in Task Manager. A hardware monitor replaces it with its fastest core.
- **FrameView** builds use the NVIDIA FrameView SDK already installed on the PC. It can start the NVIDIA service on demand for CPU package temperature, GPU fan RPM and application FPS. Clear **Use NVIDIA FrameView for this session** to pause the reader.
- **Live game FPS** follows the foreground app. Launch a game and select its running process in the Windows picker to keep tracking it in the background. Pick it again after restarting the game. The reader waits for five seconds of continuous samples. The phone receives the selected app name and frame rate. Menus, minimized windows and unsupported games may give missing or inaccurate driver readings. A fresh FPS file takes priority.
- **Hardware monitors** can provide CPU package and core temperatures and fan RPM through LibreHardwareMonitor, Open Hardware Monitor or a local JSON feed. NVIDIA driver fan percentages stay separate from RPM. Missing sensors remain unavailable.
- **ASUS laptops** can try **Sensors → Read ASUS fans**. Windows may require approval for a separate PowerShell reader that queries [ASUS fan status](https://github.com/seerge/g-helper/discussions/4385) through WMI. It reports speeds in local memory and has no fan controls. It exits on failure, **Stop ASUS reader**, or quitting H.A.L.O. Some models do not expose RPM. Keep the main app running as a standard user.
- For game FPS select an updating single-game [PresentMon CSV](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md) with a **MsBetweenPresents** or **FrameTime** column in milliseconds. H.A.L.O. calculates an estimate from up to 120 frame intervals for the most frequent swap chain in the recent sample. It also accepts a local JSON file such as `{"fps": 90}`. The file must be refreshed within eight seconds. **Clear file** stops using it. Only the resulting FPS is shared with the phone.
- Sleep, restart and shutdown require a separate device permission and a fresh confirmation. A countdown shows when the request expires. Cancel to leave the PC unchanged.

## Weather on your desk

With **Connected services** enabled for the phone, open **Tools → Weather** and choose a city, or use the PC default. Tap the temperature on the dock for current conditions, the next six hours of rain chances, a five-day forecast, sunrise, sunset, humidity, wind and feels-like temperature. Times use the selected location's time zone. Tap the unit to switch between Celsius and Fahrenheit. Tap the location to override it on this phone or return to the PC location. The standby clock shows a compact reading.

For weather at your current position, tap the temperature → **Use current location** and allow access on the phone. **Near me** means H.A.L.O. is using the phone's position. It checks on the first request and every 15 minutes while the paired dock is connected and visible. **Update location** requests a new check. **Stop using location** returns to the saved city or PC default. Choosing a city also stops location updates. To pause automatic location, hide weather on the dock.

The phone rounds coordinates to two decimal places before sending them to the PC. The PC forwards them to [Open-Meteo](https://open-meteo.com/en/docs) and keeps a bounded forecast cache in memory. The phone remembers the choice for that pairing and keeps the detected position out of saved settings. Location access is optional. If a position is unavailable the app identifies the saved city in use. Manual city searches send the search text and the selected town's coordinates to Open-Meteo. The [CAMS air-quality forecast via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) shows **US AQI** and PM2.5 when available. The PC caches forecasts in memory for 15 minutes. During a failed refresh the app labels saved readings and hides them after an hour. PC monitoring continues if a forecast is unavailable.

## Use the dock

- Disable the phone's rotation lock. Rotate the stand to switch between the wide and upright layouts. The installed display uses the full available height and reserves safe areas.
- **On an iPhone, the upright dock can start a little lower than before.** iOS 26 to 27.2 blurs what is just below the status bar, and no website can turn that off for an icon that was added before version 0.3.0-dev.6. iOS 27.3 makes the blur smaller, but the dock keeps its distance. A newly added icon has neither the blur nor the distance. You do not need to add it again: that would delete the tasks, the wallpaper, the weather location and the PC links on this phone, and it needs a new pairing.
- The top right profile selector switches among **Overview**, **Gaming**, **PCs**, **Developer**, **Focus** and **Standby**. **PCs** is listed once this PC watches another one. Tap anywhere on the standby clock to return. Select **Settings** to choose **Orbit**, **Pulse**, **Daylight**, **Ember** or **AMOLED Black**, a wallpaper, accent, night schedule, 24-hour clock, idle timer and slight clock movement. In standby, a dot goes around the clock once a minute.
- **Animations** under **Settings → Display** turns all movement on or off. H.A.L.O. also follows **Reduce Motion** on iPhone and **Remove animations** on Android.
- Under **Settings → Dashboard**, edit the current orientation in Overview or Gaming. Hide a metric to free a space, widen another one, or add a new reading.
- **The PC keeps each display's look**: its theme, widgets, macros, app shortcuts and display settings. A phone that lost its storage gets them back by itself. A newly paired phone, or the same phone under another link, is asked once whether it wants the saved layout of another display. Later you find the list under **Settings → Dashboard → Copy from another display**, together with the way back to your earlier layout, until you close the page. After copying, each display goes its own way. Tasks, wallpaper, weather location and PC links stay on the phone, and clearing site data removes them. The PC keeps the twelve newest looks, also after you revoke a display.
- **Keep screen awake** requests a [screen wake lock](https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API) while the display is visible. The OS can release it. Use comfortable brightness, good ventilation and standby during long sessions.
- **Monitor** shows up to six minutes of history held in RAM. The default sample interval is two seconds. Tap a reading to see its graph. Next to it, the rings show the load of CPU, GPU and memory, and the marks around them show the CPU threads. The number in the middle is the highest temperature. The dot on the outer ring goes faster when the CPU works harder. A dash means a reading is unavailable. After a connection loss the clock keeps running, readings are marked offline and commands are disabled. Reconnection does not replay old actions.
- **Control** includes audio, media playback, brightness, approved apps, macros, sharing and power actions. Only supported displays accept brightness changes. Media title, artwork and playback position depend on the active Windows media session. A macro runs up to eight approved steps and stops at the first failure. Earlier steps are not undone.
- **Tools** opens the workspace with a focus timer, local task calendar, reminders, service status and optional integrations. A reminder shows while H.A.L.O. is open on the phone and stays until you tap it. One that came due while the phone was locked or the PC was off is there when you return. They do not sync to the phone's calendar. The Wi-Fi QR generator is under **Settings → Connections** and keeps entered credentials on the current screen.
- **PCs & permissions** saves links to the docks of other PCs. To control a PC, open its own dock and pair with it. To only see how your PCs are doing, use [one dock for all of them](#several-pcs-on-one-dock). For remote access, use an existing private VPN, select its supported IPv4 address in the agent and restrict inbound access to your own peers. H.A.L.O. does not set up or operate a VPN.

## Several PCs on one dock

One phone can show all your PCs. The PC that serves the phone asks the others, so the phone needs no further certificate or pairing. Another PC only ever learns the load, the temperatures and the uptime. Process names, media titles and files stay where they are, and nothing can be controlled this way.

1. **On the PC you want to see**, select its Ethernet or Wi-Fi address, check **Remember this connection at startup** and press **Connect**. Let H.A.L.O. start when you sign in. Then choose **Other PCs → New code**.
2. **On the PC that your phone uses**, choose **Other PCs**. Enter the link and the code of the other one within three minutes and press **Add PC**.
3. **On the phone**, tap the profile name at the top right and choose **PCs**. If it is not listed, give the phone **Connected services** access with **Edit permissions**.

The code consists of eight digits, which work once, and sixteen characters that stand for the certificate of that PC. H.A.L.O. checks the characters before it sends the digits, so there is no fingerprint to compare. A code for a phone does not work here, and this one does not work on a phone.

| State | Meaning |
| --- | --- |
| Offline | The PC sleeps, H.A.L.O. is closed there, nobody has signed in yet, or the network is down. It returns by itself. |
| Renew on Windows | The session ended after 90 days or was revoked on that PC. Under **Other PCs** select the PC, which fills in its link, and add it again with a new code. |
| Check on Windows | Something with another certificate answers at this link. It got no data. That PC may have renewed its certificate, which happens once a year, or the address now belongs to another device. Add the PC again with a new code. |
| No data | The phone lost the connection to its own PC, so it cannot know about the others. |

- If the name of the other PC is not found although both run, the network does not pass such names on. [Some routers do that](#when-the-local-link-is-not-found). On the other PC clear **Stable phone link**, press **Connect** and use the address link it shows. Reserve that address in your router.
- **Remove selected** also ends the session on the other PC. If that PC is off at the time, revoke the entry marked **Another PC** in its device list later.
- Links, sessions and certificates of the other PCs are saved in **config.json**. If a PC cannot be added, **agent.log** in the data folder has the exact reason.

## Device access

Every paired device can view PC metrics, process names and media metadata. It can also list the saved looks of your other displays with their names. Macros and app shortcuts are only shared between displays with **PC controls & apps**. Leave all boxes clear to create a monitoring-only display. The extra permissions apply when the code is issued.

| Access | What the phone can do |
| --- | --- |
| PC controls & apps | Lock, adjust sound and brightness, switch outputs, control media and launch approved applications |
| Sleep, restart & off | Request power changes after an extra confirmation that expires in 20 seconds |
| Files, clipboard & screenshots | Send or read text, capture displays and exchange files |
| Connected services | View weather, air quality and your other PCs, read configured integrations and trigger their approved controls |

Share access only with a phone you trust. The clipboard and screenshots may include sensitive information. The app asks before copying PC text, replacing the clipboard, taking a screenshot or changing power. To revoke a phone, select its row on Windows and choose **Revoke selected**. To change access without a new code, open **Settings → PCs & permissions** on the phone and match the six-character device ID to the row in Windows. Select that row, choose **Edit permissions**, check the capabilities you want and press **Save permissions**. Changes apply to that pairing only. Clear all boxes for monitoring only. The dock refreshes its permissions on the next live update and cancels pending confirmations. The original expiry stays the same. Device sessions expire after 90 days. The agent keeps the most recent 1,000 action records in SQLite.

## Local files and optional integrations

Select **Data folder** to open `%LOCALAPPDATA%\MT Studio\HALO`. The configuration, session hashes, action log, **Inbox**, **Outbox**, current logs and local TLS keys live there. Only put files intended for paired devices in **Outbox**. Phone uploads arrive in **Inbox** with a 32 MiB per-file limit and a 1 GiB inbox threshold. Existing names are preserved. Review files before opening them.

### Service health and repository activity

Open **Services** in the Windows agent. Enter a service name and the URL of a trusted read-only endpoint. For example, if Kitna is running on your PC and exposes a health route, enter its name and actual health URL. Select **Add or update** for each service, then **Save services**. Select a row to edit it or remove it. The agent checks HTTP endpoints every 15 seconds. Redirects are reported without following them. A failed check appears as offline.

Tap a service on the dock to review its last 20 checks in this session. Redirects count as warnings. Changing the service list or repository clears the history. Name a service **Kitna** or **Kitna API** to interpret a JSON health response (up to 16 KiB). A top-level `status` such as `"ok"`, `"degraded"` or `"unhealthy"`, or a boolean `healthy` or `ok`, maps to a fixed status label. Other JSON shows Unknown. A regular HTTP endpoint still shows its code and latency. Only the status label, timing, code and recent results reach the phone.

Enter a GitHub repository as **owner/repository** to show stars, open items and recent activity. Leave the field blank to disable it. Repository checks run every five minutes. A previously configured token stays in the local configuration. To switch repositories with a token, update both together in the configuration file while the app is closed.

The dock updates automatically. Devices with **Connected services** access can see names, response codes, latency and repository activity in **Tools → Developer**. Endpoint URLs and API tokens stay on the PC. Keep credentials out of names and URLs.

### Calendar, tasks and playback

Choose **Services → Calendar → Choose .ics file** on Windows, select a trusted local iCalendar export (up to 2 MiB) and press **Save services**. Choose **Remove calendar** and save to stop sharing. The file is read once a minute. Replace it with a fresh export to update the schedule. H.A.L.O. does not sign into a calendar provider or write events back.

**Tools** shows up to 50 events over 14 days to displays with **Connected services** access. Select a marked day to view its events and tasks. The calendar initially shares times as **Busy**. Enable **Show public event titles** only for devices you trust. Private and confidential entries remain hidden behind **Busy**. Locations, descriptions, links and attendee lists stay on the PC. Floating times use the PC's time zone. Daily, weekly, monthly and yearly recurrences are supported. Entries with more frequent rules or unreadable details are left out and counted in **Services → Calendar**. Export a smaller date range for calendars with over 2,000 entries.

Local reminders can be edited on the phone. They remain separate from calendar entries. **Tools → Now playing** uses the active Windows media session. Transport buttons also require **PC controls & apps**.

### ESP32 and MQTT

1. On Windows open **Services → MQTT**. Enable the adapter and enter the broker host and port. TLS defaults to port 8883. Without TLS the default is 1883. Use a trusted broker with dedicated credentials.
2. Select **Insert example in empty list** for a starting point. Replace the sensor and action names with the labels you want on the dock. Each list is a JSON object. For example, this ESP32 setup reads a plain message and two numbers from one JSON topic.

```json
{
  "Door": "desk/door",
  "Temperature": {"topic":"desk/env", "field":"temp", "unit":"°C", "stale_after":90},
  "Humidity": {"topic":"desk/env", "field":"rh", "unit":"%"}
}
```

3. Publish a non-retained message such as `{"temp":23.5,"rh":45}` from your sensor to `desk/env`. Use exact topics. The optional field selects one top-level value. Readings expire after 90 seconds by default. Set `stale_after` from 5 to 86,400 seconds to suit your device. Retained messages, invalid payloads and stale values are labelled separately.
4. Leave the actions list as `{}` for monitoring only. Each approved button maps to a fixed topic and text, for example `{"Desk light on":{"topic":"desk/light/set","payload":"ON"}}`. The phone confirms the button name and cannot choose a topic or payload. A successful publish means the client sent the command. Check the actual device state separately.
5. **Save services**, choose **Stop & quit** and reopen H.A.L.O. Check the broker status under **Tools → Smart devices**. On connection loss readings clear and actions are disabled. There is no command replay.

### Home Assistant

In **Services → Home Assistant** enable the adapter, enter the base URL and a long-lived access token. Insert the sample entity list, then replace it with your names and exact IDs, for example `{"Desk light":"light.desk","Temperature":"sensor.room_temperature"}`. Save and restart the agent. Each entity updates independently every 10 seconds. An entity must report on or off to enable its toggle. Only lights, fans, switches and input booleans can be toggled. The dock refreshes the state after a change.

Device setup changes, including disabling an adapter, apply when the agent restarts. Saved tokens and broker passwords stay in the local configuration file. Leave a masked credential field blank to keep the existing value for the same server and account. Disabling an adapter and saving removes its saved configuration. Keep a private backup if you plan to re-enable it. Use **Edit permissions** in the Windows pairing panel to withdraw a display's Connected services access immediately.

### Other integrations

To enable another integration, quit the agent, edit **config.json** in that folder, then restart and select the connection again. Keep secrets out of the source project and the phone. The following examples illustrate individual keys. Use only the ones you need, with your own addresses and credentials. All external services start disabled.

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
- Wake-on-LAN needs another awake agent on a network that can reach the target's broadcast address. A sleeping PC cannot wake itself using its own agent. On the target also check **Only allow a magic packet to wake the computer** (Device Manager → network adapter → Power Management). Otherwise any request can wake it, for example from a PC that watches it.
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

For a local build with the optional NVIDIA adapter, use the x64 Visual Studio C++ build tools and the installed FrameView SDK. Append `-FrameView` to the packaging command. This compiles the helper against the local SDK. The package does not copy the vendor DLL or drivers. Keep SDK builds local until you have reviewed distribution rights. Builds without this switch support hardware monitors and FPS files.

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

Packaging also writes **THIRD-PARTY-NOTICES.txt** and stops if a dependency has a license that is not listed in **tools/licenses.py**. Being listed is not legal clearance. Some of these licenses set conditions for sharing the executable, and the script prints them. The **Checks** workflow repeats the tests, packaging, installation and removal on a clean Windows runner.

The release verifier needs port 8765 free on loopback. It compares the bundled web assets and example configuration with the current build, starts the Windows executable with temporary data, tests pairing, telemetry and revocation, and generates **SHA256SUMS.txt**. **halo-check.json** records local test results. Leave that report out of release archives. To stage a build while a portable copy is open, give both scripts the same alternate **-OutputDir**.

## Physical phone checks

After pairing each phone, rotate with the dashboard open and confirm the notch and gesture area stay clear. Verify volume with a small change and restore it. Turn off phone Wi-Fi briefly, confirm the buttons disable and reconnect, then return from standby. Test extended sessions at your desk before relying on continuous wake. Power commands, screenshots, the clipboard and external services should be tested only when you intend their real effects.
