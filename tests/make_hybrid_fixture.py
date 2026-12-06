"""Generate a deterministic synthetic fixture with the actual HA transport encoder."""
from pathlib import Path
import sys
import random
sys.path.append(str(Path(__file__).resolve().parents[1]/'custom_components'/'trmnl_family_screen'))
from transport import frame_attributes
if __name__=='__main__':
    rng=random.Random(72)
    raw=bytes([255])*12000 + bytes(rng.randrange(256) for _ in range(12000)) + bytes(range(250))*48 + bytes([0,0,0,255])*3000
    slot=498700
    _,parts=frame_attributes(raw,slot)
    Path(sys.argv[1]).write_text(str(slot)+'\n'+'\n'.join(parts[f'part_{i}'] for i in range(4))+'\n',
                                encoding='ascii', newline='\n')
    Path(sys.argv[2]).write_bytes(raw)
