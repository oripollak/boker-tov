#pragma once

#include <array>
#include <string>

#include "esphome/components/api/api_server.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/wifi/wifi_component.h"
#include "hourly_frame.h"
#include "battery_model.h"
#include "hybrid_policy.h"
#include "runtime_config_store.h"
#include "trmnl_clock_panel.h"

namespace esphome::epaper_spi {

class TRMNLHybridRuntime {
 public:
  using Frame = std::array<uint8_t, trmnl_hourly::FRAME>;
  using Parts = std::array<text_sensor::TextSensor *, 4>;

  TRMNLHybridRuntime(TRMNLClockPanel &panel, Frame &frame, wifi::WiFiComponent &wifi, api::APIServer &api,
                     text_sensor::TextSensor &ack, Parts parts, text_sensor::TextSensor &request,
                     text_sensor::TextSensor &response, text_sensor::TextSensor &battery_frame);
  static void prepare_key1();
  bool manual_sample_due(uint32_t ms, uint32_t last_sync) const {
    return !request_id_.empty() && !key1_sampled_ && !key1_drawn_ &&
        ms - last_sync <= ms - key1_started_ms_;
  }
  void manual_sample_taken() { key1_sampled_ = true; }
  void tick(const trmnl_hybrid::Clock &now, bool sleep_enabled, bool maintenance_enabled, bool key1_pressed);

 private:
  void finish_refresh_(uint32_t ms);
  void close_network_(uint32_t ms, bool retry, bool quiet_clock);
  void sleep_(const trmnl_hybrid::Plan &plan, const trmnl_hybrid::Clock &now, uint32_t ms);
  void start_key1_(uint32_t ms);
  bool handle_key1_(const trmnl_hybrid::Clock &now, uint32_t ms, bool subscribed, bool panel_ready);
  bool decode_frame_(uint32_t slot);
  void draw_(trmnl_hybrid::Action action, const trmnl_hybrid::Clock &now, uint32_t slot = 0);

  TRMNLClockPanel &panel_;
  Frame &frame_;
  wifi::WiFiComponent &wifi_;
  api::APIServer &api_;
  text_sensor::TextSensor &ack_;
  Parts parts_;
  text_sensor::TextSensor &request_;
  text_sensor::TextSensor &response_;
  text_sensor::TextSensor &battery_frame_;
  Frame staging_;
  std::array<uint8_t, trmnl_hourly::MAX_PACKED> packed_;
  std::array<char, 22> pending_token_{};
  std::string pending_ack_;
  bool ack_sent_ = false;
  bool radio_stopped_ = false;
  bool time_requested_ = false;
  trmnl_hybrid::Displayed shown_;
  trmnl_hybrid::Action refresh_ = trmnl_hybrid::Action::Wait;
  trmnl_hybrid::Clock drawn_;
  uint32_t drawn_slot_ = 0;
  std::string request_id_;
  uint32_t key1_started_ms_ = 0;
  bool key1_published_ = false;
  bool key1_drawn_ = false;
  bool key1_sampled_ = false;
  int64_t retry_slot_ = trmnl_hybrid::NONE;
  uint32_t boot_ms_;
  uint32_t boot_grace_ms_;
  uint32_t network_ms_;
  uint32_t subscribed_ms_ = 0;
  uint32_t retry_ms_;
  uint32_t panel_ms_;
  uint32_t sleep_ms_;
  uint32_t ack_ms_;
  unsigned failures_ = 0;
};

}  // namespace esphome::epaper_spi
