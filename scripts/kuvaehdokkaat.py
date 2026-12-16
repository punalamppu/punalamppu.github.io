"""Lataa kuvapankkien (Unsplash, Pexels) ehdokaskuvat esikatseltaviksi data/ehdokkaat-kansioon.
Ehdokkaat luetaan tiedostosta data/ehdokkaat/lista.json: [{"id": "unsplash:XXXX" | "pexels:1234", "page": "..."}]."""
import io, json, os, sys, urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "ehdokkaat")
UA = "Punalamppu/1.0 (harrastussivusto; https://punalamppu.com)"


def url_for(src):
    kind, ident = src.split(":", 1)
    if kind == "unsplash":
        return f"https://unsplash.com/photos/{ident}/download?force=true"
    if kind == "pexels":
        return f"https://images.pexels.com/photos/{ident}/pexels-photo-{ident}.jpeg?auto=compress&cs=tinysrgb&w=2400"
    raise ValueError(src)


def main():
    lst = json.load(open(os.path.join(D, "lista.json"), encoding="utf-8"))
    out = {}
    for it in lst:
        src = it["id"]
        fn = src.replace(":", "-")
        try:
            req = urllib.request.Request(url_for(src), headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=60).read()
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            out[src] = {"w": im.size[0], "h": im.size[1], "page": it.get("page", "")}
            im.thumbnail((640, 640))
            im.save(os.path.join(D, fn + ".jpg"), "JPEG", quality=80)
            print("ok", src, out[src]["w"], out[src]["h"])
        except Exception as e:
            out[src] = {"error": str(e)[:120]}
            print("virhe", src, e)
    json.dump(out, open(os.path.join(D, "tulos.json"), "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
