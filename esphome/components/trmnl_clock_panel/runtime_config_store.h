#pragma once
#include "runtime_settings.h"
#include <nvs.h>
#include <cmath>

namespace trmnl_runtime {
// Dedicated NVS key; never erase other ESPHome preferences.
class ConfigStore {
 public:
  Settings current;
  bool initialized=false, draining=false, attempted=false;
  uint32_t drain_since=0, last_attempt=0;
  void load(float gain,float offset) {
    if(initialized) return;
    initialized=true;
    if(std::isfinite(gain)&&std::isfinite(offset)&&gain>=1.5f&&gain<=2.5f&&offset>=-.3f&&offset<=.3f) {
      current.gain_milli=static_cast<int>(std::lround(gain*1000));
      current.offset_mv=static_cast<int>(std::lround(offset*1000));
    }
    nvs_handle_t h;
    if(nvs_open("trmnl_runtime",NVS_READONLY,&h)!=ESP_OK) return;
    char data[101]{};size_t length=sizeof(data);Settings saved;
    if(nvs_get_str(h,"config_v1",data,&length)==ESP_OK&&length>1&&length<=sizeof(data)&&parse(data,saved)) current=saved;
    nvs_close(h);
  }
  // 1 = persisted and read back; 0 = no change; -1 = storage error.
  int apply(const std::string &raw,uint32_t ms) {
    Settings next;
    if(!parse(raw,next)||next.revision<=current.revision) return 0;
    if(attempted&&static_cast<uint32_t>(ms-last_attempt)<60000U) return 0;
    attempted=true;last_attempt=ms;
    nvs_handle_t h;
    if(nvs_open("trmnl_runtime",NVS_READWRITE,&h)!=ESP_OK) return -1;
    auto status=nvs_set_str(h,"config_v1",raw.c_str());
    if(status==ESP_OK) status=nvs_commit(h);
    char checked[101]{};size_t length=sizeof(checked);
    if(status==ESP_OK) status=nvs_get_str(h,"config_v1",checked,&length);
    nvs_close(h);
    if(status!=ESP_OK||raw!=checked) return -1;
    current=next;draining=true;drain_since=ms;return 1;
  }
  bool wait_for_ack(uint32_t ms) {
    if(draining&&static_cast<uint32_t>(ms-drain_since)>=2000U) draining=false;
    return draining;
  }
};
} // namespace trmnl_runtime
