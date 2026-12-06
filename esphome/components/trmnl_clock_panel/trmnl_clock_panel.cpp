#include "trmnl_clock_panel.h"

#include <algorithm>

#include "esphome/core/log.h"

namespace esphome::epaper_spi {

ESPHOME_LOG_TAG(TAG, "trmnl_clock_panel");

void TRMNLClockPanel::draw_frame(const uint8_t *pixels, bool full) {
  // Save the previous clock before the display lambda replaces the frame.
  // The first refresh and recovery after a BUSY timeout already force a full update.
  if (!full) {
    for (size_t i = 0; i < CLOCK_BYTES; ++i)
      this->old_clock_[i] = this->buffer_[this->clock_frame_offset_(i)];
  }

  bool changed = false;
  for (size_t y = 0; y < this->height_; ++y) {
    for (size_t x = 0; x < this->row_width_; ++x) {
      const size_t index = y * this->row_width_ + x;
      if (this->buffer_[index] == pixels[index])
        continue;
      this->buffer_[index] = pixels[index];
      changed = true;
      // A frame that changes pixels outside the clock must reach the entire panel.
      full |= y < CLOCK_TOP || y >= CLOCK_BOTTOM || x < CLOCK_LEFT / 8 || x >= CLOCK_RIGHT / 8;
    }
  }
  if (changed)
    this->mark_all_drawn_();
  if (full)
    this->request_full_update();
}

bool TRMNLClockPanel::initialise(bool partial) {
  if (!EPaperBase::initialise(partial))
    return false;
  this->command(CMD_POWER_ON);
  this->next_delay_ = 100;
  return true;
}

bool HOT TRMNLClockPanel::transfer_data() {
  const bool partial = this->partial_;
  const size_t plane_bytes = partial ? CLOCK_BYTES : this->buffer_length_;
  if (this->current_data_index_ == 0) {
    this->cmd_data(CMD_CDI, {0xA9, 0x07});
    this->cmd_data(CMD_CCSET, {0x02});
    this->cmd_data(CMD_TSSET, {static_cast<uint8_t>(partial ? 0x6E : 0x5A)});
    if (partial) {
      this->set_partial_window_(CLOCK_LEFT, CLOCK_RIGHT - 1, CLOCK_TOP, CLOCK_BOTTOM - 1);
    } else {
      this->command(CMD_PARTIAL_OUT);
    }
  }

  // Restore the previous window explicitly. Both partial planes use the same polarity.
  // For fast full refresh, the inverted old plane still forces every pixel to transition.
  const uint32_t started = millis();
  const size_t total_bytes = 2 * plane_bytes;
  uint8_t chunk[MAX_TRANSFER_SIZE];
  while (this->current_data_index_ < total_bytes) {
    const bool old_plane = this->current_data_index_ < plane_bytes;
    const size_t plane_start = old_plane ? 0 : plane_bytes;
    const size_t plane_end = old_plane ? plane_bytes : total_bytes;
    if (this->current_data_index_ == plane_start)
      this->command(old_plane ? CMD_DTM1 : CMD_DTM2);
    this->start_data_();
    while (this->current_data_index_ < plane_end) {
      const size_t count = std::min(MAX_TRANSFER_SIZE, plane_end - this->current_data_index_);
      const size_t start = this->current_data_index_ - plane_start;
      for (size_t offset = 0; offset < count; ++offset) {
        const size_t i = start + offset;
        if (partial) {
          chunk[offset] = old_plane ? this->old_clock_[i] : this->buffer_[this->clock_frame_offset_(i)];
        } else {
          const uint8_t byte = this->buffer_[i];
          chunk[offset] = old_plane ? ~byte : byte;
        }
      }
      this->write_array(chunk, count);
      this->current_data_index_ += count;
      if (millis() - started > MAX_TRANSFER_TIME) {
        this->disable();
        return false;
      }
    }
    this->disable();
  }
  this->current_data_index_ = 0;
  return true;
}

void TRMNLClockPanel::refresh_screen(bool partial) {
  ESP_LOGI(TAG, "%s refresh", partial ? "Clock window" : "Whole panel");
  this->command(CMD_REFRESH);
  this->next_delay_ = 100;
}

void TRMNLClockPanel::power_off() { this->command(CMD_POWER_OFF); }

}  // namespace esphome::epaper_spi
