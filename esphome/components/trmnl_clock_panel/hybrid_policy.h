#pragma once
// Pure policy: no ESPHome/driver dependency. Adapter owns I/O, pending refresh,
// verified network shutdown, maintenance/OTA, retries and time validity.
#include <cstdint>
#include <ctime>

namespace trmnl_hybrid {
constexpr int64_t NONE = -1;
constexpr int64_t MORNING_LEAD_SECONDS = 120;
constexpr uint32_t RECOVERY_NETWORK_MS = 150000;
constexpr uint32_t NORMAL_NETWORK_MS = 30000;
constexpr uint32_t WAKE_BATTERY_WAIT_MS = 10000;
constexpr uint32_t PARENT_CLOCK_SYNC_INTERVAL_MS = 60 * 60 * 1000;
struct Clock {
  int64_t epoch = NONE; // UTC seconds, valid/synchronized by adapter
  int hour = -1, minute = -1, second = -1; // Israel local time
  int wake_hour = 6, sleep_hour = 20, clock_minutes = 1;
  bool deep_sleep = true;
  int64_t wake_seconds = NONE;
  int content_minutes = 60;
  int64_t wake_epoch = NONE;
  bool clock_only_after_hours = false;
  bool clock_sync_due = false;
  bool valid() const { return epoch >= 0 && hour >= 0 && hour < 24 && minute >= 0 && minute < 60 && second >= 0 && second < 60; }
  bool day() const { return valid() && hour >= wake_hour && hour < sleep_hour; }
  bool accepts_key1() const { return true; }  // Explicit user request, including quiet hours.
  int64_t slot() const {
    const int64_t elapsed = wake_epoch != NONE ? epoch / 60 - wake_epoch / 60 : (hour-wake_hour)*60+minute;
    const int64_t remainder=((elapsed%content_minutes)+content_minutes)%content_minutes;
    const int64_t start=epoch/60-remainder;
    return content_minutes==60 ? start/60 : start;
  }
  int64_t tick() const { return epoch / (60 * clock_minutes); }
};
inline bool preparing_morning(const Clock &now, int64_t seconds_to_wake) {
  return now.valid() && !now.day() && now.deep_sleep && !now.clock_only_after_hours &&
         seconds_to_wake > 0 && seconds_to_wake <= MORNING_LEAD_SECONDS;
}
// Uses the process/device TZ, which MUST already be Asia/Jerusalem (or its
// equivalent POSIX rule). mktime resolves the offset of tomorrow, not today's.
inline int64_t seconds_to_morning(std::time_t now) {
  std::tm local{};
#ifdef _WIN32
  if (localtime_s(&local, &now)) return NONE;
#else
  if (!localtime_r(&now, &local)) return NONE;
#endif
  if (local.tm_hour >= 6) ++local.tm_mday;
  local.tm_hour = 6; local.tm_min = 0; local.tm_sec = 0; local.tm_isdst = -1;
  const auto wake = std::mktime(&local);
  if (wake == static_cast<std::time_t>(-1) || wake <= now) return NONE;
  return static_cast<int64_t>(wake) - static_cast<int64_t>(now);
}
enum class View { Unknown, Day, Night };
enum class Action { Wait, Connect, CloseNetwork, FullDay, MinuteClock, FullNight, LightSleep, DeepSleep };
struct Displayed {
  View view = View::Unknown;
  int64_t content_slot = NONE;
  int64_t clock_tick = NONE;
  // Call only after physical driver reports completed successfully.
  void full_day(const Clock &drawn, int64_t received_slot) { view=View::Day; content_slot=received_slot; clock_tick=drawn.tick(); }
  void minute(const Clock &drawn) { clock_tick=drawn.tick(); }
  void night() { view=View::Night; content_slot=clock_tick=NONE; }
  void invalidate() { view=View::Unknown; content_slot=clock_tick=NONE; }
};
struct Inputs {
  Clock now;
  Displayed shown;
  bool busy = false; // refresh/SPI or an ACK being flushed; no sleep while true
  bool maintenance = false; // explicit opt-out; no automatic sleep or Wi-Fi shutdown
  bool network_open = false; // includes enabling/connecting and verified shutdown pending
  bool network_expired = false; // adapter's monotonic deadline; close and set backoff
  bool retry_due = true; // adapter's monotonic backoff; new hour can reset it
  bool fresh_frame = false; // complete verified staged frame for current slot
  bool panel_ready = true; // false if driver's warning requires recovery/backoff
  int64_t morning_seconds = NONE; // from local calendar, not a fixed 10h
  uint32_t retry_wait_seconds = 60; // remaining bounded backoff if retry_due=false
};
struct Plan { Action action; uint32_t seconds = 0; };
inline uint32_t network_window(const Clock &now, const Displayed &shown) {
  return !now.clock_only_after_hours && (!now.valid() || shown.view != View::Day)
      ? RECOVERY_NETWORK_MS : NORMAL_NETWORK_MS;
}
inline bool accept_wake_frame(const Clock &now, const Displayed &shown, bool has_battery, uint32_t subscribed_ms) {
  return now.clock_only_after_hours || shown.view == View::Day || has_battery ||
         subscribed_ms >= WAKE_BATTERY_WAIT_MS;
}
inline Plan decide(const Inputs &i) {
  using A=Action;
  if(i.busy) return {A::Wait};
  if(!i.now.valid()) {
    if(i.network_open) return {i.network_expired && !i.maintenance ? A::CloseNetwork : A::Wait};
    if(i.retry_due || i.maintenance) return {A::Connect};
    return {A::LightSleep, i.retry_wait_seconds ? i.retry_wait_seconds : 1};
  }
  if(!i.now.day()) {
    if(i.now.clock_only_after_hours) {
      if(i.network_open && !i.maintenance && (!i.now.clock_sync_due || i.network_expired))
        return {A::CloseNetwork};
      if(i.now.clock_sync_due && !i.network_open && (i.retry_due || i.maintenance))
        return {A::Connect};
      if(i.shown.view==View::Day && i.shown.clock_tick!=i.now.tick() && i.panel_ready) return {A::MinuteClock};
      if(i.network_open || i.maintenance) return {A::Wait};
      return {A::LightSleep, static_cast<uint32_t>(60-i.now.second)};
    }
    if(i.shown.view!=View::Night && i.panel_ready) return {A::FullNight};
    if(i.maintenance) return {A::Wait};
    // Bring up Wi-Fi and synchronize with HA shortly before the content boundary.
    // Deep sleep still covers the rest of the night.
    if(preparing_morning(i.now, i.morning_seconds)) {
      if(i.network_open) return {i.network_expired ? A::CloseNetwork : A::Wait};
      if(i.retry_due) return {A::Connect};
      const auto until_wake = static_cast<uint32_t>(i.morning_seconds);
      return {A::LightSleep, i.retry_wait_seconds && i.retry_wait_seconds < until_wake
          ? i.retry_wait_seconds : until_wake};
    }
    if(i.network_open) return {A::CloseNetwork};
    // Failed night refresh is not a successful night's sleep. Retry only after
    // adapter's driver recovery/backoff. Never request deep sleep without time.
    if(i.shown.view!=View::Night || i.morning_seconds<=0 || i.morning_seconds>48*3600 || !i.now.deep_sleep)
      return {A::LightSleep, 30};
    return {A::DeepSleep, static_cast<uint32_t>(i.morning_seconds - MORNING_LEAD_SECONDS)};
  }
  const bool needs_content=i.shown.view!=View::Day || i.shown.content_slot!=i.now.slot();
  const bool needs_network=needs_content || i.now.clock_sync_due;
  const bool needs_clock=i.shown.view==View::Day && i.shown.clock_tick!=i.now.tick();
  if(needs_content && i.fresh_frame && i.panel_ready) return {A::FullDay};
  if(i.network_open && (!needs_network || i.network_expired) && !i.maintenance) return {A::CloseNetwork};
  if(needs_network && !i.network_open && (i.retry_due || i.maintenance)) return {A::Connect};
  // Keep last valid DAY background while network is failing; never draw minute
  // hands onto a night image or unknown buffer after a reboot.
  if(needs_clock && i.panel_ready) return {A::MinuteClock};
  if(i.network_open || i.maintenance) return {A::Wait};
  uint32_t delay=static_cast<uint32_t>(60-i.now.second);
  if(needs_network && !i.retry_due && i.retry_wait_seconds && i.retry_wait_seconds<delay) delay=i.retry_wait_seconds;
  return {A::LightSleep, delay};
}
} // namespace trmnl_hybrid
