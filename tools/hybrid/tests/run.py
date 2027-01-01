# SPDX-License-Identifier: Apache-2.0
"""Run the actual Settings filter with synthetic card IDs (kotlinc and java)."""
from pathlib import Path
import tempfile,subprocess
here = Path(__file__).resolve().parent
patch = (here.parent/'sim-list.patch').read_text()
added = '\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+'))
start = added.index('private data class HybridState')
end = added.index('private fun z3sState')
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp)/'Test.kt'
    source.write_text(added[start:end]+'\n'+(here/'Visibility.kt').read_text())
    jar = Path(tmp)/'test.jar'
    subprocess.run(['kotlinc',source,'-include-runtime','-d',jar],check=True)
    subprocess.run(['java','-jar',jar],check=True)
