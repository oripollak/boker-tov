# Boker Tov – Family E-Ink Dashboard

*A smarter morning for the whole family.*

Boker Tov means “Good Morning” in Hebrew.

**Local family dashboards for Home Assistant, ESPHome and 7.5-inch e-paper displays.**

Personal project initiated and directed by [Ori Pollak](https://github.com/oripollak). Developed with extensive AI assistance.

> **Production release v3.0.0 — source only.** Automated source, security, Python, firmware and clean Home Assistant checks passed on the tested runtime/assets. The project owner confirms both profiles are stable in regular production use in his household. Dedicated timing and disconnect tests were not independently repeated. Start with backups and the documented hardware target. See [VALIDATION.md](VALIDATION.md).

Boker Tov – Family E-Ink Dashboard brings useful household information to two glanceable displays: one for children and one for adults. Home Assistant renders the board, ESPHome drives the display, and the clock can be refreshed independently of the rest of the screen.

## Why this project?

A household does not always need another tablet or a cloud-connected screen. A monochrome e-paper display can show a family's next activities, weather and selected home information without a bright, distracting interface.

## Features

- Two screen profiles: children's schedule and parents' dashboard.
- Hebrew and right-to-left layout, with Hebrew and Gregorian dates and configurable calendar content.
- Home Assistant-rendered monochrome 800 × 480 images, with a matching authenticated image entity for viewing from HA.
- ESPHome firmware for Seeed Studio TRMNL 7.5-inch (OG) DIY Kit, XIAO ESP32-S3 Plus, UC8179.
- Independent partial clock refresh, full-board refresh, frame acknowledgement, battery indication and configurable activity schedules.
- KEY1 manual refresh can request fresh data from configured sources at any hour; sources that cannot refresh on demand use their supported update path or last available state.
- Children's profile: school timetable, upcoming events, holidays, notes, weather and optional daily content.
- Parents' profile: family agenda, weather, optional market/FX and read-only home status.
- Missing or stale sources are shown with an unavailable or stale indication where applicable. Configure household integrations locally.

The children’s layout supports up to two school-age children and two younger children; the parents’ layout supports two names. The current rendering/calendar implementation targets Hebrew and Israel time. Optional integrations are configured separately.

See the [installation guide](INSTALL.md) for the compatibility target and known limitations.

## Architecture

```mermaid
flowchart LR
  S[Optional HA data sources] --> H[Home Assistant custom integration]
  H --> R[800 x 480 renderer]
  R --> P[Authenticated HA image]
  R --> F[Framed pixel transport]
  F --> E[ESPHome device]
  E --> D[E-paper panel]
  E --> A[Frame acknowledgement]
  A --> H
```

Pixel frames use PackBits compression, Base64 and frame identifiers. The firmware updates clock windows locally and acknowledges completed frame refreshes.

## Getting started

[Open Boker Tov in your Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=oripollak&repository=boker-tov&category=integration) (custom repository; administrator with a GitHub connection; select v3.0.0 if versions are listed). The Marketplace installs the Home Assistant integration only. The ESPHome firmware must be built and paired separately using the installation guide.

Start with the [installation and backup guide](INSTALL.md) for one or both profiles. For a hardware-free demo, run the two renderer tools with the documented Python dependencies. They use fictional data and run offline.

## Privacy

No personal calendars, school details, location, network addresses, API keys or device credentials are part of the public distribution. Users configure their own local data sources. Optional online data integrations are explicitly described and can be omitted. The integration contains no project telemetry.

## Acknowledgements

Special thanks to **Nir Ben Yair**, creator of [ha-mashov](https://github.com/NirBY/ha-mashov), the independent Home Assistant integration that makes school timetables, holidays and activities available to the children's dashboard. Our project consumes its entities; we did not develop the Mashov connector. Thanks also to the Home Assistant, ESPHome, Waveshare, Seeed Studio, Python library and font contributors. See [CREDITS.md](CREDITS.md) for attribution and third-party sources.

## Feedback and credits

Report bugs through GitHub Issues with sanitized logs only. Please do not include private household information, access tokens or firmware dumps.

Project creator is Ori Pollak, M.Sc. Physics, with a professional background in product and process engineering and R&D. [GitHub profile](https://github.com/oripollak)

Boker Tov is an independent community project. Eligible original integration code is MIT; the C/C++ firmware is GPL-3.0-only and bundled fonts and third-party material retain their own notices. The root MIT license does not override those scopes. [Licensing](LICENSE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## Screenshots

![Children’s dashboard with fictional events](screenshots/children-normal.png)

![Parents’ dashboard with fictional agenda and market data](screenshots/parents-normal.png)

[All scenarios](screenshots/) · [עברית](README.he.md)
