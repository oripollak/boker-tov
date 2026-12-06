#include "../esphome/components/trmnl_clock_panel/hybrid_policy.h"
#include "../esphome/components/trmnl_clock_panel/runtime_settings.h"
#include "../esphome/components/trmnl_clock_panel/hourly_frame.h"
#include <cassert>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>
using namespace trmnl_hybrid;
using A=Action;
static Clock at(int h,int m,int s=0) {return {1700006400LL+h*3600+m*60+s,h,m,s};}
static std::time_t local(int y,int mo,int d,int h) {std::tm t{};t.tm_year=y-1900;t.tm_mon=mo-1;t.tm_mday=d;t.tm_hour=h;t.tm_isdst=-1;return std::mktime(&t);}
static void policy() {
  Inputs i; assert(decide(i).action==A::Connect);
  i.network_open=true;assert(decide(i).action==A::Wait);
  i.network_expired=true;assert(decide(i).action==A::CloseNetwork);
  i.network_open=false;i.retry_due=false;i.retry_wait_seconds=45;assert(decide(i).action==A::LightSleep && decide(i).seconds==45);
  i=Inputs{};i.now=at(5,59);i.morning_seconds=60;assert(decide(i).action==A::FullNight);
  i.shown.night();assert(decide(i).action==A::Connect);
  i.now=at(6,0);assert(decide(i).action==A::Connect);
  i.network_open=true;assert(decide(i).action==A::Wait);
  i.fresh_frame=true;assert(decide(i).action==A::FullDay);
  i.busy=true;assert(decide(i).action==A::Wait);i.busy=false;
  i.shown.full_day(i.now,i.now.slot());assert(decide(i).action==A::CloseNetwork);
  i.network_open=false;i.fresh_frame=false;i.now=at(6,0,17);assert(decide(i).action==A::LightSleep&&decide(i).seconds==43);
  i.now=at(6,1);assert(decide(i).action==A::MinuteClock);i.shown.minute(i.now);assert(decide(i).action==A::LightSleep);
  i.now=at(7,0);assert(decide(i).action==A::Connect);
  i.network_open=true;i.network_expired=true;assert(decide(i).action==A::CloseNetwork);
  i.network_open=false;i.retry_due=false;i.retry_wait_seconds=20;assert(decide(i).action==A::MinuteClock);i.shown.minute(i.now);assert(decide(i).seconds==20);
  i.now=at(7,1);i.shown.night();assert(decide(i).action==A::LightSleep); // no hands on night
  i.now=at(19,59);i.shown.full_day(at(19,0),at(19,0).slot());i.panel_ready=false;assert(decide(i).action==A::LightSleep);
  i.now=at(20,0);i.panel_ready=true;i.morning_seconds=36000;assert(decide(i).action==A::FullNight);
  i.busy=true;assert(decide(i).action==A::Wait);i.busy=false;i.shown.night();assert(decide(i).action==A::DeepSleep);
  i.maintenance=true;assert(decide(i).action==A::Wait);
  i.maintenance=false;i.morning_seconds=-1;assert(decide(i).action==A::LightSleep);
  // A long refresh crossing an hourly boundary must keep the original source slot.
  i=Inputs{};i.now=at(7,0);i.shown.full_day(at(6,59),at(6,0).slot());assert(decide(i).action==A::Connect);
  // Full simulated normal day: 14 hourly fulls, 826 local minutes, 1 night full.
  i=Inputs{};int hourly=0,minute=0,night=0,connections=0;
  for(int h=6;h<=20;++h) for(int m=0;m<(h==20?1:60);++m) {
    i.now=at(h,m);i.morning_seconds=36000;
    for(int k=0;k<8;++k) {
      auto p=decide(i);if(p.action==A::Connect){++connections;i.network_open=true;i.fresh_frame=true;}
      else if(p.action==A::FullDay){++hourly;i.shown.full_day(i.now,i.now.slot());i.fresh_frame=false;}
      else if(p.action==A::CloseNetwork){i.network_open=false;}
      else if(p.action==A::MinuteClock){++minute;i.shown.minute(i.now);}
      else if(p.action==A::FullNight){++night;i.shown.night();}
      else {assert(p.action==A::LightSleep||p.action==A::DeepSleep);break;}
      assert(k<7);
    }
  }
  assert(hourly==14&&minute==826&&night==1&&connections==14);
#ifndef _WIN32
  setenv("TZ","Asia/Jerusalem",1);tzset();
  assert(seconds_to_morning(local(2026,11,25,20))==10*3600);
  assert(seconds_to_morning(local(2026,3,26,20))==9*3600);
  assert(seconds_to_morning(local(2026,10,24,20))==11*3600);
#endif
  std::cout<<"policy: 14 hourly + 826 minute + 1 night; recovery, DST, maintenance and busy guards passed\n";
}
static void runtime_config() {
  using namespace trmnl_runtime;
  Settings s; const std::string wire="v2|1|06-20,06-20,06-20,06-20,06-24,06-20,06-20|2000|0|1|1|60";
  assert(parse(wire,s)&&s.wire()==wire);
  assert(s.active(4,20)&&s.active(4,23)&&!s.active(5,0)&&!s.active(5,20));
  assert(!parse(wire+"|1",s)&&s.revision==1);
  Inputs i;
  i.now=at(23,59);i.now.sleep_hour=24;
  assert(i.now.day()&&decide(i).action==A::Connect);
  i.now=at(0,0);i.morning_seconds=21600;assert(decide(i).action==A::FullNight);
  i.shown.night();assert(decide(i).action==A::DeepSleep);
  i.now.deep_sleep=false;assert(decide(i).action==A::LightSleep);
  i.now=at(6,0);i.now.clock_minutes=5;auto tick=i.now.tick();
  i.now=at(6,4);i.now.clock_minutes=5;assert(i.now.tick()==tick);
  i.now=at(6,5);i.now.clock_minutes=5;assert(i.now.tick()==tick+1);
#ifndef _WIN32
  setenv("TZ","Asia/Jerusalem",1);tzset();
  assert(seconds_to_wake(local(2026,11,28,0),s)==21600);
  auto early = s;
  early.wake[4] = 2;
  early.wake[6] = 1;
  const auto autumn = local(2026,10,25,0) + 3600;
  const auto spring = local(2026,3,27,0) + 7200;
  assert(wake_epoch(spring,early,0)==spring);
  assert(wake_epoch(autumn+3600,early,0)==autumn);
  assert(seconds_to_wake(autumn-1,early)==1);
  assert(seconds_to_wake(spring-1,early)==1);
#endif
  for(int period : {15,30,60,120,180}) {
    Clock base=at(6,0);base.content_minutes=period;
    for(int minute=0;minute<14*60;++minute) {
      Clock now=at(6+minute/60,minute%60);now.content_minutes=period;
      auto expected=base.epoch/60+minute/period*period;
      assert(now.slot()==(period==60 ? expected/60 : expected));
    }
  }
  std::cout<<"runtime config: Friday midnight and sleep policy passed\n";
}
static void parents_quiet_hours() {
  Inputs input;
  input.now = at(21, 59);
  input.now.sleep_hour = 22;
  input.now.clock_only_after_hours = true;
  assert(input.now.accepts_key1());
  input.shown.full_day(input.now, input.now.slot());
  input.now.hour = 22;
  input.now.minute = 0;
  input.now.epoch += 60;
  input.network_open = true;
  input.fresh_frame = true;
  assert(input.now.accepts_key1()); // Manual input is permitted; automatic policy remains quiet.
  assert(decide(input).action == A::CloseNetwork);
  input.network_open = false;
  assert(decide(input).action == A::MinuteClock);
  input.shown.minute(input.now);
  assert(decide(input).action == A::LightSleep);
  input.now.clock_sync_due = true;
  assert(decide(input).action == A::Connect);
  input.network_open = true;
  assert(decide(input).action == A::Wait);
  input.network_expired = true;
  assert(decide(input).action == A::CloseNetwork);
  input.network_open = false;
  input.network_expired = false;
  input.retry_due = false;
  assert(decide(input).action == A::LightSleep);
  input.now.clock_sync_due = false;
  input.retry_due = true;
  input.shown.invalidate();
  assert(decide(input).action == A::LightSleep);
  input.now.hour = 5;
  assert(input.now.accepts_key1()); // Manual input is permitted; automatic policy remains quiet.
  input.now.hour = 6;
  assert(input.now.accepts_key1() && decide(input).action == A::FullDay);
}
static void morning_recovery() {
  Inputs i;
  i.now = at(20, 0);
  i.shown.night();
  i.morning_seconds = 36000;
  assert(decide(i).action == A::DeepSleep && decide(i).seconds == 36000 - MORNING_LEAD_SECONDS);
  i.now = at(5, 58);
  i.morning_seconds = MORNING_LEAD_SECONDS;
  assert(decide(i).action == A::Connect && preparing_morning(i.now, i.morning_seconds));
  assert(network_window(i.now, i.shown) == RECOVERY_NETWORK_MS);
  i.network_open = true;
  assert(decide(i).action == A::Wait);
  i.network_expired = true;
  assert(decide(i).action == A::CloseNetwork);
  i.network_open = false;
  i.retry_due = false;
  i.retry_wait_seconds = 300;
  assert(decide(i).action == A::LightSleep && decide(i).seconds == MORNING_LEAD_SECONDS);
  i.now = at(6, 0);
  i.retry_due = true;
  assert(decide(i).action == A::Connect);
  assert(!accept_wake_frame(i.now, i.shown, false, WAKE_BATTERY_WAIT_MS - 1));
  assert(accept_wake_frame(i.now, i.shown, true, 0));
  assert(accept_wake_frame(i.now, i.shown, false, WAKE_BATTERY_WAIT_MS));
  i.fresh_frame = true;
  assert(decide(i).action == A::FullDay);
  i.shown.full_day(i.now, i.now.slot());
  assert(network_window(i.now, i.shown) == NORMAL_NETWORK_MS);
  i.now.clock_only_after_hours = true;
  i.shown.invalidate();
  assert(network_window(i.now, i.shown) == NORMAL_NETWORK_MS);
  assert(accept_wake_frame(i.now, i.shown, false, 0));
}
static void transport(const char* path,const char* raw) {
  using namespace trmnl_hourly;
  std::ifstream f(path);assert(f);uint32_t slot;f>>slot;f.ignore();std::array<std::string,4> parts;for(auto &p:parts)assert(std::getline(f,p));
  std::ifstream ref(raw,std::ios::binary);assert(ref);std::vector<uint8_t> expected((std::istreambuf_iterator<char>(ref)),{});assert(expected.size()==FRAME);
  std::vector<uint8_t> staging(FRAME),workspace(MAX_PACKED);std::array<char,22> token;
  auto decode_parts=[&](uint32_t s){std::array<std::string_view,4> views{parts[0],parts[1],parts[2],parts[3]};return decode(views,s,staging.data(),staging.size(),workspace.data(),workspace.size(),token);};
  assert(decode_parts(slot));assert(staging==expected);assert(std::string(token.data())==parts[0].substr(0,21));
  const std::string request(32, 'a');
  const std::string response = request + ":" + token.data();
  uint32_t requested_slot;
  assert(refresh_slot(request, response, parts[0], requested_slot) && requested_slot == slot);
  assert(!refresh_slot(std::string(32, 'b'), response, parts[0], requested_slot));
  assert(!refresh_slot(request, response, "", requested_slot));
  assert(!refresh_slot(request, "", parts[0], requested_slot));
  auto stale = parts[0];
  stale[0] = stale[0] == 'a' ? 'b' : 'a';
  assert(!refresh_slot(request, response, stale, requested_slot));
  assert(!decode_parts(slot+1)&&token[0]=='\0');
  auto saved=parts[1];parts[1][0]=parts[1][0]=='a'?'b':'a';assert(!decode_parts(slot));parts[1]=saved;
  parts[1][22]='!';assert(!decode_parts(slot));parts[1]=saved;
  parts[1].resize(30);assert(!decode_parts(slot));parts[1]=saved;
  size_t n;uint8_t out[3];assert(decode64("Zg==",out,3,n)&&n==1&&out[0]=='f');
  assert(!decode64("Zh==",out,3,n));assert(!decode64("Zg=A",out,3,n));assert(!decode64("Zg==AAAA",out,3,n));
  assert(!decode64("Zm9v",out,2,n));uint8_t bad[]={128};assert(!unpack(bad,1,out,3));
  std::cout<<"transport: Python-generated 48KB frame matches exactly; stale slot, mixed ID, invalid and truncated payload rejected\n";
}
int main(int argc,char**argv){assert(argc==3);policy();runtime_config();parents_quiet_hours();morning_recovery();transport(argv[1],argv[2]);}
