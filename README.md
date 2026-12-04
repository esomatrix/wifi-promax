# Wifi ProMax

See what your Wi-Fi is doing, in plain words, and get told what to do about it. For macOS, Windows and Linux, in English, Arabic and Swedish.

![The dashboard on a good Wi-Fi: "Nothing to do", 100% steady, Smooth](docs/shot-good.png)

*A real Wi-Fi, measured by Wifi ProMax. The colors are made stronger.*

**New here? Open the [product page](https://esomatrix.github.io/wifi-promax/).** It explains Wifi ProMax and has the download buttons.

**Did it help you?** Please press **Star** at the top of this page. It helps other people find it.

| Part | What it is | Needs |
|---|---|---|
| **Speed ProMax** | A page that tells you if the slow part is your Wi-Fi or your provider | Any browser |
| **Wifi ProMax** | A page on your own computer that shows your Wi-Fi second by second | Mac, Windows or Linux |

Neither one uses AI, and neither one changes any setting. A separate project, [Wifi ProMax Tuner](https://github.com/esomatrix/wifi-promax-tuner), lets a coding agent change settings for you.

## Wifi ProMax, the dashboard

It answers these questions without any jargon:

1. **What should I do?** One box at the top with one piece of advice, such as "Your Wi-Fi is fine. The slow part is your internet provider. Call them and read out these numbers."
2. **Is my Wi-Fi okay right now?** One word: Smooth, Hiccuping, Rough or Offline.
3. **Who is on my Wi-Fi?** Every device that answers. Give each one a name you recognise, and anything that joins later is marked **New device**.
4. **When is it bad?** It remembers the last week and tells you which hours of the day are roughest.
5. **What is around me?** The networks in range, with the ones that share your channel.
6. **What is using my internet?** On a Mac and on Linux, the apps that send and receive the most. On Windows, the apps that are connected, without speeds. Only for the computer it runs on.

It also draws **where the delay happens**: your computer, your router and the internet in a row, with moving dots that slow down on the slow part. Under that come signal, speed and delay, and a 60-second chart with one line for your router and one for the internet. On a Mac it runs a test that tells you whether AirDrop is causing the stalls.

**Languages:** press **English**, **العربية** or **Svenska** at the top. Arabic also switches the page to right-to-left layout.

### Get it

No account is needed. The apps bring everything they need, including Python.

| Your computer | Download version 1.3.0 |
|---|---|
| Mac (Apple or Intel chip, macOS 11 or newer) | [Wifi-ProMax-1.3.0-mac.dmg](https://github.com/esomatrix/wifi-promax/releases/download/v1.3.0/Wifi-ProMax-1.3.0-mac.dmg) |
| Windows 10 or 11 (most PCs) | [Wifi-ProMax-1.3.0-windows-x64-Setup.exe](https://github.com/esomatrix/wifi-promax/releases/download/v1.3.0/Wifi-ProMax-1.3.0-windows-x64-Setup.exe) |
| Windows on ARM | [Wifi-ProMax-1.3.0-windows-arm64-Setup.exe](https://github.com/esomatrix/wifi-promax/releases/download/v1.3.0/Wifi-ProMax-1.3.0-windows-arm64-Setup.exe) |
| Ubuntu or Debian (most PCs) | [wifi-promax_1.3.0_amd64.deb](https://github.com/esomatrix/wifi-promax/releases/download/v1.3.0/wifi-promax_1.3.0_amd64.deb) |
| Ubuntu or Debian on ARM | [wifi-promax_1.3.0_arm64.deb](https://github.com/esomatrix/wifi-promax/releases/download/v1.3.0/wifi-promax_1.3.0_arm64.deb) |

**These are test builds. Please know this first:**

- **Mac:** Apple has not notarized the app, so your Mac stops it the first time.
- **Windows:** the setup programs are not signed, so Windows may show a warning. They have **not yet been installed on a real Windows PC**.
- **Linux:** the packages were tried on Debian only.

**On a Mac:** open the file and drag **Wifi ProMax** onto **Applications**. Open it from there. The Mac says **Not Opened**: press **Done**. Open **System Settings**, **Privacy & Security**, scroll to the bottom and press **Open Anyway**. Press it again and use Touch ID or your Mac password. If it asks about your local network or location, press **Allow**, so it can see your devices and the names of nearby Wi-Fi.

**On Windows:** open the file. If a blue warning shows, press **More info**, then **Run anyway**. Press **Install**, then **Finish**. Later you find it in the Start menu.

**On Ubuntu or Debian:** open a terminal in your Downloads folder and run the line below. It asks for your password. Then open **Wifi ProMax** from your apps menu.

```bash
sudo apt install ./wifi-promax_1.3.0_*.deb
```

To stop Wifi ProMax, close its window. To let it remember your week, leave it open. On Windows, a build made from this source also puts an icon next to the clock: minimize the window to keep only the icon.

#### Without installing an app

This way needs Python 3, which is free.

**Mac and Linux:** open Terminal, paste this line and press Return. It asks for no password. [See what it does](docs/start.sh).

```bash
curl -fsSL https://esomatrix.github.io/wifi-promax/start.sh | sh
```

It makes one folder named `Wifi ProMax` in your home folder. Run the same line again to update. Delete the folder to remove it. On a Mac, Python comes with Apple's command line tools, and your Mac offers to install them if they are missing. On Linux, Python is usually there already.

**Windows:** [download wifi-promax-windows.zip](https://github.com/esomatrix/wifi-promax/releases/latest/download/wifi-promax-windows.zip), right-click it and choose **Extract All**, then double-click **Start Wifi ProMax.bat**. If Python is missing, it offers to install it.

Zip files for [Mac](https://github.com/esomatrix/wifi-promax/releases/latest/download/wifi-promax-mac.zip) and [Linux](https://github.com/esomatrix/wifi-promax/releases/latest/download/wifi-promax-linux.zip) are there too. On every system your browser opens `http://127.0.0.1:8765`.

The list of nearby networks on Linux needs NetworkManager (`nmcli`).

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
- Each test downloads for 8 seconds, at most 40 MB, from Cloudflare's public speed test, so Cloudflare sees the visitor's internet address. Results stay on the page.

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
| Mac app 1.3.0 | Opened, quit, reopened and force-closed on a real Mac with an Apple chip. The Intel part was run with Apple's Rosetta. **Not yet tried on a real Intel Mac** |
| Windows setup programs 1.3.0 | Their contents were checked against this source. **Not yet installed or opened on any Windows PC** |
| Linux packages 1.3.0 | The dashboard was started on Debian, on both kinds of computer. The app window was tried on ARM only. **Not yet tried on Ubuntu** |
| Dashboard on macOS 15 | Tested on a real Mac |
| Dashboard on Windows | Starts and passes its tests on GitHub's Windows computers. **Not yet run on a home computer with Wi-Fi** |
| Dashboard on Linux | Starts and passes its tests on GitHub's Linux computers. **Not yet run on a home computer with Wi-Fi** |
| Download packages | The Windows and Linux ones are built and started for every change, the Mac one before each release. The trust warnings and the Python install on Windows are **not yet tried by a person** |
| Apps using the internet | Checked against a download limited to 8.2 Mbps: on Windows and Linux for every change, on a Mac before each release. An app that closes during the check is missed. Linux also misses traffic that is not TCP, such as many video calls. Windows shows connections, not speeds. It works without administrator permission |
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

```bash
python3 tests/test_downloads.py
```

```bash
python3 tests/check_apps.py
```

The first checks the text readers and decisions. The second starts the real dashboard for a few seconds and checks that it answers. The third checks the web page's sums and decisions. The fourth builds the download packages and starts the one for your system. The fifth downloads 10 MB at a known speed and checks that the app list sees it. All five run on Windows and Linux for every change, through GitHub Actions, and on a Mac before each release.

```
dashboard/                  the live dashboard
  server.py                 measuring service and local web page
  advice.py                 picks the one thing to do
  apps.py                   which apps use the internet
  memory.py                 the week's history and the names you give devices
  platform_mac.py           how to read things on macOS (also _win and _linux)
  dashboard.html            the page, in English, Arabic and Swedish
  demo.py                   made-up data for --demo and the screenshots
  scan.swift                lists nearby networks on macOS
mac/                        makes the Mac app: sh mac/build.sh
windows/                    makes the Windows setup programs: sh windows/build.sh
linux/                      makes the Ubuntu and Debian packages: python3 linux/build.py
downloads/                  makes the zip files: python3 downloads/build.py
web/                        the web check (plain files, wording in text-en.js, text-ar.js, text-sv.js)
tests/                      automatic checks
docs/                       product page and screenshots (made-up data only)
```

The dashboard uses only what ships with Python and the operating system. It installs nothing.

A few internal names keep the project's earlier name, so that existing data is not lost: the data folder is called `WifiTuner`, and settings start with `WIFITUNER_`.

## Credits and license

All code here is new, under the [MIT license](LICENSE). Two of the dashboard's diagrams follow a report by **Omar M. El Monayar**: the row that shows where the delay happens, and the chart that compares Wi-Fi with the internet.
