"""Génère le logo moderne de PC Tool : logo_mark.png (header) + icon.ico (fenêtre)."""
from PIL import Image, ImageDraw

INDIGO = (99, 102, 241)      # #6366f1
VIOLET = (139, 92, 246)      # #8b5cf6
WHITE  = (255, 255, 255)

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def render(size, ss=4):
    """Rend le logo à size px (supersampling ss pour l'anti-aliasing)."""
    S = size * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(S * 0.05)
    r = int(S * 0.26)
    box = [pad, pad, S - pad, S - pad]

    # Dégradé diagonal indigo -> violet dans un masque arrondi
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gp = grad.load()
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * S)
            c = lerp(INDIGO, VIOLET, t)
            gp[x, y] = (c[0], c[1], c[2], 255)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=r, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # Légère lumière en haut (dégradé vers le blanc translucide)
    hi = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hi)
    hd.rounded_rectangle([pad, pad, S - pad, int(S * 0.42)], radius=r,
                         fill=(255, 255, 255, 38))
    img.paste(hi, (0, 0), Image.composite(hi.split()[3], Image.new("L", (S, S), 0), mask))

    # Ligne "pulse" blanche (monitoring / santé système)
    cx0, cx1 = int(S * 0.18), int(S * 0.82)
    midy = int(S * 0.52)
    amp = int(S * 0.17)
    pts = [
        (cx0, midy),
        (int(S * 0.34), midy),
        (int(S * 0.43), midy - amp),      # pic haut
        (int(S * 0.52), midy + amp),      # creux bas
        (int(S * 0.60), midy),
        (cx1, midy),
    ]
    w = max(2, int(S * 0.055))
    d.line(pts, fill=WHITE, width=w, joint="curve")
    # embouts arrondis
    for (px, py) in (pts[0], pts[-1]):
        d.ellipse([px - w // 2, py - w // 2, px + w // 2, py + w // 2], fill=WHITE)
    # petit point d'accent au sommet du pic
    hx, hy = pts[2]
    rr = int(S * 0.045)
    d.ellipse([hx - rr, hy - rr, hx + rr, hy + rr], fill=WHITE)

    return img.resize((size, size), Image.LANCZOS)

# Logo header (haute résolution, transparent)
render(256).save("logo_mark.png")

# Icône fenêtre / exe multi-tailles
sizes = [16, 24, 32, 48, 64, 128, 256]
imgs = [render(s) for s in sizes]
imgs[-1].save("icon.ico", format="ICO", sizes=[(s, s) for s in sizes])
print("OK : logo_mark.png + icon.ico (tailles", sizes, ")")
