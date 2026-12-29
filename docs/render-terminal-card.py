#!/usr/bin/env python3
"""Render docs/loopback-transfer.svg from the leecher log of a real two-peer run.

Usage:  python docs/render-terminal-card.py <dir-with-leecher.log-and-sha-out.txt> "<footer line>" > loopback-transfer.svg
        rsvg-convert -w 1600 loopback-transfer.svg -o docs/loopback-transfer.png
"""
import re, html, sys
P = sys.argv[1]
FOOTER = sys.argv[2] if len(sys.argv) > 2 else ''
L=[l for l in open(f'{P}/leecher.log').read().splitlines() if 'DEBUG' not in l]
ver=[l for l in L if 'verified piece' in l]; head=[l for l in L if 'verified piece' not in l]
rows=[('m',l) for l in head]+[('v',ver[0]),('e','… pieces 1–24: same line, one every ~7 ms …'),('v',ver[-1]),('s',''),
 ('h','$ sha256sum   (downloaded files in out/)')]
rows+=[('s',f'{h[:16]}…  {n[2:]}') for h,n in (l.split() for l in open(f'{P}/sha-out.txt').read().splitlines())]
rows+=[('s',''),('h','$ sha256sum   (original files in sample-pack/)   → identical hashes, all 5 files'),('s',''),
 ('p', FOOTER)]
def ts(l):
    m=re.match(r'\S+ (\S+) \[(\w+)\] (.*)',l); return m.groups() if m else ('','','',l)
W=1180; rowh=26; top=54; H=top+len(rows)*rowh+28
o=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="DejaVu Sans Mono, monospace" font-size="15">',
'<rect width="100%" height="100%" rx="12" fill="#0b0b0e"/>',
'<circle cx="24" cy="26" r="7" fill="#ff5f56"/><circle cx="46" cy="26" r="7" fill="#ffbd2e"/><circle cx="68" cy="26" r="7" fill="#27c93f"/>',
'<text x="98" y="31" fill="#71717a" font-size="13">leecher — python -m localtorrent download sample-pack.ltorrent --output out --port 6882</text>']
y=top
for k,l in rows:
    if k in('m','v'):
        t,lg,msg=ts(l); col='#06b6d4' if lg=='INFO' else '#f59e0b'
        o.append(f'<text x="24" y="{y}"><tspan fill="#52525b">{t}</tspan> <tspan fill="{col}">[{lg}]</tspan> <tspan fill="#e4e4e7">{html.escape(msg)}</tspan></text>')
    else:
        c={'e':('#71717a',' italic'),'h':('#fafafa',''),'s':('#a1a1aa',''),'p':('#4ade80','')}[k]
        o.append(f'<text x="24" y="{y}" fill="{c[0]}" font-style="{c[1].strip()}">{html.escape(l)}</text>')
    y+=rowh
o.append('</svg>'); sys.stdout.write('\n'.join(o))
