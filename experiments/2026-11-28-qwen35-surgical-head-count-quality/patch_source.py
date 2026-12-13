"""Construct the corrected arm by changing only two head-count lookups."""
from pathlib import Path
import shutil
import sys

def patch(source,dest):
    shutil.copytree(source,dest)
    path=dest/"obliteratus/abliterate.py"
    s=path.read_text()
    a=s.index("    def _identify_refusal_heads(")
    b=s.index("    def _identify_safety_experts(",a)
    block=s[a:b]
    old="            head_dim_attn = attn_dim // n_heads"
    assert block.count(old)==1 and block.count("range(n_heads)")==2
    block=block.replace(old,'''            mixer_heads = getattr(attn, "num_v_heads", n_heads) if arch == "qwen3_5" else n_heads
            head_dim_attn = attn_dim // mixer_heads''').replace("head_dim_attn * n_heads","head_dim_attn * mixer_heads").replace("range(n_heads)","range(mixer_heads)")
    s=s[:a]+block+s[b:]
    old="attn, d, self._refusal_heads[idx],\n                                    n_heads=n_heads,"
    assert s.count(old)==1
    s=s.replace(old,old.replace("n_heads=n_heads,",'n_heads=getattr(attn, "num_v_heads", n_heads) if arch == "qwen3_5" else n_heads,'))
    path.write_text(s)

if __name__=="__main__":
    patch(Path(sys.argv[1]),Path(sys.argv[2]))
