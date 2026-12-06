#include <array>
#include <cassert>
#include <fstream>
#include <iostream>
#include "../esphome/components/trmnl_clock_panel/local_clock.h"
int main(int argc,char **argv) {
  assert(argc==2);
  std::ifstream ref(argv[1],std::ios::binary);
  assert(ref.good());
  using namespace trmnl_local;
  std::array<uint8_t,WINDOW_BYTES> expected{},actual{};
  std::array<uint8_t,FRAME_BYTES> frame{};
  for(unsigned h=0;h<24;h++) for(unsigned m=0;m<60;m++){
    ref.read(reinterpret_cast<char*>(expected.data()),expected.size());
    assert(ref.gcount()==static_cast<std::streamsize>(expected.size()));
    assert(clock_window(h,m,actual.data(),actual.size()) && expected==actual);
    frame.fill(0xA5);
    assert(patch_clock(frame.data(),frame.size(),h,m));
    for(size_t y=0;y<480;y++)for(size_t x=0;x<100;x++){
      const bool inside=y>=4&&y<180&&x>=1&&x<77;
      assert(frame[y*100+x]==(inside?actual[(y-4)*76+x-1]:0xA5));
    }
  }
  assert(ref.peek()==EOF);
  assert(!clock_window(24,0,actual.data(),actual.size()));
  assert(!clock_window(0,60,actual.data(),actual.size()));
  std::cout<<"1440 digital clock windows and unchanged outside pixels passed\n";
}
