"""Lataa kuvapankkien (Unsplash, Pexels) ehdokaskuvat esikatseltaviksi data/ehdokkaat-kansioon.
Ehdokkaat luetaan tiedostosta data/ehdokkaat/lista.json: [{"id": "unsplash:XXXX" | "pexels:1234", "page": "..."}]."""
import io, json, os, re, sys, urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "ehdokkaat")
UA = "Punalamppu/1.0 (harrastussivusto; https://punalamppu.com)"


def url_for(src):
    kind, ident = src.split(":", 1)
    if kind == "url":
        return ident
    if kind == "unsplash":
        # kuvasivun og:image osoittaa images.unsplash.com-palvelimelle; pyydetään 2400 px leveä versio
        html_ = urllib.request.urlopen(urllib.request.Request(f"https://unsplash.com/photos/{ident}", headers={"User-Agent": UA}), timeout=40).read().decode("utf-8", "replace")
        m = re.search(r'property="og:image" content="(https://(?:images|plus)\.unsplash\.com/[^"?]+)', html_) or re.search(r'(https://images\.unsplash\.com/photo-[A-Za-z0-9_-]+)', html_)
        if not m:
            raise ValueError("og:image puuttuu")
        return m.group(1) + "?w=2400&q=85&fm=jpg"
    if kind == "pexels":
        return f"https://images.pexels.com/photos/{ident}/pexels-photo-{ident}.jpeg?auto=compress&cs=tinysrgb&w=2400"
    raise ValueError(src)


FREE = re.compile(r"^(CC0|CC[ -]?BY(-SA)?( \d\.\d)?|Public domain|PD\b)", re.I)


def jget(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40).read())


def plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h or "")).strip()


def commons(query, limit, team_tags):
    """Commons-haku: vapaat lisenssit, vaakakuvat, vähintään 1600 px leveät."""
    from urllib.parse import quote
    res = jget("https://commons.wikimedia.org/w/api.php?action=query&list=search&srnamespace=6&srlimit=50&format=json&srsearch=" + quote(query))
    titles = [h["title"] for h in (res.get("query") or {}).get("search") or [] if re.search(r"\.(jpe?g)$", h["title"], re.I)]
    out = []
    for i in range(0, len(titles), 25):
        ii = jget("https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo&iiprop=url|size|extmetadata&iiurlwidth=2400&format=json&titles="
                  + quote("|".join(titles[i:i + 25])))
        for pg in ((ii.get("query") or {}).get("pages") or {}).values():
            info = (pg.get("imageinfo") or [{}])[0]
            em = info.get("extmetadata") or {}
            lic = plain((em.get("LicenseShortName") or {}).get("value"))
            if info.get("width", 0) < 1600 or info.get("width", 0) <= info.get("height", 0) or not FREE.match(lic):
                continue
            out.append({"id": "url:" + (info.get("thumburl") or info["url"]), "key": "c-" + re.sub(r"[^A-Za-z0-9]+", "-", pg["title"][5:60]).strip("-"),
                        "page": info.get("descriptionurl"), "artist": plain((em.get("Artist") or {}).get("value"))[:100], "license": lic,
                        "licurl": plain((em.get("LicenseUrl") or {}).get("value")), "title": pg["title"][5:], "tags": team_tags})
            if len(out) >= limit:
                return out
    return out


def openverse(query, limit, tags):
    """Openverse (WordPress): vapaasti lisensoidut kuvat mm. Flickristä. Vain kaupallisen käytön sallivat lisenssit."""
    from urllib.parse import quote
    res = jget("https://api.openverse.org/v1/images/?page_size=20&license=by,by-sa,cc0,pdm&q=" + quote(query))
    out = []
    for r in res.get("results") or []:
        w, h = r.get("width") or 0, r.get("height") or 0
        if w and (w < 1600 or w <= h):
            continue
        lic = (r.get("license") or "").upper()
        lic = {"CC0": "CC0", "PDM": "Public domain"}.get(lic, f"CC {lic} {r.get('license_version') or ''}".strip())
        out.append({"id": "url:" + r["url"], "key": "o-" + re.sub(r"[^A-Za-z0-9]+", "-", (r.get("title") or r["id"])[:50]).strip("-") + "-" + r["id"][:6],
                    "page": r.get("foreign_landing_url") or "", "artist": (r.get("creator") or "")[:100], "license": lic,
                    "licurl": r.get("license_url") or "", "title": r.get("title") or "", "tags": tags, "provider": r.get("provider")})
        if len(out) >= limit:
            break
    return out


def main():
    lst = json.load(open(os.path.join(D, "lista.json"), encoding="utf-8"))
    exp = []
    for it in lst:
        if "openverse" in it:
            try:
                import time
                time.sleep(4)
                exp += openverse(it["openverse"], it.get("limit", 8), it.get("tags", []))
            except Exception as e:
                print("openverse epäonnistui", it["openverse"], e)
        elif "commons" in it:
            try:
                exp += commons(it["commons"], it.get("limit", 6), it.get("tags", []))
            except Exception as e:
                print("haku epäonnistui", it["commons"], e)
        else:
            exp.append(it)
    lst = exp
    out = json.load(open(os.path.join(D, "tulos.json"))) if os.path.exists(os.path.join(D, "tulos.json")) else {}
    for it in lst:
        src = it["id"]
        fn = it.get("key") or src.replace(":", "-")
        try:
            req = urllib.request.Request(url_for(src), headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=60).read()
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            src = it.get("key") or src
            out[src] = {"w": im.size[0], "h": im.size[1], "page": it.get("page", ""), "artist": it.get("artist", ""), "url": url_for(it["id"]),
                        "license": it.get("license", ""), "licurl": it.get("licurl", ""), "title": it.get("title", ""), "tags": it.get("tags", [])}
            im.thumbnail((640, 640))
            im.save(os.path.join(D, fn + ".jpg"), "JPEG", quality=80)
            print("ok", src, out[src]["w"], out[src]["h"])
        except Exception as e:
            out[src] = {"error": str(e)[:120]}
            print("virhe", src, e)
    json.dump(out, open(os.path.join(D, "tulos.json"), "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
