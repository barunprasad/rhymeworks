"""Instagram / X captions built from the YouTube upload text (kidzone/upload.py: social, x_length, YOUTUBE_URL)."""
from types import SimpleNamespace

from kidzone import upload as up

TEXT = {
    "title": "Little Red Kite 🪁 Fly, Fly Little Red Kite | Kids Song & Nursery Rhyme | Gaana Gaadi",
    "description": "Up goes the little red kite! Tara and her puppy fly a kite over green hills. A happy sing-along.\n\n"
                   "00:00 Up goes my kite\n00:22 Fly, fly\n\n🎵 Lyrics\n\nUp goes my little red kite\n\n#kidssongs #nurseryrhymes",
    "tags": "little red kite, kite song for kids, रघुपति राघव, toddler songs, a very very long tag that will not fit as a hashtag",
}


def _ep(title="Little Red Kite"):
    return SimpleNamespace(spec={"episode": {"title": title, "project": "no-such-project"}})


def test_x_length_counts_links_as_23_and_emoji_as_2():
    url = "https://youtu.be/abcdEFGH123456789"
    assert up.x_length("hi " + url, url) == 3 + 23
    assert up.x_length("🪁") == 2
    assert up.x_length("राम") == 3   # Devanagari weighs 1 per character


def test_captions_skip_chapters_and_lyrics_and_fit_x():
    r = up.social(_ep(), TEXT, None)
    for cap in (r["instagram"], r["x"]):
        assert "00:22" not in cap and "Lyrics" not in cap
    assert r["x_length"] <= up.X_LIMIT and len(r["instagram"]) <= up.IG_LIMIT
    assert "#kidssongs" in r["instagram"] and "#kitesongforkids" in r["instagram"]
    assert "#averyvery" not in r["instagram"]   # tags too long for a hashtag are left out


def test_link_goes_into_x_and_long_titles_are_cut():
    url = "https://www.youtube.com/watch?v=abcdEFGH123"
    r = up.social(_ep(), {**TEXT, "title": "A" * 300, "description": "B" * 400}, url)
    assert url in r["x"] and r["x_length"] <= up.X_LIMIT


def test_hand_written_sections_win():
    r = up.social(_ep(), {**TEXT, "instagram": "my caption", "x": "my post"}, None)
    assert r["instagram"] == "my caption" and r["x"] == "my post"
    parsed = up.parse_text("# x\n\n## Title\n\nT\n\n## Description\n\nD\n\n## Tags\n\nt\n\n## Instagram\n\nIG\n\n## X\n\nXX\n")
    assert parsed["instagram"] == "IG" and parsed["x"] == "XX"


def test_youtube_link_check():
    ok = ["https://youtu.be/abcdEFGH123", "https://www.youtube.com/watch?v=abcdEFGH123", "https://youtube.com/shorts/abcdEFGH123"]
    bad = ["http://youtu.be/abcdEFGH123", "https://example.com/watch?v=abcdEFGH123", "youtu.be/abc", "https://youtu.be/ab"]
    assert all(up.YOUTUBE_URL.match(u) for u in ok)
    assert not any(up.YOUTUBE_URL.match(u) for u in bad)


def test_captions_skip_a_description_that_starts_with_chapters(monkeypatch):
    monkeypatch.setattr(up.paths, "projects", lambda: {"p": {"name": "गाना गाड़ी"}})
    ep = SimpleNamespace(spec={"episode": {"title": "Song", "project": "p"}})
    text = {**TEXT, "description": "00:00 Start\n00:20 Verse\n\nThe real pitch. Second line.\n\n#kidssongs"}
    r = up.social(ep, text, None)
    assert "00:00" not in r["instagram"] and "00:00" not in r["x"]
    assert "The real pitch." in r["instagram"] and "The real pitch." in r["x"]
    assert not any(h == "#" for h in r["instagram"].split())   # a channel name without Latin letters gives no "#"


def test_emoji_sequences_count_once():
    assert up.x_length("▶️") == 2           # U+25B6 + VS16
    assert up.x_length("👨‍👩‍👧") == 2           # ZWJ family
    assert up.x_length("a https://x.co/1 b https://x.co/2") == len("a  b ") + 2 * 23
