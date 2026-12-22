"""Public photos are unmodified frames from Ivan's DcTjCTWDF2j carousel."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]


def test_only_owner_photos_are_served() -> None:
    static = SERVER / "static"
    photos = {
        str(path.relative_to(static)): sha256(path.read_bytes()).hexdigest()
        for path in (static / "images").rglob("*")
        if path.suffix.lower() in {".jpg", ".jpeg", ".webp", ".avif", ".png", ".gif"}
    }
    assert photos == {
        "images/studio-balance.jpg": "5a4d7d2506f6b6c80f39516209a8ac980bfc30d2b15b41fc13cc079373c4334d",
        "images/ivan-coach.jpg": "7665de045d2b097edcb0ca459153381f0f1f2be7db8e08b677a9fbc67b05ce52",
    }


class PhotoSources(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sources: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"img", "source"}:
            for name, value in attrs:
                if name in {"src", "srcset"}:
                    self.sources.append(value)


def test_owner_photos_are_local_with_credit() -> None:
    for page, file in [
        ("public/index.html", "studio-balance.jpg?v=ivan-2"),
        ("member/programs.html", "ivan-coach.jpg"),
    ]:
        markup = (SERVER / "templates" / page).read_text()
        parser = PhotoSources()
        parser.feed(markup)
        assert parser.sources == [f"/static/images/{file}"]
        assert "@dariphoto" in markup
        assert "Іван" in markup and "Ivan" in markup


def test_training_preview_uses_owner_line_example() -> None:
    flow = SERVER.parent / "tools/previews/training-flow"
    assert not (flow / "assets/cinema-handstand.png").exists()
    assert "./assets/ivan-line.jpg" in (flow / "app.js").read_text()
    assert sha256((flow / "assets/ivan-line.jpg").read_bytes()).hexdigest() == (
        "10b1a0ecafc3ccfc22881536256af19a52dc23f4de56e1399dc05c11bdf8d5a8"
    )
