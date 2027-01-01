# SPDX-License-Identifier: Apache-2.0
"""Private signing against the tested 1798726561 release."""
import hashlib, os, shutil, struct, subprocess as sp, tempfile, zipfile, re
from pathlib import Path
os.umask(0o077)
TF='target/product/z3s/obj/PACKAGING/target_files_intermediates/lineage_z3s-target_files.zip'
PREVIOUS='701cf9f0b658ea73e072f58aabe675dda796fad6d073e48251aa22703eebe56c'
SIGNED='lineage_z3s-signed-target_files.zip'
CERT='META-INF/com/android/otacert'
APK='SYSTEM_EXT/priv-app/OpenEUICC/OpenEUICC.apk'
def check(b,s):
 if not b: raise ValueError(s)
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def der(cert):
 return sp.check_output(['openssl','x509','-outform','DER'],input=cert)
def verify(p,pem,tmp):
 # Android whole-file detached signature. Only the pinned signer is supplied.
 with p.open('rb') as f:
  n=f.seek(0,2)
  f.seek(-6,2)
  off,magic,size=struct.unpack('<HHH',f.read(6))
  check(magic==65535 and 6<off<=size<=n-22,'OTA-Signaturfooter ungültig')
  f.seek(-size-22,2)
  end=f.read()
  check(end.startswith(b'PK\x05\x06') and b'PK\x05\x06' not in end[4:] and int.from_bytes(end[20:22],'little')==size,'ZIP-Ende ungültig')
  sig=tmp/'signature.der'
  sig.write_bytes(end[-off:-6])
  pin=tmp/'pinned.pem'
  pin.write_bytes(sp.check_output(['openssl','x509','-inform','DER'],input=der(pem)))
  f.seek(0)
  with sp.Popen(['openssl','cms','-verify','-binary','-inform','DER','-in',sig,'-nointern','-certfile',pin,'-noverify','-content','/dev/stdin','-out','/dev/null'],stdin=sp.PIPE) as proc:
   left=n-size-2
   while left:
    chunk=f.read(min(1048576,left))
    check(chunk,'OTA abgeschnitten')
    proc.stdin.write(chunk)
    left-=len(chunk)
   proc.stdin.close()
   check(proc.wait()==0,'OTA-Signatur passt nicht zum bisherigen Zertifikat')
def metadata(z):
 data=z.read('META-INF/com/android/metadata').decode().splitlines()
 d=dict(line.split('=',1) for line in data if line)
 check(len(d)==len([l for l in data if l]),'Doppelte OTA-Felder')
 check(d.get('pre-device')=='z3s' and d.get('ota-type')=='BLOCK' and d.get('post-build-incremental')==BUILD,'Falsches OTA-Ziel')
 check(int(d['post-timestamp'])>1798726567 and d['post-security-patch-level']>='2026-12-01','Zeitstempel oder Patchlevel zu alt')
 check(not {'ota-wipe','ota-downgrade','spl-downgrade','pre-build','pre-build-incremental'}&d.keys(),'Wipe, Downgrade oder inkrementelles Paket')
 return d
def compare_cert(output,expected,label):
 lines=[s.strip() for s in output.splitlines() if 'certificate SHA-256' in s and not s.strip().startswith('Source Stamp Signer ')]
 check(lines,label+' – kein SHA-256-Zertifikat von apksigner auswertbar. Kein Schlüsselvergleich möglich.')
 rx=r'(?:V[123](?:\.[01])? Signer:|Signer (?:#\d+|\(minSdkVersion=\d+(?: \(dev release=true\))?, maxSdkVersion=\d+\))) certificate SHA-256 digest:\s*([a-fA-F0-9]{64})'
 hashes=[]
 for line in lines:
  hit=re.fullmatch(rx,line)
  check(hit,label+' – unbekanntes apksigner-Format. Vergleich angehalten.')
  hashes.append(hit[1].lower())
  print(label,'|',line.split(' certificate')[0],'| SHA-256',hashes[-1],flush=True)
 check(len(hashes)==1,label+' – mehrere Signaturangaben. Bitte vor der Freigabe prüfen.')
 check(hashes[0]==expected,label+' – Zertifikat stimmt nicht mit platform.x509.pem überein. Erwartet: '+expected)
 print(label,'– Plattformzertifikat bestätigt.',flush=True)

