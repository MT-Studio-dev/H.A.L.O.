from pathlib import Path

from PIL import Image, ImageDraw

dest = Path("public")
dest.mkdir(exist_ok=True)
img = Image.new("RGB", (1024, 1024), "#08151c")
draw = ImageDraw.Draw(img)
for radius, width in ((330, 44), (218, 24)):
    draw.ellipse(
        (512 - radius, 512 - radius, 512 + radius, 512 + radius),
        outline="#5af0ce",
        width=width,
    )
draw.ellipse((645, 199, 831, 385), fill="#08151c")
draw.ellipse((677, 231, 799, 353), fill="#5af0ce")
for size in (180, 192, 512):
    img.resize((size, size), Image.Resampling.LANCZOS).save(dest / f"icon-{size}.png")
sizes = [(size, size) for size in (16, 24, 32, 48, 64, 256)]
img.save(dest / "halo.ico", sizes=sizes)
