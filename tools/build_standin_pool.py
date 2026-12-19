"""Curate the stand-ins that hang in the empty frames of The Ones That Got Away.

The thief couldn't take those pieces (still in copyright), so each one hangs
as an empty frame at its real size with something absurd in it instead: a
John Margolies photo of a giant roadside statue or a duck-shaped building
(1970s to 2000s, Library of Congress, no known restrictions), or a 1905 to
1915 tall-tale postcard of a carload of mammoth apples (public domain). No
one mistakes a fiberglass gorilla for a Henry Taylor; the link goes to the
real thing.

loc.gov 403s the GitHub runner, so like the Vault this pool is curated from
a laptop and committed. Re-run to refresh or grow it:

    python tools/build_standin_pool.py heist/standin_pool.json
"""
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from build_loc_pool import AVOID, UA, best_image, wsrv  # noqa: E402
from heist.build_issue import inoffensive, is_color, secular  # noqa: E402

API = "https://www.loc.gov/photos/"
MARGOLIES = "partof:john margolies roadside america photograph archive"
# The giants, the oddly shaped buildings, the big signs: the over-the-top end
# of the archive, not its thousands of plain storefronts and theaters.
# (Plain motel signs, diners and putt-putt holes were too ordinary: the
# frame needs a giant, not a storefront.)
ROADSIDE = [
    "giant", "statue", "dinosaur", "gorilla", "king kong", "elephant", "giraffe",
    "muffler man", "paul bunyan", "lumberjack", "bigfoot", "world's largest", "duck",
    "donut", "coffee pot", "teapot", "hot dog", "milk bottle", "shoe", "chicken",
    "rooster", "cow", "bull", "horse", "bear", "pig", "lobster", "whale", "shark",
    "octopus", "alligator", "frog", "rabbit", "cowboy", "astronaut", "rocket",
    "flying saucer", "pirate", "orange", "peach", "pineapple", "pumpkin", "watermelon",
]
# Tall-tale ("exaggeration") postcards: giant crops on railcars, fish bigger
# than wagons, jackrabbits you ride.
TALL_TALES = ["carload", "car load", "exaggeration", "mistral"]
# A loose search drags in plain postcards ("Tampa Bay Hotel"), so a Library of
# Congress card only counts as a tall tale if its title says so.
TALL = re.compile(r"\bcar ?load\b|exaggerat|effet du mistral", re.I)
# Commons keeps a category of them, many from the Met and the Rijksmuseum.
COMMONS = "https://commons.wikimedia.org/w/api.php"
COMMONS_CATS = ["Category:Exaggeration postcards"]
COMMONS_UA = {"User-Agent": "the-heist-newsletter/1.0 (https://heist.arugulamotors.com)"}
PD_YEAR = 1929
# Roadside kitsch of the period leans on caricature the vault's list doesn't
# cover; none of it goes in a frame.
KITSCH = re.compile(r"\b(indian\w*|chief|wigwam\w*|te?e?pee\w*|tipi|squaw|injun|redskin\w*|brave|"
                    r"mammy|sambo|jemima|pickaninn\w*|plantation|dixie|rebel|geisha|coolie|"
                    r"gun\w*|rifle|pistol|cannon|shoot\w*|hunt\w*|liquor|beer|bar|saloon|"
                    r"tavern|lounge|adult|strip|massage|nude|topless|cigar\w*|tobacco)\b", re.I)
# A search for "shoe" or "horse" also turns up a Payless and the Quarter Horse
# Motel; a plain business only hangs if it's also a giant or a statue.
DULL = re.compile(r"\b(motel|inn|lodge|storefront|store|shop|shoe source|realty|realtor|office|"
                  r"bank|apartments?|plaza|mall|center)\b", re.I)
WONDER = re.compile(r"\b(giant|statue|big|world's largest|huge|shaped|building|house)\b", re.I)
PER_QUERY = 30
PAGES = 4


def search(q, partof=None):
    out = []
    for page in range(1, PAGES + 1):
        params = {"q": q, "fo": "json", "c": 100, "sp": page}
        if partof:
            params["fa"] = partof
        for i in range(4):
            try:
                r = requests.get(API, params=params, headers=UA, timeout=90)
                r.raise_for_status()
                got = r.json().get("results") or []
                break
            except Exception:  # noqa: BLE001
                got = None
                time.sleep(4 * (i + 1))
        if not got:
            break
        out += got
        if len(got) < 100:
            break
    random.Random(q).shuffle(out)
    return out


