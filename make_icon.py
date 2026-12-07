"""Génère icon.ico — icône moderne pour PC Tool."""
from PIL import Image, ImageDraw

def render(size):
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Fond arrondi dégradé bleu
    pad = int(s * 0.06)
    r = int(s * 0.22)
    # dégradé vertical simple
    for y in range(s):
        t = y / s
        col = (
            int(0x21 + (0x15 - 0x21) * t),
            int(0x96 + (0x65 - 0x96) * t),
            int(0xf3 + (0xc0 - 0xf3) * t),
            255,
        )
        d.line([(0, y), (s, y)], fill=col)
    # masque arrondi
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([pad, pad, s - pad, s - pad], radius=r, fill=255)
    bg = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    bg.paste(img, (0, 0), mask)
    img = bg
    d = ImageDraw.Draw(img)
    # Écran (moniteur) blanc
    mw, mh = int(s * 0.46), int(s * 0.30)
    mx, my = (s - mw) // 2, int(s * 0.26)
    d.rounded_rectangle([mx, my, mx + mw, my + mh], radius=int(s*0.04), fill="white")
    # "écran" intérieur bleu foncé
    inset = int(s * 0.03)
    d.rounded_rectangle([mx + inset, my + inset, mx + mw - inset, my + mh - inset],
                        radius=int(s*0.02), fill="#0d3b66")
    # pied du moniteur
    d.rectangle([s//2 - int(s*0.03), my + mh, s//2 + int(s*0.03), my + mh + int(s*0.06)], fill="white")
    d.rounded_rectangle([s//2 - int(s*0.10), my + mh + int(s*0.06),
                         s//2 + int(s*0.10), my + mh + int(s*0.09)], radius=int(s*0.015), fill="white")
    # petite coche verte (santé)
    cx, cy, cr = int(s*0.66), int(s*0.40), int(s*0.07)
    d.ellipse([cx-cr, cy-cr, cx+cr, cy+cr], fill="#4caf50")
    d.line([(cx-cr*0.4, cy), (cx-cr*0.05, cy+cr*0.4), (cx+cr*0.5, cy-cr*0.45)],
           fill="white", width=max(2, int(s*0.02)))
    return img

sizes = [16, 24, 32, 48, 64, 128, 256]
imgs = [render(s) for s in sizes]
imgs[-1].save("icon.ico", format="ICO", sizes=[(s, s) for s in sizes])
print("icon.ico cree:", sizes)
