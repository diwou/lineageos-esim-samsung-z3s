# SPDX-License-Identifier: Apache-2.0
import hashlib,json,os,subprocess,sys,tempfile,zipfile,shutil,re
from pathlib import Path
import xml.etree.ElementTree as ET
os.umask(0o077)
def fail(s):sys.exit("Abbruch: "+s)
def sha(p):
 digest=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(2**20),b''):digest.update(block)
 return digest.hexdigest()
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('tree',nargs='?',type=Path,default=Path('/data/github/lineageos'))
parser.add_argument('--build',action='store_true')
parser.add_argument('--jobs',type=int,default=6)
parser.add_argument('--image',default='lineageos-build:24.0')
parser.add_argument('--work',type=Path,default=Path.home())
parser.add_argument('--vendor',action='store_true',help='Vorhandenen Modulbuild für vendorimage und check-vintf-all nutzen')
parser.add_argument('--resume',type=Path,help='Passender z3s-radio-Ordner')
parser.add_argument('--full',action='store_true',help='Radio und eSIM zusammen als target_files bauen')
parser.add_argument('--ota',action='store_true',help='Vollständiger Testbuild mit lokaler Signierung')
parser.add_argument('--fresh',action='store_true',help='Neuen, leeren Labor-Ausgabeordner verwenden')
parser.add_argument('--keys',type=Path,default=Path('/projects/lineageos/keys'))
parser.add_argument('--firmware',type=Path,default=Path('/software/lineageos'))
parser.add_argument('--reference',type=Path)
parser.add_argument('--retry-sign',type=Path,help='Lokale build.json nach einer abgebrochenen Signierung')
args=parser.parse_args()
def sign(dest,number,digest):
 from hybrid_release import release
 try:release(args.tree,args.keys,args.firmware,dest,number,digest,args.reference)
 except subprocess.CalledProcessError as e:fail(f'{e.cmd[0]} ist mit Status {e.returncode} beendet worden.')
 except (KeyError,ValueError,OSError,zipfile.BadZipFile) as e:fail(str(e))
if args.retry_sign:
 import fcntl
 data=json.loads(args.retry_sign.read_text())
 dest=Path(data['dest'])
 lock=(dest.parent/'radio.lock').open('a')
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 sign(dest,data['build'],data['sha256'])
 sys.exit(0)
if args.ota:
 args.full=True
 for f in ['sign.sh','ota.sh','releasekey.x509.pem','platform.x509.pem']:
  if not (args.keys/f).is_file():fail('Fehlt: '+f)
if args.fresh and not args.full:fail('--fresh erfordert --full oder --ota')
if args.fresh and args.resume:fail('Entweder --fresh oder --resume')
if args.full:args.vendor=True
if args.vendor:args.build=True
if args.build and not args.vendor:fail("Bitte --vendor für die Wiederaufnahme verwenden.")
root=args.tree
root=root.resolve()
class Source:
 def read(self,name):
  return (Path(__file__).parent/name).read_bytes()
z=zipfile.ZipFile(sys.argv[0]) if zipfile.is_zipfile(sys.argv[0]) else Source()
hashes=json.loads(z.read('hashes.json'))
h=Path('hardware/samsung/aidl/radio')
d=Path('device/samsung/universal9830-common')
extra=[h/'config/HybridSlots.h',h/'Android.bp',h/'android.hardware.radio-service.samsung.xml',h/'android.hardware.radio-service.samsung.rc']
for f in list(hashes)+extra:
 if not (root/f).is_file():fail('Fehlt: '+str(f))
bad=[f for f,(a,b) in hashes.items() if sha(root/f)!=a]
if bad:fail('Anderer Quellstand: '+', '.join(bad))
out=Path(tempfile.mkdtemp(prefix='z3s-radio-',dir=args.work.resolve()))
print('Private Kopie:',out,flush=True)
for f in list(hashes)+extra:
 p=out/f
 p.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(root/f,p)
