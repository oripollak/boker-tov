# Validation and limits

## Production release v3.0.0

The corrected source baseline passed release gates on December 6, 2026 with synthetic configurations and no household credentials. It includes the revised RTC configuration for the children's kit and hassfest manifest key ordering.

| Check | Result on tested runtime and assets |
| --- | --- |
| Source manifest | 118 baseline files verified |
| Secret scan | Gitleaks PASS |
| Python | Full pinned host suite with Hebrew text support PASS |
| Firmware | ESPHome 2026.11.0, children and parents builds PASS |
| Home Assistant | Core 2026.11.2, children-only, parents-only and both profiles PASS |
| hassfest | Dedicated release repository PASS |
| Final staged tree | All 122 manifest entries verified independently against downloaded GitHub bytes on December 30, 2026; SHA256SUMS also retrieved at the exact staged commit |

The original tested 118-entry manifest SHA-256 was
`61bf04341495367b30cb57c7060f9030e4856e03913630d4135715afb403f62f`.
The additional four files in the staged tree were one Marketplace validation
workflow and three brand assets. Removing those four entries reconstructs
the exact tested manifest hash. The initial public release-preparation revision added documentation, scoped license copies and a validation workflow. The production release changes only the integration version in manifest.json and release-facing documentation relative to the prior public beta. Runtime logic, firmware and visual asset bytes are unchanged. Its current SHA256SUMS records all tracked content except itself.

## Household field evidence

On December 6 the matching beta integration and both separately built
firmwares were installed in a household. Both devices returned fresh battery
samples and matching frame acknowledgements after approved updates; each
responded to a daytime KEY1 request. The children's RTC source was subsequently
updated, with a fresh battery sample and matching frame acknowledgement.
The owner reported on December 30 that both displays are working well in
stable regular use, clarified that the current implementation is production, and designated the public release as v3.0.0. This is owner acceptance based on use, not a new independent instrumented test.
Exact 06:00 natural battery wake and the return to deep sleep, the parents'
clock during disconnected operation and reconnect accuracy, and specific
out-of-hours KEY1 cases remain unverified on the exact candidate in a dedicated
post-update observation. No comprehensive battery-life or all-households
compatibility claim is made.

Before unattended use on a new device: verify board revision, backups and
recovery; test independent pairing, full frame and matching ACK; inspect the
physical display; verify KEY1 during and outside scheduled hours, natural
battery wake/return to sleep, disconnected clock and resynchronization,
stale-source handling and battery reporting. Keep private credentials and
device logs local. The Marketplace custom-repository install, upgrade and
catalog inclusion are separately tracked, not established by the host tests.

## Rights and release boundary

The owner approved scoped MIT/GPL licensing and confirmed that the project's
original material was created by or for him. The bundled font and third-party
license notices were checked, and the partial-refresh driver was reviewed
against its Waveshare and pinned ESPHome references. See LICENSE.md,
THIRD_PARTY_NOTICES.md and CREDITS.md. This is a documented project review,
not an independent legal certification. Cloud server code, third-party
unverified enclosure files, built firmware, device secrets, private
configuration and household logs are excluded. Synthetic screenshots are
provided to demonstrate the software, not as physical test evidence.
