"""Colour drawings of the dashboard looks that follow a series or a sport.

Fan art drawn for this project as plain SVG: ART holds the small emblems, POSTERS the scenes under the side menu.
Nothing here is copied from the series: no frame, picture or logo of the original works.
"""

from __future__ import annotations

import math


def polar(cx: float, cy: float, radius: float, turn: float) -> str:
    """The point at ``turn`` (1 = full circle, 0 = up) around a centre."""
    return f"{cx + radius * math.sin(turn * math.tau):.0f} {cy - radius * math.cos(turn * math.tau):.0f}"


def spiral(cx: float, cy: float, turns: int, step: float) -> str:
    return "M" + "L".join(polar(cx, cy, step * i / 16, i / 16) for i in range(turns * 16 + 1))


def star(cx: float, cy: float, radius: float, points: int = 5, waist: float = 0.4) -> str:
    return "M" + "L".join(polar(cx, cy, radius * (waist if i % 2 else 1), i / points / 2) for i in range(points * 2)) + "z"


BOX = "-4 -6 208 228"
_INK = 'stroke="#1d1a1a" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"'
ART = {
"ninja":(
 # two kunai, a steel headband, a bowl of noodles with a fish cake
 f'<g {_INK}><g fill="#5d6675"><path d="M22 92L70 28l14 12-46 62z"/><path d="M178 92L130 28l-14 12 46 62z"/></g>'
 '<g fill="none" stroke="#1d1a1a" stroke-width="9"><path d="M28 98L16 114M172 98l12 16"/></g>'
 '<g fill="none" stroke-width="4"><circle cx="11" cy="121" r="7"/><circle cx="189" cy="121" r="7"/></g>'
 '<path fill="#24407c" d="M4 58q96-22 192 0l-3 38q-93-20-186 0zM192 60l8 44-16-10zM8 60L0 104l16-10z"/>'
 '<path fill="#c9d0da" d="M44 52q56-10 112 0v34q-56-9-112 0z"/><path fill="none" stroke="#fff" stroke-width="2" d="M50 57q50-8 100 0"/></g>'
 '<g fill="#59616e"><circle cx="52" cy="60" r="2.5"/><circle cx="52" cy="79" r="2.5"/><circle cx="148" cy="60" r="2.5"/><circle cx="148" cy="79" r="2.5"/></g>'
 f'<path fill="none" stroke="#2b313c" stroke-width="3.4" stroke-linecap="round" d="{spiral(100,66,2,6)}"/>'
 f'<g {_INK}><path fill="#f6d98a" d="M38 158q62-34 124 0z"/><g fill="none" stroke="#c98f2c" stroke-width="3"><path d="M56 154q10-14 20 0M80 150q10-14 20 0M126 152q9-12 18 0"/></g>'
 '<path fill="#8b4a2b" d="M118 152q4-20 26-14 8 8 2 18z"/>'
 '<circle fill="#fff" cx="74" cy="140" r="15"/>'
 '<path fill="#fff" d="M98 150q0-20 14-20t14 20z"/><circle fill="#f6a723" cx="112" cy="143" r="6" stroke-width="2"/>'
 '<path fill="#c8401a" d="M30 156h140q-4 42-40 54H70q-36-12-40-54z"/><path fill="#fff" d="M34 168h132l-3 9H37z" stroke-width="2"/>'
 '<path fill="none" stroke="#6b3a1c" stroke-width="5" d="M140 148l44-40M148 152l46-34"/></g>'
 f'<path fill="none" stroke="#ec5f8a" stroke-width="3.4" stroke-linecap="round" d="{spiral(74,140,2,4.6)}"/>'),
"pirate":(
 # a straw hat on a treasure chest, a plain black flag behind, sea in front
 f'<g {_INK}><path fill="#7a4a1e" d="M148 14h6v130h-6z"/><path fill="#17161a" d="M148 18q-28-12-48 0t-44-2v52q24 14 46 2t46 0z"/></g>'
 '<g fill="#fff"><circle cx="102" cy="38" r="12"/><rect x="95" y="45" width="14" height="10" rx="2"/></g><path stroke="#fff" stroke-width="4" stroke-linecap="round" d="M82 58l40-8M82 48l40 12"/>'
 '<g fill="#17161a"><circle cx="97.500" cy="38" r="3.400"/><circle cx="106.500" cy="38" r="3.400"/><path d="M100 50h1v5h-1zM104 50h1v5h-1z"/></g>'
 f'<g {_INK}><path fill="#f2c84b" d="M34 104q4-34 62-34t62 34z" opacity="0"/>'
 '<path fill="#a9682c" d="M32 138q0-28 26-28h84q26 0 26 28z"/><path fill="#8a4f1d" d="M32 146h136v46H32z"/>'
 '<g fill="#e9b83a"><path d="M38 146q8-14 18-4 8-12 20-2 10-12 22-1 12-11 22 1 10-10 20 2 12-8 22 4z"/><path d="M52 110h10v82H52zM138 110h10v82h-10z"/><rect x="90" y="142" width="20" height="24" rx="3"/></g><path d="M100 151v7" stroke-width="4"/>'
 '<ellipse fill="#f0c95a" cx="100" cy="106" rx="66" ry="13"/><path fill="#f6d778" d="M62 104q0-42 38-42t38 42q-38 12-76 0z"/><path fill="#c9252d" d="M61 92q39 13 78 0l-.500 13q-38 12-77 0z"/></g>'
 '<g fill="none" stroke="#c0912c" stroke-width="2" stroke-linecap="round"><path d="M74 82q26 8 52 0M82 71q18 5 36 0M44 108q14 7 28 8M156 108q-14 7-28 8M90 116h20"/></g>'
 f'<path fill="#2b86b5" {_INK} d="M0 190q17-14 34 0t34 0 34 0 34 0 34 0 30-2v32H0z"/><path fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" d="M14 204q12-9 24 0M82 206q12-9 24 0M148 204q12-9 24 0"/>'),
"ghoul":(
 # red tendrils behind a leather mask: a patch, one red eye, a zip for a mouth
 '<g fill="#b3122b" stroke="#4d0612" stroke-width="3" stroke-linejoin="round"><path d="M60 120C20 110 6 70 22 12c10 40 22 60 60 70zM140 120c40-10 54-50 38-108-10 40-22 60-60 70zM66 150C30 160 8 140 2 104c20 22 40 24 68 18zM134 150c36 10 58-10 64-46-20 22-40 24-68 18z"/></g>'
 '<path fill="#2a2529" stroke="#0c0a0c" stroke-width="4" stroke-linejoin="round" d="M44 84q0-52 56-52t56 52v40q0 58-56 80-56-22-56-80z"/>'
 '<path fill="none" stroke="#514850" stroke-width="3" d="M100 34v44M52 118q20 8 34 2M148 118q-20 8-34 2" stroke-dasharray="5 4"/>'
 '<path fill="#0c0a0c" stroke="#6b606a" stroke-width="2.500" d="M54 82q18-14 38 0 2 26-18 28-20-2-20-28z"/><path stroke="#0c0a0c" stroke-width="6" d="M56 84L46 62M90 82l58-34"/>'
 '<path fill="#0a0709" stroke="#6b606a" stroke-width="2.500" d="M108 96q18-24 40-6-14 24-40 6z"/><circle fill="#ff2742" cx="129" cy="93" r="9"/><circle cx="129" cy="93" r="3.600"/><path stroke="#ff2742" stroke-width="1.800" fill="none" d="M120 94l-9 3M138 91l9-2M124 101l-3 5M135 100l4 4M125 85l-3-5"/>'
 '<path fill="#7d0f22" stroke="#0c0a0c" stroke-width="3" d="M56 134q44 24 88 0-6 34-44 44-38-10-44-44z"/>'
 '<g fill="#f3ead9" stroke="#0c0a0c" stroke-width="2">'+"".join(f'<path d="M{x} {y}h12v13q-6 5-12 0z"/>' for x,y in ((62,140),(75,145),(88,147),(101,147),(114,145),(127,140)))
 +"".join(f'<path d="M{x} {y}h11v-11q-5.500-5-11 0z"/>' for x,y in ((77,168),(89,173),(101,173),(113,168)))+'</g>'
 '<g fill="#c9c2c8" stroke="#0c0a0c" stroke-width="2"><circle cx="50" cy="128" r="5"/><circle cx="150" cy="128" r="5"/></g>'),
"dragon":(
 # a green dragon coiled round the four-star ball, over a yellow cloud
 '<circle fill="#f58a1f" stroke="#8a3c05" stroke-width="4" cx="98" cy="126" r="56"/><path fill="#ffb84d" d="M56 116a46 46 0 0 1 60-36 60 60 0 0 0-60 36z"/><ellipse fill="#fff" opacity=".85" cx="72" cy="97" rx="10" ry="6" transform="rotate(-40 72 97)"/>'
 +f'<path fill="#c81e1e" d="{star(98,104,13)}{star(76,128,13)}{star(120,128,13)}{star(98,150,13)}"/>'
 '<g fill="#e0522a"><path d="M112 33l8 -13 8 16z"/><path d="M140 37l12 -10 4 17z"/><path d="M163 55l14 -6 -1 17z"/><path d="M178 80l14 1 -7 15z"/><path d="M181 108l14 6 -12 11z"/></g>'
 '<g fill="none" stroke-linecap="round"><path stroke="#14532d" stroke-width="28" d="M44 162C84 192 152 188 170 150C194 108 180 60 134 48S70 46 62 30"/><path stroke="#14532d" stroke-width="10" d="M44 162Q24 152 18 134"/><path stroke="#2f9e4f" stroke-width="22" d="M44 162C84 192 152 188 170 150C194 108 180 60 134 48S70 46 62 30"/><path stroke="#2f9e4f" stroke-width="5" d="M44 162Q24 152 18 134"/><path stroke="#f3dc8c" stroke-width="6" stroke-dasharray="3 6" stroke-linecap="butt" d="M50 169C88 196 144 184 163 146C184 108 172 68 131 56S76 54 60 40"/></g>'
 '<g stroke="#14532d" stroke-width="3" stroke-linejoin="round"><path fill="#e9d9a0" d="M74 22l26-20-8 26zM60 14L68-2l8 20z"/><path fill="#2f9e4f" d="M84 20q10 16-2 32-14 12-34 8L16 58q-12-4-8-14l24-8q6-18 24-22 18-4 28 6z"/><path fill="#fff" d="M18 58l5 8 5-7 5 9 5-8 5 8 5-8" stroke-width="2"/></g>'
 '<path fill="#fff7d0" d="M46 30l16-5-3 12z"/><circle cx="55" cy="31" r="3" fill="#c81e1e"/><g fill="none" stroke="#14532d" stroke-width="3" stroke-linecap="round"><path d="M14 46Q0 34 4 14M18 62Q2 76 10 94"/></g><circle cx="15" cy="49" r="2" fill="#14532d"/>'
 '<path fill="#ffd84a" stroke="#b7860b" stroke-width="3" stroke-linejoin="round" d="M22 214a16 16 0 0 1 4-30 22 22 0 0 1 40-6 26 26 0 0 1 46 0 24 24 0 0 1 42 6 16 16 0 0 1 8 30z"/><path fill="none" stroke="#b7860b" stroke-width="2.500" stroke-linecap="round" d="M44 200q10-12 20 0M96 202q12-14 24 0"/>'),
"manga":(
 f'<path fill="#fff" stroke="#111" stroke-width="5" stroke-linejoin="round" d="{star(100,96,96,14,.7)}"/><path fill="#fff" stroke="#111" stroke-width="5" stroke-linejoin="round" d="M112 150l34 60-6-66"/><path fill="#fff" d="M106 142h38v12h-38z"/>'
 '<g transform="rotate(-10 100 96)" font-family="Segoe UI Black,Arial Black,sans-serif" font-weight="900" text-anchor="middle"><text x="103" y="113" font-size="41" fill="#111">ĐÙNG!</text><text x="100" y="110" font-size="41" fill="#e11d2e" stroke="#111" stroke-width="2">ĐÙNG!</text></g>'),
"football":(
 '<g stroke="#5f4305" stroke-width="3" stroke-linejoin="round"><path fill="none" stroke="#5f4305" stroke-width="13" d="M58 34H30q0 44 38 48M142 34h28q0 44-38 48"/><path fill="none" stroke="#f0bb34" stroke-width="7" d="M58 34H30q0 44 38 48M142 34h28q0 44-38 48"/>'
 '<path fill="#f0bb34" d="M52 14h96q0 80-38 94v18h16v14H74v-14h16v-18Q52 94 52 14z"/><path fill="#ffe08a" stroke="none" d="M62 20h14q2 50 18 76-30-18-32-76z"/><rect fill="#3b2a1a" x="64" y="140" width="72" height="16" rx="3"/></g>'
 f'<path fill="#fff" stroke="#5f4305" stroke-width="2" d="{star(102,52,17)}"/>'
 '<circle fill="#fff" stroke="#14181c" stroke-width="4" cx="100" cy="176" r="38"/><g fill="#14181c"><path d="M'+"L".join(polar(100,176,14,i/5) for i in range(5))+'z"/>'
 +"".join('<path d="M'+polar(100,176,37,i/5-.05)+'L'+polar(100,176,27,i/5-.045)+'L'+polar(100,176,22,i/5)+'L'+polar(100,176,27,i/5+.045)+'L'+polar(100,176,37,i/5+.05)+'z"/>' for i in [k+.5 for k in range(5)])+'</g>'
 '<path stroke="#14181c" stroke-width="2.500" fill="none" d="'+"".join('M'+polar(100,176,14,i/5)+'L'+polar(100,176,24,i/5)+'M'+polar(100,176,24,i/5)+'L'+polar(100,176,27,(i+.5)/5-.045)+'M'+polar(100,176,24,i/5)+'L'+polar(100,176,27,(i-.5)/5+.045) for i in range(5))+'"/>'),
}

