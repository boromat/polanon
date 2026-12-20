"""Draw the animated comparison of polanon and Presidio for the README, in English and Polish.

    python benchmarks/comparison_chart.py

writes docs/comparison.svg and docs/comparison.pl.svg. The numbers are fixed here, as
benchmarks/run_external.py --presidio --arbiter --judge measured them on data never used to tune
polanon: the Polish rows of ai4privacy's OpenPII held out for testing and the test part of
CLARIN-PL's KPWr. polanon is shown three ways: with spaCy's pl_core_news_md, with the arbiter
(FastPDN beside it) and with the arbiter and polanon's judge; Presidio with the same spaCy model,
as benchmarks/compare_presidio.py sets it up. The SVG animates with CSS alone, so GitHub shows it
as an image; with reduced motion asked for, the first scene stands still.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

DOCS = Path(__file__).resolve().parent.parent / "docs"

WIDTH, HEIGHT = 960, 700
SCENE = 7.0  # seconds each scene is shown
SCENES = 3
LOOP = SCENE * SCENES

#: The series, in the order of their bars: polanon three ways, then Presidio.
SERIES = ("spacy", "arbiter", "judge", "presidio")
CLASSES = ("p1", "p2", "p3", "pre")

#: OpenPII's held-out part, 5,255 values: masked whole, and spans over nothing annotated.
VALUES = 5255
WHOLE = (3765, 4032, 4969, 3456)
FALSE_ALARMS = (299, 256, 256, 2640)

#: (label key, annotated, masked whole per series) on OpenPII's held-out part.
BY_TYPE = [
    ("postcodes", 300, (295, 295, 296, 1)),
    ("addresses", 701, (452, 480, 583, 231)),
    ("phones", 437, (262, 262, 364, 149)),
    ("people", 1558, (1231, 1439, 1514, 1087)),
    ("places", 503, (424, 455, 462, 408)),
    ("licences", 189, (97, 97, 189, 168)),
]
#: The same on KPWr's test part, real Polish text, where only recall counts.
KPWR = [
    ("people", 949, (856, 920, 932, 856)),
    ("streets", 95, (66, 89, 90, 56)),
    ("cities", 437, (408, 431, 435, 407)),
    ("companies", 76, (63, 62, 66, 65)),
]

TEXT = {
    "en": {
        "title": "polanon vs Presidio on Polish personal data",
        "spacy": "polanon + spaCy",
        "arbiter": "+ arbiter",
        "judge": "+ arbiter + judge",
        "presidio": "Presidio",
        "s1": "Held-out Polish texts: 1,000 from ai4privacy OpenPII, 5,255 values",
        "whole": "Values masked whole",
        "alarms": "False alarms: spans over nothing personal",
        "more": "points more masked whole than Presidio,",
        "more2": "with the arbiter and the judge",
        "fewer": "{ratio}× fewer",  # noqa: RUF001 - the multiplication sign, meant
        "fewer_note": "false alarms than Presidio,",
        "fewer2": "with the arbiter and the judge",
        "s2": "The same texts, by kind of value",
        "postcodes": "Postcodes",
        "addresses": "Street addresses",
        "phones": "Phone numbers",
        "people": "People",
        "places": "Places",
        "licences": "Driving licences",
        "streets": "Streets",
        "cities": "Cities",
        "companies": "Companies",
        "s3": "Real Polish text: CLARIN-PL KPWr, 4,323 sentences",
        "tie": "With the same spaCy model a tie; the arbiter and the judge pull ahead",
        "footer": "Data never used to tune polanon. All with spaCy pl_core_news_md; the arbiter "
        "adds CLARIN-PL's FastPDN, the judge is polanon-judge-1.5B.",
        "footer2": "presidio-analyzer 2.2.366 set up for Polish. Measured on 20 December 2026.",
        "thousands": ",",
        "decimal": ".",
    },
    "pl": {
        "title": "polanon i Presidio na polskich danych osobowych",
        "spacy": "polanon + spaCy",
        "arbiter": "+ arbiter",
        "judge": "+ arbiter + sędzia",
        "presidio": "Presidio",
        "s1": "Polskie teksty odłożone do testu: 1000 z ai4privacy OpenPII, 5255 wartości",
        "whole": "Wartości zamaskowane w całości",
        "alarms": "Fałszywe alarmy: zamaskowane coś, co nie jest daną osobową",
        "more": "punktu procentowego więcej w całości",
        "more2": "niż Presidio, z arbitrem i sędzią",
        "fewer": "{ratio}× mniej",  # noqa: RUF001 - the multiplication sign, meant
        "fewer_note": "fałszywych alarmów niż Presidio,",
        "fewer2": "z arbitrem i sędzią",
        "s2": "Te same teksty według rodzaju danych",
        "postcodes": "Kody pocztowe",
        "addresses": "Adresy",
        "phones": "Telefony",
        "people": "Osoby",
        "places": "Miejsca",
        "licences": "Prawa jazdy",
        "streets": "Ulice",
        "cities": "Miasta",
        "companies": "Firmy",
        "s3": "Prawdziwe polskie teksty: CLARIN-PL KPWr, 4323 zdania",
        "tie": "Z tym samym modelem spaCy remis; arbiter i sędzia wychodzą na prowadzenie",
        "footer": "Dane, na których polanon nie był strojony. Wszystkie z modelem spaCy "
        "pl_core_news_md; arbiter dokłada FastPDN, sędzia to polanon-judge-1.5B.",
        "footer2": "presidio-analyzer 2.2.366 ustawiony dla polskiego. Pomiar z 20 grudnia 2026 r.",
        "thousands": " ",
        "decimal": ",",
    },
}

STYLE = """
.bg{fill:#ffffff}.edge{stroke:#d0d7de}.fg{fill:#1f2328}.muted{fill:#59636e}
.track{fill:#eff2f5}.p1{fill:#aee5bb}.p2{fill:#4ac26b}.p3{fill:#1a7f37}.pre{fill:#8c959f}
.win{fill:#1a7f37}.lose{fill:#59636e}.dot{fill:#d0d7de}.on{fill:#2da44e}
@media (prefers-color-scheme:dark){
.bg{fill:#0d1117}.edge{stroke:#30363d}.fg{fill:#e6edf3}.muted{fill:#9198a1}
.track{fill:#161b22}.p1{fill:#245c34}.p2{fill:#2ea043}.p3{fill:#6fdd8b}.pre{fill:#6e7681}
.win{fill:#3fb950}.lose{fill:#9198a1}.dot{fill:#30363d}.on{fill:#3fb950}}
text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,
sans-serif}
.bar{transform-box:fill-box;transform-origin:0 50%}
.s2,.s3{opacity:0}
"""


def _pct(at: float) -> str:
    return f"{100 * at / LOOP:.2f}%"


def _scene_keyframes(index: int) -> str:
    """Visible during its own slot, fading in and out."""
    start, end = index * SCENE, (index + 1) * SCENE
    frames = [(0.0, 0), (start, 0), (start + 0.4, 1), (end - 0.4, 1), (end, 0), (LOOP, 0)]
    if index == 0:
        frames = [(0.0, 1), (end - 0.4, 1), (end, 0), (LOOP - 0.4, 0), (LOOP, 1)]
    body = "".join(f"{_pct(t)}{{opacity:{o}}}" for t, o in frames)
    return (
        f"@keyframes scene{index}{{{body}}}.s{index + 1}{{animation:scene{index} {LOOP}s infinite}}"
    )


def _grow(name: str, scene: int, delay: float, *, fade: bool = False) -> str:
    """A bar that grows, or a label that fades in, once its scene is up, and resets after it."""
    start, end = scene * SCENE + 0.3 + delay, (scene + 1) * SCENE
    if fade:
        shown, hidden = "opacity:1", "opacity:0"
    else:
        shown, hidden = "transform:scaleX(1)", "transform:scaleX(0)"
    frames = [
        (0.0, hidden),
        (start, hidden),
        (start + (0.4 if fade else 0.9), shown),
        (end - 0.05, shown),
        (end, hidden),
        (LOOP, hidden),
    ]
    body = "".join(f"{_pct(t)}{{{style}}}" for t, style in frames)
    timing = "linear" if fade else "ease-out"
    return f"@keyframes {name}{{{body}}}.{name}{{animation:{name} {LOOP}s {timing} infinite}}"


class Chart:
    """One language's SVG, built part by part with the CSS that animates it."""

    def __init__(self, language: str) -> None:
        """Start an empty chart in `language`, "en" or "pl"."""
        self.t = TEXT[language]
        self.parts: list[str] = []
        self.styles: list[str] = [STYLE]
        self.timings: dict[tuple[int, int, bool], str] = {}

    def text(self, x: float, y: float, content: str, cls: str, size: int, **attrs: str) -> None:
        """Add a line of text; attributes are written with hyphens for underscores."""
        extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
        self.parts.append(
            f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}"{extra}>'
            f"{escape(content)}</text>"
        )

    def _timing(self, scene: int, delay: float, *, fade: bool) -> str:
        """The class that animates at this moment, its keyframes written once."""
        key = (scene, round(delay * 100), fade)
        if key not in self.timings:
            name = f"{'f' if fade else 'g'}{len(self.timings) + 1}"
            self.timings[key] = name
            self.styles.append(_grow(name, scene, delay, fade=fade))
        return self.timings[key]

    def bar(
        self, x: float, y: float, w: float, h: float, cls: str, scene: int, delay: float
    ) -> None:
        """Add a bar that grows from the left when its scene comes up."""
        name = self._timing(scene, delay, fade=False)
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{max(w, 0.01):.1f}" height="{h}" rx="{min(h / 2, 4)}" '
            f'class="bar {cls} {name}"/>'
        )

    def label(
        self,
        x: float,
        y: float,
        content: str,
        cls: str,
        size: int,
        scene: int,
        delay: float,
        **attrs: str,
    ) -> None:
        """Add text that fades in when its scene comes up."""
        name = self._timing(scene, delay, fade=True)
        self.text(x, y, content, f"{cls} {name}", size, **attrs)

    def number(self, value: float) -> str:
        """A whole number with the language's thousands separator."""
        return f"{value:,.0f}".replace(",", self.t["thousands"])

    def share(self, value: float) -> str:
        """A percentage, whole unless that would round a near miss up to 100%."""
        if 99.5 <= value < 100:
            return f"{value:.1f}%".replace(".", self.t["decimal"])
        return f"{value:.0f}%"

    def group(
        self,
        y: float,
        label: str,
        values: tuple[float, ...],
        top: float,
        scene: int,
        delay: float,
        *,
        unit: str = "%",
        lower_is_better: bool = False,
    ) -> None:
        """One comparison: a label and a bar per series, the best value in green."""
        left, width, h, gap = 300, 500, 12, 4
        block = len(values) * h + (len(values) - 1) * gap
        self.text(
            left - 16, y + block / 2 + 6, label, "fg", 17, text_anchor="end", font_weight="600"
        )
        best = min(values) if lower_is_better else max(values)
        for row, (value, cls) in enumerate(zip(values, CLASSES, strict=True)):
            top_y = y + row * (h + gap)
            self.parts.append(
                f'<rect x="{left}" y="{top_y}" width="{width}" height="{h}" rx="4" class="track"/>'
            )
            self.bar(left, top_y, width * value / top, h, cls, scene, delay + row * 0.12)
            shown = self.share(value) if unit == "%" else self.number(value)
            winner = round(value) == round(best)
            self.label(
                left + width + 12,
                top_y + h - 1,
                shown,
                "win" if winner else "lose",
                13,
                scene,
                delay + 0.8,
                font_weight="700" if winner else "500",
            )

    def legend(self, y: float) -> None:
        """The series' colours, in the order of their bars."""
        x = 40.0
        for key, cls in zip(SERIES, CLASSES, strict=True):
            self.parts.append(
                f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" class="{cls}"/>'
            )
            name = self.t[key]
            self.text(x + 20, y + 12, name, "fg", 15, font_weight="600")
            x += 20 + 8.4 * len(name) + 26

    def draw(self) -> str:
        """The whole SVG document."""
        t = self.t
        self.parts.append(
            f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="14" '
            'class="bg edge" stroke-width="1.5"/>'
        )
        self.text(40, 52, t["title"], "fg", 26, font_weight="700")
        self.legend(70)

        # scene 1: the whole held-out set
        self.parts.append('<g class="s1">')
        self.text(40, 130, t["s1"], "muted", 16)
        whole = tuple(100 * value / VALUES for value in WHOLE)
        self.group(160, t["whole"], whole, 100, 0, 0.0)
        name, note = (part.strip() for part in t["alarms"].split(":", 1))
        self.group(
            270, name, FALSE_ALARMS, max(FALSE_ALARMS), 0, 0.7, unit="", lower_is_better=True
        )
        self.text(284, 336, note, "muted", 13, text_anchor="end")
        points = f"+{whole[2] - whole[3]:.1f}".replace(".", t["decimal"])
        ratio = f"{FALSE_ALARMS[3] / FALSE_ALARMS[2]:.1f}".replace(".", t["decimal"])
        self.label(300, 430, points, "win", 40, 0, 1.6, font_weight="800")
        self.label(300, 458, t["more"], "muted", 14, 0, 1.7)
        self.label(300, 478, t["more2"], "muted", 14, 0, 1.7)
        self.label(630, 430, t["fewer"].format(ratio=ratio), "win", 40, 0, 2.0, font_weight="800")
        self.label(630, 458, t["fewer_note"], "muted", 14, 0, 2.1)
        self.label(630, 478, t["fewer2"], "muted", 14, 0, 2.1)
        self.parts.append("</g>")

        # scene 2: by kind of value
        self.parts.append('<g class="s2">')
        self.text(40, 130, t["s2"], "muted", 16)
        for row, (key, annotated, masked) in enumerate(BY_TYPE):
            shares = tuple(100 * value / annotated for value in masked)
            self.group(150 + row * 76, t[key], shares, 100, 1, row * 0.25)
        self.parts.append("</g>")

        # scene 3: real Polish text
        self.parts.append('<g class="s3">')
        self.text(40, 130, t["s3"], "muted", 16)
        for row, (key, annotated, masked) in enumerate(KPWR):
            shares = tuple(100 * value / annotated for value in masked)
            self.group(160 + row * 86, t[key], shares, 100, 2, row * 0.3)
        self.label(40, 530, t["tie"], "muted", 15, 2, 1.8, font_style="italic")
        self.parts.append("</g>")

        # progress dots and footer
        for index in range(SCENES):
            x = WIDTH / 2 - 20 + index * 20
            self.parts.append(f'<circle cx="{x}" cy="618" r="5" class="dot"/>')
            self.parts.append(f'<circle cx="{x}" cy="618" r="5" class="on s{index + 1}"/>')
        self.text(40, 656, t["footer"], "muted", 12)
        self.text(40, 674, t["footer2"], "muted", 12)

        self.styles += [_scene_keyframes(i) for i in range(SCENES)]
        self.styles.append(
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
            ".s1{opacity:1}.s2,.s3{opacity:0}}"
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(t["title"])}">'
            f"<title>{escape(t['title'])}</title>"
            f"<style>{''.join(self.styles)}</style>{''.join(self.parts)}</svg>\n"
        )


def main() -> None:
    """Write both languages' SVGs into docs/."""
    for language, name in (("en", "comparison.svg"), ("pl", "comparison.pl.svg")):
        (DOCS / name).write_text(Chart(language).draw(), encoding="utf-8", newline="\n")
        print("written", DOCS / name)


if __name__ == "__main__":
    main()