def signing_image():
 base='lineageos-build:24.0'
 sp.run(['docker','image','inspect',base],stdout=sp.DEVNULL,check=True)
 # No local build context, no host mounts, no keys. Use the resulting ID.
 recipe="""FROM lineageos-build:24.0
USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends cpio lz4 gzip unzip zip openssl && rm -rf /var/lib/apt/lists/* && cpio --version
USER 1000
"""
 print('Bereite separates Docker-Image für die Signierung vor …',flush=True)
 with tempfile.TemporaryDirectory() as work:
  iid=Path(work)/'image.id'
  sp.run(['docker','build','--pull=false','--iidfile',str(iid),'-t','z3s-radio-sign:24.0-cpio-v1','-'],input=recipe.encode(),check=True)
  image=iid.read_text().strip()
  check(re.fullmatch(r'sha256:[a-f0-9]{64}',image),'Ungültige Docker-Image-ID')
 return image

PREFLIGHT="""for t in cpio gzip lz4 openssl unzip zip python3 sha256sum apksigner avbtool sign_target_files_apks ota_from_target_files; do
 command -v "$t" >/dev/null || { echo "Werkzeug fehlt: $t" >&2; exit 127; }
done
d=$(mktemp -d)
( cd "$d"
  echo z3s > probe
  printf 'probe\\n' | cpio -o -H newc --quiet | gzip > ramdisk.gz
  mkdir unpack
  cd unpack
  gzip -dc ../ramdisk.gz | cpio -id --quiet
  cmp probe ../probe
)
rm -f "$d/unpack/probe" "$d/probe" "$d/ramdisk.gz"
rmdir "$d/unpack" "$d"
echo 'Werkzeuge und cpio-Rundlauf OK.'
"""

