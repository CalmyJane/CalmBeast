"""Write docs/labels.svg (A4, 1:1 in mm) and docs/labels.txt."""
KEYS = [("G+B", "GREEN + BLUE"), ("C", "UNDO"), ("C#", "REDO"), ("D", "LENGTH"), ("D#", None), ("E", "GROOVE"),
        ("F", "DICE ▶"), ("F#", "◀ DICE"), ("G", "SPICE −"), ("G#", "SPICE ON/OFF"),
        ("A", "SPICE +"), ("A#", None), ("B", "BAKE"), ("C2", "REPEAT")]
H = 4.0          # label height, mm
FS = 3.1         # font size, mm (caps about 2.9 mm high)
CW = 2.0        # rough width per character at FS, condensed bold
PAD = 1.0
SETS = 4

def width(t):
    return round(len(t) * CW + 2 * PAD, 1)

out = []
out.append('<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">')
out.append('<style>text{font-family:"Arial Narrow","Liberation Sans Narrow","DejaVu Sans Condensed",sans-serif;'
           f'font-weight:bold;font-size:{FS}px;letter-spacing:.15px}}'
           '.cut{fill:none;stroke:#999;stroke-width:.1;stroke-dasharray:.6 .6}'
           '.note{font-weight:normal;font-size:3px;fill:#555}</style>')
out.append('<text class="note" x="12" y="14" style="font-size:5px;font-weight:bold;fill:#000">Calm Beast key labels</text>')
out.append('<text class="note" x="12" y="20">Print at 100 % / actual size (no "fit to page"). Labels are 4 mm high, text about 2.2 mm.'
           ' The bar below must measure exactly 50 mm.</text>')
out.append('<rect x="12" y="23" width="50" height="1.2" fill="#000"/>')
out.append('<text class="note" x="64" y="24.3">50 mm</text>')
out.append('<text class="note" x="12" y="30">Third layer: hold Green, then Blue, then press the key. Cut along the dashed lines;'
           ' one extra set per row.</text>')
y = 38
for s in range(SETS):
    x = 12
    for key, t in KEYS:
        if t is None:
            continue
        w = width(t)
        if x + w > 198:
            x, y = 12, y + H + 4
        out.append(f'<rect class="cut" x="{x}" y="{y}" width="{w}" height="{H}"/>')
        out.append(f'<text x="{x + w / 2:.2f}" y="{y + H / 2 + FS * 0.36:.2f}" text-anchor="middle">{t}</text>')
        out.append(f'<text class="note" x="{x + w / 2:.2f}" y="{y + H + 2.4:.2f}" text-anchor="middle" style="font-size:2.2px">{key}</text>')
        x += w + 3
    y += H + 12
out.append('</svg>')
open("docs/labels.svg", "w", encoding="utf-8").write("\n".join(out))

lines = ["Calm Beast key labels (third layer: hold Green, then Blue, then the key)",
         "One label per line: key, then the text to print.",
         "Dymo D1 / LetraTag: 6 mm tape, smallest font, no border. LabelWriter: labels 4 mm high, text about 2.2 mm, leave 6 mm at the left end.",
         ""]
lines += [f"{k:<3} {t}" for k, t in KEYS if t]
open("docs/labels.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")