for f in ['z3s-radio.patch','README.md','mock.h','check.cpp']:(out/f).write_bytes(z.read(f))
def run(*cmd):
 r=subprocess.run(cmd,cwd=out)
 if r.returncode:fail('Fehler bei '+str(cmd[0]))
run('git','apply','--check','z3s-radio.patch')
run('git','apply','z3s-radio.patch')
for f,(a,b) in hashes.items():
 if sha(out/f)!=b or sha(root/f)!=a:fail('Prüfsumme '+f)
for xml in (out/d/'manifest.xml',out/extra[2]):ET.parse(xml)
mk=(out/d/'device-common.mk').read_text()
if 'android.hardware.radio-service.samsung' not in mk or any(x in mk for x in ('vendor.samsung.rilchip.slsi.rc','    sehradiomanager ','    libsec-ril ')):fail('RIL-Auswahl')
print('7 Änderungen in Kopie geprüft, beide XML-Dateien lesbar.',flush=True)
for f in ['android-base/'+x+'.h' for x in ('logging','file','properties','strings')]+['samsung_ril/structs.h','aidl/android/hardware/radio/config/SimSlotStatus.h','aidl/android/hardware/radio/config/SlotPortMapping.h','aidl/android/hardware/radio/sim/CardStatus.h']:
 p=out/'stubs'/f
 p.parent.mkdir(parents=True,exist_ok=True)
 p.touch()
if shutil.which('g++'):
 run('g++','-std=c++20','-pthread','-include','mock.h','-Istubs','-I'+str(h),str(h/'config/HybridSlots.cpp'),'check.cpp','-o','check')
 for mode in ('mapped','fallback','other'):run('./check',mode)
 print('3 C++-Testläufe OK. Simulierte Zustände, keine Modemtests.')
else:print('Kein g++ gefunden, C++-Tests ausgelassen.')
v=root/'vendor/samsung/universal9830-common'
import difflib
mk=v/'universal9830-common-vendor.mk'
old=['rild','vendor.samsung.hardware.radio_manifest_2_34.xml','vendor.samsung.hardware.sehradio_manifest_2_34.xml']
if mk.is_file():
 text=mk.read_text()
 lines=text.splitlines(True)
 omit=set()
 for name in old:
  dest='bin/hw/rild' if name=='rild' else 'etc/vintf/manifest/'+name
  hits=[i for i,l in enumerate(lines) if l.strip().rstrip(chr(92)).strip().split('/')[-1]==name and (l.strip().rstrip(chr(92)).strip()==name or ':$(TARGET_COPY_OUT_VENDOR)/'+dest in l or ':vendor/'+dest in l)]
  print(name,len(hits),'eindeutige Einträge')
  if len(hits)==1:omit.update(hits)
 if len(omit)==3 and all(lines[i].startswith((' ','\t')) and lines[i].rstrip().endswith(chr(92)) for i in omit):
  new=[l for i,l in enumerate(lines) if i not in omit]
  rel=mk.relative_to(root)
  p=out/rel
  p.parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(mk,p)
  (out/'vendor-review.patch').write_text(''.join(difflib.unified_diff(lines,new,'a/'+str(rel),'b/'+str(rel))))
  run('git','apply','--check','vendor-review.patch')
  run('git','apply','vendor-review.patch')
  print('Separater Vendor-Entwurf in privater Kopie geprüft.')
 else:print('Vendor-Regeln nicht eindeutig, kein automatischer Vendor-Entwurf.')
else:print('Generiertes Vendor-Makefile fehlt.')
# The original SLSI exclusion is retained. It does not declare an AIDL radio service.
if not (out/'vendor-review.patch').exists():fail('Vendor-Auswahl unklar')
def check(ok,reason):
 if not ok:fail(reason)
def read(p):
 check(p.is_file(),'Fehlt: '+str(p.relative_to(root)))
 return p.read_text(errors='replace')
