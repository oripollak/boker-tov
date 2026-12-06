#pragma once

#include "esphome/components/epaper_spi/epaper_spi_ultrachip.h"

namespace esphome::epaper_spi {

class TRMNLClockPanel final : public EPaperUltraChip {
 public:
  TRMNLClockPanel(const char *name, uint16_t width, uint16_t height, const uint8_t *sequence, size_t length)
      : EPaperUltraChip(name, width, height, sequence, length, DISPLAY_TYPE_BINARY) {}

  void draw_frame(const uint8_t *pixels, bool full);
  void queue_hybrid_frame(const uint8_t *pixels, bool full) {
    this->hybrid_pixels_ = pixels;
    this->hybrid_full_ = full;
    this->update();
  }
  void draw_hybrid_frame() {
    if (this->hybrid_pixels_ != nullptr)
      this->draw_frame(this->hybrid_pixels_, this->hybrid_full_);
  }
  void clear_hybrid_frame() { this->hybrid_pixels_ = nullptr; }

 protected:
  bool initialise(bool partial) override;
  bool transfer_data() override;
  void power_on() override {}
  void refresh_screen(bool partial) override;
  void power_off() override;

 private:
  // Exclusive right and bottom edges. These match CLOCK_WINDOW in layout.py.
#ifdef TRMNL_PARENTS
  static constexpr uint16_t CLOCK_LEFT = 8;
  static constexpr uint16_t CLOCK_TOP = 4;
  static constexpr uint16_t CLOCK_RIGHT = 616;
  static constexpr uint16_t CLOCK_BOTTOM = 180;
#else
  static constexpr uint16_t CLOCK_LEFT = 64;
  static constexpr uint16_t CLOCK_TOP = 32;
  static constexpr uint16_t CLOCK_RIGHT = 160;
  static constexpr uint16_t CLOCK_BOTTOM = 124;
#endif
  static constexpr size_t CLOCK_ROW_BYTES = (CLOCK_RIGHT - CLOCK_LEFT) / 8;
  static constexpr size_t CLOCK_BYTES = CLOCK_ROW_BYTES * (CLOCK_BOTTOM - CLOCK_TOP);
  size_t clock_frame_offset_(size_t index) const {
    return (CLOCK_TOP + index / CLOCK_ROW_BYTES) * this->row_width_ + CLOCK_LEFT / 8 +
           index % CLOCK_ROW_BYTES;
  }
  uint8_t old_clock_[CLOCK_BYTES]{};
  const uint8_t *hybrid_pixels_ = nullptr;
  bool hybrid_full_ = false;
};

}  // namespace esphome::epaper_spi
