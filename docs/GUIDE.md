# Use H.A.L.O.

Your phone is paired and shows the dock? This page explains what is behind the five buttons at the bottom. If you are not there yet, start with the [setup guide](SETUP.md).

- [Dock](#dock) · [Monitor](#monitor) · [Control](#control) · [Tools](#tools) · [Settings](#settings)
- [Weather](#weather) · [Several PCs on one dock](#several-pcs-on-one-dock) · [What is saved where](#what-is-saved-where)

## Dock

Turn off the phone's rotation lock. Then turn the phone to switch between the wide and the upright layout.

Tap a tile to see the history of that reading. A dash means that there is no reading.

The button at the top right switches the profile:

| Profile | Shows |
| --- | --- |
| Overview | Clock, weather and the readings you chose |
| Gaming | A second layout of your own. It starts with the load and temperature of the graphics |
| PCs | [All your PCs](#several-pcs-on-one-dock). It is listed as soon as this PC watches another one |
| Developer | Service health and repository activity |
| Focus | The timer and your tasks |
| Standby | A large clock in the colors of your theme, with a dot that goes around it once a minute. Tap anywhere to return |

When the connection breaks, the clock keeps running, the readings are marked as offline and the buttons are disabled. The dock reconnects by itself. It never repeats an action from before the break.

**On an iPhone, the upright dock can start a little lower.** iOS 26 to 27.2 blurs a strip below the status bar, and no website can turn that off for an icon that was added before version 0.3.0. A newly added icon has neither the blur nor the distance. You do not need to add yours again: that would delete the tasks, the wallpaper, the weather location and the PC links on this phone, and it needs a new pairing.

## Monitor

Tap a reading to see its graph with the low, average and peak above it. **6 min** switches to the last minute and back. **Sensors** has further readings: battery of the PC, graphics memory, power, fan and clock speeds. In a temperature graph, the dashed line is your alert limit.

The rings beside the graph show the load of CPU, GPU and memory. The marks around them are the threads of the CPU, the number in the middle is the highest temperature, and the dot goes faster when the CPU works harder.

When a part reaches your alert limit, a red alert appears at the top. Tap it to open the graph of that part. It goes away once the part is more than 3 °C below the limit.

Which readings your PC has depends on its hardware. [Temperatures, fans and frame rate](INTEGRATIONS.md#temperatures-fans-and-frame-rate) explains how to get the missing ones.

## Control

- **Audio & display:** volume, mute, microphone, audio output, brightness, and **Lock**, which works at once. Only displays that support it accept a change of brightness.
- **Now playing:** title, artwork and buttons of the program that plays music or video on the PC.
- **Apps and macros:** open the programs that your PC offers. A macro runs up to eight steps and stops at the first one that fails. Earlier steps are not undone.
- **Share:** send files and text to the PC and back, read or set the clipboard, take a screenshot.
- **Power:** sleep, restart and shut down. Each asks for a confirmation, which expires after 20 seconds.

What a phone may do is decided on the PC, see [device access](../SECURITY.md#device-access).

## Tools

- **Focus timer and tasks.** A reminder shows while H.A.L.O. is open on the phone and stays until you tap it. One that came due while the phone was locked or the PC was off is there when you return. Tasks stay on the phone and do not reach its calendar.
- **Calendar.** Shows the next 14 days of an [exported calendar](INTEGRATIONS.md#calendar) next to your tasks.
- **Services, repository, smart devices.** Whatever you connected under [integrations](INTEGRATIONS.md).

## Settings

- **Dashboard:** change the layout of Overview and Gaming, separately for wide and upright. Hide a reading to free its place, make another one wider, or add a new one. **Copy from portrait** and **Copy from landscape** start from the other layout. **Copy from another display** takes over the look of another phone.
- **Appearance:** the themes Orbit, Pulse, Daylight, Ember and AMOLED Black, a wallpaper and an accent color.
- **Display:** a second theme for the night, the 24-hour clock, and when standby starts. **Shift standby clock slightly** protects the screen.
- **Animations** switches all movement on or off. H.A.L.O. also follows **Reduce Motion** on iPhone and **Remove animations** on Android.
- **Keep screen awake** is on for new phones and works while the dock is visible. An iPhone needs iOS 18.4 for it. The phone can still turn the screen off, for example to save power. For long sessions use a comfortable brightness, a charger and good ventilation.
- **PCs & permissions:** what this phone may do, and links to the docks of other PCs.
- **Connections:** makes a QR code for your Wi-Fi, for guests. What you type stays on the screen.

Tap the name of the PC at the top to see its address, the version, and when the pairing ends. **Check connection** measures how fast the PC answers.

## Weather

The phone needs the permission **Connected services** for this, see [device access](../SECURITY.md#device-access). Then open **Tools → Weather** and choose a city. Tap the temperature on the dock to see the next six hours, five days, sunrise and sunset, humidity, wind and air quality. Times are those of the place. Tap the unit to switch between Celsius and Fahrenheit.

**Use current location** asks the phone for its position once, and then every 15 minutes while the dock is visible. The phone rounds the position to two decimal places, which is about a kilometer, before it leaves the phone, and does not save it. **Stop using location** returns to the city.

The PC gets the forecast from [Open-Meteo](https://open-meteo.com/) and keeps it for 15 minutes. If that fails, the dock marks the old forecast and hides it after an hour. Air quality comes from the [CAMS forecast via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api).

## Several PCs on one dock

<img src="images/pcs.png" width="560" alt="The dock with three PCs and their load, memory and temperature">

One phone can show all your PCs. The PC that serves the phone asks the others, so the phone needs no further certificate or pairing. It only learns their load, temperatures and uptime. Program names, media titles and files stay where they are, and nothing can be controlled this way.

1. **On the PC you want to see**, choose its Ethernet or Wi-Fi address, check **Remember this connection at startup** and press **Connect**. Let H.A.L.O. start when you sign in. Then choose **Other PCs → New code**.
2. **On the PC that your phone uses**, choose **Other PCs**. Enter the link and the code within three minutes and press **Add PC**.
3. **On the phone**, tap the profile name at the top right and choose **PCs**. If it is not listed, give the phone **Connected services** access with **Edit permissions**.

The code has eight digits, which work once, and sixteen characters that stand for the certificate of that PC. H.A.L.O. checks the characters before it sends the digits, so there is nothing to compare by eye. A code for a phone does not work here, and this one does not work on a phone.

| State | Meaning |
| --- | --- |
| Offline | The PC sleeps, H.A.L.O. is closed there, nobody has signed in yet, or the network is down. It returns by itself. |
| Renew on Windows | The session ended after 90 days or was revoked on that PC. Under **Other PCs** select the PC, which fills in its link, and add it again with a new code. |
| Check on Windows | Something with another certificate answers at this link. It got no data. That PC may have renewed its certificate, which happens once a year, or the address now belongs to another device. Add the PC again with a new code. |
| No data | The phone lost the connection to its own PC, so it cannot know about the others. |

- If the name of the other PC is not found although both run, the network does not pass such names on. [Some routers do that](CONNECTION.md#when-the-local-link-is-not-found). On the other PC clear **Stable phone link**, press **Connect** and use the address link it shows. Reserve that address in your router.
- **Remove selected** also ends the session on the other PC. If that PC is off at the time, revoke the entry marked **Another PC** in its device list later.
- If a PC cannot be added, **agent.log** in the data folder has the exact reason.

To *control* another PC, open its own dock on the phone and pair with it. **Settings → PCs & permissions** keeps the links.

## What is saved where

**The PC keeps the look of each display:** theme, layout, macros, app shortcuts and display settings. A phone that lost its storage gets them back by itself. A newly paired phone is asked once whether it wants the look of another display. The PC keeps the twelve newest looks, also after you revoke a display.

**The phone keeps** tasks, wallpaper, weather location and PC links. On an iPhone, deleting the icon removes them. On Android they stay in Chrome until you delete the data of this site there.
