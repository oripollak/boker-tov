#include "hybrid_runtime.h"

#include <algorithm>
#include <cstdio>
#include <sys/time.h>

#include <driver/gpio.h>
#include <driver/rtc_io.h>
#include <driver/usb_serial_jtag.h>
#include <esp_random.h>
#include <esp_sleep.h>
#include <esp_system.h>
#include <esp_wifi.h>

#include "esphome/core/log.h"
#include "local_clock.h"

namespace esphome::epaper_spi {
using trmnl_hybrid::Action;
using trmnl_hybrid::Clock;
using trmnl_hybrid::View;

ESPHOME_LOG_TAG(TAG, "trmnl_hybrid");

static constexpr uint32_t KEY1_WINDOW_MS = 55000;
static constexpr uint32_t KEY1_COOLDOWN_MS = 2000;
static constexpr gpio_num_t KEY1 = GPIO_NUM_2;
static constexpr uint64_t KEY1_MASK = 1ULL << KEY1;
static constexpr uint32_t ACK_DRAIN_MS = 2000;
static constexpr uint32_t RETRY_DELAYS_MS[] = {60000, 120000, 300000};
static constexpr uint32_t QUIET_CLOCK_RETRY_MS = 15 * 60 * 1000;

static bool due(uint32_t now, uint32_t deadline) { return static_cast<int32_t>(now - deadline) >= 0; }

static bool key1_deep_wake() {
  return esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_EXT1 && (esp_sleep_get_ext1_wakeup_status() & KEY1_MASK);
}

void TRMNLHybridRuntime::prepare_key1() {
  // The GPIO may have been configured as RTC IO even when the timer won the wake race.
  if (esp_reset_reason() == ESP_RST_DEEPSLEEP)
    rtc_gpio_deinit(KEY1);
}

TRMNLHybridRuntime::TRMNLHybridRuntime(TRMNLClockPanel &panel, Frame &frame, wifi::WiFiComponent &wifi,
                                       api::APIServer &api, text_sensor::TextSensor &ack, Parts parts,
                                       text_sensor::TextSensor &request, text_sensor::TextSensor &response,
                                       text_sensor::TextSensor &battery_frame)
    : panel_(panel), frame_(frame), wifi_(wifi), api_(api), ack_(ack), parts_(parts), request_(request),
      response_(response), battery_frame_(battery_frame), boot_ms_(millis()),
      boot_grace_ms_(esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_TIMER || key1_deep_wake() ? 0 : 900000),
      network_ms_(boot_ms_), retry_ms_(boot_ms_), panel_ms_(boot_ms_), sleep_ms_(boot_ms_), ack_ms_(boot_ms_) {
  this->key1_started_ms_ = this->boot_ms_ - KEY1_COOLDOWN_MS;
  ESP_LOGI(TAG, "Boot reset=%d wake=%d", static_cast<int>(esp_reset_reason()),
           static_cast<int>(esp_sleep_get_wakeup_cause()));
  if (esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_TIMER)
    this->shown_.night();
  if (key1_deep_wake()) {
    // E-paper retains its night image through reset. Keep it if HA is offline.
    this->shown_.night();
    this->start_key1_(this->boot_ms_);
  }
}

void TRMNLHybridRuntime::start_key1_(uint32_t ms) {
  if (!this->request_id_.empty() || ms - this->key1_started_ms_ < KEY1_COOLDOWN_MS)
    return;
  uint8_t random[16];
  esp_fill_random(random, sizeof(random));
  char request[33];
  for (size_t i = 0; i < sizeof(random); ++i)
    std::snprintf(request + 2 * i, 3, "%02x", static_cast<unsigned>(random[i]));
  this->request_id_ = request;
  this->key1_started_ms_ = ms;
  this->key1_published_ = false;
  this->key1_drawn_ = false;
  this->key1_sampled_ = false;
  this->time_requested_ = false;  // Request fresh HA time even if already connected.
  ESP_LOGI(TAG, "KEY1 refresh started");
}

bool TRMNLHybridRuntime::decode_frame_(uint32_t slot) {
  const std::array<std::string_view, 4> parts{
      this->parts_[0]->state, this->parts_[1]->state, this->parts_[2]->state, this->parts_[3]->state};
  return trmnl_hourly::decode(parts, slot, this->staging_.data(), this->staging_.size(),
                              this->packed_.data(), this->packed_.size(), this->pending_token_);
}

bool TRMNLHybridRuntime::handle_key1_(const Clock &now, uint32_t ms, bool subscribed, bool panel_ready) {
  if (this->request_id_.empty())
    return false;
  if (!now.accepts_key1() || ms - this->key1_started_ms_ >= KEY1_WINDOW_MS ||
      (this->key1_drawn_ && this->pending_ack_.empty())) {
    if (this->key1_published_ || this->request_.has_state())
      this->request_.publish_state("");
    this->request_id_.clear();
    return false;
  }
  if (this->wifi_.is_disabled()) {
    this->radio_stopped_ = false;
    this->network_ms_ = ms;
    this->wifi_.enable();
  } else if (subscribed && !this->key1_drawn_) {
    if (!this->key1_published_) {
      this->request_.publish_state(this->request_id_);
      this->key1_published_ = true;
      ESP_LOGI(TAG, "KEY1 request published after %u ms", static_cast<unsigned>(ms - this->key1_started_ms_));
    }
    uint32_t slot;
    if (now.valid() && panel_ready &&
        trmnl_hourly::refresh_slot(this->request_id_, this->response_.state, this->parts_[0]->state, slot) &&
        this->decode_frame_(slot)) {
      ESP_LOGI(TAG, "KEY1 frame ready after %u ms", static_cast<unsigned>(ms - this->key1_started_ms_));
      this->draw_(Action::FullDay, now, slot);
    }
  }
  return true;
}

void TRMNLHybridRuntime::finish_refresh_(uint32_t ms) {
  if (this->refresh_ == Action::Wait)
    return;
  this->panel_.clear_hybrid_frame();
  if (this->panel_.is_failed() || this->panel_.status_has_warning()) {
    // The retained background can recover a failed clock refresh without HA.
    if (!(this->refresh_ == Action::MinuteClock && this->drawn_.clock_only_after_hours && !this->drawn_.day()))
      this->shown_.invalidate();
    this->panel_ms_ = ms + 15000;
    ESP_LOGW(TAG, "Display refresh failed; next frame must be full");
  } else if (this->refresh_ == Action::FullDay) {
    if (this->drawn_.day() || this->drawn_.clock_only_after_hours)
      this->shown_.full_day(this->drawn_, this->drawn_slot_);
    else
      this->shown_.night();  // Retain the one-shot content while resuming night sleep.
    this->key1_drawn_ = !this->request_id_.empty();
    if (this->key1_drawn_)
      ESP_LOGI(TAG, "KEY1 physical refresh complete after %u ms", static_cast<unsigned>(ms - this->key1_started_ms_));
    this->pending_ack_ = this->pending_token_.data();
    this->ack_sent_ = false;
    this->failures_ = 0;
  } else if (this->refresh_ == Action::FullNight) {
    this->shown_.night();
  } else {
    this->shown_.minute(this->drawn_);
  }
  this->refresh_ = Action::Wait;
}

void TRMNLHybridRuntime::close_network_(uint32_t ms, bool retry, bool quiet_clock) {
  this->wifi_.disable();
  // ESPHome stops the adapter synchronously. Check the IDF result before sleeping.
  const esp_err_t result = esp_wifi_stop();
  this->radio_stopped_ = result == ESP_OK || result == ESP_ERR_WIFI_NOT_INIT;
  if (!this->radio_stopped_) {
    ESP_LOGW(TAG, "Wi-Fi stop failed: %s", esp_err_to_name(result));
  }
  this->time_requested_ = false;
  for (auto *part : this->parts_)
    part->state.clear();
  this->response_.state.clear();
  this->battery_frame_.state.clear();
  if (retry) {
    this->retry_ms_ = ms + (quiet_clock ? QUIET_CLOCK_RETRY_MS : RETRY_DELAYS_MS[this->failures_]);
    this->failures_ = std::min(this->failures_ + 1, 2U);
  }
}

void TRMNLHybridRuntime::sleep_(const trmnl_hybrid::Plan &plan, const Clock &now, uint32_t ms) {
  if (!this->radio_stopped_ || !due(ms, this->sleep_ms_))
    return;
  timeval wall{};
  if (gettimeofday(&wall, nullptr) != 0)
    return;
  const int64_t start = now.valid() ? now.epoch : wall.tv_sec;
  const bool key1_wake = now.accepts_key1();
  const bool held = key1_wake && gpio_get_level(KEY1) == 0;
  // A level-triggered wake source would loop while the button is held.
  const uint32_t seconds = held ? 1 : plan.seconds;
  const int64_t delay_us = (start + seconds - wall.tv_sec) * 1000000 - wall.tv_usec;
  if (delay_us < 20000)
    return;
  esp_err_t result = esp_sleep_enable_timer_wakeup(static_cast<uint64_t>(delay_us));
  if (result == ESP_OK && plan.action == Action::DeepSleep && !held) {
    const esp_err_t wake = esp_sleep_enable_ext1_wakeup_io(KEY1_MASK, ESP_EXT1_WAKEUP_ANY_LOW);
    if (wake != ESP_OK)
      ESP_LOGW(TAG, "KEY1 deep sleep wake setup failed: %s", esp_err_to_name(wake));
    ESP_LOGI(TAG, "Night frame complete; sleep timer=%u s, content wake in %lld s",
             static_cast<unsigned>(plan.seconds), static_cast<long long>(now.wake_seconds));
    this->panel_.on_safe_shutdown();
    esp_deep_sleep_start();
  }
  if (result == ESP_OK) {
    if (key1_wake && !held) {
      result = gpio_wakeup_enable(KEY1, GPIO_INTR_LOW_LEVEL);
      if (result == ESP_OK)
        result = esp_sleep_enable_gpio_wakeup();
    }
    if (result == ESP_OK)
      result = esp_light_sleep_start();
    if (key1_wake && result == ESP_OK && esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_GPIO)
      this->start_key1_(millis());
    gpio_wakeup_disable(KEY1);
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_GPIO);
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_TIMER);
  }
  if (result != ESP_OK) {
    this->sleep_ms_ = ms + 5000;
    ESP_LOGW(TAG, "Sleep failed: %s", esp_err_to_name(result));
  }
}

