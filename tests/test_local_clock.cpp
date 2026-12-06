// Host-only test against raw Python renderer reference, all 720 minutes.
#include "../esphome/components/trmnl_clock_panel/local_clock.h"
#include <array>
#include <cassert>
#include <fstream>
#include <iostream>
int main(int argc,char **argv) {
  assert(argc==2);
  std::ifstream in(argv[1],std::ios::binary); assert(in);
  std::array<uint8_t,trmnl_local::WINDOW_BYTES> expected{},actual{};
  std::array<uint8_t,trmnl_local::FRAME_BYTES> frame{},night{};
  for(unsigned i=0;i<720;i++) {
    assert(in.read(reinterpret_cast<char*>(expected.data()),expected.size()));
    assert(trmnl_local::clock_window(i/60,i%60,actual.data(),actual.size()));
    assert(expected==actual);
    assert(trmnl_local::clock_window(i/60+12,i%60,actual.data(),actual.size()));
    assert(expected==actual);
    frame.fill(0xAA);
    assert(trmnl_local::patch_clock(frame.data(),frame.size(),i/60,i%60));
    for(size_t j=0;j<frame.size();j++) {
      size_t y=j/100,x=j%100;
      uint8_t ref=(y>=32 && y<124 && x>=8 && x<20)?expected[(y-32)*12+x-8]:0xAA;
      assert(frame[j]==ref);
    }
  }
  assert(in.read(reinterpret_cast<char*>(night.data()),night.size()));
  assert(trmnl_local::night_frame(frame.data(),frame.size())); assert(frame==night);
  assert(!trmnl_local::is_day(5) && trmnl_local::is_day(6) && trmnl_local::is_day(19) && !trmnl_local::is_day(20));
  const uint8_t bad[]={128}; assert(!trmnl_local::unpack(bad,sizeof bad,actual.data(),actual.size()));
  assert(!trmnl_local::clock_window(24,0,actual.data(),actual.size()));
  std::cout<<"720 windows, 12h repeats, full-frame isolation, night bitmap and bounds passed\n";
}
