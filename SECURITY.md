# Security and privacy

H.A.L.O. runs on your PC and talks to your phone directly, inside your own network. There is no account, no server of ours and no usage statistics.

## Device access

A phone gets in with a code of eight digits that you create on the PC. The code works once and for three minutes. You decide what each phone may do:

| Access | What the phone can do |
| --- | --- |
| Always included | See PC readings, program names, sound levels and media titles, and the names and layouts of your other displays |
| PC controls & apps | Lock, adjust sound and brightness, switch outputs, control media and open the programs that your PC offers |
| Sleep, restart & off | Request power changes after an extra confirmation that expires in 20 seconds |
| Files, clipboard & screenshots | Send or read text, take screenshots and exchange files |
| Connected services | View weather, air quality and your other PCs, read the integrations you set up and use their approved controls |

- **Change it:** select the row of the phone in the Windows app and choose **Edit permissions**. **Settings → PCs & permissions** on the phone shows the same six characters as the row. It takes effect within seconds.
- **End it:** choose **Revoke selected**. Every pairing also ends by itself after 90 days.
- A phone can only open the programs, send the MQTT messages and switch the devices that you listed on the PC. It cannot choose a command, a path or an address.
- Give access only to phones you trust. Screenshots and the clipboard can contain private things.

## What stays on the PC

**Data folder** in the Windows app opens `%LOCALAPPDATA%\MT Studio\HALO`. It has the settings, the pairings, the last 1,000 actions, the certificates and the log. Pairings are only stored as a hash. Passwords and tokens that you enter for integrations are stored there as plain text, protected by your Windows account.

Files from a phone arrive in **Inbox**, up to 32 MB each. Look at them before you open them. The phone can fetch what you put into **Outbox**.

## What goes to the internet

Nothing, until you switch it on:

| Feature | Who gets what |
| --- | --- |
| Weather | [Open-Meteo](https://open-meteo.com/) gets the place, rounded to about a kilometer, and the text of a city search |
| Repository activity | GitHub gets the name of the repository |
| Services, Home Assistant, MQTT, OBS, other PCs | The addresses you enter, usually in your own network |

## Keep it inside

- Connect H.A.L.O. only to networks you trust, and never forward its ports in your router. For access from outside use a [private VPN](docs/CONNECTION.md#from-outside-with-tailscale).
- The connection is encrypted. Do not skip a certificate warning on the phone. It means that something else may answer in place of your PC.
- H.A.L.O. needs no administrator rights. Do not start it as administrator. Two buttons ask for them: **Allow phones** once, to add [one rule](docs/CONNECTION.md#firewall) to Windows Firewall, and on ASUS PCs **Read ASUS fans…** each time, for a [separate reader](docs/INTEGRATIONS.md#cpu-temperature-and-fans).

## Report a security problem

Please do not open a public issue. Write to [official.mtstudio.dev@gmail.com](mailto:official.mtstudio.dev@gmail.com?subject=H.A.L.O.%20security) with the version and the steps to see the problem. Fixes go into the [newest version](https://github.com/MT-Studio-dev/H.A.L.O./releases/latest); older versions do not get updates.
