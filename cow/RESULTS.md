# T490 test record

Fedora 45 Workstation, Intel UHD 620, one eDP-1 panel reporting 1920×1080 at 60.009 Hz. Host GNOME Wayland reported 1536×864. The four other DRM connectors were disconnected. One system pack exposes energy_now and energy_full. No reimage, display-manager change, upstream patch or FVWM file change.

River 0.5.1 +xwayland and CoW 0.4 connected successfully. River advertised river_window_manager_v1 version 6. The packaged CoW source binds version 4. Installed manuals and the [0.4 release manuals](https://cow-wm.codeberg.page/cow/man/release/) were used. [Package revisions, source hashes and build dependencies](evidence/versions.txt) come from RPM metadata and signature-checked Fedora source packages, tags 0.4 and v0.5.1. Both Codeberg git ls-remote tag lookups returned HTTP 504. Upstream commit hashes remain unverified. No local rebuild.

## Visual evidence

[Reference](../docs/screenshot.png) · [1024×768 at 100%](evidence/nested-1024x768-1.png) · [1920×1080 at 100%](evidence/nested-1920x1080-1.png) · [125%](evidence/nested-1920x1080-1.25.png) · [150%](evidence/nested-1920x1080-1.5.png) · [enlarged 100% workaround](evidence/nested-1920x1080-1-large.png)

Unresized 125% crops show [title, bevels and terminal](evidence/frame.png), [Toolchest and menu](evidence/menu.png), [icon](evidence/icon.png), [status and pager](evidence/dock.png), [window operations](evidence/window-menu.png) and [XWayland xterm](evidence/xterm.png). These captures are nested. The T490 subsequently reached the physical Indigo login. Compare actual eDP-1 crops at [125% output](evidence/physical-toolchest-125.png) and [100% output with enlarged artwork and text](evidence/physical-toolchest-sharp.png). The respective physical Toolchest sizes are 160×225 and 158×226 pixels. The second avoids compositor resampling. The user reported unacceptable blur at 125%. Full physical acceptance across profiles remains open.

The nested compositor used hardware GLES on Mesa iris. [Protocol and process evidence](evidence/session.log) shows viewporter, fractional scale and session lock. The CoW 0.4 source creates logical-size shared-memory buffers for decorations and uses viewport source/destination rectangles for tiles. There is no fractional-scale binding in CoW, cowbuttons or cowpager. Text, button images, icon edges and grid lines show resampling at 125%. WezTerm's client trace showed a transition to integer buffer scale 2. Xterm's small bitmap glyphs show visibly coarser resampling. The native GTK3 panel uses toolkit scaling. Exact buffer ratios for GTK and rofi were not traced individually.

## Feature matrix

Passed denotes the indicated test only. Physical acceptance remains open.

| Check | Result | Evidence or limitation |
|---|---|---|
| Clean baseline and installer isolation | Passed | 2a2c9c9, no previous cow directory. Original installer untouched. User install twice, staged user and login rollback including edited files tested. GDM entry compared byte-for-byte and validated. |
| Nested launch, focus, input, quit and restart | Passed | WezTerm typed a marker through wtype, focused across XTerm, second launch exited 0. Repeated visual runs exited without surviving helpers. |
| Rendering and output changes | Passed | WL-1 reported 1536×864 at 1.25. Changing to 1 and back regenerated background and restored dock origin 1370,628. |
| Frame, three buttons, left menu and double-click | Passed | Virtual pointer opened operations, two quick presses closed the test terminal. Reference vectors, 6-unit borders, Nimbus Sans and raised rose/slate frames. |
| Exact pressed and maximized vector states | Untested | Uses built-in pressed relief. No custom reversed maximize glyph. |
| Dialog and client-decorated parity | Failed | [GTK test](evidence/dialog.png) showed a separate transient and a double header. CoW requests SSD even for CSD-only clients. Prefer apps supporting server decoration or add an app-specific no-title style. |
| Toolchest, desktop clicks, pager and page navigation | Passed | Three root buttons, Toolchest Desktop, Ctrl+Alt page keys and pager clicks verified. Pager columns changed 0→1→0. Full cascade coverage and cowident targeting pending. |
| Region screenshots | Passed | Super+Shift+4 and Ctrl+Super+Shift+4 each captured a 421×261 selection in isolated River. Escape cancelled without saving. Both bindings loaded in the physical session. |
| Print Screen | Passed | In isolated River, Print copied a 421×261 selection and Ctrl+Print saved one. Adding Shift copied or saved the full 1280×720 output. Verified all four bindings in the physical session. |
| Launcher and finder | Passed | Super+Space filtered Calculator, Escape dismissed and returned focus. Super+Tab listed clients without shell helpers. |
| Window keys | Passed | Ctrl+Alt+Return, Alt+Tab, F4/F9/F10 with Alt and Super+arrows tested. Halves measured 768×864. Down unmaximizes to the previous rectangle, which may be a half. |
| Exact FVWM mouse and selection parity | Failed | CoW restores icons on single click and supports native drag. Alt+Tab cycles immediately. Right desktop uses pick operations. No force-kill, exact all-modifier root matching, full background palette or Alt-release popup. |
| Edge drag, click-through, opaque resize, long menus and corner targets | Untested | Mapped where supported. Repeat with physical pointer, page changes, logout and resume. |
| Status, media and clock | Passed | Native panel and pager attached to the dock. Volume menu and calendar opened. [Mock media calls](evidence/mock-media.log) cover five keys, right mute and two scroll directions. |
| Live device changes and password prompts | Untested | NetworkManager and BlueZ readable. No real joins, secrets, pairing, audio or brightness changes. Credentials tested with a private fixture file. |
| Manual and accelerated idle lock | Passed | Super+L and separate 3-second swayidle test each logged session locked. No real suspend. |
| Battery logic and suspend gate | Passed | Unequal packs, peripheral exclusion, alerts, repeated critical discharge, charge suppression, rejected readiness and mocked suspend tested. |
| Original Indigo GDM launch | Failed | GDM 51.2 rejected three arguments after authentication. The packaged cow session separately reached eDP-1. |
| Updated Indigo entry | Passed | Installed copy validated, both GLib parsing stages reproduced, login command exercised on a nested backend. |
| Physical Indigo login, native mode and live profile change | Passed | eDP-1 at 1920×1080 60.01 Hz, River, CoW, WezTerm, two hosts, one panel, one pager, one idle manager. |
| Physical 125% sharpness | Failed | Use the sharp profile for native pixels. |
| 600s idle, lid, unlock, resume and mixed DPI | Untested | No claim of safe resume. No second display. |
| Power comparison, stalls under load and Meteor Lake | Untested | AC online. [Rejected preflight](evidence/preflight.json). No eligible runs. |
| Original FVWM runtime | Untested | No fvwm3 executable or X session here. Shared calculations and FVWM panel command formatting exercised without contacting FVWM. |

## Implementation notes

The first sandboxed smoke command failed with BackendCreateFailed and operation not permitted. The same command succeeded with display access. During testing wlroots warned of invalid initial 0×0 client geometry and inactive text input. A virtual-pointer run logged “No free output buffer slot”. The accelerated swayidle run warned about BlockInhibited. The desktop remained interactive, but these warnings need investigation on a direct login.

[CoW buttons](https://cow-wm.codeberg.page/cow/man/release/cowbuttons.1.html) offers interval script cells and compositor status. No supported arbitrary push-label API was found. Two distinct cowbuttons hosts run once each. The top one uses Cairo-rendered Nimbus labels because the module fixes family text at 12px. The bottom host embeds one native GTK3 panel and one cowpager. D-Bus and a single audio subscriber drive changes. A 30-second timer refreshes battery, clock and radios and covers audio subscriber failure. The panel reuses netctl queries and actions without calling its FVWM daemon, socket, alarm or X11 locker. The original gradient stops are rasterized by its PNG routine because CoW displayed the source gradient as flat lilac.

The 35-second post-change exec trace showed only startup audio reads and the subscriber, with no additional nmcli, bluetoothctl or pactl launches. The first implementation leaked pactl on logout. Parent-death signaling fixed it. The final series left zero session processes and zero temporary session directories. These process checks do not measure watts.


## GDM login correction

At 18:48:56 and 18:48:59 the journal recorded “gdm-wayland-session takes one argument (the session)” followed by “Session never registered”. GDM 51.2 wraps Exec in double quotes before parsing the worker invocation. The previous embedded shell quotation split the command before River ran. The replacement keeps the shell expression to a single word and relies on the launcher's default login mode. The installer upgrades its unchanged managed entry in place, preserving the original backup. The startup probe waits for the selected connector to report its current mode and requested scale. Use `journalctl -b -t gdm-wayland-session --no-pager` and check for the Indigo-generated cow.conf if diagnosing another greeter return.