channel='vendor.samsung.hardware.radio.channel'
expected={'android.hardware.radio.'+s for s in 'config data messaging modem network sap sim voice'.split()}
def hals(p):
 return {a.findtext('name'):a for a in ET.parse(p).findall('./hal')}
def instances(e):
 return {x.findtext('name')+'/'+i.text for x in e.findall('interface') for i in x.findall('instance')}|{i.text for i in e.findall('fqname')}
def vendorxml(name):
 found=list(v.rglob(name))
 check(len(found)==1,'Manifest nicht eindeutig: '+name)
 return hals(found[0])
newradio=hals(out/extra[2])
oldradio=vendorxml(old[1])
seh=vendorxml(old[2])
excl=vendorxml('vendor.samsung.hardware.radio.exclude.slsi.xml')
check(set(excl)=={'vendor.samsung_slsi.hardware.radio'},'SLSI-Ausschluss prüfen')
check(set(newradio)==expected and expected.issubset(oldradio),'Unerwartete Radio-Schnittstellen')
for name,node in newradio.items():
 check(node.get('format')=='aidl' and node.findtext('version')==('1' if name.endswith('.sap') else '5'),'AIDL-Version '+name)
 labels={x.split('/')[-1] for x in instances(node)}
 check(labels==({'default'} if name.endswith('.config') else {'slot1','slot2'}),'Instanzen '+name)
check(channel in seh,'ISehRadioChannel fehlt')
target=hals(out/d/'manifest.xml')[channel]
check(instances(seh[channel])==instances(target) and seh[channel].findtext('version','1')=='1','Abweichende Samsung-Kanäle: '+str(sorted(instances(seh[channel]))))
print('VINTF-Quellen: 8 AIDL-Dienste, Samsung-Kanäle abgeglichen, SLSI-Ausschluss bleibt.')
print('Entfallende Deklarationen:',', '.join(sorted((set(oldradio)|set(seh))-expected-{channel})))
slsi=Path('device/samsung_slsi/sepolicy')
common=slsi/'common/vendor'
board=read(root/d/'BoardConfigCommon.mk')
check(str(slsi/'sepolicy.mk') in board and str(common) in read(root/slsi/'sepolicy.mk') and '$(COMMON_PATH)/sepolicy/vendor' in board,'Policy-Einbindung weicht ab')
dirs=[common,slsi/'tee/teegris/vendor',d/'sepolicy/vendor',Path('device/samsung/z3s/sepolicy/vendor')]
for p in (root/'device/lineage/sepolicy/exynos').glob('**/file_contexts'):
 dirs.append(p.parent.relative_to(root))
binary='/vendor/bin/hw/android.hardware.radio-service.samsung'
label='u:object_r:rild_exec:s0'
def rules(p):
 for line in p.read_text(errors='replace').splitlines():
  parts=line.split('#')[0].split()
  if len(parts)<2 or not parts[0].startswith('/'):continue
  try:matches=re.fullmatch(parts[0],binary)
  except re.error:continue
  if matches:yield parts[0],parts[-1]
def specific(p):
 return [(expr,c) for expr,c in rules(p) if 'radio' in expr or c==label]
changes=list(hashes)+[str(rel)]
matches=[]
for folder in dict.fromkeys(dirs):
 f=root/folder/'file_contexts'
 if f.is_file():
  for expr,c in specific(f):
   print(f.relative_to(root),expr,c)
   matches.append(c)
 elif folder==common:fail('Gemeinsame SLSI-file_contexts fehlen')