def release(src,keys,fw,build,number,expected,reference=None):
 global BUILD, EXPECTED
 BUILD,EXPECTED=number,expected
 check(number.isdecimal() and int(number)>1798726567,'Buildnummer zu alt')
 src,keys,fw,build=[x.resolve(strict=True) for x in (src,keys,fw,build)]
 inp=build/TF
 if reference is None:
  refs=list((fw/'releases').glob('z3s-sign-*/firmware/releases/20261231-radio-1798726561/lineage-24.0-20261231-UNOFFICIAL-z3s-signed.zip'))
  refs=[x for x in refs if (x.parent/SIGNED).is_file() and digest(x)==PREVIOUS]
  check(len(refs)==1,'Genau ein Referenz-OTA erforderlich. Bitte --reference mit dem Pfad zum signierten OTA vom 31.12. verwenden.')
  ref=refs[0]
 else:ref=reference.resolve(strict=True)
 old=ref.parent
 for f in [ref,old/SIGNED,inp,keys/'sign.sh',keys/'ota.sh',keys/'releasekey.x509.pem',keys/'platform.x509.pem']:
  check(f.is_file(),'Fehlt: '+str(f))
 for tool in ['openssl','docker']:check(shutil.which(tool),tool+' fehlt')
 tools=['ota_from_target_files','sign_target_files_apks','avbtool','apksigner']
 candidates=[src/'out',Path('/projects/lineageos/out'),build]
 out=next((x.resolve() for x in candidates if all((x/'host/linux-x86/bin'/t).is_file() for t in tools)),None)
 check(out,'Kein vollständiger Host-Werkzeugsatz inkl. apksigner gefunden')
 print('Werkzeuge:',out,'| Prüfe beide SHA-256-Referenzen …',flush=True)
 check(digest(inp)==EXPECTED,'Falsches target_files')
 check(digest(ref)==PREVIOUS,'Altes OTA weicht ab')
 with zipfile.ZipFile(ref) as z:pem=z.read(CERT)
 check(der(pem)==der((keys/'releasekey.x509.pem').read_bytes()),'OTA-Zertifikat geändert')
 platform=hashlib.sha256(der((keys/'platform.x509.pem').read_bytes())).hexdigest()
 image=signing_image()
 name='hybrid-'+BUILD
 (fw/'releases').mkdir(exist_ok=True)
 stage=Path(tempfile.mkdtemp(prefix='z3s-sign-',dir=fw/'releases'))
 print('Privater Arbeitsordner:',stage,'| Frei:',shutil.disk_usage(stage).free//2**30,'GiB',flush=True)
 dest=stage/'firmware/releases'/name
 dest.parent.mkdir(parents=True)
 cmd=['docker','run','--rm','--pull=never','--network=none','--user',f'{os.getuid()}:{os.getgid()}','--workdir','/src','-e','HOME=/tmp','-e','OUT_DIR=out','-e','PYTHONDONTWRITEBYTECODE=1']
 def mount(path,to,rw=False):
  check(not any(c in str(path) for c in ',\n'),'Mountpfad ungültig')
  return ['--mount',f'type=bind,src={path},dst={to}'+('' if rw else ',readonly,bind-recursive=disabled')]
 with tempfile.TemporaryDirectory(dir=stage) as td:
  tmp=Path(td)
  cmd+=mount(src,'/src')+mount(out,'/src/out')+mount(tmp,'/src/out/tmp',True)+mount(stage/'firmware','/firmware',True)
  # Android ZipWrite needs writable metadata on the public OTA certificate.
  # A separate file mount shadows just that path under the read-only key tree.
  certfile=keys/'releasekey.x509.pem'
  public=certfile.read_bytes()
  check(public.strip().startswith(b'-----BEGIN CERTIFICATE-----') and public.strip().endswith(b'-----END CERTIFICATE-----') and b'PRIVATE KEY' not in public,'Kein reines öffentliches PEM-Zertifikat')
  copy=tmp/'releasekey.x509.pem'
  copy.write_bytes(public)
  def run(shell,sign=False):
   opts=[]
   if sign:
    check(copy.read_bytes()==public and certfile.read_bytes()==public,'Zertifikat geändert')
    opts=mount(keys,'/keys')+mount(copy,'/keys/releasekey.x509.pem',True)+mount(inp,'/input.zip')
    shell="""python3 - <<'PYCHECK'
import os
p='/keys/releasekey.x509.pem'
assert os.statvfs('/keys').f_flag & os.ST_RDONLY, 'Schlüsselordner muss schreibgeschützt sein'
assert os.path.samefile(p,'/src/out/tmp/releasekey.x509.pem'), 'Kopie nicht eingebunden'
st=os.stat(p)
os.chmod(p,0o644)
os.utime(p,(1230768000,1230768000))
os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
os.chmod(p,st.st_mode & 0o777)
print('Zertifikatskopie beschreibbar, Schlüsselordner schreibgeschützt.',flush=True)
PYCHECK
"""+shell
   sp.run(cmd+opts+['--entrypoint','/bin/bash',image,'-ec','set -o pipefail\nexport PATH=/src/out/host/linux-x86/bin:/src/prebuilts/jdk/jdk21/linux-x86/bin:/src/prebuilts/jdk/jdk17/linux-x86/bin:$PATH\n'+shell,'bash',name],check=True)
   if sign:check(copy.read_bytes()==public and certfile.read_bytes()==public,'Zertifikat geändert')
  run(PREFLIGHT)
  def app(tf):
   with zipfile.ZipFile(tf) as z:
    (tmp/'app.apk').write_bytes(z.read(APK))
   run('apksigner verify --print-certs /src/out/tmp/app.apk > /src/out/tmp/app.txt')
   label='OpenEUICC 1798726561' if tf==old/SIGNED else 'OpenEUICC '+BUILD
   output=(tmp/'app.txt').read_text(errors='replace')
   (stage/(label.replace(' ','-')+'.txt')).write_text(output)
   compare_cert(output,platform,label)
  app(old/SIGNED)
  print('Bisheriges OTA-Zertifikat und Plattformzertifikat von OpenEUICC passen.',flush=True)
  run('bash -n /keys/sign.sh && bash -n /keys/ota.sh && test -w /src/out/tmp',True)
  run('bash /keys/sign.sh "$1" /input.zip',True)
  signed=dest/SIGNED
  app(signed)
  with zipfile.ZipFile(signed) as z:
   check(('ro.build.version.incremental='+BUILD).encode() in z.read('SYSTEM/build.prop').splitlines(),'Falscher signierter Build')
   check('VENDOR/bin/hw/rild' not in z.namelist() and 'VENDOR/bin/hw/android.hardware.radio-service.samsung' in z.namelist(),'Radio-Dienst abweichend')
  run('bash /keys/ota.sh "$1"',True)
  files=list(dest.glob('lineage-*-signed.zip'))
  check(len(files)==1,'OTA-Datei nicht eindeutig')
  ota=files[0]
  with zipfile.ZipFile(ota) as z:
   check(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,'OTA-ZIP fehlerhaft')
   check(der(z.read(CERT))==der(pem),'Neues OTA-Zertifikat weicht ab')
   info=metadata(z)
  verify(ota,pem,tmp)
  final=digest(ota)
  (stage/'geprueft.txt').write_text(f'{ota}\nSHA-256 {final}\n{info}\n')
  print('OTA-Signatur, Zertifikate, Geräteziel und ZIP geprüft. Kein Flash.\n',ota,'\nSHA-256',final,'\nBuild',BUILD,'Timestamp',info['post-timestamp'])
