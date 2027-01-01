// SPDX-License-Identifier: Apache-2.0
#include "config/HybridSlots.h"
using namespace aidl::android::hardware::radio;
int main(int argc,char** argv){
 auto& prop=::android::base::props;
 const std::string mode=argv[1];
 prop["persist.radio.esim.slotswitch"]="tsds2";
 if(mode!="other")prop["ro.vendor.radio.z3s_hybrid"]="1";
 prop["ril.simslottype2"]="1";
 auto& h=samsung::HybridSlots::get();
 config::SimSlotStatus first{1,"A","nine",{{"x",0,true}}};
 config::SimSlotStatus builtin{1,"B","internal",{{"y",1,true}}};
 config::SimSlotStatus second{1,"C","china",{{"z",1,true}}};
 if(mode=="fallback"){
   h.onCardStatus(0,{1,"A","nine","x"});
   h.onCardStatus(1,{1,"B","internal","y"});
   auto list=h.slotStatusUnsupported();
   assert(list&&list->size()==3&&list->at(1).eid=="internal");
   prop["ril.simslottype2"]="0";
   h.onCardStatus(1,{1,"C","china","z"});
   list=h.slotStatusUnsupported();
   assert(list&&list->at(2).eid=="china"&&!list->at(1).portInfo[0].portActive);
   return 0;
 }
 auto v=h.present({first,builtin});
 if(mode=="other"){assert(v.size()==2);return 0;}
 assert(v.size()==3&&v[1].eid=="internal"&&v[2].cardState==0);
 auto map=h.toRil({{0,0},{2,0}});
 assert(map[1].physicalSlot==1);
 prop["ril.simslottype2"]="0";
 v=h.present({first,second});
 assert(v[2].eid=="china"&&v[1].eid=="internal"&&!v[1].portInfo[0].portActive);
 assert(h.toFramework(1)==2);
 v=h.present({second,first});
 assert(v[0].eid=="china"&&v[2].eid=="nine");
 first.portInfo[0].iccId.clear();
 v=h.present({second,first});
 assert(v[2].eid=="nine"&&v[2].portInfo[0].portActive);
 prop["ril.simslottype2"]="";
 v=h.present({second,first});
 assert(v[1].cardState==0&&v[2].cardState==0);
 map=h.toRil({{0,0},{1,0}});
 assert(map[1].physicalSlot==2);
 prop["ril.simslottype2"]="1";
 v=h.present({second,builtin});
 assert(v[1].eid=="internal"&&v[2].eid=="nine"&&!v[2].portInfo[0].portActive);
 assert(h.toFramework(1)==1);
}
