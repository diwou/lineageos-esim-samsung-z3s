#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a private companion to the two verified 1798464222 source archives."""
from pathlib import Path
import argparse, csv, gzip, hashlib, io, os, re, shutil, tarfile, tempfile
import urllib.request, xml.etree.ElementTree as ET, zipfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = '1798464222'
KERNEL = '1a781d0331ae4bf4dea6d99be05af1df8c333310'
ORIGINALS = {
    'kernel-z3s-1798464222.tar.gz': '8453067434458a9ca3dc06b1fde00e7905b077dea42197c7161fe1941aa8758f',
    'openeuicc-z3s-1798464222.tar.gz': '971f2746f3d1c9515722bb87854a9f5f7ad58dec56729edc4887a4ea18b1f67c',
}
home = Path.home()

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def members(root):
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in
                         ('out', 'keys', 'proprietary', 'security', 'testdata', 'tests'))
        for name in sorted(files):
            p = Path(base)/name
            if not p.is_symlink() and p.is_file():
                yield p

def put(t, name, data, executable=False):
    check(not name.startswith('/') and '..' not in Path(name).parts, name)
    info = tarfile.TarInfo('z3s-source-support-'+BUILD+'/'+name)
    info.mode = 0o755 if executable else 0o644
    info.size = len(data)
    t.addfile(info, io.BytesIO(data))

def checked(path):
    check(path.is_file() and not path.is_symlink(), 'Missing or symlink: '+str(path))
    data = path.read_bytes()
    check(not re.search(rb'-----BEGIN [^-]*PRIVATE KEY-----|LPA:1\$|https?://[^/\s]+:[^/\s]+@',data),
          'Inspect possible private material: '+str(path))
    return data

def integration(src, t, issues):
    # Limit the external snapshot to text build inputs. Never walk proprietary trees.
    groups = ['vendor/lineage/build','vendor/lineage/config','build/make/core',
              'build/make/tools/releasetools','device/samsung/z3s',
              'device/samsung/universal9830-common','vendor/custom/openeuicc-deps']
    names = []
    for group in groups:
        root = src/group
        count = 0
        for path in members(root):
            if path.suffix not in {'.mk','.bp','.py','.sh','.config','.bzl','.go','.toml','.xml','.aidl','.inc'} and not path.name.startswith(('COPYING','LICENSE','NOTICE','Makefile')):
                continue
            if not path.resolve().is_relative_to(src.resolve()):
                issues.append('External path omitted: '+group)
                continue
            data = checked(path)
            if b'\x00' in data:
                issues.append('Non-text input omitted: '+str(path.relative_to(src)))
                continue
            rel = path.relative_to(src).as_posix()
            put(t, 'integration/'+rel, data, bool(path.stat().st_mode & 0o111))
            names.append(rel)
            count += 1
        if not count:
            issues.append('No build inputs: '+group)
    for rel in ['build/make/envsetup.sh','build/soong/soong_ui.bash',
                'vendor/custom/config/z3s.mk','build/make/Makefile']:
        f=src/rel
        if rel=='build/make/Makefile' and not f.exists() and not f.is_symlink():
            continue
        if f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(src.resolve()):
            put(t,'integration/'+rel,checked(f),bool(f.stat().st_mode & 0o111))
            names.append(rel)
        else:
            issues.append('Check integration path: '+rel)
    if not any('kernel' in n.lower() and n.startswith('vendor/lineage/') for n in names):
        issues.append('Locate external LineageOS kernel rules manually')
    print('Build inputs:',len(names))
    put(t,'integration-files.txt',('\n'.join(sorted(names))+'\n').encode())

def maven(args,t,issues):
    rows = list(csv.DictReader((ROOT/'docs/maven.tsv').read_text().splitlines(),delimiter='\t'))
    check(len(rows)==20 and sum(r['kind']=='source' for r in rows)==6,'Maven index')
    deps=args.tree/'vendor/custom/openeuicc-deps'
    binaries={r['path'] for r in rows if r['kind']=='binary'}
    check(len(binaries)==6,'Expected six imports')
    bp=checked(deps/'Android.bp').decode()
    check(set(re.findall(r'"([^"]+\.(?:aar|jar))"',bp))==binaries,'Changed Android.bp imports')
    for row in rows:
        rel=row['path']
        check(re.fullmatch(r'[a-zA-Z0-9._/-]+',rel) and '..' not in rel and not rel.startswith('/'),'Bad Maven path')
        if row['kind']=='binary':
            f=deps/rel
            if not f.is_file() or digest(f)!=row['sha256']:
                issues.append('Maven binary mismatch or missing: '+rel)
            continue
        if args.maven:
            data=(args.maven/rel).read_bytes()
        else:
            with urllib.request.urlopen('https://repo.maven.apache.org/maven2/'+rel,timeout=45) as response:
                data=response.read()
        check(hashlib.sha256(data).hexdigest()==row['sha256'],'Maven source mismatch: '+rel)
        if row['kind']=='source':
            with zipfile.ZipFile(io.BytesIO(data)) as jar:
                check(jar.testzip() is None,'Corrupt JAR: '+rel)
        put(t,'maven/'+rel,data)
    put(t,'maven.tsv',(ROOT/'docs/maven.tsv').read_bytes())

