"""Stamp each got-away piece with its real size, so its empty frame hangs true.

The Ones That Got Away draws an empty frame for each piece at its actual
height and width, all on one scale, so a small Guston hangs small next to a
wall-sized Henry Taylor. Sizes come from each museum's own open catalog:

  MoMA        Artworks.csv            Height (cm), Width (cm)
  the Whitney artworks.csv            "72 × 96 in. (182.9 × 243.8 cm)"
  Tate        artwork_data.csv        height, width in mm
  Cleveland   openaccess API          dimensions.unframed, in meters
  the Met     collection API          measurements "Overall", in cm

The Guggenheim's API carries no sizes, so its pieces get none and sit out
(gotaway.steal only draws pieces that have a size).

Usage (from the repo root):
    python tools/add_gotaway_sizes.py heist/gotaway_pool.json
"""
import csv
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

MOMA = "https://media.githubusercontent.com/media/MuseumofModernArt/collection/main/Artworks.csv"
WHITNEY = "https://raw.githubusercontent.com/whitneymuseum/open-access/main/artworks.csv"
TATE = "https://raw.githubusercontent.com/tategallery/collection/master/artwork_data.csv"
CMA = "https://openaccess-api.clevelandart.org/api/artworks/"
MET = "https://collectionapi.metmuseum.org/public/collection/v1/objects/"
HEAD = {"User-Agent": "the-heist-newsletter/1.0 (https://heist.arugulamotors.com)"}


def rows(url):
    r = requests.get(url, headers=HEAD, timeout=300)
    r.raise_for_status()
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def num(s):
    try:
        v = float(s)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def pair(h, w):
    h, w = num(h), num(w)
    return [round(h, 1), round(w, 1)] if h and w else None


def moma_sizes():
    return {r["ObjectID"]: pair(r.get("Height (cm)"), r.get("Width (cm)")) for r in rows(MOMA)}


CM = re.compile(r"\(([\d.]+)\s*[×x]\s*([\d.]+)(?:\s*[×x]\s*[\d.]+)?\s*cm\)")


def whitney_sizes():
    out = {}
    for r in rows(WHITNEY):
        m = CM.search(r.get("dimensions") or "")
        if m:
            out[r["id"]] = pair(m.group(1), m.group(2))
    return out


def tate_sizes():
    out = {}
    for r in rows(TATE):
        if (r.get("units") or "mm") == "mm":
            p = pair(r.get("height"), r.get("width"))
            out[(r.get("accession_number") or "").lower()] = p and [round(p[0] / 10, 1), round(p[1] / 10, 1)]
    return out


def get_json(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEAD, timeout=40)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except Exception:  # noqa: BLE001
            time.sleep(2 * (i + 1))
    return None


def cma_size(url):
    d = get_json(CMA + url.rstrip("/").rsplit("/", 1)[-1])
    dims = ((d or {}).get("data") or {}).get("dimensions") or {}
    box = dims.get("unframed") or dims.get("overall") or dims.get("framed") or {}
    p = pair(box.get("height"), box.get("width"))
    return p and [round(p[0] * 100, 1), round(p[1] * 100, 1)]


def met_size(url):
    d = get_json(MET + url.rstrip("/").rsplit("/", 1)[-1]) or {}
    for m in d.get("measurements") or []:
        e = m.get("elementMeasurements") or {}
        if e.get("Height") and e.get("Width"):
            return pair(e["Height"], e["Width"])
    return None


def main(path):
    pool = json.loads(open(path).read())
    tables = {"MoMA": moma_sizes(), "the Whitney": whitney_sizes(), "Tate": tate_sizes()}
    key = {
        "MoMA": lambda u: u.rstrip("/").rsplit("/", 1)[-1],
        "the Whitney": lambda u: u.rstrip("/").rsplit("/", 1)[-1],
        "Tate": lambda u: u.rstrip("/").rsplit("-", 1)[-1].lower(),
    }
    live = {"the Cleveland Museum of Art": cma_size, "the Met": met_size}
    for item in pool:
        if item["museum"] in tables:
            item["size"] = tables[item["museum"]].get(key[item["museum"]](item["url"]))
    todo = [i for i in pool if i["museum"] in live]
    with ThreadPoolExecutor(max_workers=8) as ex:
        for item, size in zip(todo, ex.map(lambda i: live[i["museum"]](i["url"]), todo)):
            item["size"] = size
    for item in pool:
        if not item.get("size"):
            item.pop("size", None)
    open(path, "w").write(json.dumps(pool, indent=0, ensure_ascii=False) + "\n")
    have = {}
    for i in pool:
        have.setdefault(i["museum"], [0, 0])[0 if i.get("size") else 1] += 1
    for m, (y, n) in sorted(have.items()):
        print(f"  {m}: {y} sized, {n} without")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "heist/gotaway_pool.json")
