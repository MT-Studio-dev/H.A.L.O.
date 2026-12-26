# Sensors and integrations

Everything on this page is optional. You set it up on the PC, and the phone never sees an address, a password or a token. Apart from the readings of your PC and your own programs, the phone needs the permission **Connected services**. Tick it with **Edit permissions** in H.A.L.O. on the PC.

- [Temperatures, fans and frame rate](#temperatures-fans-and-frame-rate)
- [Services and repository](#services-and-repository) · [Calendar](#calendar) · [ESP32 and MQTT](#esp32-and-mqtt) · [Home Assistant](#home-assistant)
- [Settings in config.json](#settings-in-configjson): your own programs, OBS, Wake-on-LAN, latency, weather for all phones

## Temperatures, fans and frame rate

A dash on the phone means that the PC does not report this reading. **Sensors** in H.A.L.O. on the PC shows where each reading comes from and what is missing.

| Reading | Without any other program | With LibreHardwareMonitor |
| --- | --- | --- |
| CPU load and clock speed, memory, storage, network, uptime, battery | Yes | |
| Graphics load | Yes | |
| Graphics temperature and clock speed | NVIDIA, and others if Windows knows them | More cards, and chips inside some processors |
| Graphics memory | Graphics cards. A chip inside the processor uses the normal memory | |
| Graphics power | NVIDIA | AMD as well |
| Graphics fan | Where the driver reports it | AMD as well |
| CPU temperature | No. Windows does not provide it | Yes |
| CPU and case fans | No | Most desktop PCs, few laptops |
| Frame rate in games | No | No, see [frame rate](#frame-rate) |

### CPU temperature and fans

[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) is a free program that reads the sensors of your PC.

1. Download **LibreHardwareMonitor.zip** from [its release page](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest), extract it and open **LibreHardwareMonitor.exe**. It needs administrator rights.
2. At the first start it offers to install the driver PawnIO. Without it there is no CPU temperature.
3. Choose **Options → Remote Web Server → Run**. H.A.L.O. finds it within a few seconds. Leave **Interface / Port** as it is, because H.A.L.O. looks at `127.0.0.1:8085`. Windows Firewall keeps other devices away from it.
4. To have it every day, also tick **Run On Windows Startup**, **Start Minimized** and **Minimize To Tray** under **Options**.

Another program that offers its readings in the same JSON format works too. Put its address into `hardware_url` in [config.json](#settings-in-configjson).

**ASUS laptops** can try **Sensors → Read ASUS fans…**. It starts a separate reader that Windows may ask you to approve as administrator. The reader cannot change a fan. It ends with **Stop ASUS reader** or when you quit H.A.L.O. Some models do not report a speed.

### Frame rate

Windows does not tell other programs the frame rate of a game. H.A.L.O. can read it from a file that another program keeps writing, for example [PresentMon](https://github.com/GameTechDev/PresentMon):

1. Create the folder `C:\Tools`. Open **Terminal (Admin)**, go to the folder with PresentMon and start it with the name of your game: `.\PresentMon-2.6.1-x64.exe --process_name Game.exe --output_stdout | Out-File -Encoding utf8 C:\Tools\fps.csv`. Do not use its `--output_file`, because that keeps the file locked.
2. In H.A.L.O. on the PC choose **Sensors → Choose FPS file** and select that file.

H.A.L.O. needs a CSV file with the column **MsBetweenPresents** or **FrameTime**, or a JSON file such as `{"fps": 90}`. It ignores data older than eight seconds. **Clear file** stops it. The phone only gets the number.

## Services and repository

Choose **Services** in H.A.L.O. on the PC. Enter a name and the address of something that answers over HTTP, for example `http://127.0.0.1:8080/health`, press **Add or update**, then **Save services**.

H.A.L.O. asks each address every 15 seconds. The phone shows the answer code, the time it took and the last 20 results under **Tools → Developer**. A redirect counts as a warning and is not followed. Use addresses you trust, and keep passwords out of names and addresses.

A service named **Kitna** or **Kitna API** may answer with JSON. A `status` such as `"ok"`, `"degraded"` or `"unhealthy"`, or a boolean `healthy` or `ok`, then becomes a word on the dock.

Below the services you can enter a GitHub repository as **owner/repository**. The phone shows its stars, open issues and recent activity, updated every five minutes. For a private one, put a token into `github_token` in [config.json](#settings-in-configjson).

## Calendar

Export your calendar as an .ics file. In H.A.L.O. on the PC choose **Services → Calendar → Choose .ics file…**, then **Save services**. **Tools** on the phone then shows the next 14 days.

- H.A.L.O. reads the file once a minute, so replace it to update the calendar. It never signs in to a calendar and never writes to one.
- The phone only learns when you are **Busy**. Tick **Show public event titles** to show titles as well. Private and confidential events always stay **Busy**. Places, descriptions, links and guests never leave the PC.
- The file can have up to 2 MB and 2,000 events. Events that repeat daily, weekly, monthly or yearly work. What cannot be read is left out and counted under **Services → Calendar**.

## ESP32 and MQTT

Choose **Services → MQTT** in H.A.L.O. on the PC, tick **Enable MQTT** and enter the broker. **Insert example in empty list** gives you a start. Each list is a JSON object with the names that the dock shows:

```json
{
  "Door": "desk/door",
  "Temperature": {"topic": "desk/env", "field": "temp", "unit": "°C", "stale_after": 90},
  "Humidity": {"topic": "desk/env", "field": "rh", "unit": "%"}
}
```

Here one sensor sends plain text to `desk/door`, and an ESP32 sends `{"temp": 23.5, "rh": 45}` to `desk/env`.

- **Topics** are exact, without wildcards. `field` picks one value of a JSON message.
- **A reading expires** after 90 seconds, or after `stale_after`, from 5 to 86,400 seconds. The dock marks readings that are old, unreadable or retained by the broker.
- **Actions** send a fixed text to a fixed topic, for example `{"Desk light on": {"topic": "desk/light/set", "payload": "ON"}}`. The phone asks before it sends and cannot choose a topic or text. Leave `{}` for sensors only.
- The port is 8883 with TLS and 1883 without. Use an account of its own for H.A.L.O.

Choose **Save services**, then **Stop & quit**, and start H.A.L.O. again. **Tools → Smart devices** on the phone shows the readings and whether the broker answers. When the connection breaks, readings disappear and actions are switched off. Nothing is sent later.

## Home Assistant

Choose **Services → Home Assistant** in H.A.L.O. on the PC, tick **Enable Home Assistant**, and enter the address and a long-lived access token from your Home Assistant profile. Then list what the dock should show:

```json
{"Desk light": "light.desk", "Temperature": "sensor.room_temperature"}
```

Save and start H.A.L.O. again. Every entry is updated every ten seconds. Lights, switches, fans and input booleans get a **Toggle** button, everything else is read only.

Leave a password or token field empty to keep the saved one. If you switch an integration off and save, its settings are deleted from the PC.

## Settings in config.json

Some things have no window yet. Choose **Data folder** in H.A.L.O. on the PC, then **Stop & quit**, edit **config.json** and start H.A.L.O. again. The file already has a line for every setting. Change the lines you need instead of adding them a second time. For example:

```json
{
  "name": "Studio PC",
  "apps": {"Editor": "C:\\Tools\\Editor\\Editor.exe", "Calculator": null},
  "obs": {"host": "127.0.0.1", "port": 4455, "password": "replace-me"},
  "wake": {"Office PC": {"mac": "00:11:22:33:44:55", "broadcast": "192.168.1.255"}},
  "ping_host": ["192.168.1.1", 443],
  "weather": [48.86, 2.35],
  "weather_name": "Paris",
  "weather_region": "France"
}
```

In paths, write two backslashes for each one. If the file is damaged, H.A.L.O. says so at the start and changes nothing.

| Setting | What it does |
| --- | --- |
| `name` | The name of this PC on the dock. Without it, the dock shows the computer name |
| `apps` | Programs the phone may open. H.A.L.O. finds Chrome, Edge, VS Code, Steam, OBS Studio, Spotify, Discord, Notepad and Calculator by itself. `null` takes one away. A phone cannot add a program or an option to it |
| `obs` | Shows whether [OBS Studio](https://obsproject.com/) records or streams, and starts or stops it after a confirmation. In OBS, switch on **Tools → WebSocket Server Settings → Enable WebSocket server** |
| `wake` | Wakes another PC in your network with a button on the dock. That PC must allow Wake-on-LAN in its BIOS and in Windows. In Device Manager also tick **Only allow a magic packet to wake the computer**, or any request can wake it |
| `ping_host` | Measures how long an address and port take to answer, shown as **TCP latency** on **Monitor** |
| `weather`, `weather_name`, `weather_region` | The place for phones that did not choose one of their own |
| `github_token` | A token for the [repository](#services-and-repository). Change both together |
| `hardware_url` | The address of a [hardware monitor](#cpu-temperature-and-fans) that does not run on this PC or uses another port |

H.A.L.O. saves this file as plain text, protected by your Windows account. Do not share it, because it can contain passwords.