POSTER_BOX = "0 0 240 360"


def _lin(i,*stops,v=True): return f'<linearGradient id="{i}" x1="0" y1="0" x2="{0 if v else 1}" y2="{1 if v else 0}">'+"".join(f'<stop offset="{o}" stop-color="{c}"/>' for o,c in stops)+'</linearGradient>'
def _rad(i,*stops): return f'<radialGradient id="{i}">'+"".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o,c,a in stops)+'</radialGradient>'
def _frame(defs, body): return f'<defs>{defs}<clipPath id="f"><rect width="240" height="360" rx="16"/></clipPath></defs><g clip-path="url(#f)">{body}</g><rect x="1.500" y="1.500" width="237" height="357" rx="15" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="3"/>'
def _tail(a,l,w):
    # one fox tail: a leaf-like S curve from the bottom centre
    dx,dy=math.sin(a),-math.cos(a); nx,ny=-dy,dx; x,y=120,262; s=1 if a>=0 else -1
    p=lambda t,o:f"{x+dx*l*t+nx*o*s:.0f} {y+dy*l*t+ny*o*s:.0f}"
    return f"M{x} {y}C{p(.3,-w)} {p(.65,-w*1.5)} {p(1,w*.9)}C{p(.86,w*.95)} {p(.45,w*1.3)} {x} {y}z"
