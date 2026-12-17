# Changelog

## Unreleased

Bug fixes from a code review of 1.5.0. Each item links to its issue, which has the details and the code it refers to.

### Security

- **Imported profiles can no longer inject HTML or script into the window** ([#1](https://github.com/bananamonster12345/Anansi-Reloaded/issues/1)). Effect settings were never validated. A crafted `.anansi.json` could put markup into the control window, and that script could reach the macro API and run programs. Every effect setting is now checked against the effect's schema (`engine.clean_params`): colours must be `#rrggbb`, numbers are clamped to their range, and selects must be one of their options. This applies on import, when the window changes a setting and when `settings.json` loads. The window also escapes the values it displays.

### Fixed

- Each notification toast in the window is shown once instead of 15-20 times ([#2](https://github.com/bananamonster12345/Anansi-Reloaded/issues/2)).
- The status banner is no longer rebuilt every 30 ms, so its **Close Synapse** button no longer loses clicks ([#3](https://github.com/bananamonster12345/Anansi-Reloaded/issues/3)).
- The window no longer freezes while the keyboard is unplugged: the engine retries the connection without holding its lock ([#4](https://github.com/bananamonster12345/Anansi-Reloaded/issues/4)).
- Settings saves can no longer be lost when a change arrives mid-save. All changes are made under one lock, and saves write a consistent snapshot ([#5](https://github.com/bananamonster12345/Anansi-Reloaded/issues/5)).
- A failing internal call no longer stalls the calls queued after it. Errors are now written to the device log on the Device & Onboard page instead of being hidden ([#6](https://github.com/bananamonster12345/Anansi-Reloaded/issues/6)).
- The USB handle is closed when the keyboard is unplugged or errors, instead of leaking ([#7](https://github.com/bananamonster12345/Anansi-Reloaded/issues/7)).
- The first on-screen popup no longer blocks the keyboard hook while its window starts ([#8](https://github.com/bananamonster12345/Anansi-Reloaded/issues/8)).

### Performance

- Typing no longer forces the engine to full frame rate when nothing reacts to keys, such as a static colour with no keypress indicator. Colour strings are parsed once and cached instead of on every frame ([#9](https://github.com/bananamonster12345/Anansi-Reloaded/issues/9)).

### Code quality

- Removed unused functions, a dead API call and duplicated lists ([#10](https://github.com/bananamonster12345/Anansi-Reloaded/issues/10)).
- Added unit tests: `python -m unittest discover tests`. They stub the USB layer, so no keyboard is needed.

## 1.5.0

Macro recording, layers, timers, smart text, popups, on-air light and chatter filter. See the [release notes](https://github.com/silverrrsurferrr/Anansi-Reloaded/releases/tag/v1.5.0).
