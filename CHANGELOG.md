# Changelog

## 3.0.0 · Production

- First regular public release. The project owner designated the mature household implementation as production and selected the 3.x public version series to reflect its prior internal iterations; this is not a claim of three prior public releases.
- Updated integration version metadata and bilingual installation/release documentation. The preceding public source beta remains in Git history; no functional runtime, firmware or graphic asset changes from that release.
- See VALIDATION.md for automated and household evidence and the remaining compatibility limitations.

## 0.1.0-beta.1 · Public beta

- Separate children’s and parents’ Home Assistant profiles with a shared ESPHome driver, independent device mappings and encrypted OTA profiles.
- Children’s weekly school notices include deduplication and ongoing holidays. The second forecast day appears after noon.
- Parents’ profile includes a larger digital clock, distinct birthday calendar, compact market data and optional home and travel sources. News is not displayed.
- Added offline synthetic previews, templates for a one- or two-panel installation, and a source-only release structure.

- KEY1 requests full content refresh independently of scheduled hours; configured sources are refreshed where supported, with unavailable or stale data handled by the existing source policy.
- Parents’ clock masks regenerated for 144 × 176 digit cells; added compile-time guards against stale asset sizes.
- Synthetic previews regenerated using RAQM. Host checks are not a substitute for full firmware and clean HA validation.

- Replaced two unverified Noto font binaries with exact official full static TTFs, regenerated clock assets and synthetic screenshots using pinned Pillow 13.0.0, and documented the approved mixed licensing policy.
- Corrected the children's deep-sleep RTC clock source and fixed manifest key ordering; repeated automated release gates on the corrected source. Added scoped root licensing, Marketplace entry link and final integrity checks. See VALIDATION.md for field evidence and limitations.
