#pragma once
// Portable helpers. No ESPHome or network dependencies.
#include <cstdint>
#include <cstddef>
#include <cstring>
#include "local_assets.h"
#ifdef TRMNL_PARENTS
#include "parents_clock_assets.h"
#endif
namespace trmnl_local {
inline constexpr size_t FRAME_BYTES = 48000;
inline constexpr size_t ROW_BYTES = 100;
#ifdef TRMNL_PARENTS
inline constexpr size_t WINDOW_BYTES = 608 / 8 * 176;
#else
inline constexpr size_t WINDOW_BYTES = 96 / 8 * 92;
#endif
inline bool unpack(const uint8_t *src, size_t len, uint8_t *out, size_t expected) {
  size_t r=0,w=0;
  while (r<len) {
    const uint8_t c=src[r++];
    if (c==128) return false;
    const size_t n=c<128?c+1:257-c;
    if (n>expected-w) return false;
    if (c<128) {
      if(n>len-r) return false;
      std::memcpy(out+w,src+r,n); r+=n;
    } else {
      if(r==len) return false;
      std::memset(out+w,src[r++],n);
    }
    w+=n;
  }
  return w==expected;
}
#ifdef TRMNL_PARENTS
inline void parent_clock_row(unsigned hour,unsigned minute,size_t y,uint8_t *out) {
  constexpr size_t row_bytes=76, glyph_row=18, glyph_size=176*glyph_row;
  static_assert(sizeof(PARENT_DIGITS) == 10 * glyph_size, "Regenerate parent digit masks for current geometry");
  static_assert(sizeof(PARENT_COLON) == 176 * 4, "Regenerate parent colon mask for current geometry");
  constexpr size_t offsets[]={0,18,40,58};
  const unsigned digits[]={hour/10,hour%10,minute/10,minute%10};
  std::memset(out,255,row_bytes);
  for(size_t i=0;i<4;i++)
    std::memcpy(out+offsets[i],PARENT_DIGITS+digits[i]*glyph_size+y*glyph_row,glyph_row);
  std::memcpy(out+36,PARENT_COLON+y*4,4);
}
inline bool clock_window(unsigned hour,unsigned minute,uint8_t *out,size_t size) {
  if(hour>=24 || minute>=60 || size!=WINDOW_BYTES || out==nullptr) return false;
  for(size_t y=0;y<176;y++) parent_clock_row(hour,minute,y,out+y*76);
  return true;
}
inline bool patch_clock(uint8_t *frame,size_t size,unsigned hour,unsigned minute) {
  if(size!=FRAME_BYTES || frame==nullptr || hour>=24 || minute>=60) return false;
  // No full-window temporary on the ESP task stack.
  for(size_t y=0;y<176;y++) parent_clock_row(hour,minute,y,frame+(4+y)*ROW_BYTES+1);
  return true;
}
#else
inline bool clock_window(unsigned hour,unsigned minute,uint8_t *out,size_t size) {
  if(hour>=24 || minute>=60 || size!=WINDOW_BYTES) return false;
  const size_t i=(hour%12)*60+minute;
  const auto begin=CLOCK_OFFSETS[i],end=CLOCK_OFFSETS[i+1];
  if (!unpack(CLOCK_PACKED+begin,end-begin,out,size)) return false;
  for (size_t j=0;j<size;j++) out[j]^=CLOCK_BASE[j];
  return true;
}
inline bool patch_clock(uint8_t *frame,size_t size,unsigned hour,unsigned minute) {
  if(size!=FRAME_BYTES) return false;
  uint8_t window[WINDOW_BYTES];
  if(!clock_window(hour,minute,window,sizeof(window))) return false;
  for(size_t y=0;y<92;y++) std::memcpy(frame+(32+y)*ROW_BYTES+8,window+y*12,12);
  return true;
}
#endif
inline bool night_frame(uint8_t *frame,size_t size) {
  return size==FRAME_BYTES && unpack(NIGHT_PACKED,sizeof(NIGHT_PACKED),frame,size);
}
inline bool is_day(unsigned hour) {return hour>=6 && hour<20;}
} // namespace trmnl_local