def year(date):
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", date or "")
    return int(m.group(1)) if m else None


def vet(item, kind):
    title = (item.get("title") or "").strip(" .")
    if not title or not secular(title) or not inoffensive(title):
        return None
    if AVOID.search(title) or KITSCH.search(title):
        return None
    if kind == "roadside" and DULL.search(title) and not WONDER.search(title):
        return None
    image, _ = best_image(item.get("image_url"))
    if not image:
        return None
    # Margolies slides live under /pnp/mrg/, the postcards under /pnp/pcrd/;
    # anything else a search drags in is off the wall.
    if kind == "roadside" and "/pnp/mrg/" not in image:
        return None
    if kind == "tall tale":
        if "/pnp/pcrd/" not in image or not TALL.search(title):
            return None
        y = year(item.get("date"))
        if not y or y > PD_YEAR:
            return None
    try:
        r = requests.get(wsrv(image), headers=UA, timeout=45)
        if not r.headers.get("content-type", "").startswith("image/") or not is_color(r.content):
            return None
    except Exception:  # noqa: BLE001
        return None
    return {"title": title, "date": item.get("date") or "", "image": image,
            "url": item.get("id") or item.get("url") or "https://www.loc.gov", "kind": kind}


def commons_tall_tales():
    """Public-domain exaggeration postcards from Commons, titles tidied."""
    out = []
    for cat in COMMONS_CATS:
        files = requests.get(COMMONS, params={"action": "query", "format": "json", "list": "categorymembers",
                                              "cmtitle": cat, "cmtype": "file", "cmlimit": 500},
                             headers=COMMONS_UA, timeout=60).json()["query"]["categorymembers"]
        for f in files:
            time.sleep(0.5)
            pages = requests.get(COMMONS, params={"action": "query", "format": "json", "titles": f["title"],
                                                  "prop": "imageinfo", "iiprop": "url|extmetadata",
                                                  "iiurlwidth": 1400}, headers=COMMONS_UA, timeout=60).json()
            info = next(iter(pages["query"]["pages"].values())).get("imageinfo", [{}])[0]
            lic = ((info.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value", "")
            if not re.search(r"public domain|\bpd\b|cc0", lic, re.I):
                continue
            title = re.sub(r"\.(jpe?g|png|tiff?)$", "", f["title"][5:], flags=re.I)
            title = re.sub(r"\s*-\s*Exaggeration Postcard.*$|\s+(MET\s+DP\d+|RP-F-[\w-]+|\(\d+\))$", "", title).strip(" -")
            if not secular(title) or not inoffensive(title) or AVOID.search(title) or KITSCH.search(title):
                continue
            out.append({"title": title, "date": "", "image": info.get("thumburl") or info.get("url"),
                        "url": info.get("descriptionurl", ""), "kind": "tall tale"})
    return out


def main(out):
    pool, seen, titles = [], set(), set()
    jobs = [(q, "roadside", MARGOLIES) for q in ROADSIDE] + [(q, "tall tale", None) for q in TALL_TALES]
    for q, kind, partof in jobs:
        added = 0
        results = search(q, partof)
        with ThreadPoolExecutor(max_workers=8) as ex:
            for start in range(0, len(results), 24):
                if added >= PER_QUERY:
                    break
                for got in ex.map(lambda it: vet(it, kind), results[start:start + 24]):
                    # Margolies often shot a place twice; one per title.
                    key = re.sub(r"\W+", " ", got["title"].lower()).strip() if got else None
                    if not got or got["image"] in seen or key in titles or added >= PER_QUERY:
                        continue
                    seen.add(got["image"])
                    titles.add(key)
                    pool.append(got)
                    added += 1
        print(f"  {kind:9} {q:18} +{added}  (pool={len(pool)})")
    commons = [c for c in commons_tall_tales() if c["image"] not in seen]
    print(f"  tall tale commons            +{len(commons)}")
    pool += commons
    pool.sort(key=lambda x: x["image"])
    with open(out, "w") as f:
        json.dump(pool, f, indent=0, ensure_ascii=False)
        f.write("\n")
    kinds = {k: sum(1 for p in pool if p["kind"] == k) for k in ("roadside", "tall tale")}
    print(f"\nwrote {len(pool)} stand-ins {kinds} -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "heist/standin_pool.json")
