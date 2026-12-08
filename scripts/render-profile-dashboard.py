"""Render the four existing cards on a shared transparent-edged surface."""
from datetime import date
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from xml.dom import minidom

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GITSKINS = "https://www.gitskins.com/api/section"
QUERY = "username=guilhermeziggiatti&theme=github-dark&mode=dark"
CALENDAR = "https://github.com/users/Guilhermeziggiatti/contributions"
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


class ContributionCalendar(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.days = {}
        self.feed(markup)
        heading = re.search(
            r"([0-9,]+)\s+contributions?\s+in the last year", markup, re.IGNORECASE
        )
        if heading is None or not 350 <= len(self.days) <= 380:
            raise ValueError("GitHub contribution calendar is missing its annual total or daily cells")
        self.total = int(heading[1].replace(",", ""))

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "td" and "ContributionCalendar-day" in attrs.get("class", "").split():
            self.days[date.fromisoformat(attrs["data-date"])] = int(attrs["data-level"])


def stats_with_calendar_total(source, total):
    document = minidom.parseString(source)
    for label in document.getElementsByTagName("text"):
        if label.firstChild and label.firstChild.nodeValue == "Contributions":
            siblings = elements(label.parentNode)
            value = siblings[siblings.index(label) + 1]
            if value.localName == "text" and value.firstChild:
                value.firstChild.nodeValue = f"{total:,}"
                return document.toxml(encoding="utf-8")
    raise ValueError("GitSkins stats no longer has the expected Contributions field")


def calendar_heatmap(calendar):
    first_day = min(calendar.days)
    first_column_offset = (first_day.weekday() + 1) % 7
    colors = ("#242c36", "#173b5d", "#245986", "#347db5", "#58a6ff")
    cells = []
    for day, level in sorted(calendar.days.items()):
        column, row = divmod((day - first_day).days + first_column_offset, 7)
        cells.append(
            f'<rect x="{46 + 14 * column}" y="{100 + 14 * row}" '
            f'width="11" height="11" rx="2.5" fill="{colors[level]}"/>'
        )
    legend = "".join(
        f'<rect x="{656 + 15 * level}" y="63" width="11" height="11" rx="2.5" fill="{color}"/>'
        for level, color in enumerate(colors)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="230" viewBox="0 0 860 230">
      <rect x="28" y="26" width="804" height="178" rx="20" fill="#08080c" fill-opacity=".5"
            stroke="#58a6ff" stroke-opacity=".48"/>
      <g font-family="DejaVu Sans, sans-serif">
        <text x="46" y="60" font-size="24" font-weight="bold" fill="#e6edf3">Contribution Activity</text>
        <text x="48" y="84" font-size="13" fill="#9da7b3">{calendar.total:,} contributions in the last year</text>
        <text x="648" y="72" font-size="11" fill="#9da7b3" text-anchor="end">Less</text>
        {legend}
        <text x="737" y="72" font-size="11" fill="#9da7b3">More</text>
      </g>
      {"".join(cells)}
      <text x="815" y="222" fill="#9da7b3" font-family="DejaVu Sans, sans-serif"
            font-size="10" text-anchor="end">GitHub contribution calendar</text>
    </svg>""".encode("utf-8")


def card_image(name, source, width, directory):
    document = minidom.parseString(source)
    root = document.documentElement
    if root.localName != "svg":
        raise ValueError(f"{name}: expected an SVG")
    if name == "stats":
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
        calendar = ContributionCalendar(fetch(CALENDAR).decode("utf-8"))
        stats_source = stats_with_calendar_total(fetch(f"{GITSKINS}/stats?{QUERY}"), calendar.total)
        stats = card_image("stats", stats_source, half, directory)
        streak = card_image("streak", fetch(STREAK), half, directory)
        languages = card_image("languages", (ROOT / "assets/language-stack.svg").read_bytes(), inner, directory)
        heatmap = card_image("heatmap", calendar_heatmap(calendar), inner, directory)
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
