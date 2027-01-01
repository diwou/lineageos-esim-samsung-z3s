// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <iostream>
#include <map>
#include <string>
#include <vector>
#include <sstream>
#include <cassert>
#include <cstdint>
#define LOG(x) if (false) std::cerr
#define PLOG(x) std::cerr
constexpr int RIL_CARDSTATE_ABSENT=0,RIL_CARDSTATE_PRESENT=1,kSecMaxPorts=2;
struct SecSlotMapping{int physicalSlot,port;};
namespace android::base {
inline std::map<std::string,std::string> props;
inline std::string GetProperty(std::string k,std::string d){return props.count(k)?props[k]:d;}
inline bool ReadFileToString(const char*,std::string*){return false;}
inline bool WriteStringToFile(std::string,const char*){return true;}
inline std::vector<std::string> Split(std::string,std::string){return {};}
inline std::string Join(std::vector<std::string>,char){return {};}
}
namespace aidl::android::hardware::radio::config {
enum class MultipleEnabledProfilesMode { NONE,MEP_B };
struct Port{std::string iccId;int logicalSlotId=-1;bool portActive=false;bool operator==(const Port&)const=default;};
struct SimSlotStatus{
 int cardState=0;std::string atr,eid;std::vector<Port> portInfo;
 MultipleEnabledProfilesMode supportedMepMode=MultipleEnabledProfilesMode::NONE;
 bool operator==(const SimSlotStatus&)const=default;
};
struct SlotPortMapping{int physicalSlotId,portId;};
}
namespace aidl::android::hardware::radio::sim {
struct CardStatus{int cardState;std::string atr,eid,iccid;};
}