def package(args,t,issues):
    index={}
    for e in ET.parse(args.manifest).iter('project'):
        path=e.get('path') or e.get('name','')
        rev=e.get('revision','')
        if re.fullmatch('[a-zA-Z0-9_./+-]+',path) and re.fullmatch('[a-f0-9]{40,64}',rev):
            index[path]=rev
    check(index.get('kernel/samsung/universal9830')==KERNEL,'Kernel manifest mismatch')
    pins=dict(line.split() for line in (ROOT/'revisions.txt').read_text().splitlines() if line.strip())
    for name,rev in pins.items():
        if not name.startswith('vendor/custom/'):
            check(index.get(name)==rev,'Manifest mismatch: '+name)
    if len(index)!=1254:
        issues.append('Fixed project paths in index: '+str(len(index))+' of 1254 expected')
    put(t,'projects.tsv',''.join(f'{k}\t{v}\n' for k,v in sorted(index.items())).encode())
    entries=['README.md','LICENSE','NOTICE','THIRD_PARTY_LICENSES.md','revisions.txt',
             'config/z3s.mk','tools/install.py','tools/status.sh','tools/export.py','tools/source_release.py',
             'patches/SHA256SUMS']
    entries += ['LICENSES/'+n+'.txt' for n in ('Apache-2.0','GPL-2.0-only','GPL-3.0-only','LGPL-2.1-only','AGPL-3.0-only','CC-BY-SA-4.0')]
    entries += ['docs/'+n+'.md' for n in ('01-lineageos','02-architecture','03-integration','04-telephony','05-switching','06-diagnostics','07-maintenance','index','build','tests','source-release')]+['docs/maven.tsv']
    sums=(ROOT/'patches/SHA256SUMS').read_text().splitlines()
    for part in ['openeuicc','settings','telephony','z3s']:
        path='patches/'+part+'.patch'
        check(digest(ROOT/path)+'  '+path in sums,'Patch mismatch: '+path)
        entries.append(path)
    for rel in sorted(entries):
        put(t,'project/'+rel,checked(ROOT/rel),rel.endswith(('.sh','.py')))
    with tarfile.open(args.archives/('openeuicc-z3s-'+BUILD+'.tar.gz')) as app:
        def read(rel):
            f=app.extractfile('openeuicc-z3s-'+BUILD+'/'+rel)
            check(f is not None,rel)
            return f.read()
        check(read('openeuicc.patch')==(ROOT/'patches/openeuicc.patch').read_bytes(),'OpenEUICC patch differs')
        for rel in ['LICENSE','libs/lpac-jni/src/main/jni/cjson/cjson/LICENSE',
                    'libs/lpac-jni/src/main/jni/lpac/REUSE.toml','libs/lpac-jni/src/main/jni/lpac/euicc/LICENSE']:
            put(t,'upstream-notices/'+rel,read('source/'+rel))
    with tarfile.open(args.archives/('kernel-z3s-'+BUILD+'.tar.gz')) as ker:
        base='kernel-z3s-'+BUILD+'/'
        for n in ['build/kernel.config','build/kernel.release','source/COPYING']:
            check(ker.getmember(base+n).size>0,'Missing kernel input: '+n)
    integration(args.tree,t,issues)
    maven(args,t,issues)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree',type=Path,default=Path('/data/github/lineageos'))
    parser.add_argument('--archives',type=Path,default=home/'z3s-quellen-pwva46h2')
    parser.add_argument('--manifest',type=Path,default=home/'z3s-nachweis.p0ucmwr9/build-manifest.xml')
    parser.add_argument('--maven',type=Path,help='Offline source cache in Maven repository layout')
    args=parser.parse_args()
    os.umask(0o077)
    for n,h in ORIGINALS.items():
        check(digest(args.archives/n)==h,'Unexpected source archive: '+n)
    out=Path(tempfile.mkdtemp(prefix='z3s-review-',dir=home))
    print('Private review directory:',out,flush=True)
    issues=[]
    support=out/('z3s-source-support-'+BUILD+'.tar.gz')
    tmp=out/'support.partial'
    with tmp.open('wb') as stream,gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0) as gz,tarfile.open(fileobj=gz,mode='w|') as t:
        package(args,t,issues)
    with gzip.open(tmp,'rb') as g:
        while g.read(1024*1024): pass
    prefix='z3s-source-support-'+BUILD+'/integration/build/make/core/'
    with tarfile.open(tmp,'r:gz') as archive:
        for name in ('Makefile','main.mk'):
            try:
                entry=archive.getmember(prefix+name)
            except KeyError:
                entry=None
            if entry is None or not entry.isfile() or not entry.size:
                issues.append('Missing or empty archive input: build/make/core/'+name)
            else:
                print('Archive OK: build/make/core/'+name)
    tmp.rename(support)
    for n,h in ORIGINALS.items():
        shutil.copyfile(args.archives/n,out/n)
        check(digest(out/n)==h,'Copy failed: '+n)
    (out/'SHA256SUMS').write_text(''.join(f'{digest(f)}  {f.name}\n' for f in sorted(out.glob('*.tar.gz'))))
    report=issues+['Manual review: compare build scripts against reference including packaging steps.',
        'Verify a clean build and modified-library relink. Review vendor permissions separately.',
        'No files uploaded. Review the selected files for private data and third-party rights.']
    (out/'REVIEW.txt').write_text('\n'.join(report)+'\n')
    print(*report,sep='\n')
    if issues: raise SystemExit(2)

if __name__=='__main__':
    main()