POSTERS: dict[str, str] = {}
# Naruto: a ninja boy seen from behind on a roof, nine tails of chakra before a huge sun
POSTERS["ninja"]=_frame(
 _lin('s',(0,'#2b1b52'),(.4,'#a83a55'),(.72,'#f58a3c'),(1,'#ffd27a'))+_rad('m',(0,'#fff6d6',1),(.8,'#ffe08a',1),(1,'#ffc65a',1))+_rad('g',(0,'#ffb347',.8),(1,'#ff7a2f',0))
 +_lin('t',(0,'#ffcf6b'),(.5,'#ff8a2a'),(1,'#d6420f'))+_lin('j',(0,'#ff9a35'),(1,'#d95a10')),
 '<path fill="url(#s)" d="M0 0h240v360H0z"/><circle cx="120" cy="165" r="150" fill="url(#g)"/><circle cx="120" cy="165" r="82" fill="url(#m)"/>'
 '<g fill="url(#t)" stroke="#a52f08" stroke-width="1.200" stroke-opacity=".6">'+"".join(f'<path d="{_tail(a*math.pi/180,l,w)}"/>' for a,l,w in ((-82,122,15),(82,122,15),(-62,150,16),(62,150,16),(-41,176,16),(41,176,16),(-20,196,15),(20,196,15),(0,206,13)))+'</g>'
 '<path fill="#5b2340" opacity=".75" d="M0 262l20-8 10-18 12 18 24 4 14-26 16 24 26 6 20-10 16-22 14 24 24-4 12-20 12 20 20 4v110H0z"/>'
 '<path fill="#351634" d="M0 300h30v-14H18l22-18 22 18H50v14h36l34-20 34 20h30v-16h-12l24-18 24 18h-12v16h24v60H0z"/>'
 # roof ridge
 '<path fill="#1f0e24" d="M0 338q60-6 120-22 60 16 120 22v22H0z"/><path fill="none" stroke="#5c2a3f" stroke-width="2" d="M0 338q60-6 120-22 60 16 120 22"/>'
 # legs, jacket, arms on the hips
 '<path fill="#e06f1c" d="M99 268h42l5 48h-19l-7-30-7 30H94z"/><path fill="#17202f" d="M92 312h20v8H88zM128 312h20l4 8h-24z"/>'
 '<path fill="none" stroke="#1b2438" stroke-width="13" stroke-linecap="round" stroke-linejoin="round" d="M96 218L76 244l20 20M144 218l20 26-20 20"/>'
 '<path fill="url(#j)" d="M93 208q27-12 54 0l-3 62h-48z"/><path fill="#1b2438" d="M90 209q30-16 60 0l-2 18q-28-10-56 0z"/><path fill="none" stroke="#c4210f" stroke-width="3" stroke-linecap="round" d="M120 247m0 0a3 3 0 0 1 4 4 7 7 0 0 1-10 0 9 9 0 0 1 4-13 12 12 0 0 1 14 5"/>'
 # flying ends of the headband, head, hair
 '<path fill="#22305c" d="M122 186q24 2 36-8 12-8 26-2-10 4-16 12-14 14-44 6zM122 190q22 12 34 8 10-2 18 6-12-2-20 4-18 6-34-10z"/>'
 '<path fill="#f0b98a" d="M112 196h16v14h-16z"/><ellipse cx="120" cy="184" rx="21" ry="20" fill="#e9ac7b"/>'
 '<path fill="#ffd23e" stroke="#b9780d" stroke-width="1.500" stroke-linejoin="round" d="M98 192l-14-2 9-9-15-9 15-4-9-15 17 5-1-18 15 11 6-19 9 17 14-14 1 18 18-5-9 15 15 5-14 8 9 9-14 2-4 8q-22 8-44 0z"/>'
 '<path fill="#22305c" d="M97 178q23 8 46 0v8q-23 8-46 0z"/><path fill="none" stroke="#fff3b0" stroke-width="1.500" stroke-linecap="round" d="M104 164l-4-12M121 160l1-14M136 164l6-10"/>'
 '<g fill="#7fb24a">'+"".join(f'<path transform="translate({x} {y}) rotate({r})" d="M0 0q8-8 16 0-8 8-16 0z"/>' for x,y,r in ((22,60,30),(52,30,-20),(196,48,60),(214,110,10),(30,130,70),(170,20,-40),(205,200,35)))+'</g>')
