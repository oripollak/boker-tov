#include "../esphome/components/trmnl_clock_panel/runtime_config_store.h"
#include <cassert>
#include <iostream>

static std::string persisted, staged;
static unsigned writes = 0;
static bool fail_commit = false, bad_read = false;

int nvs_open(const char *ns, int mode, nvs_handle_t *handle) {
  assert(std::string_view(ns) == "trmnl_runtime");
  *handle = mode;
  return ESP_OK;
}

int nvs_get_str(nvs_handle_t, const char *key, char *value, std::size_t *size) {
  assert(std::string_view(key) == "config_v1");
  if (persisted.empty() || *size <= persisted.size()) return 1;
  persisted.copy(value, persisted.size());
  if (bad_read) value[0] = '?';
  value[persisted.size()] = '\0';
  *size = persisted.size() + 1;
  return ESP_OK;
}

int nvs_set_str(nvs_handle_t h, const char *key, const char *value) {
  assert(h == NVS_READWRITE && std::string_view(key) == "config_v1");
  ++writes;
  staged = value;
  return ESP_OK;
}

int nvs_commit(nvs_handle_t h) {
  assert(h == NVS_READWRITE);
  if (fail_commit) return 1;
  persisted = staged;
  return ESP_OK;
}

void nvs_close(nvs_handle_t) { staged.clear(); }

int main() {
  using trmnl_runtime::ConfigStore;
  ConfigStore store;
  store.load(2.015f, -0.010f);
  assert(store.current.gain_milli == 2015 && store.current.offset_mv == -10);
  assert(store.current.sleep[4] == 24);
  auto next = store.current;
  next.revision = 1;
  next.content_minutes = 180;
  assert(store.apply("invalid", 0) == 0 && writes == 0);
  assert(store.apply(next.wire(), 1) == 1 && writes == 1);
  assert(store.wait_for_ack(2000) && !store.wait_for_ack(2001));
  assert(store.apply(next.wire(), 60001) == 0 && writes == 1);
  ConfigStore rebooted;
  rebooted.load(2.0f, 0.0f);
  assert(rebooted.current.wire() == next.wire());
  next.revision = 2;
  fail_commit = true;
  assert(store.apply(next.wire(), 60001) == -1 && store.current.revision == 1);
  assert(store.apply(next.wire(), 60002) == 0 && writes == 2);
  fail_commit = false;
  bad_read = true;
  assert(store.apply(next.wire(), 120001) == -1 && store.current.revision == 1);
  bad_read = false;
  assert(store.apply(next.wire(), 180001) == 1 && store.current.revision == 2);
  std::cout << "Simulated NVS: defaults, restart, failed commit/readback, duplicate writes and ACK passed\n";
}
