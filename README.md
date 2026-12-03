# Wifi ProMax

See what your Wi-Fi is doing, in plain words, and get told what to do about it. For macOS, Windows and Linux, in English, Arabic and Swedish.

![The dashboard, showing made-up demo data](docs/dashboard-top.png)

*The picture shows made-up demo data, not a real network.*

There is also a [product page](docs/index.html) that explains Wifi ProMax to people who have never seen it.

| Part | What it is | Needs |
|---|---|---|
| **Speed ProMax** | A page that tells you if the slow part is your Wi-Fi or your provider | Any browser |
| **Wifi Dashboard ProMax** | A page on your own computer that shows your Wi-Fi second by second | Python 3 |

Neither one uses AI, and neither one changes any setting. A separate project, [ProMax Tuner](https://github.com/esomatrix/wifi-promax-tuner), lets a coding agent change settings for you.

## Wifi Dashboard ProMax

It answers these questions without any jargon:

1. **What should I do?** One box at the top with one piece of advice, such as "Your Wi-Fi is fine. The slow part is your internet provider. Call them and read out these numbers."
2. **Is my Wi-Fi okay right now?** One word: Smooth, Hiccuping, Rough or Offline.
3. **Who is on my Wi-Fi?** Every device that answers. Give each one a name you recognise, and anything that joins later is marked **New device**.
4. **When is it bad?** It remembers the last week and tells you which hours of the day are roughest.
5. **What is around me?** The networks in range, with the ones that share your channel.

It also draws **where the delay happens**: your computer, your router and the internet in a row, with moving dots that slow down on the slow part. Under that come signal, speed and delay, and a 60-second chart with one line for your router and one for the internet. On a Mac it runs a test that tells you whether AirDrop is causing the stalls.

**Languages:** press **English**, **العربية** or **Svenska** at the top. Arabic also switches the page to right-to-left layout.

### Start it

| System | Do this |
|---|---|
| macOS | Open Terminal, type `sh ` (with the space), drag `start-dashboard.sh` onto the window, press Return |
| Windows | Double-click `start-dashboard.bat` |
| Linux | Run `sh start-dashboard.sh` |

Your browser opens `http://127.0.0.1:8765`. Close the small window that appeared to stop it. To let it remember your week, leave that window open.

You need Python 3:

- **macOS:** it comes with Apple's command line tools. If it is missing, run `xcode-select --install`.
- **Windows:** run `winget install Python.Python.3.12`.
- **Linux:** it is usually there already. The list of nearby networks needs NetworkManager (`nmcli`).

### Look before you run it

Full-page pictures, all with made-up data: [on a Mac](docs/dashboard-mac.png), [on Windows](docs/dashboard-windows.png), [in Arabic](docs/dashboard-arabic.png) and [in Swedish](docs/dashboard-swedish.png).

To open the dashboard with that same made-up data, without measuring anything on your network:

```bash
python3 dashboard/server.py --demo --open
```

### What it can and cannot do

- It only watches. It **cannot change any setting** on your computer or your router.
- It **cannot remove a device** from your network. To lock out devices you don't know, change your Wi-Fi password on the router.
- It lists devices on the network your computer is on. If you have a second router behind the first, devices on that one are not listed.
- Phones often hide their name, so they show up as "Unnamed phone, tablet or laptop" until you name them.
- A phone set to change its hidden identity now and then will show up as a new device again.
- It remembers your week only while its program is running. It does not start by itself when you log in.

## Speed ProMax (web check)

Open it at https://wifi-promax.vercel.app

`web/` holds a small page that needs no install and works in phone browsers. To host your own copy, put the folder on any web host that serves HTTPS.

It measures twice: next to the router, then where you usually sit. Comparing the two tells you whether the Wi-Fi or the provider is the likely cause. It is an estimate.

- A web page cannot see the router, the signal, the devices or nearby networks. Only the dashboard can.
- Each test downloads up to 9 MB from Cloudflare's public speed test, so Cloudflare sees the visitor's internet address. Results stay on the page.

## Safety and privacy

- **Local only.** The dashboard listens on `127.0.0.1`, which only your own computer can reach. It refuses requests that arrive under any other name.
- **What leaves your computer:** while the page is open, one tiny ping a second to `1.1.1.1`. The speed test talks to `speed.cloudflare.com` when you press its button (about 10 MB). Nothing else.
- **What stays inside your home:** pings to your own router. With the page closed, the program sends five of them a minute so it can remember the week. Start it with `--no-memory` to turn that off.
- **Your data stays with you.** Network names, device names, the names you type and the week's history are kept in one folder on your computer and sent nowhere.
- **No passwords.** Nothing here asks for, stores or types a password.
- **Names are treated as text.** A Wi-Fi name or device name is chosen by its owner. They are displayed and never acted on.

## What has been tested

| Part | Status |
|---|---|
| Dashboard on macOS 15 | Tested on a real Mac |
| Dashboard on Windows | **Not yet run on a real Windows computer.** Its text readers pass tests against sample output |
| Dashboard on Linux | **Not yet run on a real Linux computer.** Its text readers pass tests against sample output |
| Web check | Tested in a desktop browser at phone size. Runs on a public host. **Not yet run on a real phone** |
| Arabic and Swedish | Checked on screen by the tool that wrote them. **Not yet reviewed by native-speaking editors** |

If you run any of the untested parts, please report what happened. That is the most useful contribution right now.

## For contributors

```bash
python3 -m unittest discover -s tests -v
```

```bash
python3 tests/smoke.py
```

```bash
node tests/test_web.js
```

The last one checks the web page's sums and decisions. The first checks the text readers and decisions. The second starts the real dashboard for a few seconds and checks that it answers. Both run on macOS, Windows and Linux for every change, through GitHub Actions.

```
dashboard/                  the live dashboard
  server.py                 measuring service and local web page
  advice.py                 picks the one thing to do
  memory.py                 the week's history and the names you give devices
  platform_mac.py           how to read things on macOS (also _win and _linux)
  dashboard.html            the page, in English, Arabic and Swedish
  demo.py                   made-up data for --demo and the screenshots
  scan.swift                lists nearby networks on macOS
web/                        the web check (plain files, wording in text-en.js, text-ar.js, text-sv.js)
tests/                      automatic checks
docs/                       product page and screenshots (made-up data only)
```

The dashboard uses only what ships with Python and the operating system. It installs nothing.

A few internal names keep the project's earlier name, so that existing data is not lost: the data folder is called `WifiTuner`, and settings start with `WIFITUNER_`.

## Credits and license

All code here is new, under the [MIT license](LICENSE). Two of the dashboard's diagrams follow a report by **Omar M. El Monayar**: the row that shows where the delay happens, and the chart that compares Wi-Fi with the internet.
