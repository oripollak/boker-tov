# Third-party notices and licensing status

The project owner approved Option B. See [LICENSE.md](LICENSE.md) for the scoped MIT/GPL policy. Third-party materials retain their own terms. The owner confirmed that original material was created by or for him and the partial-refresh driver was compared with its Waveshare and pinned ESPHome references before the public production release. This review is not an independent legal certification.

| Material | How it is used | Evidence and terms |
| --- | --- | --- |
| ESPHome 2026.11.0 | Firmware framework and UC8179 base classes. The local C++ driver subclasses the upstream runtime and follows its partial-refresh command structure. The Python registration extends the upstream model. | [Pinned ESPHome license](https://github.com/esphome/esphome/blob/2026.11.0/LICENSE) declares GPLv3 for C++ runtime and MIT for Python and other code. [Full notice](licenses/ESPHome-LICENSE.txt). |
| Waveshare driver example | Reference for partial-refresh command sequences, panel windows and previous/current image planes. | [Driver V3.0 notice](licenses/Waveshare-EPD_7in5_V2-NOTICE.txt), preserved verbatim from the [upstream example](https://github.com/waveshareteam/e-Paper/blob/master/STM32/STM32-F103ZET6/User/e-Paper/EPD_7in5_V2.c). |
| Seeed Studio | Pinout, hardware documentation and partial-refresh technique references. | [Seeed ESPHome guide](https://wiki.seeedstudio.com/ogdiy_kit_works_with_esphome/) and [Arduino reference](https://wiki.seeedstudio.com/ogdiy_kit_works_with_arduino/). Board vendor examples are not shipped as standalone files. |
| Home Assistant Core 2026.11.2 | Host platform, image and entity APIs and optional integrations. | [Apache-2.0](https://github.com/home-assistant/core/blob/2026.11.2/LICENSE.md). |
| ha-mashov 1.7.1 | Optional separately installed school-data source. | [MIT, © 2025 Nir Ben Yair](https://github.com/NirBY/ha-mashov/blob/v1.7.1/LICENSE). The HA template consumes HA entities. |
| Pyluach 2.3.0 | Hebrew calendar and parasha dependency. | [MIT notice](licenses/Pyluach-MIT.txt); [v2.3.0 upstream license](https://github.com/simlist/pyluach/blob/v2.3.0/license.txt), identical except for a final newline. |
| python-bidi 0.6.7 (HA) and 0.6.12 (host) | Hebrew directional layout fallback, including Rust unicode-bidi 0.3.18. | [LGPLv3 v0.6.7](https://github.com/MeirKriheli/python-bidi/blob/v0.6.7/COPYING.LESSER), [LGPLv3 v0.6.12](https://github.com/MeirKriheli/python-bidi/blob/v0.6.12/COPYING.LESSER), and [pinned Rust manifest](https://github.com/MeirKriheli/python-bidi/blob/v0.6.7/Cargo.toml). |
| Pillow 13.0.0 | Image renderer and test dependency. | [MIT-CMU](https://github.com/python-pillow/Pillow/blob/13.0.0/LICENSE). FreeType, HarfBuzz, RAQM and FriBidi are supplied by the rendering environment. |
| Jinja2 3.1.6, PyYAML 6.0.3, tzdata 2026.6 | Host tests of template data and local Israel time. | [Jinja BSD-3-Clause](https://github.com/pallets/jinja/blob/3.1.6/LICENSE.txt), [PyYAML MIT](https://github.com/yaml/pyyaml/blob/6.0.3/LICENSE), [tzdata package license](https://github.com/python/tzdata/blob/2026.6/LICENSE) (Apache-2.0; underlying time-zone data has its own terms). |
| Noto Sans Hebrew, Assistant and Rubik | Bundled TTFs. Generated clock masks embed raster output and demo PNGs use rendered glyphs. | Full SIL OFL 1.1 notices in [fonts](custom_components/trmnl_family_screen/fonts/). Preserve the original notices. |
| Calendar drawings, sample text and PNGs | Renderer-generated output, line drawings, and short authored or adapted educational reading. | No third-party icon files or screenshots are included. Font provenance was verified as described below. The owner confirmed the original project material; the educational text contains short factual statements, original paraphrases and jokes. Third-party text is not relicensed. |

ESP-IDF, esptool, libraries installed by ESPHome, private configurations and compiled firmware are outside the source package. If binaries are distributed later, audit the concrete build graph and satisfy its notices and corresponding source requirements first. The runtime accepts market history and rates via independently configured sources. Confirm the applicable provider terms before redistributing any data. Screenshots use fictional quotes.

## Verified font provenance

Noto Sans Hebrew Regular and Bold are the unchanged full static TTF variants
from the official [NotoSansHebrew-v3.001 release](https://github.com/notofonts/hebrew/releases/tag/NotoSansHebrew-v3.001).
The release archive SHA256 is df0a71814b4e63644cf40fcc4529111b61266b7a2dafbe95068b29a7520cc3cb. The exact file SHA256 values are:

- NotoSansHebrew-Regular.ttf: 671951828bd5c95db818e5bb12dcea2d0c0dda00311888522be061ee6835125e
- NotoSansHebrew-Bold.ttf: 96f88305d31a8432f0fe6648c853cb9ef77db8e52ada8948ed0c577037d45423

The tagged OFL notice is preserved unchanged (Git blob
56662b6243717dbe8acee6d87c3f0e795f9c4295). It uses copyright year 2022;
the font version's metadata uses 2024. Assistant and Rubik TTFs and
their OFL notices match the upstream Google Fonts Git blobs:
Assistant 97aea543ae2c6f72ecde92c9476fd3426eae2eaf,
Assistant OFL c8f36f791b630595ba646d922245a6f5eb6d18ee,
Rubik a59aeb632df494345a542697c357f608875481b0,
Rubik OFL 03af63b533942ef3bb9919f81138fde8824d4554.


The bundled ESPHome license is also byte-identical to the upstream 2026.11.0 LICENSE (Git blob 215460a32c17c1b9a83c877c828e3ee7db512295). The ha-mashov v1.7.1 MIT attribution and the Waveshare V3.0 notice were checked against upstream text. The project owner has approved this licensing policy and source-only public production release. If a third-party rights concern is identified, report it through the project's security or issue-reporting channel for review and correction.