check(all(c==label for c in matches),'Abweichende explizite Dienstregel')
if not matches:
 path=d/'sepolicy/vendor/file_contexts'
 before=read(root/path)
 after=before.rstrip()+'\n\n# Samsung AIDL radio service (z3s lab)\n'+r'/vendor/bin/hw/android\.hardware\.radio-service\.samsung    '+label+'\n'
 (out/path).write_text(before)
 (out/'selinux-review.patch').write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),'a/'+str(path),'b/'+str(path))))
 run('git','apply','--check','selinux-review.patch')
 run('git','apply','selinux-review.patch')
 check(any(c==label for _,c in specific(out/path)),'Lokaler Label-Test fehlgeschlagen')
 changes.append(str(path))
 print('rild_exec: exakte Zuordnung nur in Arbeitskopie ergänzt.')
else:print('rild_exec: vorhandene Quellregel verwendet.')
service_labels=read(root/common/'service_contexts')
for name in instances(target):
 check(any(l.split()[:2]==[channel+'.'+name,'u:object_r:hal_radio_service:s0'] for l in service_labels.splitlines()),'Fehlendes Service-Label '+name)
check('set_prop(rild, vendor_radio_prop)' in read(root/d/'sepolicy/vendor/rild.te'),'vendor_radio_prop prüfen')
check('service ril-daemon '+binary in (out/extra[3]).read_text(),'Abweichender Dienstpfad')
bp=h/'Android.bp'
patch=out/'replace-rild.patch'
patch.write_bytes(z.read(patch.name))
run('git','apply','--check',patch.name)
run('git','apply',patch.name)
check((out/bp).read_text().count('overrides: ["rild"]')==1,'Unerwartete Einträge für rild')
inherit=root/'build/make/target/product/telephony_vendor.mk'
if inherit.is_file() and any(l.strip().rstrip(chr(92)).strip()=='rild' for l in inherit.read_text().splitlines()):
 print('rild auch in telephony_vendor.mk gefunden.')
print('Samsung HAL ersetzt das Standardmodul rild in der Arbeitskopie.')
print('Statische Prüfung abgeschlossen. Keine Aussage über die geladene Policy.',flush=True)
added=[]
if args.full or not args.build:
 for key,(base,name,before,after) in json.loads(z.read('manifest.json')).items():
  relpath=str(Path(base)/name)
  orig=root/relpath
  copy=out/relpath
  check(orig.is_file() and sha(orig)==before,'Quellstand weicht ab: '+relpath)
  copy.parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(orig,copy)
  patch=z.read(key+'.patch')
  (out/(key+'.patch')).write_bytes(patch)
  check(subprocess.run(['git','apply','-'],cwd=out/base,input=patch).returncode==0 and sha(copy)==after,'Patch fehlgeschlagen: '+key)
  if name.endswith('.xml'):ET.parse(copy)
  added.append(relpath)
  print(key,'in Arbeitskopie geprüft')
