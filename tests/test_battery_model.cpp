#include "../esphome/components/trmnl_clock_panel/battery_model.h"
#include <cassert>
#include <cmath>
using namespace trmnl_battery;
int main() {
  assert(std::fabs(voltage(2.0f)-4.0f)<0.001f);
  assert(std::isnan(voltage(NAN)) && std::isnan(voltage(0)) && std::isnan(voltage(2.4f)));
  assert(percent(3.0f)==0 && percent(4.2f)==100 && percent(4.3f)==100);
  assert(std::isnan(percent(INFINITY)) && std::isnan(percent(4.31f)));
  assert(std::fabs(percent(3.85f)-50.0f)<0.01f);
  float last=0;
  for(int mv=2800;mv<=4300;++mv) { float p=percent(mv/1000.f); assert(p>=last && p<=100);last=p; }
  SampleSchedule s;
  assert(!s.take(1,false,true,false,false));
  assert(!s.take(1,true,false,false,false));
  assert(!s.take(1,true,true,true,false));
  assert(!s.take(1,true,true,false,true));
  assert(s.take(1,true,true,false,false));
  assert(!s.take(1,true,true,false,false));
  assert(!s.take(0,true,true,false,false));
  assert(s.take(2,true,true,false,false));
  MaintenanceWindow m;
  assert(!m.active(0));
  m.start(0xfffffff0U);
  assert(m.active(10));
  assert(!m.active(900000U));
}