void TRMNLHybridRuntime::tick(const Clock &now, bool sleep_enabled, bool maintenance_enabled, bool key1_pressed) {
  if (this->panel_.is_updating())
    return;

  const uint32_t ms = millis();
  this->finish_refresh_(ms);
  if (this->panel_.is_failed())
    return;
  if (key1_pressed && now.accepts_key1())
    this->start_key1_(ms);
  if (ms - this->boot_ms_ >= this->boot_grace_ms_)
    this->boot_grace_ms_ = 0;
  const bool maintenance = maintenance_enabled || this->boot_grace_ms_ > 0 || usb_serial_jtag_is_connected();
  const bool needs_content = now.day() && (this->shown_.view != View::Day || this->shown_.content_slot != now.slot());
  if (now.valid() && (!now.clock_only_after_hours || now.day()) && this->retry_slot_ != now.slot()) {
    this->retry_slot_ = now.slot();
    this->retry_ms_ = ms;
    this->failures_ = 0;
    this->time_requested_ = false;
    if (!this->wifi_.is_disabled() && !maintenance)
      this->network_ms_ = ms;
  }
  if (maintenance && this->wifi_.is_disabled()) {
    this->radio_stopped_ = false;
    this->network_ms_ = ms;
    this->wifi_.enable();
    return;
  }
  const bool subscribed = !this->wifi_.is_disabled() && this->api_.is_connected_with_state_subscription();
  if (!subscribed) {
    this->time_requested_ = false;
    this->ack_sent_ = false;
    this->key1_published_ = false;
  } else if (!this->time_requested_) {
    this->api_.request_time();
    this->time_requested_ = true;
    this->subscribed_ms_ = ms;
  }
  if (subscribed && !this->pending_ack_.empty()) {
    if (!this->ack_sent_) {
      this->ack_.publish_state(this->pending_ack_);
      if (this->key1_drawn_ && !this->request_id_.empty())
        ESP_LOGI(TAG, "KEY1 ACK sent after %u ms", static_cast<unsigned>(ms - this->key1_started_ms_));
      this->ack_ms_ = ms + ACK_DRAIN_MS;
      this->ack_sent_ = true;
    }
    if (!due(ms, this->ack_ms_))
      return;
    // The HA entity verifies receipt. This grace period only lets ESPHome drain its queue.
    this->pending_ack_.clear();
  }

  const bool panel_ready = due(ms, this->panel_ms_);
  if (panel_ready)
    this->panel_ms_ = ms;
  if (due(ms, this->sleep_ms_))
    this->sleep_ms_ = ms;
  if (this->handle_key1_(now, ms, subscribed, panel_ready))
    return;
  const bool fresh = needs_content && subscribed && panel_ready &&
      this->decode_frame_(static_cast<uint32_t>(now.slot())) &&
      trmnl_hybrid::accept_wake_frame(now, this->shown_,
          this->battery_frame_.state == this->pending_token_.data(), ms - this->subscribed_ms_);
  const bool network_open = !this->wifi_.is_disabled();
  const bool retry_due = due(ms, this->retry_ms_);
  trmnl_hybrid::Inputs input;
  input.now = now;
  input.shown = this->shown_;
  input.maintenance = maintenance;
  input.network_open = network_open;
  input.network_expired = ms - this->network_ms_ >= trmnl_hybrid::network_window(now, this->shown_);
  input.retry_due = retry_due;
  input.fresh_frame = fresh;
  input.panel_ready = panel_ready;
  input.retry_wait_seconds = retry_due ? 0 : (this->retry_ms_ - ms + 999) / 1000;
  if (now.valid() && !now.day())
    input.morning_seconds = now.wake_seconds;

  const auto plan = trmnl_hybrid::decide(input);
  switch (plan.action) {
    case Action::Wait:
      return;
    case Action::Connect:
      this->radio_stopped_ = false;
      this->network_ms_ = ms;
      this->wifi_.enable();
      return;
    case Action::CloseNetwork:
      this->close_network_(ms, needs_content || !now.valid() || now.clock_sync_due ||
          trmnl_hybrid::preparing_morning(now, now.wake_seconds), now.clock_only_after_hours && now.valid() && !now.day());
      return;
    case Action::LightSleep:
    case Action::DeepSleep:
      // Retain an unsent ACK for the next association. Night sleep has priority over a lost connection.
      if (sleep_enabled)
        this->sleep_(plan, now, ms);
      return;
    case Action::FullDay:
    case Action::MinuteClock:
    case Action::FullNight:
      this->draw_(plan.action, now, static_cast<uint32_t>(now.slot()));
      return;
  }
}

void TRMNLHybridRuntime::draw_(Action action, const Clock &now, uint32_t slot) {
  switch (action) {
    case Action::FullDay:
      this->frame_ = this->staging_;
      [[fallthrough]];
    case Action::MinuteClock:
      if (!trmnl_local::patch_clock(this->frame_.data(), this->frame_.size(), now.hour, now.minute - now.minute % now.clock_minutes))
        return;
      break;
    case Action::FullNight:
      if (!trmnl_local::night_frame(this->frame_.data(), this->frame_.size()))
        return;
      break;
    default:
      return;
  }
  this->drawn_ = now;
  this->drawn_slot_ = slot;
  this->refresh_ = action;
  this->panel_.queue_hybrid_frame(this->frame_.data(), action != Action::MinuteClock);
}

}  // namespace esphome::epaper_spi
