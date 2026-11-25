from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageDraw

PUBLIC = Path(__file__).resolve().parent.parent / 'web' / 'public'
SVG = '{http://www.w3.org/2000/svg}'
# drawn this many times larger and averaged down, which antialiases the edges
SUPERSAMPLE = 16


def hex_color(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


# only knows the rect and circles the icon is made of
def render(icon: ElementTree.Element, size: int) -> Image.Image:
    scale = size * SUPERSAMPLE / float(icon.attrib['viewBox'].split()[2])
    # transparent pixels carry the background's color, so the corners don't average toward black
    background = hex_color(icon[0].attrib['fill'])
    canvas = Image.new('RGBA', (size * SUPERSAMPLE, size * SUPERSAMPLE), background + (0,))
    draw = ImageDraw.Draw(canvas)
    # pillow's boxes include their last pixel, hence the - 1s
    for shape in icon:
        fill = hex_color(shape.attrib['fill']) + (255,)
        if shape.tag == f'{SVG}rect':
            right = float(shape.attrib['width']) * scale - 1
            bottom = float(shape.attrib['height']) * scale - 1
            radius = float(shape.attrib['rx']) * scale
            draw.rounded_rectangle((0, 0, right, bottom), radius=radius, fill=fill)
        elif shape.tag == f'{SVG}circle':
            x, y, r = (float(shape.attrib[name]) * scale for name in ('cx', 'cy', 'r'))
            draw.ellipse((x - r, y - r, x + r - 1, y + r - 1), fill=fill)
        else:
            raise ValueError(f'favicon.svg has a {shape.tag}, which this script does not draw')
    return canvas.reduce(SUPERSAMPLE)


def main() -> None:
    icon = ElementTree.parse(PUBLIC / 'favicon.svg').getroot()
    render(icon, 32).save(PUBLIC / 'favicon-32.png')
    # ios rounds the corners itself and fills transparency with black, so this one stays square
    touch = Image.new('RGBA', (180, 180), hex_color(icon[0].attrib['fill']) + (255,))
    touch.alpha_composite(render(icon, 180))
    touch.convert('RGB').save(PUBLIC / 'apple-touch-icon.png')


if __name__ == '__main__':
    main()
