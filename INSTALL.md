# Install Boker Tov

This is the v3.0.0 production source release, as designated by the project owner after regular household use. The compatibility target is Home Assistant 2026.11.2 and ESPHome 2026.11.0 with ESP-IDF. Both firmware builds and all three clean Home Assistant profiles passed isolated automated validation. The project owner confirms both panels working stably in regular production use; formal timing and network-loss observations were not independently repeated. Use verified backups and validate your own hardware before unattended use.

## Hardware and software

Use one Seeed Studio TRMNL 7.5-inch (OG) DIY kit per screen. The supported target is the XIAO ESP32-S3 Plus with 16 MiB flash and the 800×480 monochrome UC8179 panel. Verify the revision, connector orientation and KEY1 assignment against the hardware guide. Other TRMNL models, controllers and panels need their own validation. Disconnect both USB and battery before adjusting the display cable. [Seeed kit documentation](https://wiki.seeedstudio.com/trmnl_7inch5_diy_kit_main_page/)

Home Assistant renders the board using Pillow, python-bidi 0.6.7 and Pyluach 2.3.0. Use a Pillow build with RAQM for Hebrew shaping and niqqud. Host tooling uses python-bidi 0.6.12, while the HA manifest preserves the 0.6.7 runtime pin. Run rendering tools in a separate Python 3.13 environment, with the dependencies in [requirements-dev.txt](requirements-dev.txt). Keep ESPHome in a separate environment to avoid dependency conflicts.

## 1. Back up the installation and hardware

Create an encrypted Home Assistant backup and verify that you can access its recovery key. Keep a copy of the active configuration and any prior component version. Before replacing factory firmware, verify that the kit permits a supported backup and recovery procedure. Follow the vendor’s supported method for the actual board and security configuration. Read each kit’s complete flash twice if the board allows it, compare SHA256, and securely store each kit’s separate backup and checksum. Keep security protections enabled. Keep backups, logs, network details and keys outside the project and cloud sync.

To roll back the Home Assistant component, restore its matching configuration and prior files or restore the HA backup, validate and restart. For physical recovery, use the matching kit’s verified original image and the vendor’s supported recovery mode. Restore flash only after verifying identity, revision and checksum. A backup from a different kit can contain different settings or credentials.

## 2. Configure Home Assistant

Copy `custom_components/trmnl_family_screen/` including the `fonts/` directory to `<HA config>/custom_components/`. Add exactly one `trmnl_family_screen:` mapping in `configuration.yaml` or a Home Assistant package.

| Screens | Example and settings |
| --- | --- |
| Children | [children.yaml](examples/children.yaml) |
| Parents | [parents.yaml](examples/parents.yaml), with `children_enabled: false` |
| Both | Start with [children.yaml](examples/children.yaml) and insert the `parents:` block from [parents.yaml](examples/parents.yaml) under the same `trmnl_family_screen:` key |

Validate the configuration and restart Home Assistant. After adopting each kit in the ESPHome integration, verify and adjust the ACK, KEY1, runtime-settings ACK and battery-sample entity IDs using **Developer tools → States**. Keep the mappings unique to the correct kit. Keep the pixel and runtime-output sensors below under those entity IDs, or update the matching firmware substitutions before building. A pre-existing entity may append a suffix. The display image is accessed through Home Assistant’s signed/authenticated image mechanism. Keep the entities inside HA and leave image directories and frame data off public endpoints.

| Profile | Frame sensor | Settings sensor | HA image |
| --- | --- | --- | --- |
| Children | `sensor.trmnl_family_pixels` | `sensor.trmnl_runtime_config` | `image.trmnl_family_screen` |
| Parents | `sensor.trmnl_parents_pixels` | `sensor.trmnl_parents_runtime_config` | `image.trmnl_parents_screen` |

## 3. Build and pair

Work on a local copy of the entire tree. Create `esphome/secrets.yaml` from the [example](examples/secrets.example.yaml). Generate one independently random API encryption key per device, for example by running the command below once per key. Save the values to your local secret store.

```sh
python -c "from base64 import b64encode; from secrets import token_bytes; print(b64encode(token_bytes(32)).decode())"
```

The public profiles select encrypted ESPHome API and encrypted OTA. Provision Wi-Fi by the supported serial provisioning procedure for the kit, or set local `wifi.ssid` and `wifi.password` via `!secret` in a private wrapper. Pair the ESPHome integration using that kit’s corresponding API key. Never distribute a build containing private credentials.

```sh
esphome config esphome/trmnl-children.yaml
esphome compile esphome/trmnl-children.yaml
esphome config esphome/trmnl-parents.yaml
esphome compile esphome/trmnl-parents.yaml
```

Run only commands for the chosen profile(s). The two profiles include the common YAML and the local driver. The parent digit masks are generated with `python tools/generate_parents_assets.py`. If you change clock geometry, regenerate the assets and update the integration and firmware together. Use the vendor’s USB method for the first install after successful builds and verified backups. Use encrypted OTA for subsequent changes where supported.

## 4. Configure sources and check the first frame

- Children can run without Mashov. For school data, install [ha-mashov](https://github.com/NirBY/ha-mashov) separately and use [children-mashov-package.yaml](examples/children-mashov-package.yaml) in place of the basic children example. Copy the ACK/KEY1/runtime/battery entries from the children example. Replace the template’s example input entities and names. Match the configured names exactly. Use only the timetable sources you actually have. The layout supports up to two school and two younger children. Use an empty list for a group with no children.
- Add optional children’s and parents’ calendars with `personal_calendars`. Map two names and up to two distinct personal calendars on the parents’ screen. Family and birthday calendars can be added separately. When both screens are configured, parents can also show upcoming children’s events.
- For daily forecasts, enter a weather entity supporting the `daily` forecast service. The children’s `null` value disables weather. Parents can set an independent weather source. Configure real calendar coordinates and customs with `calendar_zmanim`; default estimates use a public Jerusalem reference point. Keep `calendar_times_verified` false until checked.
- Parent readings are optional. Map the keys under `parents.sources` to HA entities. `travel` reads a local numeric minutes sensor, `fx_boi` reads representative rates from the `exchangeRates` attribute, and `light_entities` counts explicitly selected lights. `market_entities` expects each configured symbol to supply history, prior close and quote time, or compatible chart data. The project supplies no external data feeds or account credentials.
- Configure runtime settings through the integration’s number, select and switch entities or `trmnl_family_screen.configure_runtime`. Check both requested and applied values. Parents default to content from 06:00 to 22:00 in Israel time with a continuing clock. The children’s defaults use a night screen and deep sleep. Runtime settings previously saved on the device can override defaults.
- During active hours, verify a new frame ID, matching device ACK and the corresponding HA image separately on each screen. Press KEY1 and verify a fresh full frame. Observe the clock between content updates. Driver ACK signals that a refresh completed, so also look at the screen to check visual output. Battery percentage is an estimate and requires per-device calibration for accuracy.

## Offline demonstration

Install [requirements-dev.txt](requirements-dev.txt) into a local Python environment. Render both screens with synthetic data and no Home Assistant, hardware or accounts.

```sh
python tools/render_preview.py demo-children
python tools/render_parents_preview.py demo-parents
```

Choose new output directories. [Example output](screenshots/) includes normal, overloaded, unavailable-source and special states. The bundled demo images were regenerated with RAQM and the pinned Pillow 13.0.0 development environment; the pinned host tests, both firmware builds and three clean HA profiles passed. Verify compatibility on the actual target hardware before deployment. Regenerate the clock assets whenever renderer geometry changes. The firmware rejects incorrectly sized parent digit or colon tables at compile time.

## Marketplace

Add [Boker Tov as a custom Marketplace repository](https://my.home-assistant.io/redirect/marketplace_repository/?owner=oripollak&repository=boker-tov&category=integration) from Home Assistant 2026.11 or later, using an administrator account connected to GitHub. If the version selector is shown, select v3.0.0. Restart Home Assistant, configure the YAML as above and verify the first frame. If the version is not offered, use the documented manual source installation instead. Marketplace installation has not yet been independently demonstrated; no default catalog inclusion is claimed. The repository contains one integration directory, a manifest, `hacs.json`, and original brand icons. The Marketplace installs the HA integration only. The ESPHome source and pairing steps are separate. [Integration publishing guide](https://contributors.home-assistant.io/marketplace/guides/integrations/) · [Repository structure](https://contributors.home-assistant.io/marketplace/reference/repository-structure/) · [Catalog submission](https://contributors.home-assistant.io/marketplace/guides/catalog/)
