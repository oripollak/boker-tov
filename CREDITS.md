# Credits and acknowledgements

Boker Tov – Family E-Ink Dashboard was initiated and directed by Ori Pollak, with extensive AI-assisted design and implementation. It builds on the work of the open-source community.

## Special thanks

**Nir Ben Yair — [ha-mashov](https://github.com/NirBY/ha-mashov).** The children's screen uses Nir's unofficial Home Assistant integration to obtain school timetables, holidays and available activities. Thank you for making this data available to the Home Assistant community. The integration is installed separately; our dashboard consumes its entities, not a Mashov connector we authored. The compatibility reference is v1.7.1. Upstream [MIT license](https://github.com/NirBY/ha-mashov/blob/main/LICENSE), Copyright (c) 2025 Nir Ben Yair; [project notice](https://github.com/NirBY/ha-mashov/blob/main/NOTICE.md). Neither project is endorsed by Mashov.

## Frameworks and software dependencies

- [Home Assistant Core contributors](https://github.com/home-assistant/core): automation platform, entity and image APIs, native integrations (including Jewish Calendar and optional weather, Telegram, Waze Travel Time where configured). Apache-2.0 upstream.
- [ESPHome contributors](https://github.com/esphome/esphome): native API, firmware framework, display classes and UC81xx/UC8179 infrastructure underlying our local clock-panel component. Upstream uses MIT and GPLv3; check precise source files and version and preserve applicable notices and source obligations. [License](https://github.com/esphome/esphome/blob/dev/LICENSE).
- [Meir Kriheli and python-bidi contributors](https://github.com/MeirKriheli/python-bidi): Hebrew bidirectional text rendering, dependency 0.6.7. LGPL upstream; includes Rust unicode-bidi as documented in the pinned release.
- [Pyluach and simlist contributors](https://github.com/simlist/pyluach): Hebrew calendar and parasha calculations, dependency 2.3.0, MIT.
- [Pillow contributors, including original PIL authors](https://github.com/python-pillow/Pillow): server-side image rendering. Pillow 13.0.0 is the host rendering reference. Upstream license MIT-CMU.
- Espressif and ESP-IDF/esptool contributors: ESP32-S3 platform and programming tools. Exact distributed components and notices to be audited.

## Driver references and hardware documentation

- [Waveshare team — EPD_7in5_V2.c](https://github.com/waveshareteam/e-Paper/blob/master/STM32/STM32-F103ZET6/User/e-Paper/EPD_7in5_V2.c): documented reference for partial refresh window commands in the local ESPHome driver. Source has a permissive MIT-style notice; retain full relevant original notice where code is reused. The supplied local driver was compared to the Waveshare reference and pinned ESPHome implementation during the source review; the Waveshare notice is preserved in the package.
- [Seeed Studio — TRMNL 7.5-inch OG DIY kit documentation and Arduino examples](https://wiki.seeedstudio.com/ogdiy_kit_works_with_arduino/): hardware pin mapping and local partial-refresh clock examples. Also [ESPHome guide](https://wiki.seeedstudio.com/ogdiy_kit_works_with_esphome/). These are hardware references; standalone vendor examples are excluded from distribution.
- TRMNL and Seeed Studio: credit for the hardware ecosystem, not authorship of this dashboard.

## Fonts and assets

The source tree includes Noto Sans Hebrew (regular and bold), Assistant and Rubik with separate SIL Open Font License notices alongside them in custom_components/trmnl_family_screen/fonts/. Credit their respective original copyright holders exactly as stated in OFL.txt, Assistant-OFL.txt and Rubik-OFL.txt. Preserve those notices in distribution and check embedded generated font/clock assets. The simple standalone Boker Tov icon was created for this project; font licenses do not cover other images, icons or models.

## Research references (not a claim of incorporated code)

- [Hebcal](https://www.hebcal.com/), [Sefaria](https://www.sefaria.org/) and [NASA](https://science.nasa.gov/): calendar, Torah and factual content research used as references for the offline calendar and original educational text.
- [t0mer/hebrew-clock-ntp](https://github.com/t0mer/hebrew-clock-ntp), [t0mer/hebrew-clock](https://github.com/t0mer/hebrew-clock), [t0mer/hebrew-time-rtc](https://github.com/t0mer/hebrew-time-rtc): early research candidates. These were consulted in early research. The firmware receives time from Home Assistant.
- Bank of Israel representative exchange rates, Yahoo chart endpoints and any optional external data sources: identify provider, verify actual use and applicable terms; no endorsement implied. Data attribution separate from code attribution.
- 3D enclosure: exact original STL author and license remain unverified. Do not distribute until provenance, attribution and redistribution rights are confirmed.

See the [third-party notices](THIRD_PARTY_NOTICES.md) for licensing and source boundaries.
