"""Add the TRMNL clock-window model to ESPHome's ePaper SPI component."""

from esphome.components.epaper_spi.models.uc8179 import waveshare_7_5_v2
import esphome.config_validation as cv

AUTO_LOAD = ["epaper_spi", "split_buffer"]
CONFIG_SCHEMA = cv.Schema({})

model = waveshare_7_5_v2.extend("trmnl-clock-window", class_name="TRMNLClockPanel")
model.source_files = ("epaper_spi_ultrachip.cpp",)