# One Piece: the straw hat from behind, a ship against the sunset
POSTERS["pirate"]=_frame(
 _lin('s',(0,'#1d5fa3'),(.45,'#5fb4dd'),(.7,'#ffd9a0'),(1,'#ff9f5a'))+_lin('w',(0,'#ffb765'),(.25,'#2f8fb8'),(1,'#0c3f66'))+_rad('g',(0,'#fff3c4',1),(.35,'#ffd98a',.7),(1,'#ffb347',0))
 +_lin('h',(0,'#ffe79a'),(1,'#d99a2b'))+_lin('v',(0,'#d8232f'),(1,'#8f0f1c'))+_lin('k',(0,'#f0b184'),(1,'#c97f52')),
 '<path fill="url(#s)" d="M0 0h240v215H0z"/><circle cx="168" cy="196" r="105" fill="url(#g)"/><circle cx="168" cy="196" r="30" fill="#fff6d8"/>'
 '<g fill="#fff"><path opacity=".95" d="M-10 150a24 24 0 0 1 22-34 32 32 0 0 1 58-14 24 24 0 0 1 34 20 18 18 0 0 1 4 28z"/><path opacity=".55" d="M150 70a14 14 0 0 1 14-18 20 20 0 0 1 36-6 16 16 0 0 1 26 10 10 10 0 0 1 2 14z"/></g><path fill="#cfe6f2" opacity=".8" d="M-10 150q30-20 60-8t58 8z"/>'
 '<path fill="url(#w)" d="M0 206h240v154H0z"/><g stroke="#fff3cf" stroke-linecap="round" stroke-width="2.500" opacity=".85"><path d="M150 214h40M142 222h52M156 230h28M148 240h44M160 250h20"/></g>'
 # ship
 '<g><path fill="#6b3a18" d="M22 190h82l10-10-6 34q-40 8-76 0z"/><path fill="#8f5426" d="M22 190h82l10-10-2 10-6 6H24z"/><path fill="none" stroke="#e8b84a" stroke-width="2" d="M26 200h80"/><path stroke="#4a2812" stroke-width="3.500" d="M62 192V88M92 188v-66"/>'
 '<path fill="#fffaf0" d="M40 108h44q8 24 0 44H40q9-22 0-44z"/><path fill="#e9dcc2" d="M40 146q22 6 44 0v6H40z"/><path fill="#fffaf0" d="M80 130h26q6 14 0 30H80q6-16 0-30z"/><path fill="#17161a" d="M62 86h26l-6 7 6 7H62z"/><circle cx="72" cy="92" r="3" fill="#fff"/>'
 '<g fill="#17161a"><circle cx="62" cy="128" r="9"/></g><circle cx="62" cy="126" r="5" fill="#fff"/><path stroke="#fff" stroke-width="1.800" d="M54 133l16-6M54 127l16 6"/></g>'
 '<path fill="none" stroke="#fff" stroke-width="2.500" stroke-linecap="round" d="M14 214q12-6 22 0t22 0 22 0 26-2"/>'
 '<g fill="none" stroke="#21415e" stroke-width="2.500" stroke-linecap="round"><path d="M128 60q8-9 14 0 6-9 14 0M196 104q6-7 11 0 5-7 11 0M112 34q5-6 9 0 4-6 9 0"/></g>'
 # the captain from behind: vest, neck, hair, hat
 '<path fill="url(#k)" d="M40 360q-2-44 30-54 26-8 32-24h36q6 16 32 24 32 10 30 54z"/>'
 '<path fill="url(#v)" d="M64 360q0-40 18-56 14-6 22-14 16 12 32 0 8 8 22 14 18 16 18 56z"/><path fill="none" stroke="#5f0812" stroke-width="2" d="M104 290q16 12 32 0M120 300v60"/><path fill="#ffb27a" opacity=".55" d="M176 316q22 10 22 44h-8q-2-30-14-44z"/>'
 '<path fill="#16141a" d="M84 252q-6 20 0 34l8-6 3 14 9-9 6 12 9-10 8 11 7-12 9 9 3-14 9 5q6-16 0-34z"/><path fill="#e0a071" d="M82 262q-7 0-5 9 2 7 8 6zM158 262q7 0 5 9-2 7-8 6z"/>'
 '<path fill="#a56c14" d="M42 256q78 32 156 0-10 22-78 22t-78-22z" opacity=".9"/><ellipse cx="120" cy="253" rx="82" ry="19" fill="url(#h)" stroke="#8a5a12" stroke-width="2"/>'
 '<path fill="url(#h)" stroke="#8a5a12" stroke-width="2" d="M74 250q-4-58 46-58t46 58q-46 14-92 0z"/><path fill="#c81f2b" d="M74 234q46 15 92 0l1 16q-47 15-94 0z"/><path fill="#ff6b62" opacity=".5" d="M136 243q18-2 30-8v6q-12 6-30 8z"/>'
 '<g fill="none" stroke="#a8741d" stroke-width="1.300" opacity=".85"><path d="M82 220q38 11 76 0M90 206q30 9 60 0M46 256q30 12 60 14M194 256q-30 12-60 14M62 246l12 4M178 246l-12 4M105 194q-8 22-8 40M135 194q8 22 8 40M120 192v44"/></g><path fill="none" stroke="#fff6cf" stroke-width="3" stroke-linecap="round" d="M150 204q10 12 12 26" opacity=".8"/>')
