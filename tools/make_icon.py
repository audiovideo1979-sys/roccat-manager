"""Draw the app icon (ROCCAT_Manager/static/app.ico): a white mouse, seen from above, on the UI's accent
colour. Run it again after changing the drawing:  python tools/make_icon.py [preview.png]
Needs Pillow (only here; the app itself does not)."""
import os
import sys

from PIL import Image, ImageDraw

ACCENT = (124, 106, 245, 255)      # --accent in templates/index.html
WHITE = (255, 255, 255, 255)
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "ROCCAT_Manager", "static", "app.ico")


def draw(size=1024):
    s = size / 1024.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(x0, y0, x1, y1):
        return [round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s)]

    d.rounded_rectangle(box(32, 32, 992, 992), radius=round(220 * s), fill=ACCENT)
    d.rounded_rectangle(box(322, 152, 702, 872), radius=round(190 * s), fill=WHITE)     # body
    d.rectangle(box(494, 152, 530, 470), fill=ACCENT)                                   # button split
    d.rectangle(box(322, 452, 702, 488), fill=ACCENT)                                   # buttons / palm
    d.rounded_rectangle(box(446, 236, 578, 420), radius=round(66 * s), fill=ACCENT)     # wheel well
    d.rounded_rectangle(box(482, 272, 542, 384), radius=round(30 * s), fill=WHITE)      # wheel
    return img


def main(argv):
    master = draw(1024)
    frames = [master.resize((n, n), Image.LANCZOS) for n in SIZES]
    frames[-1].save(OUT, format="ICO", append_images=frames[:-1], sizes=[(n, n) for n in SIZES])
    print("wrote", OUT)
    if argv:
        sheet = Image.new("RGBA", (256 + 64 + 48 + 32 + 16 + 60, 256), (32, 32, 32, 255))
        x = 0
        for n in (256, 64, 48, 32, 16):
            f = master.resize((n, n), Image.LANCZOS)
            sheet.paste(f, (x, 0), f)
            x += n + 12
        sheet.save(argv[0])
        print("wrote", argv[0])


if __name__ == "__main__":
    main(sys.argv[1:])
