#!/usr/bin/env python3
"""Compose canonical CyberBerry art on the existing Workshop splash background.
Requires Pillow. Deterministic assets, no generated/repainted brand artwork.
"""
from pathlib import Path
import argparse,hashlib,json
from PIL import Image
repo=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--logo',type=Path,default=repo.parent/'cyberberry/favicon/favicon-512.png');p.add_argument('--verify',action='store_true');a=p.parse_args()
logo=Image.open(a.logo).convert('RGBA');out=repo/'blackberry/variant/workshop'
for width,height in [(768,1280),(720,1280),(720,720),(1440,1440)]:
 # Preserve dark background, centered mark, and the prior proportional footprint.
 side=round(min(width,height)*0.4);mark=logo.resize((side,side),Image.Resampling.LANCZOS)
 canvas=Image.new('RGBA',(width,height),(18,18,26,255));canvas.alpha_composite(mark,((width-side)//2,(height-side)//2));canvas=canvas.convert('RGB')
 path=out/('splash-%dx%d.png'%(width,height))
 if a.verify:
  with Image.open(path) as actual:assert actual.size==(width,height) and actual.convert('RGB').tobytes()==canvas.tobytes(),path
 else:canvas.save(path,optimize=True)
 print(('verified ' if a.verify else 'wrote ')+str(path))
print('canonical logo SHA256 '+hashlib.sha256(a.logo.read_bytes()).hexdigest())