# Tokyo Ghoul: white hair, one red eye, four red tendrils under a red moon
def _tendril(d,w): return f'<path fill="none" stroke="#4a0210" stroke-width="{w+4}" stroke-linecap="round" d="{d}"/><path fill="none" stroke="url(#r)" stroke-width="{w}" stroke-linecap="round" d="{d}"/><path fill="none" stroke="#ff8a96" stroke-width="{w/6:.1f}" stroke-linecap="round" opacity=".7" d="{d}"/>'
def _lily(x,y,s): return f'<g transform="translate({x} {y}) scale({s})"><path stroke="#23381f" stroke-width="3" fill="none" d="M0 0q3 40 0 80"/><g fill="none" stroke="#e01c38" stroke-width="3.500" stroke-linecap="round"><path d="M0 0q-20-4-24-20M0 0q-10-14-6-28M0 0q10-14 6-28M0 0q20-4 24-20M0 0q-22 8-28-2M0 0q22 8 28-2"/></g><g fill="none" stroke="#ff6d7e" stroke-width="1.200"><path d="M0 0q-22-18-18-36M0 0q22-18 18-36M0 0q-4-24 0-38M0 0q-32-2-36-14M0 0q32-2 36-14"/></g></g>'
POSTERS["ghoul"]=_frame(
 _lin('s',(0,'#09060d'),(.6,'#2a0a18'),(1,'#5a0f20'))+_rad('m',(0,'#ff5a5a',1),(.75,'#d3152f',1),(1,'#a30a22',1))+_rad('g',(0,'#ff2742',.55),(1,'#ff2742',0))+_lin('r',(0,'#ff3a50'),(1,'#7d0418'))+_lin('c',(0,'#23202a'),(1,'#0b090e')),
 '<path fill="url(#s)" d="M0 0h240v360H0z"/><circle cx="120" cy="118" r="130" fill="url(#g)"/><circle cx="120" cy="112" r="70" fill="url(#m)"/><g fill="#8f0a1f" opacity=".5"><circle cx="96" cy="92" r="10"/><circle cx="146" cy="134" r="14"/><circle cx="138" cy="80" r="6"/></g>'
 '<path fill="#120a12" d="M0 210h18v-34h20v24h14v-50h22v40h12v-22h10v90H0zM240 214h-16v-46h-22v30h-14v-60h-8l-5-14-5 14h-6v52h-16v90h92z"/><g fill="#ffb35c" opacity=".8"><path d="M24 184h3v4h-3zM30 194h3v4h-3zM58 160h3v4h-3zM65 172h3v4h-3zM58 184h3v4h-3zM170 150h3v4h-3zM177 166h3v4h-3zM210 178h3v4h-3zM216 190h3v4h-3z"/></g>'
 +_tendril("M106 250C50 250 10 210 28 150 38 118 64 112 56 76",13)+_tendril("M134 250C190 250 230 210 212 150 202 118 176 112 184 76",13)+_tendril("M108 266C60 290 12 272 14 226 16 204 34 200 30 182",11)+_tendril("M132 266C180 290 228 272 226 226 224 204 206 200 210 182",11)
 # coat, shoulders, collar
 +'<path fill="url(#c)" stroke="#4b1020" stroke-width="1.500" d="M58 360q0-76 30-92 16-8 22-14h20q6 6 22 14 30 16 30 92z"/><path fill="#0a070c" d="M104 250q16 12 32 0l8 20-24 20-24-20z"/><path fill="none" stroke="#6b2232" stroke-width="1.500" d="M120 290v70M96 270l24 20 24-20M84 300q6 30 4 60M156 300q-6 30-4 60"/>'
 # face
 '<path fill="#f3dfd6" d="M92 196h56v24q0 26-28 38-28-12-28-38z"/><path fill="#d9b9b4" d="M120 196h28v24q0 26-28 38z" opacity=".45"/>'
 '<path fill="#1a1418" d="M94 226q26 8 52 0-1 24-26 34-25-10-26-34z"/><path fill="none" stroke="#6e5f68" stroke-width="1.500" d="M94 226q26 8 52 0"/><path fill="#efe6da" d="M101 236h38l-3 8h-32z"/><path stroke="#1a1418" stroke-width="1.300" d="M101 240h36M106 236v8M112 236v8M118 236v8M124 236v8M130 236v8"/>'
 '<path fill="#fff" d="M99 213q7-6 14 0-7 5-14 0z"/><circle cx="106" cy="213" r="2.800" fill="#4a4450"/><path fill="#0c0508" d="M127 213q8-8 16 0-8 7-16 0z"/><circle cx="135" cy="213" r="7" fill="#ff2742" opacity=".35"/><circle cx="135" cy="213" r="3.200" fill="#ff2742"/><circle cx="135" cy="213" r="1" fill="#fff"/><path fill="none" stroke="#2a2026" stroke-width="2" stroke-linecap="round" d="M97 206q8-4 16-1M127 205q8-3 16 1"/><path stroke="#c01530" stroke-width="1" d="M136 219l1 6M140 218l2 5M131 219l-1 4"/>'
 # hair
 '<path fill="#f4f4fa" stroke="#a9a6bb" stroke-width="1.300" stroke-linejoin="round" d="M86 222q-10-18-4-38 8-30 40-30 34 0 38 32 4 20-6 38l-3-16-6 6-1-20-8 12-4-16-8 18-6-16-7 18-6-14-6 14-5-6-4 18z"/><path fill="none" stroke="#c7c5d6" stroke-width="1.500" stroke-linecap="round" d="M98 168q8-8 18-8M130 162q12 2 18 14M108 176l6-12M140 180l-6-12"/>'
 +_lily(28,318,.95)+_lily(68,336,.7)+_lily(206,314,1)+_lily(168,338,.7)
 +'<g fill="#ff4a5f">'+"".join(f'<path transform="translate({x} {y}) rotate({r})" d="M0 0q5-5 10 0-5 4-10 0z"/>' for x,y,r in ((40,40,20),(90,24,70),(196,40,-30),(220,120,50),(14,110,10),(150,30,0)))+'</g>')
