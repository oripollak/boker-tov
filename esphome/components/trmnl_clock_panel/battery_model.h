#pragma once
#include <cmath>
#include <cstdint>

namespace trmnl_battery {
// Nominal EE04 divider is 10k/10k. Input is calibrated ADC volts, not raw counts.
// Coefficients are adjustable after comparison with a multimeter.
inline float voltage(float adc, float gain = 2.0f, float offset = 0.0f) {
  const float v = adc * gain + offset;
  return std::isfinite(v) && v >= 2.8f && v <= 4.30f ? v : NAN;
}

// Provisional generic single-cell Li-ion voltage/SOC curve, not a fuel gauge.
// Validate against the actual cell under repeatable load; do not infer charging.
inline float percent(float v) {
  if (!std::isfinite(v) || v < 2.8f || v > 4.30f) return NAN;
  constexpr float volts[] = {3.20f, 3.45f, 3.60f, 3.70f, 3.75f, 3.80f, 3.90f, 4.00f, 4.10f, 4.20f};
  constexpr float soc[] = {0, 5, 10, 20, 30, 40, 60, 75, 90, 100};
  if (v <= volts[0]) return 0;
  for (unsigned i = 1; i < sizeof(volts)/sizeof(volts[0]); ++i)
    if (v <= volts[i]) return soc[i-1] + (soc[i]-soc[i-1])*(v-volts[i-1])/(volts[i]-volts[i-1]);
  return 100;
}

struct SampleSchedule {
  int64_t slot = -1;
  bool take(int64_t current, bool day, bool subscribed, bool panel_busy, bool ota_active) {
    if (current < 0 || !day || !subscribed || panel_busy || ota_active || current <= slot)
      return false;
    slot = current;
    return true;
  }
};

struct MaintenanceWindow {
  bool enabled = false;
  uint32_t started = 0;
  void start(uint32_t now) { started = now; enabled = true; }
  bool active(uint32_t now) {
    if (enabled && static_cast<uint32_t>(now - started) >= 900000U) enabled = false;
    return enabled;
  }
};
} // namespace trmnl_battery