if not args.build:sys.exit(0)
check(shutil.which('g++'),'Host-Test nicht ausgeführt')
check(shutil.which('docker'),'Docker fehlt')
check(1<=args.jobs<=64,'Ungültige Jobzahl')
check((root/'build/envsetup.sh').is_file() and (root/'out').is_dir(),'Android-Baum mit out-Verzeichnis erforderlich')
check(not out.is_relative_to(root),'Arbeitsordner außerhalb des Android-Baums verwenden')
check(not any(c in str(root)+str(out) for c in ',\n'),'Unzulässiger Mountpfad')
if subprocess.run(['docker','image','inspect',args.image],stdout=subprocess.DEVNULL).returncode:fail('Lokales Builder-Image fehlt')
dest=out/'build'
if args.fresh:
 import fcntl
 prev=out
 dest.mkdir()
 lock=(out/'radio.lock').open('a')
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
elif args.vendor:
 import fcntl
 def matches_lab(folder):
  try:
   if not folder.is_dir() or folder.is_symlink() or folder.stat().st_uid!=os.getuid():return False
   if folder.resolve().is_relative_to(root) or (folder/'build').is_symlink():return False
   product=folder/'build/target/product/z3s/vendor'
   if not (product/'bin/hw/android.hardware.radio-service.samsung').is_file():return False
   if not (product/'etc/selinux/vendor_file_contexts').is_file():return False
   if (folder/'hybrid-origin').is_file():
    return all((folder/n).is_file() and sha(folder/n)==sha(out/n) for n in changes+[str(bp)]) and (folder/'full.log').is_file()
   if not (folder/'build.log').is_file():return False
   if not (folder/bp).is_file() or sha(folder/bp)!=sha(root/bp):return False
   if not all((folder/n).is_file() and sha(folder/n)==sha(out/n) for n in changes):return False
   with (folder/'build.log').open('rb') as f:
    f.seek(max(0,(folder/'build.log').stat().st_size-8192))
    return b'build completed successfully' in f.read()
  except OSError:return False
 options=[args.resume.expanduser().absolute()] if args.resume else args.work.resolve().glob('z3s-radio-*')
 ok=[x for x in options if matches_lab(x)]
 check(ok,'Kein passender erfolgreicher Modulbuild. Mit --resume /Pfad/z3s-radio-... den ursprünglichen Ordner wählen. Kein Neuaufbau.')
 if args.full:
  ref='69293d0744abf44693ffe4ce6767230644337e1f80c88db4cb8c839b1d54d03f'
  def known(folder):
   if (folder/'hybrid-origin').is_file():return True
   mark=folder/'lab4-origin.txt'
   img=folder/'build/target/product/z3s/vendor.img'
   return (mark.is_file() and mark.read_text().strip()==ref) or (img.is_file() and sha(img)==ref)
  ok=[f for f in ok if known(f)]
  check(len(ok)==1,'Erwarte genau einen passenden Lab4-Ausgabeordner. Treffer: '+str(len(ok))+' (ggf. --resume verwenden)')
 prev=max(ok,key=lambda f:f.stat().st_mtime)
 dest=prev/'build'
 check(not any(c in str(dest) for c in ',\n'),'Unzulässiger Buildpfad')
 lock=(prev/'radio.lock').open('a')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:fail('Build läuft bereits')
 print('Nutze vorhandene Ausgabe:',dest,'Frei:',shutil.disk_usage(dest).free//2**30,'GiB',flush=True)
else:dest.mkdir()
cmd=['docker','run','--rm','--pull=never','--network=none','--user',f'{os.getuid()}:{os.getgid()}','--workdir','/src','--env','HOME=/tmp/z3s','--env','OUT_DIR=out','--env','SOONG_NINJA=ninja','--env','JOBS='+str(args.jobs),'--mount',f'type=bind,src={root},dst=/src,readonly,bind-recursive=disabled','--mount',f'type=bind,src={dest},dst=/src/out']
if args.full:
 import time
 if not args.fresh:check(known(prev),'Vendor-Ausgangsstand geändert')
 if not args.fresh and not (prev/'hybrid-origin').exists():(prev/'lab4-origin.txt').write_text(ref+chr(10))
 number=str(int(time.time()))
 cmd+=['--env','BUILD_NUMBER='+number]
 print('Buildnummer',number,flush=True)
for name in changes+[str(bp)]+added:
 source=(out if name==str(bp) or name in added else prev)/name
 check(source.resolve().is_relative_to((out if name==str(bp) or name in added else prev).resolve()) and sha(source)==sha(out/name),'Veränderte Labor-Datei: '+name)
 check((root/name).resolve().is_relative_to(root) and not (root/name).is_symlink(),'Kein regulärer Mountpfad: '+name)
 cmd+=['--mount',f'type=bind,src={source},dst=/src/{name},readonly']
cmd+=['--entrypoint','/bin/bash',args.image,'-c','''set -eo pipefail
mkdir -p "$HOME"
source build/envsetup.sh
lunch lineage_z3s-cp2a-userdebug
m -j"$JOBS" android.hardware.radio-service.samsung selinux_policy vendor_file_contexts
''']
if args.vendor:
 cmd[-1]=cmd[-1].replace('m -j"$JOBS" android.hardware.radio-service.samsung selinux_policy vendor_file_contexts','m -j"$JOBS" vendorimage check-vintf-all')
if args.full:
 cmd[-1]=cmd[-1].replace('vendorimage check-vintf-all','target-files-package vendorimage check-vintf-all')
log=out/('full.log' if args.full else 'vendor.log')
(out/'resume.txt').write_text(str(prev)+'\n')
print('Protokoll:',log,flush=True)
with log.open('wb') as stream:
 proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=out)
 for line in proc.stdout:
  stream.write(line)
  sys.stdout.buffer.write(line)
  sys.stdout.buffer.flush()
 if proc.wait():
  import collections
  with log.open(errors='replace') as f:
   tail=collections.deque(maxlen=32)
   hints=[]
   for line in f:
    tail.append(line[:400])
    if len(hints)<12 and re.search(r'FAILED:|error:|fatal:|incompatible|not compatible|ninja: build stopped',line,re.I):hints.append(line[:400])
  (out/'fehler.txt').write_text(''.join(hints+list(tail)))
  fail('Build fehlgeschlagen. Kurzauszug vor Weitergabe prüfen: '+str(out/'fehler.txt'))
