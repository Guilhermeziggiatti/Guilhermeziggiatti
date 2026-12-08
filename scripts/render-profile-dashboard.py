"""Render the four existing cards on a shared transparent-edged surface."""
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from xml.dom import minidom

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GITSKINS = "https://www.gitskins.com/api/section"
QUERY = "username=guilhermeziggiatti&theme=github-dark&mode=dark"
STREAK = (
    "https://streak-stats.demolab.com/?user=guilhermeziggiatti&theme=nightowl"
    "&hide_border=true&background=transparent&stroke=30363d&ring=82aaff"
    "&fire=82aaff&currStreakLabel=82aaff&currStreakNum=e6edf3"
    "&sideNums=e6edf3&sideLabels=c9d1d9&dates=9da7b3"
)


def elements(node):
    return [child for child in node.childNodes if child.nodeType == child.ELEMENT_NODE]


def fetch(url):
    request = Request(url, headers={"User-Agent": "Guilhermeziggiatti profile dashboard"})
    with urlopen(request, timeout=40) as response:
        return response.read()


def card_image(name, source, width, directory):
    document = minidom.parseString(source)
    root = document.documentElement
    if root.localName != "svg":
        raise ValueError(f"{name}: expected an SVG")
    if name in ("stats", "heatmap"):
        group = next(node for node in elements(root) if node.localName == "g")
        for node in elements(group):
            if node.getAttribute("fill").endswith("-bg)") or node.getAttribute("class").startswith("aura-orb"):
                group.removeChild(node)
    if name == "languages":
        for node in elements(root):
            if node.localName == "rect" and node.getAttribute("fill") == "url(#bg)":
                root.removeChild(node)
    if name != "languages":
        for node in list(root.getElementsByTagName("*")):
            if node.localName == "style":
                node.parentNode.removeChild(node)
            if "animation" in node.getAttribute("style"):
                node.removeAttribute("style")
            if node.localName in ("animate", "animateTransform", "set"):
                parent = node.parentNode
                value = node.getAttribute("values").split(";")[-1] or node.getAttribute("to")
                attribute = node.getAttribute("attributeName")
                if node.getAttribute("fill") == "freeze" and value and attribute:
                    if node.localName == "animateTransform":
                        value = f"{node.getAttribute('type')}({value})"
                    parent.setAttribute(attribute, value)
                parent.removeChild(node)
    source_file = directory / f"{name}.svg"
    render_file = directory / f"{name}.png"
    source_file.write_bytes(document.toxml(encoding="utf-8"))
    subprocess.run(
        ["inkscape", str(source_file), f"--export-width={width}", f"--export-filename={render_file}"],
        check=True,
    )
    return Image.open(BytesIO(render_file.read_bytes())).convert("RGBA")


def render():
    width, margin, gutter = 1440, 52, 20
    inner = width - 2 * margin
    half = (inner - gutter) // 2
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        stats = card_image("stats", fetch(f"{GITSKINS}/stats?{QUERY}"), half, directory)
        streak = card_image("streak", fetch(STREAK), half, directory)
        languages = card_image("languages", (ROOT / "assets/language-stack.svg").read_bytes(), inner, directory)
        heatmap = card_image("heatmap", fetch(f"{GITSKINS}/heatmap?{QUERY}"), inner, directory)
    row = max(stats.height, streak.height)
    height = 2 * margin + row + languages.height + heatmap.height
    with Image.open(ROOT / "assets/profile-dashboard-background.png") as background:
        dashboard = background.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
    dashboard.alpha_composite(stats, (margin, margin + (row - stats.height) // 2))
    dashboard.alpha_composite(streak, (margin + half + gutter, margin + (row - streak.height) // 2))
    dashboard.alpha_composite(languages, (margin, margin + row))
    dashboard.alpha_composite(heatmap, (margin, margin + row + languages.height))
    dashboard.save(ROOT / "assets/profile-dashboard.png", optimize=True)


if __name__ == "__main__":
    render()
