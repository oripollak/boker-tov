# Validation and limits

The runtime and assets in this pre-release candidate passed automated checks
on December 4, 2026, with synthetic configurations and no household credentials.

| Check | Result on tested runtime and assets |
| --- | --- |
| Source manifest | 117 content files verified |
| Secret scan | Gitleaks PASS |
| Python | Full unit-test suite with pinned development dependencies and RAQM PASS |
| Firmware | ESPHome 2026.11.0, children and parents builds PASS |
| Home Assistant | Core 2026.11.2, three isolated profiles PASS |
| C++ | Five programs, including all 720 child and 1,440 parent clock windows PASS |

Source manifest SHA256 of the runtime/asset baseline:
27951b3aebca9b0d5835c36a76091dfc934828dc98b1f1f9455fc1a5fca4514c

This documentation-only revision preserves every non-document file byte for
byte. Its own SHA256SUMS describes the exact revised archive. Firmware binaries
and private logs are not distributed. An automated pass does not prove physical
panel behavior, battery life, live provider behavior or correct setup in every
household. No claim of HACS catalog inclusion is made.

Before a hardware pilot: verify board revision, backups and recovery; test
independent pairing, a full frame and matching ACK on both panels; inspect the
physical display against the HA image; verify KEY1 in and out of scheduled hours,
the children's natural battery wake and return to sleep, parents' disconnected
clock and resynchronization, stale-source handling and battery reporting.
Use separate test equipment/configuration where possible. Do not alter an
existing installation without approval and a tested rollback.

Remaining manual gates: per-file rights and provenance review (including
adapted text and external driver references), physical acceptance of the
exact candidate and owner publication approval.