prod=dest/'target/product/z3s'
fc=prod/'vendor/etc/selinux/vendor_file_contexts'
check(fc.is_file() and any(c==label for _,c in specific(fc)),'Erzeugte vendor_file_contexts nicht bestätigt')
check((prod/binary.lstrip('/')).is_file(),'HAL-Binärdatei fehlt')
if not args.vendor:
 print('HAL und SELinux gebaut. Kein ROM.')
 sys.exit(0)
image=prod/'vendor.img'
check(image.is_file() and image.stat().st_size>0,'vendor.img fehlt')
fl=prod/'obj/PACKAGING/vendor_intermediates/file_list.txt'
check(fl.is_file(),'Vendor-Dateiliste fehlt. Ergebnis offen.')
paths=set(fl.read_text().splitlines())
required={'bin/hw/android.hardware.radio-service.samsung','etc/init/android.hardware.radio-service.samsung.rc','etc/vintf/manifest/android.hardware.radio-service.samsung.xml','lib64/libril-samsung.so','lib64/libsec-ril-impl.so'}
check(not required-paths,'Fehlt im Vendor-Packplan: '+str(sorted(required-paths)))
forbidden={'bin/hw/rild','bin/hw/sehradiomanager','etc/init/vendor.samsung.rilchip.slsi.rc'}|{'etc/vintf/manifest/'+x for x in old[1:]}
if forbidden & paths:
 report=['Altlast im Vendor-Packplan: '+str(sorted(forbidden&paths))]
 for f in [root/'build/make/target/product/telephony_vendor.mk',out/rel,root/'vendor/samsung/universal9830-common/Android.bp',out/bp]:
  if f.is_file():
   for i,line in enumerate(f.read_text(errors='replace').splitlines(),1):
    if re.search(r'\brild\b',line) and len(line)<250:report.append(f.name+':'+str(i)+' '+line.strip())
 for f in [prod/'module-info.json',dest/'soong/module-info.json']:
  if not f.is_file() or f.stat().st_size>120000000:continue
  try:
   for mod,entry in json.loads(f.read_text()).items():
    if isinstance(entry,dict) and any(x.endswith('/vendor/bin/hw/rild') for x in entry.get('installed',[]) or []):
     report.append('Modul: '+mod+' '+str(entry.get('path')))
  except (ValueError,TypeError,AttributeError):pass
 (out/'fehler.txt').write_text('\n'.join(report)+'\n')
 fail('\n'.join(report)+'\nSiehe '+str(out/'fehler.txt'))
