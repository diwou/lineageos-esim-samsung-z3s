#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read only selected source diffs from the builder. Never stage or push."""
from pathlib import Path
import subprocess as sp
import tempfile, os, re, sys, hashlib

root = Path(__file__).resolve().parents[1]
pins = dict(line.split() for line in (root/'revisions.txt').read_text().splitlines())
app, deps, settings, telephony, device, common, *_ = pins
network = 'src/com/android/settings/network/'
groups = {
    'openeuicc': (app, ['app/src/main/AndroidManifest.xml',
        'privapp_whitelist_im.angry.openeuicc.xml',
        'app/src/main/java/im/angry/openeuicc/service/OpenEuiccService.kt']),
    'settings': (settings, [network + f for f in [
        'SimOnboardingViewModel.kt','SwitchToEuiccSubscriptionSidecar.java',
        'SwitchToRemovableSlotSidecar.java','UiccSlotUtil.java',
        'telephony/ToggleSubscriptionDialogActivity.java']]),
    'telephony': (telephony, ['src/java/com/android/internal/telephony/subscription/SubscriptionManagerService.java']),
    'z3s': (device, ['rro_overlays/FrameworkResOverlayDevice/res/values/arrays.xml'])
}
def read(project, *args, codes=(0,)):
    cmd = ['docker','exec','-w','/src/'+project,os.getenv('BUILDER','lineageos-builder'),*args]
    p = sp.run(cmd, stdout=sp.PIPE)
    if p.returncode not in codes:
        sys.exit('Builder command failed in '+project+' for '+args[0])
    return p.stdout

def export():
    for project,sha in pins.items():
        if read(project,'git','rev-parse','HEAD').decode().strip()!=sha:
            sys.exit('Revision mismatch in '+project)
    if b'inherit-product, vendor/custom/config/z3s.mk' not in read(device,'cat','lineage_z3s.mk'):
        sys.exit('Missing product hook')
    cfg = read('vendor/custom/config','cat','z3s.mk').decode()
    def words(s):
        return re.sub(r'#.*','',s).replace(chr(92)+'\n',' ').split()
    if words(cfg)!=words((root/'config/z3s.mk').read_text()):
        sys.exit('Review changes in vendor/custom/config/z3s.mk')
    output = root/'patches'
    if output.exists():
        sys.exit('patches already exists. Use a fresh clone for a new snapshot.')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        dest=Path(tmp)/'patches'
        dest.mkdir()
        checks=[]
        for name,(project,files) in groups.items():
            patch=b''
            for f in files:
                if project == device and not read(project,'git','ls-tree','HEAD','--',f):
                    data=read(project,'git','diff','--no-index','--','/dev/null',f,codes=(1,))
                else:
                    data=read(project,'git','diff','--no-ext-diff','--no-textconv','HEAD','--',f)
                if not data.startswith(('diff --git a/'+f+' b/'+f+'\n').encode()) or ('+++ b/'+f+'\n').encode() not in data:
                    sys.exit('Missing or unexpected change in '+f)
                if re.search(rb'BEGIN .*PRIVATE KEY|LPA:1\$|\b[0-9]{15,32}\b|/keys/',data):
                    sys.exit('Review possible sensitive data in '+f)
                patch+=data
            path=dest/(name+'.patch')
            path.write_bytes(patch)
            sp.run(['git','apply','--stat',str(path)],check=True,cwd=root)
            checks.append(hashlib.sha256(patch).hexdigest()+'  patches/'+path.name)
        (dest/'SHA256SUMS').write_text('\n'.join(checks)+'\n')
        dest.rename(output)
    print('Review the four consolidated patches before committing.')
if __name__=='__main__':
    export()
