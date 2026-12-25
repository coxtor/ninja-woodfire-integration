<p align="center">
  <img src="custom_components/ninja_woodfire/brand/icon.png" width="180" alt="Ninja Woodfire">
</p>

<h1 align="center">Ninja Woodfire — Home Assistant</h1>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-orange.svg" alt="HACS"></a>
</p>

Control and monitor the **Ninja Woodfire Connect Pro XL** (`OG900-EU`) grill in
Home Assistant — **fully local over Bluetooth**, or over the Ninja cloud.

> Hobby project — Claude-assisted.

**Supported models**

| Model | Region | Status |
|---|---|---|
| OG900-EU | EU | Developed and tested against this unit (author's own grill); local BLE + cloud |
| OG901UK | UK | Reports itself as `OG900-EU` over the wire — works out of the box ([#3](https://github.com/coxtor/ninja-woodfire-integration/issues/3)) |
| OG900 | NA | Cloud confirmed working by community members ([#2](https://github.com/coxtor/ninja-woodfire-integration/issues/2), [#6](https://github.com/coxtor/ninja-woodfire-integration/issues/6)); local BLE untested on NA |
| Other Woodfire variants | — | Likely the same protocol, untested for lack of the hardware |

Other Ninja Woodfire models likely speak the same protocol and could be
supported with small tweaks. **Pull requests adding/confirming other models
are very welcome.**

## Two ways to connect

Chosen in the setup wizard:

- **Cloud** — sign in with your Ninja Kitchen account (Ayla/AWS). The simplest
  start, no extra steps, and you can keep using the Ninja app alongside Home
  Assistant. *(recommended to start)*
- **Local (Bluetooth)** — no account, no cloud. Full cook control, live
  temperatures, meat probe and lid over Bluetooth (ESPHome proxies work). Needs a
  one-time key bundle you extract yourself from your own copy of the app — see
  **[Local setup — extract your keys](#local-setup--extract-your-keys)**.

Matching Lovelace card: [ninja-woodfire-card](https://github.com/coxtor/ninja-woodfire-card) —
take a look:

<p align="center">
  <img src="assets/woodfire-card-screenshot.png" width="320" alt="Ninja Woodfire Grill Card showing a time-based cook with the settings panel open">
</p>

## Features

- **Cook control** — start, stop, skip-preheat, wake. Mode-aware target
  temperature, duration, smoke, per-probe targets. Live changes keep heat
  level, probe targets and elapsed time. `+1 min` / `+5 min` buttons extend
  a running cook's total duration without retyping it.
- **Probe food & doneness presets** — pick a protein (Beef, Chicken, Pork,
  Lamb, Fish) and a doneness level per probe instead of a raw °C target;
  resolves to the same manual-setpoint command the grill already
  understands (no protocol change, BLE has no concept of a preset).
- **Sensors** — grill / air / smoke / meat-probe temperatures, cook & preheat
  progress, end-time, mode, setpoint, lid, per-probe status & target.
- **Probe alarm** — a plain temperature threshold per probe
  (`number.probeN_alarm_temp` / `switch.probeN_alarm_enabled`), independent of
  the probe-target mechanism. It fires off a plugged-in probe's actual
  temperature regardless of cook style, so it also works as a simple
  thermometer alert during a time-based cook.
- **Pellet-refill reminder** — a bonus feature not in the vendor app:
  `number.pellet_reminder_interval` / `number.pellet_reminder_count` (0 =
  off) nudge you to check the hopper every N minutes of cook time while
  Smoke is on, up to a configured number of times per cook.
- **Diagnostics** — connection, backend, last report, Wi-Fi signal, poll health.
- **Events** for automations: `cook_started`, `preheat_complete`,
  `cook_halftime`, `cook_done`, `probe_halfway`, `probe_target_reached`,
  `probe_alarm`, `probe_resting_started`, `pellet_refill_reminder`, `prompt`
  (all prefixed `ninja_woodfire_`). `probe_resting_started` fires once a
  probe enters the grill's own 300s post-target Rest window — the only part
  of a probe-driven cook with a real countdown, shown on the grill's own
  display but never surfaced by the app's own UI. Every event also
  carries a full status snapshot (`grill_state`, `phase`, `grill_temp`,
  `seconds_left`/`seconds_set`, `probe0_temp`/`probe1_temp` + their active
  targets), so a single event has everything a notification needs without
  separately polling entities — see [Node-RED notifications](#node-red-notifications).

## Install & set up

**Install (HACS):** HACS → Integrations → ⋮ → *Custom repositories* → add this
repo as *Integration* → install → restart. *(Or copy
`custom_components/ninja_woodfire/` manually and restart.)*

**Set up:** *Settings → Devices & services → Add Integration → Ninja Woodfire*,
then pick **Cloud** (sign in, pick your grill) or **Local** (paste the key bundle
from *Local setup — extract your keys* below).

Bluetooth discovery goes straight to the **Local** step, which needs a key
bundle. To set up **Cloud** instead, use *Add Integration → Ninja Woodfire →
Cloud* rather than the discovered card. Add **Local** as a separate entry the
same way, once you have extracted your keys.

If you set up Cloud, the next two sections (Local control, Local setup) don't
apply — skip ahead to *Services*.


## Local control (no cloud)

Local communication with the grill over Bluetooth LE — no account needed. Cook
controls, live chamber and meat-probe temperatures, the lid state, the cook
phase (ignition / preheat / cooking / resting), the probe's own status
(cooking / done / get-food / resting, with a real countdown for the
300-second post-target Rest window), and the add-food / flip / done /
get-food prompts all work locally; the *Wake* button nudges a grill in
standby back online, and powered-off/standby is correctly distinguished
from idle (read from the firmware's own power-state field in the
advertisement, not inferred). Works through ESPHome Bluetooth proxies.

Reverse-engineering the local protocol is near feature-complete at this
point — close to everything observed on the beacon and over GATT has a
confirmed meaning. What's left is a handful of rare/unused bits with no
practical effect on any feature (and, almost by definition, some things we
don't know we don't know yet) — **contributions and live-test reports
welcome** if you spot a state the integration doesn't show correctly.

## Local setup — extract your keys

**This project ships no key material.** Talking to the grill locally needs a few
AES keys that live inside the vendor app. You extract them **once, yourself, from
your own copy of the app**, and paste the result into the integration. Nothing
secret is distributed here; the tool only reads the keys out of a copy you
already have, so that your own grill interoperates with Home Assistant.

**1. Get the Ninja app.** From your own device, or downloaded from another
source — an `.apkm`, `.apk` or an extracted `libgrillcore.so` all work. Use a
copy you're entitled to use.

**2. Run the extractor.** It needs Python 3 with a few packages; a throwaway
virtualenv keeps them off your system:

```bash
python3 -m venv /tmp/ninja && . /tmp/ninja/bin/activate
pip install unicorn capstone cryptography bleak
python3 scripts/extract_ninja_keys.py --app your-ninja-app.apkm
```

Power the grill on and keep it in range — if it's the only Woodfire nearby the
tool finds it automatically and prints a single key-bundle string. Close the
Ninja app and anything else talking to the grill first; a live connection can
stop it advertising, so the scan won't see it. It pulls the library out of the
package, finds the key routine inside it, and runs it on *your* copy; no keys
are baked into the tool.

> The session keys are derived from the grill's address; the bundle also
> includes a device-independent beacon key. Only use it for your own grill (or
> one you're explicitly authorised to). If auto-detect finds a single grill,
> double-check the printed address is **your own** before using the bundle;
> with several grills in range, pass `--mac` for yours.

**3. Paste it into Home Assistant.** *Add Integration → Ninja Woodfire → Local*
(the grill also shows up under Bluetooth auto-discovery), pick your grill and
paste the bundle. The keys stay on your machine. Cloud setup needs none of this.

**App versions.** In the two versions tested the keys were identical; only their
location in the library moved, and the extractor finds that itself — so it isn't
tied to one build. Verified against:

| App version | `libgrillcore_android.so` SHA-256 |
|---|---|
| 1.17.1-2361 | `acb9dfab73c7a50f7c537e8e06f0d009567319d81aa58434e61df3be4c982f83` |
| 1.28.0-3274 | `02bd4536ab1e46312d5b5899cb08581c3fd6e3b61ccafa2d1cb75da1d44f62f1` |

Versions between (and newer ones) should work too; if auto-detection ever fails,
pass `--kdf 0x…`, and please open an issue so the version can be added here.

### Extractor flags

Normally you only need `--app` — the rest are for edge cases.

| Flag | Meaning |
|---|---|
| `--app PATH` | **(required)** the `.apkm` / `.apk` you got, or an extracted `libgrillcore.so`. |
| `--mac AA:BB:…` | your grill's Bluetooth address; skips the scan. **Required if more than one grill is in range** (the tool refuses to guess). |
| `--kdf 0x…` | override the key-routine address — only needed if auto-detection ever fails on a new build. |



## Services

- **`ninja_woodfire.configure_cook`** — change several cook settings in one
  atomic call instead of racing separate `number`/`switch`/`select` services.
  Pick the grill with `device_id`; all other fields are optional and only the
  ones you pass are changed:

  ```yaml
  service: ninja_woodfire.configure_cook
  data:
    device_id: <your grill>
    mode: roast            # one of the supported cook modes
    temp: 200               # °C — heat level 1–3 in grill mode, target temp otherwise
    duration: 40             # total cook duration in MINUTES, including elapsed time
    # add_minutes: 5         # ...or add to the current total instead of replacing it
                               # (use either duration or add_minutes, not both)
    smoke: true
    skip_preheat: false
    probe_0_enabled: true
    probe_0_target: 70       # °C
    probe_1_enabled: false
    probe_1_target: 70
    start: false              # start the cook with these settings (default false)
  ```

  While a cook is running, this re-issues it once with all the changes merged
  in — no lost updates from sending two settings at the same time. While idle,
  values are only staged for the next cook unless `start: true`. The existing
  per-field entities (`number.cook_temp`, `switch.cook_smoke`, etc.) still work
  and go through the same lock, so nothing changes if you don't use this
  service.

## Blueprints (one-click import)

Ready-made Home Assistant automations — click to import, then pick your notify
service:

- **Cook prompts** (add food / flip / done / get food)
  [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fcoxtor%2Fninja-woodfire-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Fcook_prompts.yaml)
- **Meat probe reached target** (optionally also at halfway)
  [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fcoxtor%2Fninja-woodfire-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Fprobe_target.yaml)



## Node-RED notifications

A ready-to-import tab turns the integration's events into phone notifications —
generic, no private config. English (`woodfire_flow.json`) and German
(`woodfire_flow_de.json`): [`examples/node-red/`](examples/node-red/).

## Automations

```yaml
automation:
  - alias: "Steaks ready"
    trigger:
      - platform: event
        event_type: ninja_woodfire_probe_target_reached
        event_data: { probe_index: 0 }
    action:
      - service: notify.mobile_app
        data:
          # Every event carries the full status snapshot too, not just its
          # own fields - no need for a separate template sensor lookup.
          message: >-
            Probe 1 reached {{ trigger.event.data.target }}°C.
            Grill is at {{ trigger.event.data.grill_temp }}°C,
            {{ trigger.event.data.seconds_left // 60 }} min left.

  - alias: "Probe alarm"
    trigger:
      - platform: event
        event_type: ninja_woodfire_probe_alarm
    action:
      - service: notify.mobile_app
        data:
          message: >-
            Probe {{ trigger.event.data.probe_index + 1 }} hit
            {{ trigger.event.data.current }}°C
            (alarm set to {{ trigger.event.data.threshold }}°C).
```

The alarm is set with `number.probeN_alarm_temp` + `switch.probeN_alarm_enabled`
— it fires off the probe's real temperature as soon as it's plugged in, whether
or not a cook is probe-driven, so it also works as a plain thermometer alert
during a time-based cook. It re-arms once the temperature drops back below the
threshold.

## Cloud notes

<details>
<summary>AWS migration, regions, credentials</summary>

SharkNinja is moving grills from Ayla to its own AWS backend. Migrated grills
are detected and used automatically (the *Backend* sensor shows which is live);
Ayla is still used for setup and renaming. Grills registered after the
migration are only on AWS: setup finds them there, and renaming isn't
available for them. AWS queues commands for a
disconnected grill, so a cook is only started on a connected grill and an
unacknowledged start is withdrawn after 20 s.

EU and NA defaults are bundled (only EU is exercised by the author). The bundled
cloud identifiers come from the official app; if they ever rotate and login
fails, extract a fresh set from your phone with
`python3 scripts/extract_credentials.py --region EU` (needs the Ninja app, USB
debugging and `adb`) and paste them into the *advanced* config fields.

</details>

## Status & disclaimer

Personal hobby project; the cloud path depends on a third party that may change
or break it at any time.

**Safety:** this integration starts, stops and changes **cooking on a device
with a heating element**. Treat it as a convenience, not a safety control —
never leave the grill running unattended, keep it clear of flammables, and don't
rely on automations for anything safety-critical. Please operate the grill
safely — within the limits of applicable law, the software is provided as-is
without warranty (see LICENSE), and that cannot override your own duty of care.

**Independent interoperability project.** This integration enables owners to
control their own grill locally through Home Assistant, without requiring the
vendor app or cloud during operation. App analysis is limited to obtaining the
information necessary for this interoperability.

It bundles no vendor application code, libraries or keys. The app file is only
needed **once**, by you, locally, to obtain the keys — after that the local
control runs independently of it. You are responsible for complying with the
app's terms and your local law.

Unofficial and independent — **not affiliated with or endorsed by SharkNinja
Operating LLC**. "Ninja", "Woodfire" and related names are trademarks of their
owners, used here only to identify the device this integrates with. Use at your
own risk. MIT — see [LICENSE](LICENSE).
