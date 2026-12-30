# Physical tests and paired runs

## Safety and acceptance first

Use GNOME as the recovery session. Save all work and test from an attended physical login. Confirm one status client, one pager, two differently named cowbuttons hosts, one pactl subscriber and one swayidle. Inspect logind inhibitors and UPower policy before testing. The tested Fedora UPower configuration listed a 2% emergency action. Leave the OS safety policy in place and check for competing desktop power handlers.

1. Check the reported eDP mode, logical geometry, renderer and globals again in the physical login. Open a terminal, minimize one client and open the Tools menu. For anonymized test logins set OCTANT_REDACT=1 before starting the session. Avoid private titles and network menus. Use grim at the native mode, repeat at OCTANT_SCALE=1, 1.25 and 1.5, and crop original pixels with ImageMagick. Compare the reference, all corners, long cascades, drag/resize, paged windows, mixed DPI and resume.
2. Verify Super+L protects the physical display, then leave the machine idle for ten minutes. Make sure no desktop appears before authentication. Check that the login has an active sleep delay inhibitor. Confirm lock readiness before testing sleep. A failed or missing swaylock --ready-fd newline blocks the panel's own suspend request. An external lid or logind sleep request is subject to the system delay deadline. A delay inhibitor cannot guarantee protection if the locker fails.
3. Test manual suspend, lid close and resume while observing the display from wake through unlock. Stop on any exposure. Repeat after a fresh login. Keep the live battery above critical levels and test the thresholds with fixtures only.

## Benchmark

No valid measurements yet. The [preflight sample](evidence/preflight.json) was on external power. No estimate of battery life or relative efficiency follows from this result.

Run from the checkout root on the same T490 and Fedora installation. Use a separate folder per condition and keep an accompanying notes file. Record CPU/GPU, OS/kernel, browser build and clean profile, services, raw backlight, refresh, output dimensions, scale, power profile and Wi-Fi/Bluetooth state. Avoid SSIDs, serial numbers and hostnames. Use comparable starting charge and thermals. Disconnect charging, docks and external devices. Hold conditions fixed. Do not mix Cinnamon or Meteor Lake with this group.

1. Use physical GNOME Wayland and Octant logins. Start with 1920×1080, 60.009 Hz, 125%. For static runs leave no apps visible, including the measurement terminal. For scroll runs open the local cow/scroll.html in the same native Wayland Firefox build, profile, zoom and fullscreen mode. Leave it foregrounded. It scrolls at 240 CSS pixels/s and displays a count of frame gaps over 25 ms and the worst gap. Record start/end counter differences, stalls and any interruptions in the notes. This measures animation callbacks, not hardware presentation.
2. Use a terminal in the target login. On CoW, use Ctrl+Alt+Return so OCTANT_RUN is inherited. Run the same command once per session for each pair. Alternate GNOME first for pair 1, Octant first for pair 2 and GNOME first for pair 3. Complete at least three pairs separately for each workload. Never run two samples simultaneously.

```sh
runs="$HOME/octant-bench/t490-125"
python3 cow/bench.py "$runs" static --pair 1 --conditions t490-f45-125
# In separate runs, change the pair number and workload.
python3 cow/bench.py "$runs" scroll --pair 1 --conditions t490-f45-125
python3 cow/bench.py "$runs" report
```

3. Each invocation allows five minutes to settle, then takes 61 samples over 30 minutes. GNOME's session inhibitor or a CoW idle-timeout guard lasts only for the process lifetime. Stay with the machine while automatic idle locking is suppressed. Manual and before-sleep locking remain available. No persistent screen setting is written. Afterward verify normal idle behavior and restore any manually matched settings.
4. UTC, boot time, awake time, brightness, pack names and summed Wh are recorded to new JSONL files. Archive rejected files before retrying. Discard any run with unmatched conditions, screen blanking, interrupted workload, user activity or service changes. The logger checks online power, charging, pack changes, nonmonotonic energy, timing gaps, suspend, backlight changes and coarse energy steps. It cannot detect every interruption between samples.
5. Watts equal Wh lost divided by elapsed hours. Report individual readings, median and min–max, and 100 × (CoW median / GNOME median − 1). The script marks a paired-delta range above five percentage points or pairs straddling the 5% target inconclusive. This heuristic is not a statistical confidence interval. Repeat noisy groups. Require both workloads to meet the target.
6. For a regression, change one variable per new group. Check native clients versus XWayland, 100% scale, then panel activity. Keep battery protection running. Run process tracing, powertop, turbostat and intel_gpu_top outside timed intervals where available. Compare wakeups, package idle residency and GPU activity. Do not use memory consumption as a power proxy.