# Dragon Ball: a spiky fighter in a golden aura, the green dragon in the storm above, seven balls
_body='M196 196C240 170 226 118 172 122 112 126 30 128 34 82 38 44 92 40 128 50'
def _ball(x,y,r,n):
    pts=[(0,0)] if n==1 else [(math.sin(i/n*math.tau)*.42,-math.cos(i/n*math.tau)*.42) for i in range(n)]
    return f'<circle cx="{x}" cy="{y}" r="{r*1.7}" fill="url(#g)" opacity=".7"/><circle cx="{x}" cy="{y}" r="{r}" fill="url(#b)" stroke="#a34a05" stroke-width="1"/><path fill="#c81e1e" d="'+"".join(star(round(x+a*r),round(y+b*r),r*.27) if r>12 else star(x+a*r,y+b*r,r*.3) for a,b in pts)+f'"/><ellipse cx="{x-r*.35:.1f}" cy="{y-r*.45:.1f}" rx="{r*.25:.1f}" ry="{r*.15:.1f}" fill="#fff" opacity=".9"/>'
POSTERS["dragon"]=_frame(
 _lin('s',(0,'#0a1238'),(.5,'#27418f'),(.8,'#f08a3a'),(1,'#ffd36b'))+_rad('g',(0,'#fff2a8',.95),(.5,'#ffc93c',.5),(1,'#ff9a1f',0))+_lin('d',(0,'#7ddc6a'),(1,'#1c7a3c'))+'<radialGradient id="b" cx=".35" cy=".3"><stop offset="0" stop-color="#ffd98a"/><stop offset=".5" stop-color="#ff9a2a"/><stop offset="1" stop-color="#d65f08"/></radialGradient>'+_lin('o',(0,'#ff9b2f'),(1,'#e0600c')),
 '<path fill="url(#s)" d="M0 0h240v360H0z"/><g fill="none" stroke="#dbe8ff" stroke-width="2" stroke-linejoin="round" opacity=".85"><path d="M20 0l10 34-12 6 16 38M214 0l-10 26 14 8-18 44 8 4-10 22"/></g>'
 # dragon
 f'<g fill="none" stroke-linecap="round"><path stroke="#0c4423" stroke-width="35" d="{_body}"/><path stroke="url(#d)" stroke-width="30" d="{_body}"/><path stroke="#0c4423" stroke-width="30" stroke-dasharray="1.500 7" stroke-linecap="butt" opacity=".35" d="{_body}"/><path stroke="#f5e6a0" stroke-width="8" stroke-dasharray="4 2" stroke-linecap="butt" transform="translate(1 9)" d="{_body}"/></g>'
 '<g fill="#e8532b" stroke="#8d2408" stroke-width="1"><path d="M52 50l-8-16 16 8zM80 38l-4-17 14 11zM22 76L6 66l14-4zM100 112l-2-14 12 10zM150 106l2-14 10 12zM206 118l12-10-1 16z"/></g>'
 '<g stroke="#0c4423" stroke-width="2" stroke-linejoin="round"><path fill="#e9d9a0" d="M134 30q-12-10-14-26 14 6 24 20zM150 26q-4-14 2-26 10 10 10 26z"/><path fill="url(#d)" d="M116 40q4-18 26-18 20 0 28 14l30 10q10 5 6 15l-26 3q-4 12-24 13-32 2-40-14z"/><path fill="#fff" d="M172 65l4 7 4-7 4 6 4-6 4 6 4-7"/><path fill="#a01c1c" d="M160 76q10 0 18-10l16 2q-8 16-30 16z"/></g>'
 '<path fill="#fff3b8" d="M154 42l18-3-5 10z"/><circle cx="163" cy="44" r="2.800" fill="#d01616"/><g fill="none" stroke="#7ddc6a" stroke-width="2.500" stroke-linecap="round"><path d="M200 48q22-6 24-30M200 62q20 8 18 30M118 52q-14 8-14 22"/></g>'
 '<g fill="#16204f" opacity=".85"><path d="M0 178a22 22 0 0 1 36-12 26 26 0 0 1 44 4 20 20 0 0 1 30 10H0zM240 214a22 22 0 0 0-34-16 26 26 0 0 0-42-2 20 20 0 0 0-30 12z"/></g>'
 '<path fill="#8a3a2a" d="M0 300l26-24 18 10 22-18 20 22h60l22-20 20 14 24-18 28 26v80H0z"/><path fill="#4d1c22" d="M0 330l60-14h120l60 14v30H0z"/>'
 # aura
 '<path fill="#ffd84a" opacity=".55" d="M120 146q10 20 22 26l6-16q10 26 14 44l12-10q-2 30-6 50l14-4q-14 44-20 80H78q-6-36-20-80l14 4q-4-20-6-50l12 10q4-18 14-44l6 16q12-6 22-26z"/><path fill="#fff6c0" opacity=".75" d="M120 174q14 18 24 34 14 30 8 60-2 28-10 48H98q-8-20-10-48-6-30 8-60 10-16 24-34z"/>'
 # fighter from behind
 '<path fill="url(#o)" d="M100 272h40l10 46h-24l-6-24-6 24H90z"/><path fill="#17305f" d="M90 316h24v10H86zM126 316h24l4 10h-28z"/>'
 '<g fill="none" stroke-linecap="round"><path stroke="#e9ac7b" stroke-width="13" d="M94 232L80 258l8 18M146 232l14 26-8 18"/><path stroke="#17305f" stroke-width="14" d="M83 264l4 9M157 264l-4 9"/></g><circle cx="89" cy="280" r="7" fill="#e9ac7b"/><circle cx="151" cy="280" r="7" fill="#e9ac7b"/>'
 '<path fill="url(#o)" d="M88 224q32-16 64 0l-8 20 1 30h-50l1-30z"/><path fill="#17305f" d="M95 268h50v8H95zM112 216q8 8 16 0l-2-4h-12zM118 276l-10 22 7 1 8-20z"/><circle cx="120" cy="244" r="11" fill="#fff" stroke="#17305f" stroke-width="1.500"/><path fill="#17305f" d="M120 237l2 5h5l-4 3 2 6-5-4-5 4 2-6-4-3h5z"/>'
 '<path fill="#e9ac7b" d="M112 204h16v14h-16z"/><circle cx="120" cy="198" r="16" fill="#e9ac7b"/>'
 '<path fill="#ffe14f" stroke="#c98a0c" stroke-width="1.500" stroke-linejoin="round" d="M103 206l-12-8 8-3-14-12 13 0-10-18 15 6-3-22 14 13 5-26 9 23 13-19 0 20 16-10-8 18 13-2-11 12 9 4-13 5 3 9-9-2-4 10q-16 6-30 0z"/><path fill="none" stroke="#fff8c9" stroke-width="1.800" stroke-linecap="round" d="M108 176l-5-14M120 172l0-20M132 176l7-15"/>'
 +_ball(28,338,11,1)+_ball(58,346,10,2)+_ball(86,340,11,3)+_ball(120,344,14,4)+_ball(154,340,11,5)+_ball(182,346,10,6)+_ball(212,338,11,7))
