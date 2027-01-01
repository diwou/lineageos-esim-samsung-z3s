# SPDX-License-Identifier: Apache-2.0
import argparse, re, secrets, subprocess as sp, sys, tempfile, time, zipfile
from pathlib import Path
def check(ok,why):
 if not ok: raise ValueError(why)
def call(*args,timeout=12,strict=True):
 r=sp.run(['adb',*args],capture_output=True,timeout=timeout)
 if strict:check(not r.returncode,'ADB-Aufruf fehlgeschlagen: '+args[0]+' '+r.stderr.decode(errors='replace')[:180])
 return r.stdout.decode(errors='replace').replace('\r','').strip()
def shell(s,**kw):return call('shell',s,**kw)
def prop(k):return shell('getprop '+k)
def state():
 dump=shell('dumpsys activity service com.android.phone/.TelephonyDebugService')
 m=re.search(r'mPhoneIdToSlotId=\[0,\s*([12])\]',dump)
 current=int(m[1]) if m else None
 slots={}
 for i,chunk in re.findall(r'mUiccSlots\[(\d+)\]:(.*?)(?=mUiccSlots\[\d+\]:|\Z)',dump,re.S):
  def field(key):
   f=re.search(r'(?m)^\s*'+key+r'=(true|false|\{0=(?:CARDSTATE_[A-Z_]+|-?\d+)\})\s*$',chunk)
   return f[1] if f else '?'
  slots[int(i)]=tuple(field(k) for k in ['mActive','mIsRemovable','mIsEuicc','mCardState','mPortIdxToPhoneId'])
 return current,slots
def report(s):
 current,slots=s
 print('Zuordnung:',[0,current] if current else 'unklar','| ril.simslottype2:',prop('ril.simslottype2'),flush=True)
 for i,t in sorted(slots.items()):print('Slot',i,'aktiv, entnehmbar, eUICC, Status, Modem:',*t)
 data=call('exec-out','cat','/data/vendor/secradio/hybrid_slots',strict=False).split('\n')
 if len(data) in (4,5,6):data.extend(['']*(6-len(data)));print('Tray-Status:',data[4] if data[4] in ['0','1','2','3'] else 'leer/unklar','| ICCID-Länge:',len(data[5]))
def validate(s,target):
 current,slots=s
 check(set(slots)=={0,1,2} and current in [1,2],'Keine eindeutige DSDS-Zuordnung.')
 check(slots[0][0]=='true' and slots[0][4]=='{0=0}','SIM 1 nicht eindeutig zugeordnet.')
 if target==2:
  check(current==1 and slots[1]==('true','false','true','{0=CARDSTATE_PRESENT}','{0=1}') and slots[2][0:2]==('false','true'),'Ausgangslage für SIM 2 weicht ab.')
def main():
 a=argparse.ArgumentParser()
 g=a.add_mutually_exclusive_group()
 g.add_argument('--tray',action='store_true',help='SIM 2 statt interner eSIM anfordern')
 g.add_argument('--internal',action='store_true',help='interne eSIM wieder anfordern')
 args=a.parse_args()
 check(call('get-state')=='device','Genau ein autorisiertes ADB-Gerät anschließen.')
 check(prop('ro.product.model')=='SM-G988B' and prop('ro.build.version.incremental')=='1798726561','Falsches Modell oder Build.')
 check(prop('sys.boot_completed')=='1' and prop('persist.radio.multisim.config')=='dsds' and prop('ro.telephony.sim_slots.count')=='3','Boot oder Slot-Konfiguration nicht bereit.')
 s=state()
 report(s)
 if not (args.tray or args.internal):return
 target=2 if args.tray else 1
 check(shell('id -u')=='0','Bitte zuerst adb root und adb wait-for-device ausführen.')
 validate(s,target)
 if s[0]==target and prop('ril.simslottype2')==str(2-target):
  print('Zuordnung bereits vorhanden. Kein Aufruf.');return
 if target==2:check(prop('ril.simslottype2')=='1','Aktuelle Modemseite unklar.')
 remote='/data/local/tmp/z3s-'+secrets.token_hex(8)+'.jar'
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'route.jar'
  with zipfile.ZipFile(sys.argv[0]) as src,zipfile.ZipFile(p,'w') as dst:dst.writestr('classes.dex',src.read('classes.dex'))
  try:
   call('push',str(p),remote)
   shell('chmod 0444 '+remote)
   validate(state(),target)
   print('Fordere [0, '+str(target)+'] an …',flush=True)
   r=sp.run(['adb','shell','CLASSPATH='+remote+' app_process /system/bin Z3sRoute '+str(target)],capture_output=True,timeout=45)
   result=(r.stdout+r.stderr).decode(errors='replace')
   for line in result.splitlines():
    if re.search('setSimSlotMapping=|Exception|Error|denied',line):print(re.sub(r'\d{8,}','[ID]',line)[:220])
   time.sleep(8)
   after=state()
   report(after)
   logs=shell('logcat -b all -d -s RadioSamsungConfig RadioSamsungHybridSlots',strict=False)
   for line in re.findall(r'Slot mapping: logical \d+ -> physical \d+ port \d+|Slot mapping failed \(-?\d+\)|Hybrid slot action \d+ failed: -?\d+',logs)[-6:]:print('Log (ggf. älter):',line)
   check(r.returncode==0 and 'setSimSlotMapping=true' in result and after[0]==target and after[1].get(target,('?',))[0]=='true','Umschaltung nicht bestätigt. Keine automatische Wiederholung.')
   print('Android-Zuordnung bestätigt. Kartenerkennung und Netzeinbuchung separat prüfen.')
  finally: shell('rm -f '+remote,strict=False)
if __name__=='__main__':
 try:main()
 except (OSError,ValueError,sp.TimeoutExpired) as e:sys.exit('Stopp: '+str(e))
