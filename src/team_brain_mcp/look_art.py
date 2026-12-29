"""Colour drawings of the dashboard looks that follow a series or a sport.

All drawn for this project: objects that bring the series to mind, no character, frame or official logo.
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