# Manga page: eyes, a flying fist, the bang
def _rays(cx,cy,r0,r1,n,w): return "".join(f"M{polar(cx,cy,r0+(k*37%11)*4,k/n)}L{polar(cx,cy,r1,k/n-w)}L{polar(cx,cy,r1,k/n+w)}z" for k in range(n))
def _eye(x,f): return (f'<g transform="translate({x} 62) scale({f} 1)"><path fill="#fff" d="M-34 4Q-14-20 26-8L30 10Q0 26-28 14z"/><ellipse cx="0" cy="3" rx="14" ry="16" fill="#c81e2c"/><ellipse cx="0" cy="3" rx="14" ry="16" fill="none" stroke="#111" stroke-width="3"/><circle cx="0" cy="4" r="6" fill="#111"/><circle cx="-5" cy="-4" r="4" fill="#fff"/><circle cx="5" cy="9" r="2" fill="#fff"/><path fill="#111" d="M-40 6Q-16-28 30-12l4 10Q-6-20-32 8z"/><path fill="none" stroke="#111" stroke-width="2" d="M-26 16Q0 28 28 12"/><path fill="#111" d="M-42-16Q-12-42 34-22l-2 8Q-10-30-38-8z"/></g>')
POSTERS["manga"]=_frame(
 '<pattern id="t" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.300" fill="#111"/></pattern><clipPath id="a"><path d="M10 10h220v92L10 122z"/></clipPath><clipPath id="b"><path d="M10 134l220-20v112L10 246z"/></clipPath><clipPath id="c"><path d="M10 258l220-20v112H10z"/></clipPath>',
 '<path fill="#fff" d="M0 0h240v360H0z"/>'
 '<g clip-path="url(#a)"><path fill="#fff" d="M0 0h240v130H0z"/><path fill="url(#t)" opacity=".55" d="M0 80h240v50H0z"/><path fill="#111" d="M0 0h240v14l-20 22-10-18-22 20-14-20-28 18-20-18-22 18-26-18-18 20-22-20-12 18L0 14z"/>'+_eye(70,1)+_eye(172,-1)+'<path fill="none" stroke="#111" stroke-width="2.500" d="M118 86l4 8-6 2"/><path stroke="#111" stroke-width="2" d="M30 92l10-8M38 96l10-8M46 100l10-8M186 92l10-8M194 94l10-8"/></g>'
 f'<g clip-path="url(#b)"><path fill="#fff" d="M0 100h240v160H0z"/><path fill="#111" d="{_rays(128,178,62,240,54,.0045)}"/>'
 '<g stroke="#111" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"><path fill="#c81e2c" d="M-6 262l62-52 26 30-44 40z"/><path fill="#fff" d="M52 214l22-18 28 32-22 18z"/><path fill="#fff" d="M72 198q-4-20 14-30l34-22q12-6 20 2l8 8q10-2 14 8l4 8q8 4 6 14 6 8-2 16l-34 28q-16 12-32 4z"/><path fill="none" d="M138 150l-26 22M156 164l-28 24M168 180l-28 24M86 190q14-16 30-10 8 6 0 14l-14 10"/></g></g>'
 f'<g clip-path="url(#c)"><path fill="#111" d="M0 230h240v130H0z"/><path fill="#fff" d="{star(120,302,112,18,.62)}"/><path fill="url(#t)" opacity=".5" d="{star(120,302,92,18,.62)}"/><g transform="rotate(-8 120 300)" font-family="Segoe UI Black,Arial Black,sans-serif" font-weight="900" text-anchor="middle" font-size="54"><text x="124" y="324" fill="#111">ĐÙNG!</text><text x="120" y="320" fill="#e11d2e" stroke="#111" stroke-width="2.500">ĐÙNG!</text></g></g>'
 '<g fill="none" stroke="#111" stroke-width="4"><path d="M10 10h220v92L10 122zM10 134l220-20v112L10 246zM10 258l220-20v112H10z"/></g>')
