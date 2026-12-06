#pragma once
// Strict portable transport decoder for the existing 4-part HA protocol.
// The caller owns a STAGING buffer, never the current displayed frame. It may
// contain partial data on failure and MUST be discarded until success.
#include <array>
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <string_view>
namespace trmnl_hourly {
constexpr size_t BLOCK=12000, FRAME=48000, HEADER=22;
constexpr size_t MAX_PACKED=BLOCK+(BLOCK+127)/128;
constexpr size_t MAX_ENCODED=((MAX_PACKED+2)/3)*4;
inline int hex(char c) { return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1; }
inline bool header(std::string_view s, uint32_t slot) {
  if(s.size()<=HEADER || s.size()>HEADER+MAX_ENCODED || s[12]!=':' || s[21]!=':') return false;
  for(size_t j=0;j<12;++j) if(hex(s[j])<0) return false;
  uint32_t value=0;
  for(size_t j=13;j<21;++j) {int v=hex(s[j]); if(v<0) return false; value=(value<<4)|static_cast<uint32_t>(v);}
  return value==slot;
}
inline bool refresh_slot(std::string_view request, std::string_view response,
                         std::string_view first, uint32_t &slot) {
  constexpr size_t request_size = 32;
  if (request.size() != request_size || response.size() != request_size + HEADER ||
      response[request_size] != ':' || response.substr(0, request_size) != request ||
      first.size() <= HEADER || response.substr(request_size + 1) != first.substr(0, HEADER - 1))
    return false;
  slot = 0;
  for (const char c : first.substr(13, 8)) {
    const int digit = hex(c);
    if (digit < 0)
      return false;
    slot = (slot << 4) | static_cast<uint32_t>(digit);
  }
  return header(first, slot);
}
inline int b64(char c) {return c>='A'&&c<='Z'?c-'A':c>='a'&&c<='z'?c-'a'+26:c>='0'&&c<='9'?c-'0'+52:c=='+'?62:c=='/'?63:-1;}
inline bool decode64(std::string_view s,uint8_t *out,size_t capacity,size_t &n) {
  n=0; if(s.empty() || s.size()%4) return false;
  for(size_t i=0;i<s.size();i+=4) {
    const int a=b64(s[i]),b=b64(s[i+1]); if(a<0||b<0) return false;
    const bool last=i+4==s.size(),p2=s[i+2]=='=',p3=s[i+3]=='=';
    if((p2||p3)&&!last) return false;
    if(p2 && (!p3 || (b&15))) return false;
    const int c=p2?0:b64(s[i+2]),d=p3?0:b64(s[i+3]);
    if(c<0||d<0 || (!p2 && p3 && (c&3))) return false;
    const size_t bytes=p2?1:p3?2:3;
    if(bytes>capacity-n) return false;
    out[n++]=static_cast<uint8_t>((a<<2)|(b>>4));
    if(bytes>=2) out[n++]=static_cast<uint8_t>((b<<4)|(c>>2));
    if(bytes==3) out[n++]=static_cast<uint8_t>((c<<6)|d);
  }
  return true;
}
inline bool unpack(const uint8_t *src,size_t len,uint8_t *out,size_t expected) {
  size_t r=0,w=0;
  while(r<len) {
    const uint8_t c=src[r++]; if(c==128) return false;
    const size_t count=c<128?c+1:257-c;
    if(count>expected-w) return false;
    if(c<128) {if(count>len-r) return false; std::memcpy(out+w,src+r,count); r+=count;}
    else {if(r==len) return false; std::memset(out+w,src[r++],count);}
    w+=count;
  }
  return w==expected;
}
// workspace must not alias staging. Allocate once (heap/static), not on ESP task stack.
inline bool decode(const std::array<std::string_view,4> &parts,uint32_t slot,uint8_t *staging,size_t size,
                   uint8_t *workspace,size_t workspace_size,std::array<char,22> &token) {
  token.fill('\0');
  if(!staging||!workspace||size!=FRAME||workspace_size<MAX_PACKED) return false;
  for(const auto p:parts) if(!header(p,slot)||p.substr(0,HEADER)!=parts[0].substr(0,HEADER)) return false;
  for(size_t i=0;i<4;++i) {
    size_t n=0;
    if(!decode64(parts[i].substr(HEADER),workspace,workspace_size,n) || n>MAX_PACKED ||
       !unpack(workspace,n,staging+i*BLOCK,BLOCK)) return false;
  }
  // 12 hex frame ID + ':' + 8 hex slot + terminating null.
  std::memcpy(token.data(),parts[0].data(),21);
  return true;
}
} // namespace trmnl_hourly
