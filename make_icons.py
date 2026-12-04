from PIL import Image, ImageDraw, ImageFont
import os

NAVY = (15, 39, 64)
NAVY2 = (28, 68, 104)
MINT = (61, 213, 152)
WHITE = (255, 255, 255)
FONT = "/workspace/work/fonts/NotoSansCJKkr-Black.otf"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
os.makedirs(OUT, exist_ok=True)


def make(px, rounded=True):
    s = px * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # vertical gradient
    for y in range(s):
        t = y / (s - 1)
        col = (
            int(NAVY[0] + (NAVY2[0] - NAVY[0]) * t),
            int(NAVY[1] + (NAVY2[1] - NAVY[1]) * t),
            int(NAVY[2] + (NAVY2[2] - NAVY[2]) * t),
            255,
        )
        d.line([(0, y), (s, y)], fill=col)
    if rounded:
        mask = Image.new("L", (s, s), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.225), fill=255)
        img.putalpha(mask)

    # letter O
    f = ImageFont.truetype(FONT, int(s * 0.60))
    d.text((s / 2, s * 0.395), "O", font=f, fill=WHITE, anchor="mm")

    # ascending bars
    bw = int(s * 0.058)
    gap = int(s * 0.030)
    heights = [0.062, 0.098, 0.140]
    base = s * 0.845
    total = bw * 3 + gap * 2
    x0 = (s - total) / 2
    for i, h in enumerate(heights):
        x = x0 + i * (bw + gap)
        y = base - s * h
        d.rounded_rectangle([x, y, x + bw, base], radius=bw / 2, fill=MINT)

    return img.resize((px, px), Image.LANCZOS)


for px, name in ((192, "icon-192.png"), (512, "icon-512.png"), (180, "apple-touch-icon.png"), (32, "favicon-32.png")):
    im = make(px, rounded=(name != "apple-touch-icon.png"))
    im.save(os.path.join(OUT, name))
    print("saved", name, im.size)

# contact sheet for a quick look
sheet = Image.new("RGBA", (760, 220), (245, 247, 250, 255))
x = 20
for px in (180, 96, 56, 32):
    im = make(px, rounded=True)
    sheet.alpha_composite(im, (x, 20))
    x += px + 30
sheet.save(os.path.join(OUT, "_preview.png"))
print("preview saved")