# Football: a night match, the shot leaves a trail of fire
POSTERS["football"]=_frame(
 _lin('s',(0,'#071427'),(1,'#123a5a'))+_lin('p',(0,'#2f9a4c'),(1,'#0d4a22'))+_rad('g',(0,'#fff',.95),(.3,'#dff0ff',.5),(1,'#bfe0ff',0))+_lin('k',(0,'#ff4a4f'),(1,'#a80f24'))+_rad('b',(0,'#fff6c0',1),(.4,'#ffb52e',.8),(1,'#ff5a1f',0)),
 '<path fill="url(#s)" d="M0 0h240v240H0z"/><path fill="#0b1f38" d="M0 130q120-40 240 0v110H0z"/><path fill="none" stroke="#27517d" stroke-width="2" d="M0 130q120-40 240 0M0 152q120-34 240 0M0 176q120-28 240 0"/>'
 '<g>'+"".join(f'<circle cx="{(k * 89 + k * k * 7) % 238}" cy="{138 + (k * 53 + k * k * 3) % 74}" r="1.600" fill="{("#ffd34d","#ff6b6b","#eaf4ff","#7fc4ff")[k%4]}"/>' for k in range(110))+'</g>'
 '<g stroke="#0a1626" stroke-width="4"><path d="M36 60v90M204 60v90"/></g><g fill="#f4fbff"><path d="M18 40h36v24H18zM186 40h36v24h-36z"/></g><g fill="url(#g)"><circle cx="36" cy="52" r="62"/><circle cx="204" cy="52" r="62"/></g><path fill="#fff" opacity=".08" d="M36 52L0 240h150zM204 52l36 188H90z"/>'
 '<path fill="url(#p)" d="M0 214h240v146H0z"/><path fill="#fff" opacity=".07" d="M0 214h40L0 290zM80 214h40l-30 146H30zM160 214h36l44 100v46h-60z"/><path fill="none" stroke="#fff" stroke-width="3" opacity=".8" d="M0 236h240M70 236q50 40 170 36"/>'
 # fiery ball
 '<path fill="#ff7a1f" opacity=".85" d="M186 236q-40 30-78 74 30-14 40-10-10 10-14 18 40-22 66-62z"/><path fill="#ffe07a" d="M188 240q-28 22-52 50 18-8 26-6-6 6-8 12 24-16 42-40z"/><circle cx="196" cy="236" r="34" fill="url(#b)"/>'
 '<circle cx="196" cy="236" r="19" fill="#fff" stroke="#14181c" stroke-width="2"/><g fill="#14181c"><path d="M196 228l8 6-3 9h-10l-3-9zM196 217l7 3-7 5-7-5zM214 230l1 9-6-3 1-7zM178 230l-1 9 6-3-1-7zM205 253l-8 2 2-7 6-1zM187 253l8 2-2-7-6-1z"/></g>'
 # striker
 '<g fill="none" stroke-linecap="round" stroke-linejoin="round"><path stroke="#d99c6d" stroke-width="10" d="M78 184L44 200 22 180M108 180l32-14 22 12"/><path stroke="url(#k)" stroke-width="14" d="M80 184l-22 10M106 181l20-9"/>'
 '<path stroke="#d99c6d" stroke-width="13" d="M84 250l-14 36-8 40M106 246l40 14 28 2"/><path stroke="#fff" stroke-width="13" d="M67 296l-5 28M152 261l18 1"/><path stroke="#f6f8fb" stroke-width="21" d="M86 240l-8 24M102 240l26 12"/></g>'
 '<path fill="#17191d" d="M52 322h18l2 12q-14 6-32 2 2-8 12-14zM170 252l14-6q8 2 6 14l-6 12-12-4z"/>'
 '<path fill="url(#k)" d="M74 176q20-10 40 2l0 62q-20 8-38 0z"/><path fill="#fff" d="M80 175l6-2 2 70h-7zM98 173l6 2v66l-6 2z" opacity=".25"/><path fill="none" stroke="#fff" stroke-width="5" stroke-linejoin="round" d="M88 196h12l-7 26"/>'
 '<path fill="#d99c6d" d="M88 164h13v14H88z"/><circle cx="97" cy="152" r="16" fill="#d99c6d"/><path fill="#1c1410" d="M80 156q-6-26 16-28 18-2 20 14-8-4-14-2-8 0-10 8-2 10-6 12z"/>'
 '<g fill="#7fe08f"><circle cx="48" cy="340" r="2"/><circle cx="34" cy="330" r="2"/><circle cx="80" cy="338" r="2"/><circle cx="96" cy="330" r="1.500"/></g>')
