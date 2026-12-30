from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "website"


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.assets: list[str] = []
        self.ids: set[str] = set()
        self.has_viewport = False
        self.has_main = False
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.add(attributes["id"])
        if tag == "meta" and attributes.get("name") == "viewport":
            self.has_viewport = True
        if tag == "main":
            self.has_main = True
        if tag == "a" and "href" in attributes:
            self.links.append(attributes["href"])
        if tag in ("img", "script", "link"):
            source = attributes.get("src") or attributes.get("href")
            if source:
                self.assets.append(source)

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def parse_site() -> SiteParser:
    parser = SiteParser()
    parser.feed((SITE / "index.html").read_text(encoding="utf-8"))
    return parser


def test_all_local_assets_and_fragment_links_resolve() -> None:
    parser = parse_site()

    for asset in parser.assets:
        if asset.startswith(("http:", "https:")):
            continue
        assert (SITE / asset).is_file(), asset
    for link in parser.links:
        if link.startswith("#"):
            assert link != "#"
            assert link[1:] in parser.ids


def test_macos_download_uses_release_asset_and_windows_has_no_fake_installer() -> None:
    parser = parse_site()
    expected = "https://github.com/anuj452005/Mic-Mute/releases/download/v0.1.0/Mic-Mute-0.1.0-macOS.dmg"
    download_links = [link for link in parser.links if link.endswith(".dmg")]

    assert download_links == [expected, expected, expected]
    artifact = ROOT / "dist" / "Mic-Mute-0.1.0-macOS.dmg"
    assert artifact.is_file()
    assert artifact.stat().st_size > 1_000_000
    assert artifact.read_bytes()[:4] != b"<htm"
    assert not list(SITE.glob("**/*.exe"))
    assert not (SITE / "downloads").exists()


def test_shortcut_documentation_matches_cross_platform_defaults() -> None:
    content = (SITE / "index.html").read_text(encoding="utf-8")

    assert "Control" in content and "Option" in content and "<kbd>M</kbd>" in content
    assert "<kbd>Ctrl</kbd>" in content and "<kbd>Alt</kbd>" in content
    assert "System-wide shortcut" in content
    assert "No audio recording" in content or "no audio recording" in content


def test_demo_media_is_local_and_accessible() -> None:
    content = (SITE / "index.html").read_text(encoding="utf-8")

    assert 'id="demo-video"' in content
    assert "autoplay muted loop playsinline controls" in content
    for name in ("mic-mute-demo.mp4", "mic-mute-demo.gif", "mic-mute-poster.png"):
        artifact = SITE / "media" / name
        assert artifact.is_file()
        assert artifact.stat().st_size > 1_000


def test_page_has_responsive_and_accessible_document_structure() -> None:
    parser = parse_site()

    assert parser.has_viewport
    assert parser.has_main
    assert 'class="skip-link"' in (SITE / "index.html").read_text(encoding="utf-8")
