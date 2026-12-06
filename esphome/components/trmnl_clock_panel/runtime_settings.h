#pragma once
// Wire v2: Monday-first hours, integer calibration, canonical ASCII, no secrets.
#include <array>
#include <cstdint>
#include <ctime>
#include <string>
#include <string_view>

namespace trmnl_runtime {
struct Settings {
  uint32_t revision = 0;
  std::array<int,7> wake{{6,6,6,6,6,6,6}};
#ifdef TRMNL_PARENTS
  std::array<int,7> sleep{{22,22,22,22,22,22,22}};
  bool deep_sleep = false;
#else
  std::array<int,7> sleep{{20,20,20,20,24,20,20}};
  bool deep_sleep = true;
#endif
  int gain_milli = 2000, offset_mv = 0, clock_minutes = 1;
  int content_minutes = 60;
  bool valid() const {
    if (!(content_minutes == 15 || content_minutes == 30 || content_minutes == 60 || content_minutes == 120 || content_minutes == 180)) return false;
    if (revision > 2147483647U || gain_milli < 1500 || gain_milli > 2500 || offset_mv < -300 || offset_mv > 300 ||
        !(clock_minutes == 1 || clock_minutes == 2 || clock_minutes == 5 || clock_minutes == 10 || clock_minutes == 15)) return false;
    for (unsigned i=0; i<7; ++i) if (wake[i]<0 || wake[i]>=sleep[i] || sleep[i]>24) return false;
    return true;
  }
  static std::string two(int n) { return (n<10 ? "0" : "") + std::to_string(n); }
  std::string wire() const {
    std::string result="v2|"+std::to_string(revision)+"|";
    for (unsigned i=0;i<7;++i) { if(i) result+=','; result+=two(wake[i])+"-"+two(sleep[i]); }
    return result+"|"+std::to_string(gain_milli)+"|"+std::to_string(offset_mv)+"|"+std::to_string(clock_minutes)+"|"+(deep_sleep?"1":"0")+"|"+std::to_string(content_minutes);
  }
  bool active(int weekday, int hour) const { return weekday>=0 && weekday<7 && hour>=wake[weekday] && hour<sleep[weekday]; }
};
inline bool integer(std::string_view s,int &out) {
  if(s.empty()||s.size()>11) return false;
  bool negative=s.front()=='-'; if(negative) s.remove_prefix(1);
  if(s.empty()) return false;
  int64_t value=0;
  for(char c:s) { if(c<'0'||c>'9') return false; value=value*10+c-'0'; if(value>2147483647LL) return false; }
  out=static_cast<int>(negative?-value:value);return true;
}
inline bool parse(std::string_view raw, Settings &out) {
  if(raw.size()>100) return false;
  std::array<std::string_view,8> parts{};auto rest=raw;
  for(unsigned i=0;i<7;++i) { auto pos=rest.find('|');if(pos==rest.npos) return false;parts[i]=rest.substr(0,pos);rest.remove_prefix(pos+1); }
  parts[7]=rest;
  Settings c;int revision=0,deep=0;
  if(parts[0]!="v2"||!integer(parts[1],revision)||revision<0||parts[2].size()!=41||
      !integer(parts[3],c.gain_milli)||!integer(parts[4],c.offset_mv)||!integer(parts[5],c.clock_minutes)||
      !integer(parts[6],deep)||!integer(parts[7],c.content_minutes)||(deep!=0&&deep!=1)) return false;
  c.revision=static_cast<uint32_t>(revision);c.deep_sleep=deep==1;
  for(unsigned i=0;i<7;++i) {
    auto s=parts[2].substr(i*6,5);
    if(s[2]!='-'||(i<6&&parts[2][i*6+5]!=',')||!integer(s.substr(0,2),c.wake[i])||!integer(s.substr(3,2),c.sleep[i])) return false;
  }
  if(!c.valid()||c.wire()!=raw) return false;
  out=c;return true;
}
inline std::time_t local_wake(std::tm day, int hour) {
  day.tm_hour = hour;
  day.tm_min = day.tm_sec = 0;
  // Select the first occurrence in an autumn fold and advance through a spring gap.
  // Evaluate both offsets because tm_isdst=-1 may select a different fold.
  auto standard = day;
  auto summer = day;
  standard.tm_isdst = 0;
  summer.tm_isdst = 1;
  const auto s = std::mktime(&standard);
  const auto d = std::mktime(&summer);
  const bool standard_matches = s != static_cast<std::time_t>(-1) && standard.tm_hour == hour;
  const bool summer_matches = d != static_cast<std::time_t>(-1) && summer.tm_hour == hour;
  if (standard_matches && summer_matches) return s < d ? s : d;
  if (standard_matches) return s;
  if (summer_matches) return d;
  return s > d ? s : d;
}

inline int64_t wake_epoch(std::time_t now,const Settings &cfg,int offset) {
  std::tm local{};
#ifdef _WIN32
  if(localtime_s(&local,&now)) return -1;
#else
  if(!localtime_r(&now,&local)) return -1;
#endif
  const int weekday = (local.tm_wday + 6 + offset) % 7;
  local.tm_mday += offset;
  return local_wake(local, cfg.wake[weekday]);
}

inline int64_t seconds_to_wake(std::time_t now,const Settings &cfg) {
  const auto today = wake_epoch(now, cfg, 0);
  const auto next = today > now ? today : wake_epoch(now, cfg, 1);
  return next > now ? next - now : -1;
}
} // namespace trmnl_runtime
