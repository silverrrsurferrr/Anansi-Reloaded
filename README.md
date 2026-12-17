<div align="center">

# Anansi Reloaded
### The software your Razer Anansi keyboard deserves

**M1–M5 macro keys and T1–T7 thumb keys · Gaming mode · 31 lighting effects · Music visualizer · Macro & gaming LEDs · Per-app profiles: in one fast, free app for Windows 10 and 11.**

[![Download for Windows](https://img.shields.io/badge/Download-Windows%20.exe-44d62c?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases/latest)
[![Latest release](https://img.shields.io/github/v/release/silverrrsurferrr/Anansi-Reloaded?style=for-the-badge&color=4d8dff)](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/silverrrsurferrr/Anansi-Reloaded/total?style=for-the-badge&color=ff4dff)](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases)

![Anansi Reloaded: live lighting preview of the Razer Anansi keyboard with the Lava Lamp effect](docs/lighting.png)

</div>

---

## Bring your Razer Anansi into the modern era

The **Razer Anansi** MMO gaming keyboard was only ever supported by the old **Razer Synapse 2**, which is no longer developed and only offered a few basic lighting options. **Anansi Reloaded** is a modern alternative that unlocks lighting the keyboard was never given before. It doesn't do everything Synapse did: see [what it doesn't do](#what-it-doesnt-do).

It's a single, portable `.exe`. Download it, double-click it, and your Anansi comes back to life. There's no installer, no account, no ads and no telemetry.

- ⌨️ **Macro keys M1–M5 and thumb keys T1–T7:** click one in Key Lab or on the Macro Keys page to give it shortcuts, macros you can record and edit step by step, mouse clicks and scrolling, text, media keys, app launches, profile and lighting controls
- 🛡️ **Gaming mode:** block the Windows keys, and Alt + Tab or Alt + F4 if you like, with the green LED lit while it's on
- 📥 **Import from Razer Synapse 2:** bring over your exported Anansi profiles
- 🔄 **Updates itself** from GitHub, checked against GitHub's checksum, with a button in Settings if you'd rather choose when
- 🌈 **31 lighting effects**, from classic breathing and spectrum to strobe, fire, thunderstorm, ocean, lava lamp and synthwave
- 🎵 **Music visualizer** that lights the keyboard to whatever your PC is playing (no microphone needed)
- 🖥️ **Screen ambience** that matches the backlight to the colours on your monitor
- 🔴🟢 **Control the macro (red) and gaming (green) LEDs:** Caps Lock, Num Lock, music beat, CPU load, keypress flash and more
- 🔔 **Notification flash:** the keyboard pulses when Discord, Teams or any app wants your attention
- 🎮 **Per-game profiles** that switch automatically when you open a game or app
- 🧩 **Hidden onboard modes:** hardware breathing and blink modes that Synapse never exposed, saved on the keyboard
- 🪶 **Near-zero background use:** the tray service uses about 0% CPU and a few MB of RAM

> The top-down picture of your Anansi in the app lights up live with exactly what the keyboard is showing.

---

## Features

### Lighting effects
![All 31 lighting effects for the Razer Anansi](docs/effects.png)

Every effect has its own controls (colours, palettes, speed and more), and changes apply to the keyboard instantly.

| Group | Effects |
| --- | --- |
| **Classic** | Static, Breathing (any colours, any speed), Spectrum (your speed and saturation), Colour Cycle (your own palette), Lights Off |
| **Dynamic** | Strobe (up to 30 flashes per second), Emergency lights, Fire, Thunderstorm, Heartbeat, Aurora, Morse Beacon (blinks any message), Synthwave, Cyber Glitch |
| **Nature** | Lava Lamp, Ocean Swell, Candlelight (real flame temperature in Kelvin), Fireflies, Nebula |
| **Reactive** | Reactive (flash on every keypress), Typing Heat (colour follows your typing speed), Audio Visualizer, Chromesthesia (the pitch of the music sets the colour), Screen Ambience, System Load (CPU meter) |
| **Wellbeing** | Breathing Coach (guided box, 4-7-8 and coherent breathing), Focus Timer (a Pomodoro timer on your keyboard) |
| **Onboard** | Static, Spectrum, Breathing and Blink, saved on the keyboard itself, so they keep working without the app or on another PC |

### Macro keys (M1–M5) and thumb keys (T1–T7)
![Macro key remapping for the Razer Anansi M1–M5 keys](docs/macros.png)

Give each of the Anansi's five macro keys and seven thumb keys its own job, with no Synapse needed. Pick a key on the **Macro Keys** page, or just click it on the keyboard in **Key Lab**:

| Action | What it does |
| --- | --- |
| **Shortcut** | Any key or combination (Ctrl + Shift + M, F5, Alt + Tab…). Optional **hold mode** keeps it pressed while you hold the macro key, for movement, sprint or push-to-talk |
| **Macro** | Record keys, mouse buttons and scrolling with their real timing, then edit the steps: reorder, delete, change a key or delay, or insert presses, clicks and pauses. Play it once, up to 99 times, **while held** or **toggled** on and off. Use the recorded timing, a fixed delay or full speed |
| **Text** | Types a phrase, in any language, emoji included. **Smart text** fills in `{date}`, `{time}`, `{datetime}`, `{weekday}`, `{clipboard}`, `{counter}` (or `{counter:name}`, counted separately and remembered) and `{random:a\|b\|c}` each time it types |
| **Timer** | A cooldown key: press it to start a countdown for a spell, grenade or break. The macro LED blinks while it runs (faster for the last 5 seconds), then the keyboard pulses green and a popup says it's ready. The Anansi has a single backlight colour, so it can't light one key. Optional beep, and pressing again can restart or cancel |
| **Mouse** | Left, right, middle, double, back or forward click, or scroll. A button can stay held while you hold the key |
| **Media** | Play/pause, next, previous, stop, volume up/down, mute |
| **Launch** | Opens a program, shortcut, file, folder or website |
| **Profile / Lighting** | Switch profile, turn the lights on/off, change effect or brightness |
| **Disable** | Switch the key off so stray presses do nothing |

- **Set up in one press.** The macro keys don't have codes of their own: each sends whatever key is stored for it in the keyboard. Press a macro key once and the app learns it. If it shares its code with a real key (for example, keys you set in Synapse), the app tells you so.
- **Thumb keys:** the T1–T7 keys usually send Ctrl, Shift and Alt combinations. A thumb key set up like that runs its action when you **tap** it (press and let go quickly, with no other key or click), and keeps working as a normal modifier when you hold it or use it in shortcuts like Ctrl + C. A shortcut or mouse button can instead be **held** while you hold the thumb key: switch that on per key. Because the keyboard sends the same signal for both, your real modifier then does the same when held on its own for a quarter of a second, so keep it to a game profile.
- **Per profile:** macros belong to a profile, so linking a profile to a game gives you game-only macros.
- **Layers:** pick one key as the **layer key** and hold it: every other key does its Layer 2 action while it is held (12 keys become 24). A key with no Layer 2 action works as normal.
- **Record on the fly:** press <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Insert</kbd> (global hotkeys on), or use the button or tray menu, type your keys, press the same shortcut to finish, then press the M or T key to store it there. <kbd>Esc</kbd> cancels.
- Macro output is sent with game-friendly scan codes, never triggers another macro, and never leaves a key stuck down. Changing profile or quitting stops anything still running.
- Pressed macro keys light up live in Key Lab and on the Macro Keys page.

### Macro and gaming LEDs
The Anansi's red **macro LED** and green **gaming LED** can each show something useful: Caps Lock, Num Lock or Scroll Lock, slow blink, keypress flash, music beat, CPU over 80%, fast typing, follow the backlight, or let the effect drive them (Breathing Coach shows green for in and red for out).

### Profiles and automatic switching
- Create as many profiles as you like (Default, Gaming, Music, Movie…)
- **Link a profile to an app:** it switches the moment that game or app comes to the front, then switches back
- **Global hotkeys:** <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>PgUp</kbd> / <kbd>PgDn</kbd> changes profile, <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>End</kbd> turns the lights off, <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Home</kbd> toggles gaming mode
- Export and import profiles to share them

### Gaming mode
Turn it on in **Settings**, from the tray menu or with <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Home</kbd>. It blocks the Windows keys, and optionally Alt + Tab and Alt + F4, and lights the green gaming LED. The choice is saved with each profile. While it's on it applies to every keyboard on the PC, and it needs the app running.

### Coming from Razer Synapse 2
Export your profiles from Synapse, then choose **Profiles → Import from Synapse**. Only Razer Anansi profiles are imported: the profile name, backlight, gaming mode, linked program and what M1 to M5 and T1 to T7 were set to (a key, a combination or disabled). Remaps of ordinary keys, Synapse macros and other assignment types don't carry over, and the app lists what it left out.

### What it doesn't do
Compared with Synapse 2 on the Anansi:

- Remap ordinary keys (only M1 to M5 and T1 to T7 are programmable)
- Keep a shared macro library
- Light a single key: the Anansi's backlight is one colour for the whole board
- Control other Razer devices, or the microphone volume and mute
- Sync profiles to the cloud
- It may not work while a game or program **run as administrator** is in front: Windows stops ordinary apps
  from sending input to it, and may hide its keystrokes from them.

### Key Lab
- **Key tester** for every key, including the M1 to M5 macro keys once they're set up
- **N-key rollover test**, live **typing speed (WPM)** and a **heatmap** of the keys you use most

### Night Shift and Notification Flash
![Settings: Night Shift and Notification Flash](docs/settings.png)

- **Night Shift:** dims and warms every effect at night, with smooth 30-minute fades
- **Notification Flash:** a new message, incoming call, game invite or finished download makes the keyboard pulse over your current effect. Give each app its own colour, and it skips full-screen games and video.
- **Lights off when the PC is locked** or after a chosen idle time
- **On-air light:** while any app is using your microphone, the keyboard turns a colour you pick (red by default), solid or pulsing, with a popup. It reads the Windows privacy record that drives the microphone indicator and never listens to anything.
- **On-screen popups:** small click-through messages for profile changes, layers, timers and recording, at the bottom or top of the screen.
- **Chatter filter:** a worn switch that types a letter twice is ignored if it repeats within a few milliseconds (you pick how many), and the Settings page lists which keys have been doubling up. It is off by default; some anti-cheat systems dislike programs that filter keys, so leave it off in games that care.

### Built to be light
- The settings window only exists while it's open. Close it and only a tiny native tray service keeps your lighting running.
- Effects that don't move put the engine to sleep, and only changed frames are sent to the keyboard.
- The service runs in Windows **efficiency mode**, and the keyboard hook is only active when an effect needs keystrokes.
- 30, 60 or 120 fps animation, with perceptual (gamma) correction for smooth fades

---

## Download and install

1. Go to **[Releases](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases/latest)** and download **`Anansi-Reloaded.exe`**.
2. Plug in your Razer Anansi and double-click the exe.
3. Pick an effect. Changes apply live: there's no Apply button.

**Requirements:** Windows 10 or 11 (64-bit) and a Razer Anansi keyboard (USB). The WebView2 runtime is built into Windows 11 and most Windows 10 PCs.

> **"Windows protected your PC"?** The exe isn't code-signed yet, so SmartScreen may warn you the first time. Click **More info → Run anyway**. The full source code is in this repository if you'd rather check it or build it yourself.

> **Tip:** close Razer Synapse before using this app so the two don't fight over the lighting. The app warns you if Synapse is running and can close it for you.

---

## FAQ

**Is there Razer Anansi software for Windows 10 or Windows 11?**
Yes, this one. Anansi Reloaded is an unofficial, modern alternative to Razer Synapse 2 for the Anansi, and it runs on Windows 10 and 11. See [what it doesn't do](#what-it-doesnt-do).

**Where can I download a Razer Anansi driver?**
The Anansi works as a normal keyboard with the driver built into Windows. Anansi Reloaded adds lighting control, LED control, profiles, macro and thumb keys and gaming mode.

**How do I change the backlight colour on the Razer Anansi?**
Open the app → **Lighting** → **Static** → pick a colour. Or choose any of the 31 effects.

**Can the Razer Anansi do strobe, breathing or rainbow lighting?**
Yes. Strobe, Breathing, Spectrum (rainbow), Colour Cycle and many more are on the **Lighting** page. Breathing and Blink can also be saved on the keyboard itself under **Onboard**.

**Can the Anansi's lights react to music?**
Yes. **Audio Visualizer** and **Chromesthesia** listen to whatever your PC is playing, with no microphone needed.

**Does my lighting stay when the app is closed?**
Close the window and the tray service keeps every effect running. Quit completely and the keyboard goes back to its **onboard** lighting, which you can set on the **Device & Onboard** page.

**Can I remap the M1 to M5 macro keys or T1 to T7 thumb keys on the Razer Anansi?**
Yes. Click the key in **Key Lab** (or pick it on the **Macro Keys** page), press it once so the app learns it, then choose a shortcut, recorded macro, text, media key, app launch or lighting control.

**My Razer Anansi stopped working, its lights are off and Windows shows "Razer Bootloader". How do I fix it?**
The keyboard is stuck in firmware-update mode. Unplugging won't clear it. Run Razer's official firmware updater, [Razer_Anansi_FirmwareUpdater_v1.02.exe](https://dl.razerzone.com/drivers/Anansi/win/Razer_Anansi_FirmwareUpdater_v1.02.exe), with the keyboard plugged in, and it will be back in about a minute. Anansi Reloaded spots this state, shows the fix, and links to the updater. The app can't cause it: its protocol layer refuses every command except reads and lighting commands, so device-mode and firmware commands never reach the keyboard.

**How do I update Anansi Reloaded?**
You don't have to. From version 1.3.0 the app checks its GitHub releases a few times a day and updates itself while its window is closed, keeping all your profiles and settings. You can also press **Check for updates** in **Settings → Updates**, or turn automatic installs off there. Every download is checked against the SHA-256 checksum GitHub publishes before it replaces anything. Older versions (before 1.3.0) need one manual download from the [Releases page](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases/latest).

**Does it work with other Razer keyboards (BlackWidow, Lycosa, Naga)?**
It's made specifically for the Razer Anansi (USB ID 1532:010F). Other keyboards won't be detected.

---

## Build from source

```powershell
git clone https://github.com/silverrrsurferrr/Anansi-Reloaded.git
cd Anansi-Reloaded
pip install -r requirements.txt
python app.py            # open the app
python app.py --tray     # start in the tray only
```

Run the tests (no keyboard needed; the USB layer is stubbed):

```powershell
python -m unittest discover tests
```

Build the single-file exe:

```powershell
pip install pyinstaller
python -m PyInstaller --noconfirm --windowed --onefile --name "Anansi Reloaded" --icon icon.ico --add-data "ui;ui" --add-data "icon.ico;." --collect-data soundcard --exclude-module tkinter --exclude-module PIL --exclude-module pystray app.py
```

<details>
<summary>Project layout</summary>

| File | Purpose |
| --- | --- |
| `app.py` | Entry point and settings window process |
| `service.py` | Background tray service: owns the keyboard, profiles, hotkeys, notifications |
| `engine.py` | Lighting engine and all effects |
| `updater.py` | Self-update from GitHub releases, verified by SHA-256 |
| `macros.py` | Macro keys: learning, actions and playback |
| `synapse.py` | Import of Anansi profiles exported from Razer Synapse 2 |
| `anansi.py` | USB HID protocol for the Razer Anansi, with its safety allowlist |
| `sources.py` | Keyboard hook, audio capture, screen colour, CPU load |
| `winframe.py` | Window resizing and snapping |
| `ui/` | Interface (HTML / CSS / JS), including the top-down keyboard art |
| `tests/` | Unit tests for the parts that run without the keyboard |
| `CHANGELOG.md` | What changed in each version |

</details>

---

<sub>Anansi Reloaded is an independent, unofficial project and is not affiliated with or endorsed by Razer Inc. Razer, Anansi and Synapse are trademarks of Razer Inc. Product names are used only to identify compatible hardware.</sub>

<sub>Keywords: Razer Anansi software, Razer Anansi driver, Razer Anansi Windows 10, Razer Anansi Windows 11, Razer Anansi lighting, Razer Anansi backlight colour, Razer Anansi Synapse alternative, Razer Synapse 2 alternative, Anansi MMO keyboard, Razer Anansi RGB, Razer Anansi strobe, Razer Anansi breathing effect, Razer Anansi macro keys, Razer Anansi M1-M5 remap, Razer Anansi thumb keys T1-T7, Razer Anansi macro software, Razer Anansi bootloader fix, Razer Anansi not working, Razer Anansi macro LED, keyboard music visualizer, RGB keyboard software Windows.</sub>
