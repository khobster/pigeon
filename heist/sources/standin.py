"""What hangs in the empty frames of The Ones That Got Away.

Each piece the thief couldn't take hangs as an empty frame at its real size,
with something absurd in it instead: a John Margolies roadside giant or a
tall-tale postcard (heist/standin_pool.json, curated by
tools/build_standin_pool.py). Nobody mistakes it for the art; the caption
links to the real thing.
"""
import json
from pathlib import Path

POOL = Path(__file__).resolve().parent.parent / "standin_pool.json"
# Only a couple dozen tall-tale postcards exist against hundreds of roadside
# giants, so a card turns up in about four issues of ten, not at random odds.
TALL_TALE_ODDS = 0.4


def steal(rng, n=3, spares=4, avoid=frozenset()):
    """n stand-ins for the frames, then a few spares in case one won't load,
    skipping anything in avoid (recently hung)."""
    items = [i for i in json.loads(POOL.read_text()) if i["image"] not in avoid]
    tall = [i for i in items if i["kind"] == "tall tale"]
    road = [i for i in items if i["kind"] != "tall tale"]
    picks = [rng.choice(tall)] if tall and rng.random() < TALL_TALE_ODDS else []
    if len(road) < n + spares - len(picks):
        raise RuntimeError("Stand-in pool is nearly empty")
    picks += rng.sample(road, n + spares - len(picks))
    hung = picks[:n]
    rng.shuffle(hung)
    return [dict(i) for i in hung + picks[n:]]
