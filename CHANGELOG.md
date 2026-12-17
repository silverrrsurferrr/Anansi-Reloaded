# Changelog

## 1.5.2 (2026-12-17)

### Fixed

- The window can now be made much smaller (down to 640 x 480). Pages and the side menu scroll when they don't fit, side-by-side panels stack, and the menu becomes icons in narrow windows.
- The window no longer opens larger than the screen.

## 1.5.1 (2026-12-17)

Fixes and cleanup from a code review of 1.5.0, reported by [@bananamonster12345](https://github.com/bananamonster12345). Each item links to its issue.

### Fixed

- Imported profile settings are now checked before use: colours must be `#rrggbb`, numbers are clamped to their range and selects must be one of their options. The window also escapes the values it displays ([#1](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/1)).
- Importing a profile whose keys start programs now lists them and asks first.
- Each notification toast in the window is shown once instead of 15-20 times ([#2](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/2)).
- The status banner is no longer rebuilt every 30 ms, so its **Close Synapse** button no longer loses clicks ([#3](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/3)).
- The window no longer freezes while the keyboard is unplugged: the engine retries the connection without holding its lock ([#4](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/4)).
- Settings saves can no longer be lost when a change arrives mid-save ([#5](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/5)).
- A failing internal call no longer stalls the calls queued after it. Errors are written to the device log on the Device & Onboard page ([#6](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/6)).
- The USB handle is closed when the keyboard is unplugged or errors, instead of leaking ([#7](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/7)).
- The first on-screen popup no longer blocks the keyboard hook while its window starts ([#8](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/8)).

### Performance

- Typing no longer forces the engine to full frame rate when nothing reacts to keys. Colour strings are parsed once and cached ([#9](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/9)).

### Code quality

- Removed unused functions, a dead API call and duplicated lists ([#10](https://github.com/silverrrsurferrr/Anansi-Reloaded/issues/10)).
- Added unit tests: `python -m unittest discover tests`. They stub the USB layer, so no keyboard is needed.

## 1.5.0

Macro recording, layers, timers, smart text, popups, on-air light and chatter filter.