services=[]
for path in paths:
 if path.startswith('etc/init/') and path.endswith('.rc'):
  f=prod/'vendor'/path
  if f.is_file():services.extend(re.findall(r'^\s*service\s+ril-daemon\s+(\S+)',f.read_text(errors='replace'),re.M))
check(services==[binary],'Unerwartete ril-daemon Auswahl: '+str(services))
print('Vendor-Image erzeugt, Packplan und ril-daemon geprüft. SHA-256:',sha(image))
for name in ['check_vintf_vendor.log','check_vintf_compatible.log']:
 files=list((prod/'obj/PACKAGING').glob('*/'+name))
 print(name, 'vorhanden' if files else 'kein Protokoll gefunden, Umfang offen')
print('Buildziel check-vintf-all erfolgreich. Kein OTA und kein Nachweis der Modemfunktion. Nicht einzeln flashen.')
if args.full:
 folder=prod/'obj/PACKAGING/target_files_intermediates'
 package=folder/'lineage_z3s-target_files.zip'
 check(package.is_file() and zipfile.is_zipfile(package),'Kein lesbares Paket unter '+str(package))
 print('Prüfe',package,flush=True)
 with zipfile.ZipFile(package) as archive:
  names=set(archive.namelist())
  check(len(names)==len(archive.infolist()),'Doppelte ZIP-Einträge')
  must={'VENDOR/'+x for x in required}|{
   'SYSTEM_EXT/priv-app/OpenEUICC/OpenEUICC.apk',
   'SYSTEM_EXT/etc/permissions/privapp_whitelist_im.angry.openeuicc.xml',
   'SYSTEM_EXT/lib64/liblpac-jni.so',
   'SYSTEM/etc/permissions/android.hardware.telephony.euicc.xml',
   'IMAGES/boot.img','IMAGES/recovery.img','IMAGES/vendor.img','IMAGES/vbmeta.img'}
  check(not must-names,'Im Archiv fehlen '+str(sorted(must-names)))
  check(all(archive.getinfo(n).file_size for n in must),'Leere Pflichtdatei')
  check(any(n.endswith('/priv-app/Settings/Settings.apk') for n in names),'Settings fehlt')
  stale=names & {'VENDOR/'+x for x in forbidden}
  check(not stale,'Alte Radio-Dateien im Archiv: '+str(stale))
  services=[]
  for n in names:
   if n.startswith('VENDOR/etc/init/') and n.endswith('.rc'):
    services.extend(re.findall(r'^\s*service\s+ril-daemon\s+(\S+)',archive.read(n).decode(errors='replace'),re.M))
  check(services==[binary],'ril-daemon im Archiv: '+str(services))
  props=[n for n in ['SYSTEM/build.prop','SYSTEM/system/build.prop'] if n in names]
  check(any(('ro.build.version.incremental='+number).encode() in archive.read(n).splitlines() for n in props),'Buildnummer im Archiv stimmt nicht mit '+number+' überein')
  print('Prüfe ZIP-CRC aller Einträge …',flush=True)
  broken=archive.testzip()
  check(broken is None,'ZIP-Fehler bei '+str(broken))
 digest=sha(package)
 (out/'SHA256SUMS').write_text(digest+'  '+str(package)+'\n')
 report=f'Build {number} | OpenEUICC, Settings, Vendor-Radiodienst und ZIP-CRC geprüft.\n{package}\nSHA-256 {digest}\nZwischenstand vor der Signierung. Nicht flashen.'
 (out/'ergebnis.txt').write_text(report+'\n')
 print(report)
 print('Bericht:',out/'ergebnis.txt')

 if args.fresh:(out/'hybrid-origin').write_text(number)
 statefile=out/'build.json'
 statefile.write_text(json.dumps(dict(build=number,dest=str(dest),sha256=digest))+'\n')
 print('Bei Signierfehler --retry-sign',statefile,flush=True)
 if args.ota:sign(dest,number,digest)
