from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    picture = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(picture)
    draw.ellipse((14, 18, 242, 246), fill=(120, 78, 10, 90))
    draw.ellipse((10, 10, 246, 246), fill="#f5b544", outline="#b8860b", width=10)
    draw.ellipse((38, 38, 218, 218), fill="#ffd166", outline="#d69e2e", width=6)
    draw.arc((77, 77, 179, 179), start=40, end=320, fill="#7a4200", width=17)
    draw.line((116, 115, 164, 115), fill="#7a4200", width=9)
    draw.line((116, 141, 164, 141), fill="#7a4200", width=9)
    destination = Path(__file__).resolve().parent / "assets" / "coin.ico"
    destination.parent.mkdir(exist_ok=True)
    picture.save(destination, sizes=[(n, n) for n in (256, 128, 64, 48, 32, 16)])


if __name__ == "__main__":
    main()
