#!/usr/bin/env python3
"""Punalamppu – hakee NHL:n julkiset tulos- ja tilastotiedot ja rakentaa staattisen sivuston kansioon _site/.

Ajetaan GitHub Actionsissa (.github/workflows/update.yml). Käyttää vain Pythonin vakiokirjastoa.

Ympäristömuuttujat testaukseen:
  KA_FIXTURES=<kansio>  lukee rajapintavastaukset tiedostoista verkon sijaan
  KA_NOW=<ISO-aika>     korvaa nykyhetken (esim. 2026-11-05T04:00:00Z)
"""
import csv
import datetime as dt
import io
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET_XML
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")
HEL = ZoneInfo("Europe/Helsinki")
ET = ZoneInfo("America/New_York")
API = "https://api-web.nhle.com/v1"
STATS = "https://api.nhle.com/stats/rest/en"
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
FIXTURES = os.environ.get("KA_FIXTURES")
FINAL = {"FINAL", "OFF"}
LIVE = {"LIVE", "CRIT"}
NOT_STARTED = {"FUT", "PRE"}

TEAMS = {
    "ANA": ("Anaheim Ducks", "Ducks"), "BOS": ("Boston Bruins", "Bruins"), "BUF": ("Buffalo Sabres", "Sabres"),
    "CAR": ("Carolina Hurricanes", "Hurricanes"), "CBJ": ("Columbus Blue Jackets", "Blue Jackets"),
    "CGY": ("Calgary Flames", "Flames"), "CHI": ("Chicago Blackhawks", "Blackhawks"), "COL": ("Colorado Avalanche", "Avalanche"),
    "DAL": ("Dallas Stars", "Stars"), "DET": ("Detroit Red Wings", "Red Wings"), "EDM": ("Edmonton Oilers", "Oilers"),
    "FLA": ("Florida Panthers", "Panthers"), "LAK": ("Los Angeles Kings", "Kings"), "MIN": ("Minnesota Wild", "Wild"),
    "MTL": ("Montreal Canadiens", "Canadiens"), "NJD": ("New Jersey Devils", "Devils"), "NSH": ("Nashville Predators", "Predators"),
    "NYI": ("New York Islanders", "Islanders"), "NYR": ("New York Rangers", "Rangers"), "OTT": ("Ottawa Senators", "Senators"),
    "PHI": ("Philadelphia Flyers", "Flyers"), "PIT": ("Pittsburgh Penguins", "Penguins"), "SEA": ("Seattle Kraken", "Kraken"),
    "SJS": ("San Jose Sharks", "Sharks"), "STL": ("St. Louis Blues", "Blues"), "TBL": ("Tampa Bay Lightning", "Lightning"),
    "TOR": ("Toronto Maple Leafs", "Maple Leafs"), "UTA": ("Utah Mammoth", "Mammoth"), "VAN": ("Vancouver Canucks", "Canucks"),
    "VGK": ("Vegas Golden Knights", "Golden Knights"), "WPG": ("Winnipeg Jets", "Jets"), "WSH": ("Washington Capitals", "Capitals"),
}
COLORS = {"ANA": "#F47A38", "BOS": "#B8860B", "BUF": "#003087", "CAR": "#CE1126", "CBJ": "#002654", "CGY": "#C8102E", "CHI": "#CF0A2C",
          "COL": "#6F263D", "DAL": "#006847", "DET": "#CE1126", "EDM": "#FF4C00", "FLA": "#C8102E", "LAK": "#3a3a3a", "MIN": "#154734",
          "MTL": "#AF1E2D", "NJD": "#CE1126", "NSH": "#B8860B", "NYI": "#00539B", "NYR": "#0038A8", "OTT": "#C52032", "PHI": "#F74902",
          "PIT": "#9c7c0c", "SEA": "#00837a", "SJS": "#006D75", "STL": "#002F87", "TBL": "#002868", "TOR": "#00205B", "UTA": "#4a8fc4",
          "VAN": "#00205B", "VGK": "#8a7a4f", "WPG": "#041E42", "WSH": "#C8102E"}
# Yhtenäinen kuvakesarja (24x24, viiva = currentColor)
ICONS = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true">'
         '<symbol id="i-search" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></g></symbol>'
         '<symbol id="i-star" viewBox="0 0 24 24"><path fill="currentColor" d="M12 3.2l2.6 5.5 6 .8-4.4 4.1 1.1 5.9L12 16.6l-5.3 2.9 1.1-5.9L3.4 9.5l6-.8z"/></symbol>'
         '<symbol id="i-goalie" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 19V8l3-3h12l3 3v11"/><path d="M3 19h18M7 19v-7h10v7M7 12l-3-3M17 12l3-3"/></g></symbol>'
         '<symbol id="i-pin" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2"><path d="M12 21s-6.5-6.2-6.5-11A6.5 6.5 0 0 1 18.5 10c0 4.8-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/></g></symbol>'
         '<symbol id="i-play" viewBox="0 0 24 24"><path fill="currentColor" d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></symbol>'
         '<symbol id="i-clock" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></g></symbol>'
         '<symbol id="i-chev" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="m9 6 6 6-6 6"/></symbol>'
         '<symbol id="i-cal" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></g></symbol>'
         '<symbol id="i-wa" viewBox="0 0 24 24"><path fill="currentColor" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></symbol><symbol id="i-fb" viewBox="0 0 24 24"><path fill="currentColor" d="M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z"/></symbol><symbol id="i-x" viewBox="0 0 24 24"><path fill="currentColor" d="M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z"/></symbol><symbol id="i-tg" viewBox="0 0 24 24"><path fill="currentColor" d="M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z"/></symbol><symbol id="i-bsky" viewBox="0 0 24 24"><path fill="currentColor" d="M12 10.8c-1.087-2.114-4.046-6.053-6.798-7.995C2.566.944 1.561 1.266.902 1.565.139 1.908 0 3.08 0 3.768c0 .69.378 5.65.624 6.479.815 2.736 3.713 3.66 6.383 3.364.136-.02.275-.039.415-.056-.138.022-.276.04-.415.056-3.912.58-7.387 2.005-2.83 7.078 5.013 5.19 6.87-1.113 7.823-4.308.953 3.195 2.05 9.271 7.733 4.308 4.267-4.308 1.172-6.498-2.74-7.078a8.741 8.741 0 0 1-.415-.056c.14.017.279.036.415.056 2.67.297 5.568-.628 6.383-3.364.246-.828.624-5.79.624-6.478 0-.69-.139-1.861-.902-2.206-.659-.298-1.664-.62-4.3 1.24C16.046 4.748 13.087 8.687 12 10.8Z"/></symbol><symbol id="i-threads" viewBox="0 0 24 24"><path fill="currentColor" d="M12.186 24h-.007c-3.581-.024-6.334-1.205-8.184-3.509C2.35 18.44 1.5 15.586 1.472 12.01v-.017c.03-3.579.879-6.43 2.525-8.482C5.845 1.205 8.6.024 12.18 0h.014c2.746.02 5.043.725 6.826 2.098 1.677 1.29 2.858 3.13 3.509 5.467l-2.04.569c-1.104-3.96-3.898-5.984-8.304-6.015-2.91.022-5.11.936-6.54 2.717C4.307 6.504 3.616 8.914 3.589 12c.027 3.086.718 5.496 2.057 7.164 1.43 1.783 3.631 2.698 6.54 2.717 2.623-.02 4.358-.631 5.8-2.045 1.647-1.613 1.618-3.593 1.09-4.798-.31-.71-.873-1.3-1.634-1.75-.192 1.352-.622 2.446-1.284 3.272-.886 1.102-2.14 1.704-3.73 1.79-1.202.065-2.361-.218-3.259-.801-1.063-.689-1.685-1.74-1.752-2.964-.065-1.19.408-2.285 1.33-3.082.88-.76 2.119-1.207 3.583-1.291a13.853 13.853 0 0 1 3.02.142c-.126-.742-.375-1.332-.75-1.757-.513-.586-1.308-.883-2.359-.89h-.029c-.844 0-1.992.232-2.721 1.32L7.734 7.847c.98-1.454 2.568-2.256 4.478-2.256h.044c3.194.02 5.097 1.975 5.287 5.388.108.046.216.094.321.142 1.49.7 2.58 1.761 3.154 3.07.797 1.82.871 4.79-1.548 7.158-1.85 1.81-4.094 2.628-7.277 2.65Zm1.003-11.69c-.242 0-.487.007-.739.021-1.836.103-2.98.946-2.916 2.143.067 1.256 1.452 1.839 2.784 1.767 1.224-.065 2.818-.543 3.086-3.71a10.5 10.5 0 0 0-2.215-.221z"/></symbol><symbol id="i-google" viewBox="0 0 24 24"><path fill="currentColor" d="M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 16.133 0 12.48 0 5.867 0 .307 5.387.307 12s5.56 12 12.173 12c3.573 0 6.267-1.173 8.373-3.36 2.16-2.16 2.84-5.213 2.84-7.667 0-.76-.053-1.467-.173-2.053H12.48z"/></symbol><symbol id="i-rss" viewBox="0 0 24 24"><path fill="currentColor" d="M19.199 24C19.199 13.467 10.533 4.8 0 4.8V0c13.165 0 24 10.835 24 24h-4.801zM3.291 17.415c1.814 0 3.293 1.479 3.293 3.295 0 1.813-1.485 3.29-3.301 3.29C1.47 24 0 22.526 0 20.71s1.475-3.294 3.291-3.295zM15.909 24h-4.665c0-6.169-5.075-11.245-11.244-11.245V8.09c8.727 0 15.909 7.184 15.909 15.91z"/></symbol><symbol id="i-link" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2"/></g></symbol><symbol id="i-share" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3.5M7.5 8 12 3.5 16.5 8"/><path d="M5 12v6.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V12"/></g></symbol><symbol id="i-check" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" d="m5 12.5 4.5 4.5L19 7.5"/></symbol><symbol id="i-menu" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" d="M4 7h16M4 12h16M4 17h16"/></symbol><symbol id="i-close" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" d="M6 6l12 12M18 6 6 18"/></symbol><symbol id="i-score" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M12 5v14M7 10v4M17 10h-2.5v4H17"/></g></symbol><symbol id="i-news" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M5 4h11v16H6a2 2 0 0 1-2-2V5a1 1 0 0 1 1-1z"/><path d="M16 8h3a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2h-2M7.5 8h5M7.5 12h5M7.5 16h3"/></g></symbol><symbol id="i-table" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16M8 4v16"/></g></symbol><symbol id="i-trophy" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4v1.5A3.5 3.5 0 0 0 7.5 11M17 6h3v1.5a3.5 3.5 0 0 1-3.5 3.5M12 14v3M8.5 20h7l-1-3h-5z"/></g></symbol><symbol id="i-tv" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><rect x="3" y="6" width="18" height="12" rx="2"/><path d="M8 21h8M9 3l3 3 3-3"/></g></symbol><symbol id="i-shield" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M12 3 4.5 6v5.5c0 4.6 3.2 8.2 7.5 9.5 4.3-1.3 7.5-4.9 7.5-9.5V6z"/></symbol><symbol id="i-archive" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/></g></symbol><symbol id="i-flagfi" viewBox="0 0 24 24"><rect x="2" y="5" width="20" height="14" rx="2" fill="#fff"/><path fill="#1f4fbf" d="M7.5 5h3.5v14H7.5zM2 10.25h20v3.5H2z"/></symbol><symbol id="i-chart" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M4 19h16M6 16l4-5 3 3 5-7"/></symbol></svg>')


def ic(name, cls="ic"):
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


FLAG = '<span class="flag" aria-hidden="true"></span>'


def tbadge(a, cls="badge"):
    if not a:
        return f'<span class="{cls}" style="background:#2a3646" title="Ei NHL-joukkuetta">–</span>'
    return f'<span class="{cls}" style="background:{COLORS.get(a, "#445")}" title="{esc(TEAMS.get(a, (a,))[0])}">{esc(a)}</span>'


NAV = [("/", "Tulokset"), ("/otteluohjelma/", "Ohjelma"), ("/suomalaiset/", "Suomalaiset"), ("/uutiset/", "Uutiset"), ("/nhl-tv/", "TV-lähetykset"), ("/nhl-tapahtumat/", "Tapahtumat"),
       ("/pisteporssi/", "Pistepörssi"), ("/sarjataulukko/", "Sarjataulukko"), ("/joukkueet/", "Joukkueet"), ("/tulokset/", "Arkisto")]


def site_header(path=""):
    def on(h):
        return h == path or (h != "/" and path.startswith(h)) or (h == "/ottelut/" and path.startswith("/ottelut/"))
    nav = "".join(f'<a href="{h}"{" class=on" if on(h) else ""}>{FLAG if h == "/suomalaiset/" else ""}{t}</a>' for h, t in NAV)
    return (ICONS + '<header class="top"><a class="brand" href="/" aria-label="Punalamppu – etusivu"><img src="/logo-mark.svg" alt="" width="42" height="42"><span>PUNALAMPPU</span></a>'
            f'<form class="q" action="/" method="get" role="search">{ic("search")}<input type="search" name="q" placeholder="Hae pelaajaa tai joukkuetta" aria-label="Hae pelaajaa tai joukkuetta"></form>'
            + '<div class="hdr-btns"><button type="button" class="menubtn" data-menu aria-haspopup="dialog" aria-controls="mmenu" title="Kaikki sivut">' + ic("menu") + '<span>Valikko</span></button><button type="button" class="themebtn" onclick="plTheme()" aria-label="Vaihda vaalea tai tumma teema" title="Vaalea / tumma"><svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/></svg><svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg></button><script>function plTheme(){var r=document.documentElement,n=r.getAttribute("data-theme")==="light"?"dark":"light";r.setAttribute("data-theme",n);try{localStorage.setItem("pl-theme",n)}catch(e){}var m=document.querySelector("meta[name=theme-color]");if(m)m.content=n==="light"?"#F2F6F9":"#07090C"}</script></div></header>'
            f'<nav class="pills" aria-label="Päävalikko">{nav}</nav>')


def boxify(html):
    """Jakaa artikkelin <h2>-otsikoiden kohdalta korttiosioiksi."""
    m = re.match(r"(?s)^\s*<article>(.*)</article>\s*$", html)
    inner = m.group(1) if m else html
    parts = re.split(r"(?=<h2[ >])", inner)
    out = parts[0]
    parts = [re.sub(r"(?s)(?<!<div class='tw'>)(<table class='t'>.*?</table>)", r"<div class='tw'>\1</div>", x) for x in parts]
    secs = parts[1:]
    if "<!--fold-->" in inner and len(secs) >= 3:
        # mobiiliystävällinen rakenne: kaksi ensimmäistä osiota auki, loput taitettuina + pikalinkit
        toc, used = [], set()
        for i, prt in enumerate(secs):
            mm = re.match(r"(?s)<h2([^>]*)>(.*?)</h2>(.*)$", prt)
            if not mm:
                out += f'<section class="box">{prt}</section>'
                continue
            attrs, title, rest = mm.groups()
            txt = re.sub(r"<[^>]+>", "", title).strip()
            idm = re.search(r"id=['\"]([^'\"]+)['\"]", attrs)
            sid = idm.group(1) if idm else "o-" + slugify(txt)[:40]
            while sid in used:
                sid += "-2"
            used.add(sid)
            toc.append(f"<a href='#{sid}'>{esc(txt)}</a>")
            out += (f"<details class='box fold' id='{sid}'{' open' if i < 2 else ''}><summary><h2>{title}</h2>"
                    "<svg class='fchev' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M6 9l6 6 6-6'/></svg>"
                    f"</summary><div class='fb'>{rest}</div></details>")
        out = out.replace("<details class='box fold'", "<nav class='toc' aria-label='Tällä sivulla'>" + "".join(toc) + "</nav><details class='box fold'", 1)
        out += FOLD_JS
    else:
        for prt in secs:
            out += f'<section class="box">{prt}</section>'
    return f"<article>{out}</article>" if m else out


FOLD_JS = ("<script>(function(){function o(h){var e=h&&document.getElementById(decodeURIComponent(h.slice(1)));if(!e)return;var d=e.closest('details');if(d)d.open=true}"
           "if(matchMedia('(min-width:900px)').matches)document.querySelectorAll('details.fold').forEach(function(d){d.open=true});"
           "o(location.hash);addEventListener('hashchange',function(){o(location.hash)});"
           "document.querySelectorAll('.toc a,a[href^=\"#\"]').forEach(function(a){a.addEventListener('click',function(){o(a.getAttribute('href'))})})})()</script>")


ALIAS = {"LA": "LAK", "TB": "TBL", "NJ": "NJD", "SJ": "SJS", "UTAH": "UTA"}
CONF = {"Eastern": "Itä", "Western": "Länsi", "E": "Itä", "W": "Länsi"}
DIV_ORDER = ["Atlantic", "Metropolitan", "Central", "Pacific"]


# ---------------------------------------------------------------- apurit
def log(*a):
    print("[build]", *a, file=sys.stderr)


def L(v):
    """NHL-rajapinta palauttaa monet tekstit muodossa {"default": "..."}."""
    if isinstance(v, dict):
        return v.get("default") or next(iter(v.values()), None)
    return v


def team(v):
    t = (L(v) or "").upper()
    return ALIAS.get(t, t)


def fixture_path(url):
    name = re.sub(r"[^A-Za-z0-9]+", "_", url.split("://", 1)[-1]).strip("_")
    return os.path.join(FIXTURES, name[:180] + ".json")


def get(url, required=False):
    if FIXTURES:
        p = fixture_path(url)
        if os.path.exists(p):
            return json.load(open(p, encoding="utf-8"))
        log("fixture puuttuu:", url)
        if required:
            raise RuntimeError("fixture puuttuu: " + url)
        return None
    req = urllib.request.Request(url, headers={"User-Agent": CFG["userAgent"], "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            log("HTTP", e.code, url)
        except Exception as e:  # verkkovirhe
            log("virhe", type(e).__name__, url)
        time.sleep(2 ** attempt)
    if required:
        raise RuntimeError("haku epäonnistui: " + url)
    return None


def get_text(url, ext=".xml"):
    if FIXTURES:
        p = fixture_path(url)[:-5] + ext
        return open(p, encoding="utf-8").read() if os.path.exists(p) else None
    req = urllib.request.Request(url, headers={"User-Agent": CFG["userAgent"]})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")
    except Exception as e:
        log("virhe", type(e).__name__, url)
        return None


NICK = {v[1].lower(): k for k, v in TEAMS.items()}
NICK.update({"utah": "UTA", "canadiens": "MTL", "golden knights": "VGK", "maple leafs": "TOR", "blue jackets": "CBJ", "red wings": "DET"})
MONTHS_EN = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                             "september", "october", "november", "december"])}


def fetch_videos():
    """NHL:n virallisen YouTube-kanavan syötteestä ottelukoosteiden video-id:t.
    Otsikkomuoto: "NHL Highlights | Sharks vs. Kings | November 04, 2026". Tallennetaan data/videos.json."""
    path = os.path.join(DATA, "videos.json")
    known = load_json(path, {})
    cid = CFG.get("youtubeChannelId")
    if not cid:
        return known
    xml = get_text(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
    if not xml:
        return known
    try:
        root = ET_XML.fromstring(xml)
    except ET_XML.ParseError:
        return known
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    pat = re.compile(r"NHL Highlights\s*\|\s*(.+?)\s+(?:vs\.?|at|@)\s+(.+?)\s*\|\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", re.I)
    changed = False
    for e in root.findall("a:entry", ns):
        title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
        vid = e.findtext("yt:videoId", default="", namespaces=ns)
        m = pat.search(title)
        if not (m and vid):
            continue
        a, h = NICK.get(m.group(1).strip().lower()), NICK.get(m.group(2).strip().lower())
        mon = MONTHS_EN.get(m.group(3).lower())
        if not (a and h and mon):
            continue
        key = f"{m.group(5)}-{mon:02d}-{int(m.group(4)):02d}|{a}|{h}"
        if known.get(key) != vid:
            known[key] = vid
            changed = True
    if changed:
        known = dict(sorted(known.items())[-600:])
        save_json(path, known)
    return known


def now_utc():
    if os.environ.get("KA_NOW"):
        return dt.datetime.fromisoformat(os.environ["KA_NOW"].replace("Z", "+00:00"))
    return dt.datetime.now(dt.timezone.utc)


def season_id(d):
    y = d.year if d.month >= 7 else d.year - 1
    return f"{y}{y + 1}"


def load_json(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def save_json(path, obj, pretty=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1 if pretty else None, separators=None if pretty else (",", ":"))


FI_NAMES = {}  # NHL:n englanninkielinen nimi -> suomenkielinen kirjoitusasu (rajapinnan "fi"-kenttä)


def fi_translit(s):
    """NHL:n fi-kentän sh/zh-tyyliset translitteroinnit suomalaiseen asuun (Kotshetkov -> Kotšetkov)."""
    for a, b in (("Tsh", "Tš"), ("tsh", "tš"), ("Sh", "Š"), ("sh", "š"), ("Zh", "Ž"), ("zh", "ž")):
        s = s.replace(a, b)
    return s


def full_name(p):
    fn, ln = L(p.get("firstName")), L(p.get("lastName"))
    if fn and ln:
        fo, lo = p.get("firstName"), p.get("lastName")
        ffi = fo.get("fi") if isinstance(fo, dict) else None
        lfi = lo.get("fi") if isinstance(lo, dict) else None
        if (ffi and ffi != fn) or (lfi and lfi != ln):
            fi = fi_translit(f"{ffi or fn} {lfi or ln}")
            FI_NAMES[fixname_base(f"{fn} {ln}")] = fi
            return fi
        return f"{fn} {ln}"
    return L(p.get("name")) or L(p.get("skaterFullName")) or L(p.get("goalieFullName")) or ""


def slugify(s):
    s = s.lower()
    for a, b in (("ä", "a"), ("ö", "o"), ("å", "a"), ("é", "e"), ("ü", "u")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def fi_time(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(HEL)
    return t.strftime("%H.%M")


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


# ---------------------------------------------------------------- tiedot
def stats_rows(kind, report, sid):
    q = urllib.parse.quote(f"gameTypeId=2 and seasonId={sid}")
    url = f"{STATS}/{kind}/{report}?isAggregate=false&isGame=false&limit=-1&cayenneExp={q}"
    d = get(url)
    return (d or {}).get("data") or []


def last_team(abbrs):
    parts = [p.strip() for p in str(abbrs or "").split(",") if p.strip()]
    return team(parts[-1]) if parts else ""


NAMES = {}  # playerId -> koko nimi (tilastopalvelusta)
FIN_IDS = set()
FINN_PID = {}  # nimi -> playerId
PROFILES = {}  # playerId -> profiili
NAME_FIX = CFG.get("nameFixes") or {}


def fixname_base(n):
    for a, b in NAME_FIX.items():
        n = re.sub(r"\b" + re.escape(a) + r"\b", b, n)
    return n


def fixname(n):
    """NHL:n tilastopalvelu palauttaa nimet ilman ääkkösiä (Teravainen) – korjataan config.json:n nameFixes-listalla.
    Venäläiset ym. nimet kirjoitetaan suomalaisittain (FI_NAMES)."""
    if not n:
        return n
    if n in FI_NAMES:
        return FI_NAMES[n]
    if fixname_base(n) in FI_NAMES:
        return FI_NAMES[fixname_base(n)]
    for a, b in NAME_FIX.items():
        n = re.sub(r"\b" + re.escape(a) + r"\b", b, n)
    return n


def pname(obj):
    n = NAMES.get(obj.get("playerId"))
    return fixname(n) if n else fixname(full_name(obj))


def merge_rows(rows, sum_keys):
    """isAggregate=false voi palauttaa pelaajalle useamman rivin (seurasiirto) – yhdistetään playerId:n mukaan."""
    out = {}
    for r in rows:
        pid = r.get("playerId")
        if pid not in out:
            out[pid] = dict(r)
            out[pid]["_teams"] = [r.get("teamAbbrevs") or r.get("teamAbbrev") or ""]
            continue
        o = out[pid]
        for k in sum_keys:
            o[k] = (o.get(k) or 0) + (r.get(k) or 0)
        o["_teams"].append(r.get("teamAbbrevs") or r.get("teamAbbrev") or "")
        if (r.get("gamesPlayed") or 0) > (o.get("_maxgp") or 0):
            o["_maxgp"] = r.get("gamesPlayed") or 0
            for k in ("savePct", "goalsAgainstAverage"):
                if k in r:
                    o[k] = r[k]
    return list(out.values())


def leader_teams():
    """Varalähde pelaajan nykyiselle joukkueelle: NHL:n pörssilistat sisältävät teamAbbrev-kentän."""
    m = {}
    for path, cats in (("skater-stats-leaders", "points"), ("goalie-stats-leaders", "wins")):
        d = get(f"{API}/{path}/current?categories={cats}&limit=-1") or {}
        for p in d.get(cats) or []:
            if p.get("id") and p.get("teamAbbrev"):
                m[p["id"]] = team(p["teamAbbrev"])
    return m


def fetch_players(sid):
    """Kenttäpelaajat, maalivahdit ja suomalaiset NHL:n tilastopalvelusta."""
    sk = merge_rows(stats_rows("skater", "summary", sid), ("gamesPlayed", "goals", "assists", "points"))
    gk = merge_rows(stats_rows("goalie", "summary", sid), ("gamesPlayed", "wins", "losses", "otLosses", "shutouts"))
    skb = {r.get("playerId"): r for r in stats_rows("skater", "bios", sid)}
    gkb = {r.get("playerId"): r for r in stats_rows("goalie", "bios", sid)}
    lt = None

    def team_of(r, bio):
        nonlocal lt
        t = team((bio or {}).get("currentTeamAbbrev")) if (bio or {}).get("currentTeamAbbrev") else ""
        if not t:
            t = last_team(",".join(x for x in r.get("_teams", []) if x))
        if not t:
            if lt is None:
                lt = leader_teams()
            t = lt.get(r.get("playerId"), "")
        return t

    def is_fin(bio):
        return bool(bio) and ("FIN" in (bio.get("nationalityCode"), bio.get("birthCountryCode")))

    skaters, finns, fin_ids = [], [], set()
    for r in sk:
        pid = r.get("playerId")
        name = fixname(r.get("skaterFullName") or full_name(r))
        NAMES[pid] = name
        t = team_of(r, skb.get(pid))
        row = [name, t, r.get("gamesPlayed") or 0, r.get("goals") or 0, r.get("assists") or 0, r.get("points") or 0]
        skaters.append(row)
        if is_fin(skb.get(pid)):
            fin_ids.add(pid)
            FINN_PID[name] = pid
            pos = "P" if (r.get("positionCode") or skb[pid].get("positionCode")) == "D" else "H"
            finns.append([name, t, pos] + row[2:] + [slugify(name)])
    skaters.sort(key=lambda x: (-x[5], -x[3], x[2]))
    finns.sort(key=lambda x: (-(x[6] or 0), -(x[4] or 0)))

    goalies, fgk = [], []
    for r in gk:
        pid = r.get("playerId")
        name = fixname(r.get("goalieFullName") or full_name(r))
        NAMES[pid] = name
        t = team_of(r, gkb.get(pid))
        sv = r.get("savePct")
        gaa = r.get("goalsAgainstAverage")
        svs = f"{sv:.3f}".lstrip("0") if isinstance(sv, (int, float)) else "–"
        gaas = f"{gaa:.2f}" if isinstance(gaa, (int, float)) else "–"
        row = [name, t, r.get("gamesPlayed") or 0, r.get("wins") or 0, r.get("losses") or 0, r.get("otLosses") or 0, svs, gaas, r.get("shutouts") or 0]
        goalies.append(row)
        if is_fin(gkb.get(pid)):
            fin_ids.add(pid)
            FINN_PID[name] = pid
            fgk.append(row[:8] + [slugify(name)])
    goalies.sort(key=lambda x: -x[2])
    FIN_IDS.update(fin_ids)
    return skaters[:100], goalies, finns, fgk, fin_ids


def fetch_roster_finns(today):
    """Kaikki NHL-kokoonpanoissa olevat suomalaiset (myös loukkaantuneet ja ne, jotka eivät ole vielä pelanneet).
    Kokoonpanot haetaan kerran päivässä ja tallennetaan data/rosters.json."""
    path = os.path.join(DATA, "rosters.json")
    cache = load_json(path, {})
    if cache.get("date") != today.isoformat() or not cache.get("players") or "allIds" not in cache or "fiNames" not in cache:
        players, all_ids, failed = [], [], 0
        for abbr in TEAMS:
            d = get(f"{API}/roster/{abbr}/current") or {}
            if not d:
                failed += 1
            for grp, pos in (("forwards", "H"), ("defensemen", "P"), ("goalies", "MV")):
                for p in d.get(grp) or []:
                    if p.get("id"):
                        all_ids.append(p["id"])
                        full_name(p)  # kerää suomenkieliset kirjoitusasut
                    if (p.get("birthCountry") or "").upper() != "FIN":
                        continue
                    players.append({"id": p.get("id"), "name": fixname(full_name(p)), "team": abbr, "pos": pos})
        if players and not failed:
            cache = {"date": today.isoformat(), "players": players, "allIds": sorted(set(all_ids)), "fiNames": dict(sorted(FI_NAMES.items()))}
            save_json(path, cache)
    ROSTER_IDS.clear()
    ROSTER_IDS.update(cache.get("allIds") or [])
    return cache.get("players") or []


ROSTER_IDS = set()
try:  # edellisen ajon suomenkieliset nimet käyttöön heti alussa
    FI_NAMES.update(json.load(open(os.path.join(DATA, "rosters.json"), encoding="utf-8")).get("fiNames") or {})
except Exception:
    pass


def fetch_profiles(pids, today, gps=None):
    """Pelaajien taustatiedot ja uratilastot (/v1/player/<id>/landing), päivitetään kerran päivässä."""
    out = {}
    pdir = os.path.join(DATA, "players")
    os.makedirs(pdir, exist_ok=True)
    for pid in pids:
        if not pid:
            continue
        path = os.path.join(pdir, f"{pid}.json")
        pr = load_json(path, {})
        if pr.get("_fetched") != today.isoformat() or "preNhl" not in pr:
            d = get(f"{API}/player/{pid}/landing")
            if d:
                keep = {k: d.get(k) for k in ("playerId", "firstName", "lastName", "currentTeamAbbrev", "position", "sweaterNumber",
                                               "birthDate", "birthCity", "birthStateProvince", "birthCountry", "heightInCentimeters",
                                               "weightInKilograms", "shootsCatches", "draftDetails", "featuredStats", "careerTotals",
                                               "last5Games", "isActive")}
                keep["seasonTotals"] = [x for x in (d.get("seasonTotals") or []) if x.get("leagueAbbrev") == "NHL"]
                keep["preNhl"] = [{"s": x.get("season"), "lg": x.get("leagueAbbrev"), "team": L(x.get("teamName")) or "",
                                   "gp": x.get("gamesPlayed") or 0, "g": x.get("goals"), "a": x.get("assists"), "p": x.get("points"),
                                   "sv": x.get("savePctg")}
                                  for x in (d.get("seasonTotals") or [])
                                  if x.get("leagueAbbrev") not in ("NHL", None) and x.get("gameTypeId") == 2
                                  and not re.search(r"Finland|Suomi", L(x.get("teamName")) or "")]
                keep["_fetched"] = today.isoformat()
                for k in ("gameLog", "_glFetched"):
                    if pr.get(k) is not None:
                        keep[k] = pr[k]
                pr = keep
                save_json(path, pr)
        # kauden ottelupöytäkirja kaavioita varten: haetaan, kun pelattujen otteluiden määrä muuttuu
        want = (gps or {}).get(pid)
        if pr and want is not None and want > 0 and len(pr.get("gameLog") or []) != want and pr.get("_glFetched") != f"{today}:{want}":
            d = get(f"{API}/player/{pid}/game-log/now")
            if d and isinstance(d.get("gameLog"), list) and d.get("gameTypeId", 2) == 2:
                gl = []
                for x in d["gameLog"]:
                    if "savePctg" in x or "shotsAgainst" in x:
                        gl.append([x.get("gameDate"), x.get("opponentAbbrev"), x.get("decision") or "", x.get("shotsAgainst") or 0, x.get("goalsAgainst") or 0])
                    else:
                        gl.append([x.get("gameDate"), x.get("opponentAbbrev"), x.get("goals") or 0, x.get("assists") or 0, x.get("plusMinus") or 0])
                gl.sort(key=lambda r: r[0] or "")
                pr["gameLog"] = gl
                pr["_glFetched"] = f"{today}:{want}"
                save_json(path, pr)
        if pr:
            out[pid] = pr
    return out


# ---------------------------------------------------------------- MoneyPuck (edistyneet tilastot)
# MoneyPuck.com: "free to use for non-commercial purposes" kun MoneyPuck.com mainitaan lähteenä.
# Käytetään vain datasivulla (moneypuck.com/data.htm) listattuja valmiita CSV-tiedostoja,
# haetaan enintään kahdesti vuorokaudessa ja tallennetaan vain suomalaisten rivit.
MP = {}
MP_URL = "https://moneypuck.com/moneypuck/playerData/seasonSummary/{y}/regular/{kind}.csv"


def _f(row, *keys):
    for k in keys:
        v = row.get(k)
        if v not in (None, ""):
            try:
                return float(v)
            except ValueError:
                pass
    return None


def fetch_moneypuck(sid, pids, now):
    path = os.path.join(DATA, "moneypuck.json")
    cache = load_json(path, {})
    try:
        age = (now - dt.datetime.fromisoformat(cache.get("_fetched"))).total_seconds() / 3600
    except Exception:
        age = 1e9
    want = {str(p) for p in pids if p}
    if age < 12 and cache.get("season") == sid and want <= set(cache.get("skaters", {})) | set(cache.get("goalies", {})) | set(cache.get("_missing", [])):
        return cache
    y = str(sid)[:4]
    out = {"season": sid, "_fetched": now.isoformat(timespec="minutes"), "skaters": {}, "goalies": {}}
    for kind in ("skaters", "goalies"):
        txt = get_text(MP_URL.format(y=y, kind=kind), ext=".csv")
        if not txt:
            log("MoneyPuck: ei dataa", kind)
            if cache.get("season") == sid:
                out[kind] = cache.get(kind, {})
            continue
        for row in csv.DictReader(io.StringIO(txt)):
            pid = (row.get("playerId") or "").strip()
            if pid not in want:
                continue
            sit = row.get("situation")
            if sit not in ("all", "5on5", "5on4"):
                continue
            d = out[kind].setdefault(pid, {})
            if kind == "skaters":
                d[sit] = {"gp": _f(row, "games_played"), "toi": _f(row, "icetime"),
                          "xg": _f(row, "I_F_xGoals"), "g": _f(row, "I_F_goals"),
                          "oxf": _f(row, "OnIce_F_xGoals"), "oxa": _f(row, "OnIce_A_xGoals"),
                          "oxp": _f(row, "onIce_xGoalsPercentage")}
            else:
                d[sit] = {"gp": _f(row, "games_played"), "xga": _f(row, "xGoals"), "ga": _f(row, "goals"), "sog": _f(row, "ongoal")}
    out["_missing"] = sorted(want - set(out["skaters"]) - set(out["goalies"]))
    log("MoneyPuck:", len(out["skaters"]), "kenttäpelaajaa,", len(out["goalies"]), "maalivahtia")
    save_json(path, out)
    return out


def fi_num(v, d=1, sign=False):
    if v is None:
        return "–"
    s = f"{v:+.{d}f}" if sign else f"{v:.{d}f}"
    return s.replace(".", ",").replace("-", "−")


def mp_block(name, pid, is_goalie, data):
    if not pid:
        return ""
    src = ("<p class='mute'>Data: <a href='https://moneypuck.com/' rel='noopener'>MoneyPuck.com</a> "
           "(edistyneet tilastot, runkosarja). Maaliodottama (xG) kertoo, montako maalia laukausten paikkojen ja tyypin perusteella "
           "olisi keskimäärin odottanut syntyvän.</p>")
    if is_goalie:
        a = (MP.get("goalies", {}).get(str(pid)) or {}).get("all")
        if not a or a.get("xga") is None or a.get("ga") is None:
            return ""
        gsax = a["xga"] - a["ga"]
        allg = sorted(((v.get("all") or {}).get("xga", 0) - (v.get("all") or {}).get("ga", 0), k) for k, v in MP.get("goalies", {}).items()
                      if (v.get("all") or {}).get("xga") is not None)
        rank = next((i + 1 for i, (_, k) in enumerate(sorted(allg, reverse=True)) if k == str(pid)), None)
        word = "enemmän" if gsax >= 0 else "vähemmän"
        rows = [("Odotetut päästetyt maalit (xGA)", fi_num(a["xga"])), ("Päästetyt maalit", fi_num(a["ga"], 0)),
                ("Torjutut maalit yli odotetun (GSAx)", f"<b>{fi_num(gsax, 1, True)}</b>")]
        if rank and len(allg) > 1:
            rows.append(("Sija suomalaisten maalivahtien GSAx-vertailussa", f"{rank}./{len(allg)}"))
        lead = f"<p>{esc(name)} on torjunut tällä kaudella {fi_num(abs(gsax))} maalia {word} kuin laukausten laatu olisi antanut odottaa.</p>"
    else:
        m = MP.get("skaters", {}).get(str(pid)) or {}
        a, ev, pp = m.get("all"), m.get("5on5") or {}, m.get("5on4") or {}
        if not a or a.get("xg") is None:
            return ""
        diff = (a.get("g") or 0) - a["xg"]
        allx = sorted((((v.get("all") or {}).get("xg") or 0), k) for k, v in MP.get("skaters", {}).items())
        rank = next((i + 1 for i, (_, k) in enumerate(sorted(allx, reverse=True)) if k == str(pid)), None)
        oxp = ev.get("oxp")
        if oxp is None and ev.get("oxf") is not None and (ev.get("oxf") or 0) + (ev.get("oxa") or 0) > 0:
            oxp = ev["oxf"] / (ev["oxf"] + ev["oxa"])
        rows = [("Maaliodottama (xG), kaikki tilanteet", f"<b>{fi_num(a['xg'])}</b>"), ("Toteutuneet maalit", fi_num(a.get("g"), 0)),
                ("Maalit yli/alle odotetun", fi_num(diff, 1, True)),
                ("xG tasakentällisin (5v5)", fi_num(ev.get("xg"))), ("xG ylivoimalla (5v4)", fi_num(pp.get("xg")))]
        if oxp is not None:
            rows.append(("Joukkueen xG-osuus pelaajan ollessa kentällä (5v5)", fi_num(oxp * 100) + " %"))
        if rank and len(allx) > 1:
            rows.append(("Sija suomalaisten xG-vertailussa", f"{rank}./{len(allx)}"))
        lead = (f"<p>{esc(name)} on tehnyt {fi_num(a.get('g'), 0)} maalia, kun maaliodottama on {fi_num(a['xg'])}. "
                + ("Hän on siis viimeistellyt odotettua paremmin.</p>" if diff > 0.5 else "Hän on siis tehnyt odotettua vähemmän maaleja.</p>" if diff < -0.5 else "Maalit vastaavat siis odotettua.</p>"))
    return ("<h2>Edistyneet tilastot</h2>" + lead + "<table class='t'>" + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows)
            + "</table>" + src)


def fetch_standings():
    d = get(f"{API}/standings/now") or {}
    divs = {}
    for r in d.get("standings") or []:
        dn = L(r.get("divisionName")) or "?"
        divs.setdefault(dn, {"name": dn, "conf": CONF.get(L(r.get("conferenceName")) or "", "?"), "teams": []})
        divs[dn]["teams"].append([team(r.get("teamAbbrev")), r.get("gamesPlayed", 0), r.get("wins", 0), r.get("losses", 0),
                                  r.get("otLosses", 0), r.get("points", 0), r.get("goalFor", 0), r.get("goalAgainst", 0)])
    return [divs[k] for k in DIV_ORDER if k in divs] + [v for k, v in divs.items() if k not in DIV_ORDER]


def fetch_teams(now):
    """Joukkueiden kauden otteluohjelma ja pelaajatilastot (NHL:n julkinen rajapinta). Haetaan enintään 4 tunnin välein."""
    path = os.path.join(DATA, "teams.json")
    cache = load_json(path, {})
    try:
        age = (now - dt.datetime.fromisoformat(cache.get("_fetched"))).total_seconds() / 3600
    except Exception:
        age = 1e9
    if age < 4 and len(cache.get("teams") or {}) >= 30:
        return cache
    out = {"_fetched": now.isoformat(timespec="minutes"), "teams": {}}
    old = cache.get("teams") or {}
    for a in TEAMS:
        sch = get(f"{API}/club-schedule-season/{a}/now")
        st = get(f"{API}/club-stats/{a}/now")
        if not sch and not st:
            if a in old:
                out["teams"][a] = old[a]
            continue
        games = []
        for g in (sch or {}).get("games") or []:
            if g.get("gameType") != 2:
                continue
            at, ht = g.get("awayTeam") or {}, g.get("homeTeam") or {}
            games.append({"id": g.get("id"), "date": g.get("gameDate"), "start": g.get("startTimeUTC"),
                          "away": team(at.get("abbrev")), "home": team(ht.get("abbrev")), "state": g.get("gameState"),
                          "as": at.get("score"), "hs": ht.get("score"),
                          "last": (g.get("gameOutcome") or {}).get("lastPeriodType") or ""})
        sk = []
        for r in (st or {}).get("skaters") or []:
            sk.append([pname(r), r.get("positionCode"), r.get("gamesPlayed", 0), r.get("goals", 0), r.get("assists", 0), r.get("points", 0), r.get("plusMinus", 0)])
        gk = []
        for r in (st or {}).get("goalies") or []:
            gk.append([pname(r), r.get("gamesPlayed", 0), r.get("wins", 0), r.get("losses", 0), r.get("overtimeLosses", 0),
                       r.get("savePercentage"), r.get("goalsAgainstAverage"), r.get("shutouts", 0)])
        out["teams"][a] = {"games": games or (old.get(a) or {}).get("games") or [], "skaters": sk or (old.get(a) or {}).get("skaters") or [],
                           "goalies": gk or (old.get(a) or {}).get("goalies") or []}
    log("joukkueet:", len(out["teams"]))
    if out["teams"]:
        save_json(path, out, pretty=False)
        return out
    return cache


def fetch_upcoming(et_today):
    d = get(f"{API}/schedule/{et_today.isoformat()}") or {}
    ups = []
    for day in d.get("gameWeek") or []:
        for g in day.get("games") or []:
            if g.get("gameState") not in NOT_STARTED:
                continue
            e = {"day": day.get("date"), "away": team(g["awayTeam"].get("abbrev")), "home": team(g["homeTeam"].get("abbrev")),
                 "start": g.get("startTimeUTC")}
            if g.get("neutralSite"):
                e["venue"] = L(g.get("venue")) or ""
            ups.append(e)
    return ups


def resolve_events(hel_today):
    """Tapahtumasivujen ottelut (config.json: events) täydennettynä NHL:n otteluohjelmalla (aloitusajat) ja arkistolla (tulokset)."""
    evs = CFG.get("events") or []
    path = os.path.join(DATA, "events.json")
    cache = load_json(path, {})
    sig = json.dumps(evs, sort_keys=True)
    if cache.get("date") != hel_today.isoformat() or cache.get("sig") != sig:
        sched, weeks = {}, set()
        for ev in evs:
            for it in ev.get("games") or []:
                d = dt.date.fromisoformat(it["date"])
                if not (hel_today - dt.timedelta(days=1) <= d <= hel_today + dt.timedelta(days=150)):
                    continue
                wk = d - dt.timedelta(days=1)
                if any(w <= wk and d <= w + dt.timedelta(days=6) for w in weeks):
                    continue
                res = get(f"{API}/schedule/{wk.isoformat()}") or {}
                weeks.add(wk)
                for day in res.get("gameWeek") or []:
                    for g in day.get("games") or []:
                        a, h = team(g["awayTeam"].get("abbrev")), team(g["homeTeam"].get("abbrev"))
                        sched[f"{min(a, h)}-{max(a, h)}-{day.get('date')}"] = {"away": a, "home": h, "start": g.get("startTimeUTC")}
        cache = {"date": hel_today.isoformat(), "sig": sig, "sched": sched}
        save_json(path, cache)
    sched = cache.get("sched") or {}
    out = []
    for ev in evs:
        games = []
        for it in ev.get("games") or []:
            d = dt.date.fromisoformat(it["date"])
            t1, t2 = sorted(it["teams"])
            e = {"date": it["date"], "away": it["teams"][0], "home": it["teams"][1], "start": it.get("fallbackStart"), "label": it.get("label", ""), "status": "upcoming"}
            for et in (d, d - dt.timedelta(days=1)):
                arch = load_json(os.path.join(DATA, "archive", f"{et.isoformat()}.json"), {}).get("games") or {}
                for g in arch.values():
                    if sorted((g["away"], g["home"])) == [t1, t2]:
                        e.update(away=g["away"], home=g["home"], start=g.get("start") or e["start"], status="final", score=score_txt(g), slug=game_slug(et.isoformat(), g))
                if e["status"] == "upcoming":
                    m = sched.get(f"{t1}-{t2}-{et.isoformat()}")
                    if m:
                        e.update(away=m["away"], home=m["home"], start=m["start"] or e["start"])
            games.append(e)
        out.append(dict(ev, games=games))
    return out


def resolve_free_games(hel_today):
    """Ilmaiskanavien ottelut (config.json: freeGames) täydennettynä NHL:n otteluohjelmalla ja arkistolla.
    Tulevien otteluiden aloitusajat haetaan kerran päivässä (data/freetv.json)."""
    items = CFG.get("freeGames") or []
    path = os.path.join(DATA, "freetv.json")
    cache = load_json(path, {})
    sig = json.dumps(items, sort_keys=True)
    if cache.get("date") != hel_today.isoformat() or cache.get("sig") != sig:
        sched, weeks = {}, set()
        for it in items:
            d = dt.date.fromisoformat(it["date"])
            if not (hel_today - dt.timedelta(days=1) <= d <= hel_today + dt.timedelta(days=70)):
                continue
            if any(w <= d - dt.timedelta(days=1) and d <= w + dt.timedelta(days=6) for w in weeks):
                continue
            wk = d - dt.timedelta(days=1)
            data = get(f"{API}/schedule/{wk.isoformat()}") or {}
            weeks.add(wk)
            for day in data.get("gameWeek") or []:
                for g in day.get("games") or []:
                    a, h = team(g["awayTeam"].get("abbrev")), team(g["homeTeam"].get("abbrev"))
                    sched[f"{min(a, h)}-{max(a, h)}-{day.get('date')}"] = {"away": a, "home": h, "start": g.get("startTimeUTC"), "et": day.get("date")}
        cache = {"date": hel_today.isoformat(), "sig": sig, "sched": sched}
        save_json(path, cache)
    sched = cache.get("sched") or {}
    arch = {}
    for it in items:
        d = dt.date.fromisoformat(it["date"])
        for et in (d, d - dt.timedelta(days=1)):
            fn = os.path.join(DATA, "archive", f"{et.isoformat()}.json")
            if fn not in arch:
                arch[fn] = load_json(fn, {}).get("games") or {}
    out = []
    for it in items:
        d = dt.date.fromisoformat(it["date"])
        t1, t2 = sorted(it["teams"])
        e = {"ch": it["ch"], "date": it["date"], "away": it["teams"][0], "home": it["teams"][1], "start": None, "status": "upcoming"}
        for et in (d, d - dt.timedelta(days=1)):
            for g in arch.get(os.path.join(DATA, "archive", f"{et.isoformat()}.json"), {}).values():
                if sorted((g["away"], g["home"])) == [t1, t2]:
                    e.update(away=g["away"], home=g["home"], start=g.get("start"), status="final", score=score_txt(g), slug=game_slug(et.isoformat(), g))
            if e["status"] == "upcoming":
                m = sched.get(f"{t1}-{t2}-{et.isoformat()}")
                if m:
                    e.update(away=m["away"], home=m["home"], start=m["start"])
        if e["status"] != "final" and d < hel_today:
            e["status"] = "past"
        out.append(e)
    return out


def goal_entry(goal, fin_ids):
    pd = goal.get("periodDescriptor") or {}
    ptype = pd.get("periodType") or "REG"
    if ptype == "SO":
        return None
    p = "JA" if ptype == "OT" else str(goal.get("period") or pd.get("number") or "")
    strength = (goal.get("strength") or "").lower()
    tag = {"pp": "YV", "sh": "AV"}.get(strength, "")
    if (goal.get("goalModifier") or "") == "empty-net":
        tag = "TM"
    return {
        "p": p, "t": goal.get("timeInPeriod") or "", "team": team(goal.get("teamAbbrev")),
        "who": pname(goal), "tag": tag,
        "ast": [pname(a) for a in goal.get("assists") or []],
        "fin": goal.get("playerId") in fin_ids,
        "clip": str(goal.get("highlightClip") or ""), "gtd": goal.get("goalsToDate"),
    }


def game_details(gid):
    """Maalivahdit (boxscore) ja kolme tähteä (landing) päättyneestä ottelusta."""
    out = {"goalies": "", "threeStars": [], "venue": "", "finStats": []}
    bx = get(f"{API}/gamecenter/{gid}/boxscore") or {}
    parts = []
    abbrs = {side: team((bx.get(side) or {}).get("abbrev")) for side in ("awayTeam", "homeTeam")}
    for side in ("awayTeam", "homeTeam"):
        tm = abbrs[side]
        opp = abbrs["homeTeam" if side == "awayTeam" else "awayTeam"]
        pg = (bx.get("playerByGameStats") or {}).get(side) or {}
        for grp in ("forwards", "defense"):
            for p in pg.get(grp) or []:
                if p.get("playerId") in FIN_IDS:
                    out["finStats"].append({"name": NAMES.get(p.get("playerId")) or fixname(L(p.get("name"))), "team": tm, "opp": opp,
                                            "pos": "P" if grp == "defense" else "H", "g": p.get("goals") or 0, "a": p.get("assists") or 0,
                                            "p": p.get("points") if p.get("points") is not None else (p.get("goals") or 0) + (p.get("assists") or 0),
                                            "pm": p.get("plusMinus"), "sog": p.get("sog", p.get("shots")), "toi": p.get("toi") or ""})
        for g in pg.get("goalies") or []:
            if g.get("playerId") in FIN_IDS and (g.get("toi") or "00:00") not in ("00:00", "0:00"):
                sv, sa = g.get("saves"), g.get("shotsAgainst")
                if (sv is None or sa is None) and g.get("saveShotsAgainst"):
                    try:
                        sv, sa = (int(x) for x in str(g["saveShotsAgainst"]).split("/"))
                    except ValueError:
                        pass
                out["finStats"].append({"name": NAMES.get(g.get("playerId")) or fixname(L(g.get("name"))), "team": tm, "opp": opp,
                                        "pos": "MV", "saves": sv, "shots": sa, "dec": g.get("decision") or "", "toi": g.get("toi") or ""})
        for gk in ((bx.get("playerByGameStats") or {}).get(side) or {}).get("goalies") or []:
            if not gk.get("decision") and not gk.get("starter"):
                continue
            saves = gk.get("saves")
            if saves is None and gk.get("saveShotsAgainst"):
                saves = str(gk["saveShotsAgainst"]).split("/")[0]
            if saves is None:
                continue
            parts.append(f"{NAMES.get(gk.get('playerId')) or L(gk.get('name'))} ({tm}) {saves} torjuntaa")
    out["goalies"] = " · ".join(parts)
    out["venue"] = L(bx.get("venue")) or ""
    ld = get(f"{API}/gamecenter/{gid}/landing") or {}
    for s in ((ld.get("summary") or {}).get("threeStars") or []):
        out["threeStars"].append({
            "star": s.get("star"), "name": NAMES.get(s.get("playerId")) or full_name(s) or L(s.get("name")), "team": team(s.get("teamAbbrev")),
            "pos": s.get("position"), "goals": s.get("goals"), "assists": s.get("assists"), "points": s.get("points"),
            "svp": s.get("savePctg"),
        })
    return out


def star_line(s):
    if s.get("pos") == "G":
        return f"torjunta-% {s['svp']:.3f}".replace("0.", ".") if isinstance(s.get("svp"), (int, float)) else "maalivahti"
    g, a = s.get("goals") or 0, s.get("assists") or 0
    bits = []
    if g:
        bits.append(f"{g} maali" + ("a" if g > 1 else ""))
    if a:
        bits.append(f"{a} syöttö" + ("ä" if a > 1 else ""))
    return ", ".join(bits) or "–"


def night_stars(games):
    cands = []
    for g in games:
        for s in g.get("threeStars") or []:
            if s.get("pos") == "G":
                score = 3.5 + ((s.get("svp") or 0.9) - 0.9) * 20
            else:
                score = (s.get("points") or 0) * 1.5 + (s.get("goals") or 0)
            score += (4 - (s.get("star") or 3)) * 0.3
            cands.append((score, s))
    cands.sort(key=lambda x: -x[0])
    seen, out = set(), []
    for _, s in cands:
        if s["name"] in seen:
            continue
        seen.add(s["name"])
        out.append({"name": s["name"], "team": s["team"], "line": star_line(s)})
        if len(out) == 3:
            break
    return out


def game_note(goals, fin_names):
    per = {}
    for x in goals:
        if x["who"]:
            per.setdefault(x["who"], [0, 0, x["team"]])[0] += 1
        for a in x.get("ast") or []:
            per.setdefault(a, [0, 0, x["team"]])[1] += 1
    notes = [f"{n} hattutemppu" for n, v in per.items() if v[0] >= 3]
    fins = [f"{n.split(' ')[-1]} {v[0]}+{v[1]}" for n, v in per.items() if n in fin_names]
    if fins:
        notes.append("Suomalaiset: " + ", ".join(fins))
    return " · ".join(notes)


def pending_status(g):
    st = g.get("gameState")
    if st in NOT_STARTED:
        return f"Alkaa klo {fi_time(g['startTimeUTC'])}" if g.get("startTimeUTC") else "Ei alkanut"
    if st in LIVE:
        pd = g.get("periodDescriptor") or {}
        clock = g.get("clock") or {}
        if pd.get("periodType") == "SO":
            return "Voittolaukaukset"
        if clock.get("inIntermission"):
            return f"{pd.get('number', '')}. erätauko"
        if pd.get("periodType") == "OT":
            return f"Jatkoaika · {clock.get('timeRemaining', '')}".strip(" ·")
        return f"{pd.get('number', '')}. erä · {clock.get('timeRemaining', '')}".strip(" ·")
    return {"PPD": "Siirretty", "SUSP": "Keskeytetty"}.get(st, "Kesken")


# ---------------------------------------------------------------- pääohjelma
def collect():
    now = now_utc()
    et_today = now.astimezone(ET).date()
    hel_today = now.astimezone(HEL).date()
    sid = season_id(et_today)
    prev = get(CFG["baseUrl"].rstrip("/") + "/data.json") if not FIXTURES else None
    prev = prev if isinstance(prev, dict) else {}

    # Yön pelipäivä: tämän päivän otteluita näytetään vasta kun ensimmäinen on alkanut.
    sc_today = get(f"{API}/score/{et_today.isoformat()}") or {}
    started = any(g.get("gameState") not in NOT_STARTED for g in sc_today.get("games") or [])
    if started:
        gd, sc = et_today, sc_today
    else:
        gd = et_today - dt.timedelta(days=1)
        sc = get(f"{API}/score/{gd.isoformat()}") or {}

    try:
        skaters, goalies, finns, fgk, fin_ids = fetch_players(sid)
    except Exception as e:
        log("tilastot epäonnistuivat", e)
        skaters, goalies, finns, fgk, fin_ids = [], [], [], [], set()
    if not skaters and prev:  # varmistus: pidä edelliset tilastot
        skaters, goalies = prev.get("skaters", []), prev.get("goalies", [])
        finns = [f[:7] + [slugify(f[0])] for f in prev.get("finns", [])]
        fgk = [f[:8] + [slugify(f[0])] for f in prev.get("finnGoalies", [])]
    try:
        roster = fetch_roster_finns(hel_today)
    except Exception as e:
        log("kokoonpanot epäonnistuivat", e)
        roster = []
    have = {f[0] for f in finns} | {f[0] for f in fgk}
    for r in roster:
        FIN_IDS.add(r["id"])
        fin_ids.add(r["id"])
        if r["name"] in have:
            # korjaa joukkue kokoonpanon mukaan (seurasiirrot)
            for f in finns + fgk:
                if f[0] == r["name"] and r["team"]:
                    f[1] = r["team"]
            continue
        FINN_PID[r["name"]] = r["id"]
        if r["pos"] == "MV":
            fgk.append([r["name"], r["team"], 0, 0, 0, 0, "–", "–", slugify(r["name"])])
        else:
            finns.append([r["name"], r["team"], r["pos"], 0, 0, 0, 0, slugify(r["name"])])
    # kauden tilastoissa mutta ei nyt minkään joukkueen NHL-kokoonpanossa (esim. farmissa)
    finn_off = sorted(f[0] for f in finns + fgk
                      if len(ROSTER_IDS) > 500 and f[1] and FINN_PID.get(f[0]) and FINN_PID[f[0]] not in ROSTER_IDS)
    # paljon haetut suomalaiset, jotka eivät juuri nyt ole NHL-kokoonpanossa (config.json: extraFinns)
    have = {f[0] for f in finns} | {f[0] for f in fgk}
    extra = []
    for e in CFG.get("extraFinns") or []:
        if e.get("name") in have or not e.get("id"):
            continue
        FINN_PID[e["name"]] = e["id"]
        FIN_IDS.add(e["id"])
        row = [e["name"], "", e.get("pos", "H"), 0, 0, 0, 0, slugify(e["name"])]
        finns.append(row)
        extra.append(row)
    try:
        gps = {FINN_PID.get(f[0]): f[3] for f in finns if isinstance(f[3], int)}
        gps.update({FINN_PID.get(f[0]): f[2] for f in fgk if isinstance(f[2], int)})
        PROFILES.update(fetch_profiles([FINN_PID.get(f[0]) for f in finns + fgk], hel_today, gps))
    except Exception as e:
        log("profiilit epäonnistuivat", e)
    try:
        fetch_photos([(f[0], FINN_PID.get(f[0]), f[1]) for f in finns + fgk], hel_today)
        fetch_illustrations(hel_today)
    except Exception as e:
        log("pelaajakuvat epäonnistuivat", e)
    try:
        MP.update(fetch_moneypuck(sid, [FINN_PID.get(f[0]) for f in finns + fgk], now))
    except Exception as e:
        log("MoneyPuck epäonnistui", e)
    for row in extra:
        pr = PROFILES.get(FINN_PID[row[0]]) or {}
        got = fixname(full_name(pr)) if pr else ""
        if got and got != row[0]:  # väärä id config.json:ssa – ei näytetä väärän pelaajan tietoja
            log("extraFinns: id ei vastaa nimeä", row[0], got)
            PROFILES.pop(FINN_PID[row[0]], None)
        elif pr.get("currentTeamAbbrev"):
            row[1] = team(pr["currentTeamAbbrev"])
    fin_names = {f[0] for f in finns} | {f[0] for f in fgk}

    videos = fetch_videos()
    arch_path = os.path.join(DATA, "archive", f"{gd.isoformat()}.json")
    arch = load_json(arch_path, {"gameDate": gd.isoformat(), "games": {}})
    games, pending = [], []
    for g in sc.get("games") or []:
        a, h = g.get("awayTeam") or {}, g.get("homeTeam") or {}
        base = {"id": g.get("id"), "away": team(a.get("abbrev")), "home": team(h.get("abbrev")),
                "awayScore": a.get("score"), "homeScore": h.get("score"), "start": g.get("startTimeUTC")}
        if g.get("gameState") in FINAL:
            key = str(g.get("id"))
            old = arch["games"].get(key) or {}
            goals = [x for x in (goal_entry(x, fin_ids) for x in g.get("goals") or []) if x]
            lpt = (g.get("gameOutcome") or {}).get("lastPeriodType") or (g.get("periodDescriptor") or {}).get("periodType")
            det = old.get("details")
            if not det or "finStats" not in det or re.match(r"^[A-Z]\. ", det.get("goalies", "")):
                det = game_details(g.get("id"))
            recap = g.get("threeMinRecap") or ""
            entry = dict(base, final={"OT": "JA", "SO": "VL"}.get(lpt, ""), goals=goals, goalies=det.get("goalies", ""),
                         threeStars=det.get("threeStars", []), venue=det.get("venue", ""), finStats=det.get("finStats", []),
                         note=game_note(goals, fin_names),
                         recapUrl=("https://www.nhl.com" + recap) if recap.startswith("/") else recap,
                         videoId=videos.get(f"{gd.isoformat()}|{base['away']}|{base['home']}") or old.get("videoId") or "",
                         details=det)
            arch["games"][key] = entry
            games.append({k: v for k, v in entry.items() if k != "details"})
        else:
            pending.append(dict(base, status=pending_status(g)))
    # jo arkistoidut ottelut, joille koostevideo ilmestyi myöhemmin
    for k, e in arch["games"].items():
        if not e.get("videoId"):
            v = videos.get(f"{gd.isoformat()}|{e['away']}|{e['home']}")
            if v:
                e["videoId"] = v
                for g in games:
                    if str(g.get("id")) == k:
                        g["videoId"] = v
    if games:
        save_json(arch_path, arch)

    standings = fetch_standings() or prev.get("standings", [])
    upcoming = fetch_upcoming(et_today) or prev.get("upcoming", [])

    # suomalaisten kauden kehitys
    hist_path = os.path.join(DATA, "history.json")
    hist = load_json(hist_path, [])
    if finns:
        top = {f[0]: f[6] for f in finns[:5]}
        known = {n for hday in hist[-30:] for n in (hday.get("players") or {})}
        for f in finns:
            if f[0] in known:
                top.setdefault(f[0], f[6])
        entry = {"date": hel_today.isoformat(), "total": sum((f[6] or 0) for f in finns), "players": top}
        hist = [x for x in hist if x.get("date") != entry["date"]] + [entry]
        hist = hist[-200:]
        save_json(hist_path, hist)

    notice = None
    for n in CFG.get("notices") or []:
        if n.get("from", "0000") <= hel_today.isoformat() <= n.get("to", "9999"):
            notice = {"title": n["title"], "text": n["text"], "url": n.get("url", "")}

    try:
        free_tv = resolve_free_games(hel_today)
        try:
            events = resolve_events(hel_today)
        except Exception as e:
            log("tapahtumat epäonnistuivat", e)
            events = []
    except Exception as e:
        log("ilmaisottelut epäonnistuivat", e)
        free_tv, events = [], []
    any_live = any(p["status"] and not p["status"].startswith(("Alkaa", "Siirretty", "Ei alkanut")) for p in pending)
    return {
        "site": CFG["siteName"],
        "updated": now.astimezone(HEL).isoformat(timespec="minutes"),
        "gameDate": gd.isoformat(),
        "notice": notice,
        "games": games,
        "pending": pending,
        "refreshNote": "Sivu päivittyy otteluiden aikana noin 10 minuutin välein." if any_live else None,
        "stars": night_stars(games),
        "upcoming": upcoming,
        "standings": standings,
        "skaters": skaters,
        "goalies": goalies,
        "finns": [f[:7] for f in finns],
        "finnGoalies": [f[:8] for f in fgk],
        "finnSlugs": {f[0]: f[-1] for f in finns + fgk},
        "finnNames": sorted(fin_names),
        "finnOff": finn_off,
        "tvInfo": CFG.get("tvInfo"),
        "freeTv": free_tv,
        "events": events,
        "history": hist[-120:],
        "sources": [{"name": "NHL.com (julkiset tulos- ja tilastotiedot)", "url": "https://www.nhl.com/"}]
                   + ([{"name": "MoneyPuck.com (edistyneet tilastot pelaajasivuilla)", "url": "https://moneypuck.com/"}] if MP.get("skaters") or MP.get("goalies") else []),
    }


# ---------------------------------------------------------------- pelaajakuvat (Wikimedia Commons, vapaat lisenssit)
PHOTOS = {}  # nimi -> {"base": "/kuvat/<slug>", "sizes": {"169": (w, h), ...}, "credit": ..., "license": ..., "licurl": ..., "page": ...}
OG_SIZES = {}  # og-polku -> (leveys, korkeus)
PHOTO_DIR = os.path.join(DATA, "photos")
FREE_LIC = re.compile(r"^(CC0|CC[ -]?BY(-SA)?( \d\.\d)?|Public domain|PD\b)", re.I)
PHOTO_CROPS = {"169": (1200, 675), "43": (1200, 900), "11": (1200, 1200)}


def _plain(html_):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", html_ or ""))).strip()


def _get_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": CFG["userAgent"]})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def _crop(im, w, h):
    """Rajaa kuvan kuvasuhteeseen w:h. Vaakasuunnassa keskeltä, pystysuunnassa yläosaa painottaen (kasvot)."""
    sw, sh = im.size
    if sw / sh > w / h:
        nw = int(sh * w / h)
        x = (sw - nw) // 2
        box = (x, 0, x + nw, sh)
    else:
        nh = int(sw * h / w)
        y = int((sh - nh) * 0.22)
        box = (0, y, sw, y + nh)
    c = im.crop(box)
    if c.size[0] < w:
        return None  # ei suurenneta: Discover vaatii aidosti vähintään 1200 px leveän kuvan
    return c.resize((w, h), Image.LANCZOS)


PHOTO_VER = 3  # versio 2: vain kuvat, joissa pelaaja on nykyisen seuransa asussa


def _season_of(datestr):
    """Kuvan päivämäärästä NHL-kausi (syyskuusta alkaen), esim. 2025-11-03 -> 20252026."""
    m = re.match(r"(\d{4})-(\d\d)", datestr or "")
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    y0 = y if mo >= 9 else y - 1
    return y0 * 10000 + y0 + 1


def _current_team_seasons(pr, team_full):
    return {x.get("season") for x in pr.get("seasonTotals") or []
            if (L(x.get("teamName")) or "").lower() == team_full.lower() and (x.get("gamesPlayed") or 0) > 0}


def _fold(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t or "") if not unicodedata.combining(c)).lower()


def _subject_ok(cand, name):
    """Pelaajan sukunimen pitää olla kuvan nimessä tai kuvauksessa (ei valmentaja- tai vastustajakuvia), eikä tiedosto saa olla nimikirjoitus tai logo."""
    title = _fold(cand.get("title", ""))
    if re.search(r"signature|autograph|nimikirjoitus|logo|\.svg$|\.png$", title):
        return False
    sur = _fold(name.split()[-1])
    return sur in title or sur in _fold(cand.get("desc", ""))


def _team_ok(cand, team_abbr, team_full, seasons):
    """Hyväksytään kuva vain, jos pelaaja on siinä nykyisen seuransa asussa.
    1) Kuvan päivämäärä osuu kauteen, jonka hän pelasi nykyisessä seurassaan, eikä kuvaus kerro maajoukkueesta tai juniorista, tai
    2) päivämäärää ei ole, mutta kuvaus mainitsee nykyisen seuran eikä yhtään muuta NHL-joukkuetta."""
    txt = " ".join([cand.get("title", ""), cand.get("desc", ""), cand.get("cats", "")]).lower()
    if re.search(r"national team|maajoukkue|world championship|olympi|world junior|u20|u18|youth|junior|prospect|dev(elopment)? camp|draft|ahl|american hockey league", txt):
        return False
    nick = TEAMS.get(team_abbr, ("", ""))[1].lower()
    others = [v[0].lower() for k, v in TEAMS.items() if k != team_abbr]
    mentions_own = team_full.lower() in txt or (nick and re.search(rf"\b{re.escape(nick)}\b", txt))
    mentions_other = any(o in txt for o in others)
    se = _season_of(cand.get("date"))
    if se:
        return se in seasons and (mentions_own or not mentions_other)
    return bool(mentions_own) and not mentions_other


def fetch_photos(players, today):
    """Hakee pelaajan kuvan Wikimedia Commonsista (Wikidata: NHL-tunnus P3522 -> pääkuva P18 ja Commons-luokka P373).
    Vain vapaat lisenssit, vähintään 1200 px leveät, ja pelaaja nykyisen seuransa asussa (ks. _team_ok).
    Kuvat ja tekijätiedot talletetaan data/photos-kansioon."""
    from urllib.parse import quote
    meta_path = os.path.join(DATA, "photos.json")
    meta = load_json(meta_path, {})
    os.makedirs(PHOTO_DIR, exist_ok=True)
    changed = False
    budget = 70
    for name, pid, team_abbr in players:
        if not pid:
            continue
        k = str(pid)
        m = meta.get(k) or {}
        age = (today - dt.date.fromisoformat(m["checked"])).days if m.get("checked") else 999
        appr_f = (CFG.get("photoApproved") or {}).get(k)
        fresh = m.get("v") == PHOTO_VER and m.get("team") == team_abbr and (not appr_f or m.get("file") == appr_f)
        if (fresh and m.get("file") and age < 30) or (fresh and not m.get("file") and age < 7) or FIXTURES or not Image or budget <= 0:
            continue
        budget -= 1
        team_full = tname(team_abbr) if team_abbr else ""
        seasons = _current_team_seasons(PROFILES.get(pid) or {}, team_full)
        m = {"checked": today.isoformat(), "v": PHOTO_VER, "team": team_abbr}
        appr = (CFG.get("photoApproved") or {}).get(k)
        try:
            if appr:
                titles_direct = ["File:" + appr]
            elif not team_full or not seasons:
                raise ValueError("ei nykyistä seuraa tai kausitietoja")
            else:
                titles_direct = None
            q = None if titles_direct else get(f"https://www.wikidata.org/w/api.php?action=query&list=search&srsearch=haswbstatement:P3522={pid}&format=json")
            hits = ((q or {}).get("query") or {}).get("search") or []
            titles = list(titles_direct or [])
            if hits:
                qid = hits[0]["title"]
                for prop in ("P18", "P373"):
                    cl = get(f"https://www.wikidata.org/w/api.php?action=wbgetclaims&entity={qid}&property={prop}&format=json") or {}
                    for c in (cl.get("claims") or {}).get(prop) or []:
                        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                        if not v:
                            continue
                        if prop == "P18":
                            titles.append("File:" + v)
                        else:
                            cm = get("https://commons.wikimedia.org/w/api.php?action=query&list=categorymembers&cmtype=file&cmlimit=50&format=json&cmtitle="
                                     + quote("Category:" + v)) or {}
                            titles += [x["title"] for x in ((cm.get("query") or {}).get("categorymembers") or [])]
            titles = [t for t in dict.fromkeys(titles) if re.search(r"\.(jpe?g|png)$", t, re.I)][:50]
            cands = []
            if titles:
                ii = get("https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo|categories&cllimit=max&iiprop=url|size|extmetadata"
                         "&iiurlwidth=2000&format=json&titles=" + quote("|".join(titles))) or {}
                for pg in ((ii.get("query") or {}).get("pages") or {}).values():
                    info = (pg.get("imageinfo") or [{}])[0]
                    em = info.get("extmetadata") or {}
                    lic = _plain((em.get("LicenseShortName") or {}).get("value"))
                    cand = {"title": pg.get("title", ""), "desc": _plain((em.get("ImageDescription") or {}).get("value")),
                            "cats": " ".join(c.get("title", "") for c in pg.get("categories") or []),
                            "date": _plain((em.get("DateTimeOriginal") or {}).get("value"))[:10], "lic": lic, "info": info, "em": em}
                    if info.get("width", 0) >= 1200 and FREE_LIC.match(lic or "") and (
                            titles_direct or (_subject_ok(cand, name) and _team_ok(cand, team_abbr, team_full, seasons))):
                        cands.append(cand)
            cands.sort(key=lambda c: c["date"] or "", reverse=True)
            for cand in cands[:3]:
                info, em = cand["info"], cand["em"]
                im = Image.open(io.BytesIO(_get_bytes(info.get("thumburl") or info["url"]))).convert("RGB")
                sizes = {}
                for key, (w, h) in PHOTO_CROPS.items():
                    c = _crop(im, w, h)
                    if c is not None:
                        c.save(os.path.join(PHOTO_DIR, f"{pid}-{key}.jpg"), "JPEG", quality=82, optimize=True, progressive=True)
                        sizes[key] = [w, h]
                if "169" in sizes:
                    fn = cand["title"][5:]
                    m.update(file=fn, sizes=sizes, license=cand["lic"], licurl=_plain((em.get("LicenseUrl") or {}).get("value")),
                             artist=_plain((em.get("Artist") or {}).get("value"))[:120] or "tuntematon",
                             page=info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{quote(fn)}",
                             date=cand["date"])
                    break
            if not m.get("file"):
                m["skip"] = f"ei kelpaavaa kuvaa nykyisen seuran asussa ({len(titles)} ehdokasta)"
        except Exception as e:
            m["skip"] = str(e)[:80]
            log("pelaajakuva:", name, e)
        meta[k] = m
        changed = True
    if changed:
        save_json(meta_path, meta)
    for name, pid, team_abbr in players:
        m = meta.get(str(pid)) or {}
        if (m.get("file") and m.get("file") == (CFG.get("photoApproved") or {}).get(str(pid))
                and os.path.exists(os.path.join(PHOTO_DIR, f"{pid}-169.jpg"))):
            PHOTOS[name] = dict(m, pid=pid)


ILLU_THEMES = [("areena", "NHL-ottelu", '"at Seattle Kraken"'), ("areena", "NHL-areena", '"Climate Pledge Arena"'),
               ("areena", "NHL-ottelu", '"Stanley Cup" game'), ("ulko", "NHL:n ulkoilmaottelu", '"Winter Classic"'),
               ("ulko", "NHL:n ulkoilmaottelu", '"Stadium Series"'), ("areena", "NHL-areena", '"Madison Square Garden" Rangers'),
               ("areena", "NHL-areena", '"TD Garden" Bruins'), ("areena", "NHL-areena", '"Capital One Arena" Capitals'),
               ("areena", "NHL-areena", '"Scotiabank Arena" Maple Leafs'), ("areena", "NHL-areena", '"Bell Centre" Canadiens'),
               ("areena", "NHL-areena", '"Rogers Place" Oilers'), ("areena", "NHL-areena", '"Ball Arena" Avalanche')]
TEAM_OF = {}  # pelaajan nimi -> joukkue
SLUG_TEAM = {}  # joukkueen sivun slug -> lyhenne
ILLUS = []  # [{"key", "alt", "base", "sizes", "artist", "license", "licurl", "page"}]


def fetch_illustrations(today):
    """Kuvituskuvat Wikimedia Commonsin laatukuvista (Quality images), vain vapaat lisenssit ja vähintään 1200 px leveät."""
    meta_path = os.path.join(DATA, "illustrations.json")
    meta = load_json(meta_path, {})
    if (not meta.get("checked") or (today - dt.date.fromisoformat(meta["checked"])).days >= 90) and not FIXTURES and Image:
        from urllib.parse import quote
        items, seen = [], set()
        os.makedirs(PHOTO_DIR, exist_ok=True)
        for key, alt, q in ILLU_THEMES:
            got = 0
            res = get("https://commons.wikimedia.org/w/api.php?action=query&list=search&srnamespace=6&srlimit=50&format=json&srsearch="
                      + quote(q)) or {}
            for hit in ((res.get("query") or {}).get("search") or []):
                if got >= 6:
                    break
                title = hit["title"]
                if title in seen or title[5:] in (CFG.get("illuExclude") or []) or not re.search(r"\.(jpe?g|png)$", title, re.I):
                    continue
                seen.add(title)
                try:
                    ii = get("https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo&iiprop=url|size|extmetadata"
                             f"&iiurlwidth=2000&format=json&titles={quote(title)}") or {}
                    info = ((list(((ii.get("query") or {}).get("pages") or {}).values()) or [{}])[0].get("imageinfo") or [{}])[0]
                    em = info.get("extmetadata") or {}
                    lic = _plain((em.get("LicenseShortName") or {}).get("value"))
                    if info.get("width", 0) < 1200 or info.get("width", 0) < info.get("height", 1) or not FREE_LIC.match(lic or ""):
                        continue
                    im = Image.open(io.BytesIO(_get_bytes(info.get("thumburl") or info["url"]))).convert("RGB")
                    n = len(items)
                    sizes = {}
                    for k2, (w, h) in PHOTO_CROPS.items():
                        c = _crop(im, w, h)
                        if c is not None:
                            c.save(os.path.join(PHOTO_DIR, f"illu-{n}-{k2}.jpg"), "JPEG", quality=82, optimize=True, progressive=True)
                            sizes[k2] = [w, h]
                    if "169" not in sizes:
                        continue
                    items.append({"key": key, "alt": alt, "n": n, "file": title[5:], "sizes": sizes, "license": lic,
                                  "licurl": _plain((em.get("LicenseUrl") or {}).get("value")),
                                  "artist": _plain((em.get("Artist") or {}).get("value"))[:120] or "tuntematon",
                                  "page": info.get("descriptionurl") or ""})
                    got += 1
                except Exception as e:
                    log("kuvituskuva epäonnistui", title, e)
        if items:
            meta = {"checked": today.isoformat(), "items": items}
            save_json(meta_path, meta)
    # kuvapankkien (Unsplash ym.) hyväksytyt kuvat: config illuExtra
    extra = []
    for x in CFG.get("illuExtra") or []:
        n = "x-" + x["key"]
        if not os.path.exists(os.path.join(PHOTO_DIR, f"illu-{n}-169.jpg")) and not FIXTURES and Image:
            try:
                im = Image.open(io.BytesIO(_get_bytes(x["url"]))).convert("RGB")
                for k2, (w, h) in PHOTO_CROPS.items():
                    c = _crop(im, w, h)
                    if c is not None:
                        c.save(os.path.join(PHOTO_DIR, f"illu-{n}-{k2}.jpg"), "JPEG", quality=82, optimize=True, progressive=True)
            except Exception as e:
                log("kuvapankkikuva epäonnistui", x["key"], e)
        sizes = {k2: list(PHOTO_CROPS[k2]) for k2 in PHOTO_CROPS if os.path.exists(os.path.join(PHOTO_DIR, f"illu-{n}-{k2}.jpg"))}
        if "169" in sizes:
            extra.append({"n": n, "file": x["key"], "alt": x["alt"], "teams": x.get("teams") or [], "sizes": sizes,
                          "artist": x.get("artist", ""), "page": x.get("page", ""), "license": x.get("license") or f"{x.get('source', 'Unsplash')}-lisenssi",
                          "licurl": x.get("licurl") or ("https://unsplash.com/license" if x.get("source", "Unsplash") == "Unsplash" else ""),
                          "source": x.get("source", "Unsplash"), "scene": bool(x.get("scene"))})
    appr = CFG.get("illuApproved") or {}  # ylläpitäjän hyväksymät kuvat: {tiedostonimi: {"alt", "teams"}}
    ILLUS[:] = [dict(x, alt=appr[x["file"]]["alt"], teams=appr[x["file"]].get("teams") or [], scene=bool(appr[x["file"]].get("scene"))) for x in meta.get("items") or []
                if os.path.exists(os.path.join(PHOTO_DIR, f"illu-{x['n']}-169.jpg")) and x["file"] in appr] + extra


def illu_for(seed, teams, scene_only=False):
    """Kuvituskuva vain, jos kuvassa näkyy jutun joukkue (esim. Oilers-kuva vain Oilers-juttuihin).
    scene_only: uutisissa ja koosteissa vain areena-/yleisökuvat, joissa ei erotu yksittäisiä (muita) pelaajia."""
    want = {t for t in (teams or []) if t}
    pool = [x for x in ILLUS if want & set(x.get("teams") or []) and (x.get("scene") or not scene_only)]
    if not pool:
        return None
    import hashlib
    return pool[int(hashlib.md5(str(seed).encode()).hexdigest(), 16) % len(pool)]


def illu_figure(x):
    if not x or not x.get("base"):
        return ""
    lic = f"<a href='{esc(x['licurl'])}' rel='noopener license'>{esc(x['license'])}</a>" if x.get("licurl") else esc(x["license"])
    return (f"<figure class='artimg'><img src='{x['base']}-169.jpg' width='1200' height='675' alt='{esc(x['alt'])}' decoding='async' fetchpriority='high'>"
            f"<figcaption>Kuvituskuva. Kuva: {esc(x['artist'])} / <a href='{esc(x['page'])}' rel='noopener'>{esc(x.get('source') or 'Wikimedia Commons')}</a>, {lic}.</figcaption></figure>")


def illu_ld(x):
    base = CFG["baseUrl"].rstrip("/")
    return [base + f"{x['base']}-{k}.jpg" for k in ("169", "43", "11") if k in x["sizes"]] if x and x.get("base") else None


def _fhash(path):
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()[:7]


def publish_photos(slugs):
    """Kopioi kuvat sivustolle /kuvat/<pelaaja>-<suhde>.jpg."""
    os.makedirs(os.path.join(OUT, "kuvat"), exist_ok=True)
    for name, m in PHOTOS.items():
        sl = slugs.get(name)
        if not sl:
            continue
        h = _fhash(os.path.join(PHOTO_DIR, f"{m['pid']}-169.jpg"))
        for key in m["sizes"]:
            shutil.copyfile(os.path.join(PHOTO_DIR, f"{m['pid']}-{key}.jpg"), os.path.join(OUT, "kuvat", f"{sl}-{h}-{key}.jpg"))
        m["base"] = f"/kuvat/{sl}-{h}"
        OG_SIZES[f"{m['base']}-169.jpg"] = tuple(m["sizes"]["169"])
    for x in ILLUS:
        h = _fhash(os.path.join(PHOTO_DIR, f"illu-{x['n']}-169.jpg"))
        for key in x["sizes"]:
            shutil.copyfile(os.path.join(PHOTO_DIR, f"illu-{x['n']}-{key}.jpg"), os.path.join(OUT, "kuvat", f"kuvitus-{x['n']}-{h}-{key}.jpg"))
        x["base"] = f"/kuvat/kuvitus-{x['n']}-{h}"
        OG_SIZES[f"{x['base']}-169.jpg"] = (1200, 675)


def photo_og(name):
    m = PHOTOS.get(name)
    return f"{m['base']}-169.jpg" if m and m.get("base") else None


def photo_ld(name):
    """NewsArticle.image: kaikki saatavilla olevat kuvasuhteet (Discover suosittelee 16:9, 4:3 ja 1:1)."""
    m = PHOTOS.get(name)
    if not m or not m.get("base"):
        return None
    base = CFG["baseUrl"].rstrip("/")
    return [base + f"{m['base']}-{k}.jpg" for k in ("169", "43", "11") if k in m["sizes"]]


def photo_figure(name, alt=None, eager=True):
    """Jutun pääkuva kuvateksteineen. Ilman vapaata kuvaa käytetään pelaajan tilastokorttia."""
    m = PHOTOS.get(name)
    if m and m.get("base"):
        lic = f"<a href='{esc(m['licurl'])}' rel='noopener license'>{esc(m['license'])}</a>" if m.get("licurl") else esc(m["license"])
        yr = f" ({m['date'][:4]})" if m.get("date", "")[:4].isdigit() else ""
        return (f"<figure class='artimg'><img src='{m['base']}-169.jpg' width='1200' height='675' alt='{esc(alt or name)}'"
                f"{'' if eager else ' loading=lazy'} decoding='async' fetchpriority='high'>"
                f"<figcaption>{esc(name)}{esc(yr)}. Kuva: {esc(m['artist'])} / <a href='{esc(m['page'])}' rel='noopener'>Wikimedia Commons</a>, {lic}.</figcaption></figure>")
    return ""


# ---------------------------------------------------------------- sivut
# ---------------------------------------------------------------- jakokuvat (Open Graph, 1200x630)
OG_FONTS = os.path.join(ROOT, "assets", "fonts")
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # kuvat ovat valinnaisia; ilman Pillowia käytetään yleiskuvaa
    Image = None


def _font(name, size):
    return ImageFont.truetype(os.path.join(OG_FONTS, name + ".ttf"), size)


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


S2 = 2  # piirretään kaksinkertaisena ja pienennetään -> pehmeät reunat
W, H = 1200 * S2, 630 * S2
BG = (11, 17, 24)
INK, MUTE, ICE = (238, 243, 248), (138, 155, 176), (127, 211, 255)


def _canvas(c1=None, c2=None):
    im = Image.new("RGB", (W, H), BG)
    for col, left in ((c1, True), (c2, False)):
        if not col:
            continue
        g1 = Image.new("L", (256, 1))
        g1.putdata([int(150 * ((255 - i) / 255) ** 1.6) for i in range(256)] if left else [int(150 * (i / 255) ** 1.6) for i in range(256)])
        grad = g1.resize((W // 2, H))
        layer = Image.new("RGB", (W // 2, H), _hex(col))
        im.paste(layer, (0 if left else W // 2, 0), grad)
    return im


_LOGO = None


def _logo(im, x, y, sz):
    global _LOGO
    if _LOGO is None:
        _LOGO = Image.open(os.path.join(ROOT, "assets", "logo-512.png")).convert("RGBA")
    lg = _LOGO.resize((int(sz), int(sz)), Image.LANCZOS)
    im.paste(lg, (int(x), int(y)), lg)


def _brand(d, x, y, sz=64):
    _logo(d._image, x, y, sz)
    f = _font("inter-latin-700-normal", int(sz * .5))
    xx = x + sz * 1.15
    for ch in "PUNALAMPPU":  # väljä kirjainväli kuten sivuston logossa
        d.text((xx, y + sz / 2), ch, font=f, fill=INK, anchor="lm")
        xx += d.textlength(ch, font=f) + sz * .07


def _fit(d, text, name, size, maxw):
    while size > 20:
        f = _font(name, size)
        if d.textlength(text, font=f) <= maxw:
            return f
        size -= 4
    return _font(name, size)


def _save(im, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.resize((1200, 630), Image.LANCZOS).save(path, "PNG", optimize=True)


def og_default(path):
    im = _canvas()
    d = ImageDraw.Draw(im)
    glow = Image.new("RGB", (W, H), (60, 14, 20))
    mask = Image.radial_gradient("L").resize((W, H)).point(lambda v: 255 - v)
    im.paste(glow, (0, 0), mask)
    d = ImageDraw.Draw(im)
    _logo(im, W // 2 - 140 * S2, 90 * S2, 280 * S2)
    f = _font("inter-latin-700-normal", 84 * S2)
    sp = 14 * S2
    tw = sum(d.textlength(ch, font=f) for ch in "PUNALAMPPU") + sp * 9
    xx = W // 2 - tw / 2
    for ch in "PUNALAMPPU":
        d.text((xx, 450 * S2), ch, font=f, fill=INK, anchor="lm")
        xx += d.textlength(ch, font=f) + sp
    d.text((W // 2, 555 * S2), "Yön NHL-tulokset, maalikoosteet ja suomalaiset suomeksi", font=_font("inter-latin-500-normal", 30 * S2), fill=MUTE, anchor="mm")
    _save(im, path)


def og_game(path, gd, g):
    a, h = g["away"], g["home"]
    im = _canvas(COLORS.get(a), COLORS.get(h))
    d = ImageDraw.Draw(im)
    _brand(d, 56 * S2, 46 * S2, 56 * S2)
    d.text((W - 56 * S2, 74 * S2), fi_date(gd).capitalize(), font=_font("inter-latin-500-normal", 28 * S2), fill=INK, anchor="rm")
    bs, cy = 190 * S2, 300 * S2
    fb = _font("barlow-condensed-latin-800-normal", 84 * S2)
    for team_, cx in ((a, 230 * S2), (h, W - 230 * S2)):
        d.rounded_rectangle((cx - bs // 2, cy - bs // 2, cx + bs // 2, cy + bs // 2), 40 * S2, fill=_hex(COLORS.get(team_, "#445")))
        d.text((cx, cy + 4 * S2), team_, font=fb, fill="white", anchor="mm")
        d.text((cx, cy + bs // 2 + 44 * S2), tname(team_), font=_fit(d, tname(team_), "inter-latin-700-normal", 30 * S2, 360 * S2), fill=INK, anchor="mm")
    aw = (g.get("awayScore") or 0) > (g.get("homeScore") or 0)
    fs = _font("barlow-condensed-latin-800-normal", 250 * S2)
    sa, sh = str(g.get("awayScore")), str(g.get("homeScore"))
    wa, wh = d.textlength(sa, font=fs), d.textlength(sh, font=fs)
    wd = 70 * S2
    x0 = W / 2 - (wa + wd + wh) / 2
    d.text((x0, cy), sa, font=fs, fill=INK if aw else MUTE, anchor="lm")
    d.rounded_rectangle((x0 + wa + 16 * S2, cy + 6 * S2, x0 + wa + wd - 16 * S2, cy + 22 * S2), 6 * S2, fill=MUTE)
    d.text((x0 + wa + wd, cy), sh, font=fs, fill=MUTE if aw else INK, anchor="lm")
    st = "PÄÄTTYI" + (f" · {g['final']}" if g.get("final") else "")
    d.text((W / 2, cy + 150 * S2), st, font=_font("inter-latin-700-normal", 26 * S2), fill=ICE, anchor="mm")
    fins = [r for r in (g.get("finStats") or []) if r.get("pos") != "MV" and r.get("p")]
    line = ("Suomalaiset: " + ", ".join(f"{short_name(r['name'])} {r['g']}+{r['a']}" for r in sorted(fins, key=lambda r: -r["p"])[:4])) if fins else "Maalit, maalikooste ja suomalaiset – punalamppu.com"
    yb = H - 66 * S2
    d.rectangle((0, yb - 46 * S2, W, H), fill=(18, 27, 37))
    d.text((56 * S2, yb), line, font=_fit(d, line, "inter-latin-500-normal", 30 * S2, W - 112 * S2), fill=INK, anchor="lm")
    _save(im, path)


def og_player(path, name, t, posn, tiles, season):
    im = _canvas(COLORS.get(t) if t else None)
    d = ImageDraw.Draw(im)
    _brand(d, 56 * S2, 46 * S2, 56 * S2)
    d.text((W - 56 * S2, 74 * S2), f"Kausi {season}", font=_font("inter-latin-500-normal", 28 * S2), fill=INK, anchor="rm")
    bs = 150 * S2
    x, y = 56 * S2, 170 * S2
    d.rounded_rectangle((x, y, x + bs, y + bs), 34 * S2, fill=_hex(COLORS.get(t, "#2a3646")))
    d.text((x + bs / 2, y + bs / 2 + 4 * S2), t or "–", font=_font("barlow-condensed-latin-800-normal", 66 * S2), fill="white", anchor="mm")
    tx = x + bs + 36 * S2
    d.text((tx, y + 58 * S2), name, font=_fit(d, name, "fraunces-latin-700-normal", 92 * S2, W - tx - 56 * S2), fill=INK, anchor="lm")
    d.text((tx, y + 126 * S2), f"{tname(t) if t else 'Ei NHL-joukkuetta'} · {posn}", font=_font("inter-latin-500-normal", 32 * S2), fill=(210, 222, 234), anchor="lm")
    tw_, gap, ty = (W - 112 * S2 - 3 * 20 * S2) / 4, 20 * S2, 382 * S2
    fv, fl = _font("barlow-condensed-latin-800-normal", 104 * S2), _font("inter-latin-500-normal", 26 * S2)
    for i, (lbl, val) in enumerate(tiles):
        x0 = 56 * S2 + i * (tw_ + gap)
        d.rounded_rectangle((x0, ty, x0 + tw_, ty + 190 * S2), 24 * S2, fill=(18, 27, 37), outline=(34, 48, 64), width=2 * S2)
        vt = str(val if val not in (None, "") else "–")
        d.text((x0 + 28 * S2, ty + 82 * S2), vt, font=_fit(d, vt, "barlow-condensed-latin-800-normal", 104 * S2, tw_ - 56 * S2), fill=INK, anchor="lm")
        d.text((x0 + 30 * S2, ty + 158 * S2), lbl, font=fl, fill=MUTE, anchor="lm")
    _save(im, path)


FOLLOW = [("google", "Google", "https://www.google.com/preferences/source?q=punalamppu.com"),
          ("bsky", "Bluesky", "https://bsky.app/profile/punalamppu.bsky.social"),
          ("tg", "Telegram", "https://t.me/punalamppu"),
          ("rss", "RSS", "/rss.xml")]
SHARE_PATHS = re.compile(r"^/(uutiset/[^/]+/|koosteet/\d{4}-\d\d-\d\d/|tulokset/\d{4}-\d\d-\d\d/|ottelut/[^/]+\.html|suomalaiset/[^/]+\.html|nhl-helsinki-2026/|nhl-[a-z0-9-]+-20\d\d/|nhl-tapahtumat/)$")


def _ext(h):
    return "" if h.startswith("/") else ' target="_blank" rel="noopener"'


def share_bar(path, title, where="top"):
    """Jakopainikkeet: lukija jakaa sivun omiin kanaviinsa. Linkkiin utm_source, jotta jaot näkyvät kävijätilastoissa."""
    from urllib.parse import quote
    base = CFG["baseUrl"].rstrip("/")
    def u(src):
        return quote(f"{base}{path}?utm_source={src}&utm_medium=jako", safe="")
    t = quote(re.sub(r"\s*\|\s*Punalamppu$", "", title), safe="")
    items = [("wa", "WhatsApp", f"https://wa.me/?text={t}%20{u('whatsapp')}"),
             ("fb", "Facebook", f"https://www.facebook.com/sharer/sharer.php?u={u('facebook')}"),
             ("x", "X", f"https://x.com/intent/post?text={t}&url={u('x')}"),
             ("tg", "Telegram", f"https://t.me/share/url?url={u('telegram')}&text={t}"),
             ("bsky", "Bluesky", f"https://bsky.app/intent/compose?text={t}%20{u('bluesky')}"),
             ("threads", "Threads", f"https://www.threads.net/intent/post?text={t}%20{u('threads')}")]
    btns = "".join(f'<a class="sh sh-{k}" href="{h}" target="_blank" rel="noopener" aria-label="Jaa: {n}" title="Jaa: {n}">{ic(k)}<span>{n}</span></a>' for k, n, h in items)
    return (f'<div class="sharebar sb-{where}" role="group" aria-label="Jaa juttu"><span class="shl">{ic("share")}Jaa</span>'
            f'<button type="button" class="sh sh-native" data-share hidden>{ic("share")}<span>Jaa…</span></button>{btns}'
            f'<button type="button" class="sh sh-copy" data-copy="{base}{path}" aria-label="Kopioi linkki" title="Kopioi linkki">{ic("link")}<span>Kopioi linkki</span></button></div>')


def follow_list():
    """Google-painike näytetään vasta, kun config.json:ssa googlePreferred on true (Google listaa sivuston suosikkilähteisiin)."""
    return [x for x in FOLLOW if x[0] != "google" or CFG.get("googlePreferred")]


def follow_box():
    fl = follow_list()
    g = fl[0] if fl and fl[0][0] == "google" else None
    rest = "".join(f'<a class="fol fol-{k}" href="{h}"{_ext(h)}>{ic(k)}<span>{n}</span></a>' for k, n, h in fl if k != "google")
    if g:
        return ('<section class="box followbox"><div class="fb-txt"><b>Älä missaa yön suomalaisia</b>'
                '<span>Valitse Punalamppu suosikkilähteeksi, niin Google näyttää juttujamme hakutuloksissa ja Discoverissa useammin.</span></div>'
                f'<a class="gpref" href="{g[2]}" target="_blank" rel="noopener">{ic("google")}<span>Lisää suosikkilähteeksi Googlessa</span></a>'
                f'<div class="fol-row"><span class="mute">Seuraa myös:</span>{rest}</div></section>')
    return ('<section class="box followbox"><div class="fb-txt"><b>Älä missaa yön suomalaisia</b>'
            '<span>Yön suomalaiskooste joka aamu heti, kun viimeinen ottelu on pelattu.</span></div>'
            f'<div class="fol-row">{rest}</div></section>')


SHARE_JS = ("<script>(function(){var d=document;d.querySelectorAll('[data-share]').forEach(function(b){if(navigator.share){b.hidden=false;"
            "b.addEventListener('click',function(){navigator.share({title:d.title.replace(/\\s*\\|\\s*Punalamppu$/,''),url:location.href.split('?')[0]+'?utm_source=jakovalikko&utm_medium=jako'}).catch(function(){})})}});"
            "d.querySelectorAll('[data-copy]').forEach(function(b){b.addEventListener('click',function(){var u=b.getAttribute('data-copy'),s=b.querySelector('span'),o=s.textContent;"
            "function ok(){b.classList.add('done');s.textContent='Kopioitu!';setTimeout(function(){b.classList.remove('done');s.textContent=o},1800)}"
            "if(navigator.clipboard)navigator.clipboard.writeText(u).then(ok,function(){prompt('Kopioi linkki:',u)});else prompt('Kopioi linkki:',u)})});"
            "var f=d.querySelector('.sharefab');if(f){f.addEventListener('click',function(){if(navigator.share){navigator.share({title:d.title.replace(/\\s*\\|\\s*Punalamppu$/,''),url:location.href.split('?')[0]+'?utm_source=jakovalikko&utm_medium=jako'}).catch(function(){})}"
            "else{var t=d.querySelector('.sb-bottom');if(t)t.scrollIntoView({behavior:'smooth',block:'center'})}});"
            "var top=d.querySelector('.sb-top'),bot=d.querySelector('.sharebox'),past=false,near=false;function upd(){f.classList.toggle('show',past&&!near)}"
            "if('IntersectionObserver'in window){if(top)new IntersectionObserver(function(e){past=!e[0].isIntersecting&&e[0].boundingClientRect.top<0;upd()}).observe(top);"
            "if(bot)new IntersectionObserver(function(e){near=e[0].isIntersecting||e[0].boundingClientRect.top<0;upd()},{rootMargin:'0px 0px 120px 0px'}).observe(bot)}else f.classList.add('show')}})()</script>")


def inject_share(path, title, body):
    if not SHARE_PATHS.match(path):
        return body, ""
    bar = share_bar(path, title, "top")
    i = body.find("</h1>")
    if i < 0:
        return body, ""
    i += 5
    hdr = body.find("</header>", i)
    if 0 <= hdr < i + 800 and body.rfind("<header", 0, i) > body.rfind("</header>", 0, i):
        i = hdr + 9
    else:
        m = re.match(r"\s*<p class='(byline|kdate|gnote)'>.*?</p>", body[i:], re.S)
        if m:
            i += m.end()
    bottom = ('<section class="box sharebox"><h2 class="shh">Jaa juttu kavereille</h2>' + share_bar(path, title, "bottom") + "</section>"
              + follow_box()
              + f'<button type="button" class="sharefab" aria-label="Jaa juttu">{ic("share")}<span>Jaa</span></button>' + SHARE_JS)
    return body[:i] + bar + body[i:], bottom


def page(title, desc, path, body, jsonld=None, og=None):
    base = CFG["baseUrl"].rstrip("/")
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    body, share_bottom = inject_share(path, title, body)
    is_art = path.startswith(("/uutiset/", "/koosteet/")) and path.count("/") == 3
    pubm = re.search(r'"datePublished": ?"([^"]+)"', ld) if is_art else None
    ogtype = "article" if is_art else "website"
    artmeta = (f'<meta property="article:published_time" content="{pubm.group(1)}">' if pubm else "")
    return f"""<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{base}{path}"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="{ogtype}">{artmeta}<meta property="og:url" content="{base}{path}"><meta property="og:locale" content="fi_FI">
<meta property="og:image" content="{base}{og or '/og.png'}"><meta property="og:image:width" content="{OG_SIZES.get(og, (1200, 630))[0]}"><meta property="og:image:height" content="{OG_SIZES.get(og, (1200, 630))[1]}"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico?v=2" sizes="any"><link rel="icon" href="/favicon.svg?v=2" type="image/svg+xml"><link rel="icon" href="/favicon-48.png?v=2" sizes="48x48" type="image/png"><link rel="icon" href="/favicon-96.png?v=2" sizes="96x96" type="image/png"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=2"><link rel="manifest" href="/manifest.webmanifest"><link rel="alternate" type="application/rss+xml" title="Punalamppu – suomalaiset yön NHL-kierroksella" href="/rss.xml"><meta name="theme-color" content="#07090C"><meta name="robots" content="max-image-preview:large"><link rel="stylesheet" href="/static.css?v=4"><script>try{{var t=localStorage.getItem("pl-theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script><link rel="stylesheet" href="/theme.css?v=7">{ld}</head>
<body><div class="wrap">{site_header(path)}
<main>{boxify(body)}{share_bottom}</main>{footer()}</div><script data-goatcounter="https://punalamppu.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script><script>if("serviceWorker"in navigator)addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{{}}))</script></body></html>"""


MENU_GROUPS = [
    ("NHL", [("/", "score", "Yön tulokset"), ("/otteluohjelma/", "cal", "Tulevat ottelut"), ("/sarjataulukko/", "table", "Sarjataulukko"),
             ("/pisteporssi/", "trophy", "Pistepörssi"), ("/joukkueet/", "shield", "Joukkueet"), ("/pudotuspelit/", "chart", "Pudotuspelit"),
             ("/tulokset/", "archive", "Tulosarkisto")]),
    ("Suomalaiset", [("/suomalaiset/", "flagfi", "Suomalaiset"), ("/#suomalaiset", "star", "Yön suomalaiset"), ("/koosteet/", "play", "Päivän koosteet"),
                     ("/uutiset/", "news", "Uutiset"), ("/virstanpylvaat/", "trophy", "Virstanpylväät"), ("/kaikkien-aikojen-suomalaiset/", "star", "Kaikkien aikojen")]),
    ("Katso", [("/nhl-tv/", "tv", "TV-lähetykset"), ("/nhl-tv/#ilmaisottelut", "play", "Ilmaisottelut"), ("/nhl-tapahtumat/", "pin", "Tapahtumat")]),
]
BAR = [("/", "score", "Tulokset"), ("/otteluohjelma/", "cal", "Ohjelma"), ("/suomalaiset/", "flagfi", "Suomalaiset"), ("/uutiset/", "news", "Uutiset")]


def menu_html():
    """Mobiilin alapalkki ja kaikkien kategorioiden valikkopaneeli (myös tietokoneella yläreunan Valikko-painikkeesta)."""
    tod = now_utc().astimezone(HEL).date()
    nxt = sorted((e for e in CFG.get("events") or [] if e.get("end", e["start"]) >= tod.isoformat()), key=lambda e: e["start"])
    nxt_html = ""
    if nxt:
        e = nxt[0]
        days = (dt.date.fromisoformat(e["start"]) - tod).days
        when = "käynnissä" if days <= 0 else ("huomenna" if days == 1 else f"{days} päivän päästä")
        nxt_html = (f'<a class="mnext" href="/{e["slug"]}/">{ic("pin")}<span><small>Seuraava tapahtuma · {when}</small>'
                    f'<b>{esc(e["short"])}</b></span>{ic("chev")}</a>')
    groups = "".join(f'<h3>{esc(g)}</h3><div class="mgrid">' + "".join(
        f'<a href="{h}">{ic(i_)}<span>{esc(t)}</span></a>' for h, i_, t in items) + "</div>" for g, items in MENU_GROUPS)
    follow = "".join(f'<a href="{h}"{_ext(h)}>{ic(k)}<span>{n}</span></a>' for k, n, h in follow_list() if k != "google")
    bar = "".join(f'<a href="{h}" data-p="{h}">{ic(i_)}<span>{t}</span></a>' for h, i_, t in BAR)
    return ('<div class="mbar" role="navigation" aria-label="Pikavalikko">' + bar
            + f'<button type="button" class="mbar-menu" data-menu aria-haspopup="dialog" aria-controls="mmenu">{ic("menu")}<span>Valikko</span></button></div>'
            + '<dialog class="mmenu" id="mmenu" aria-label="Kaikki sivut"><div class="mm-in">'
            + f'<div class="mm-top"><b>Kaikki sivut</b><button type="button" class="mm-x" data-close aria-label="Sulje valikko">{ic("close")}</button></div>'
            + f'<form class="mm-q" action="/" method="get" role="search">{ic("search")}<input type="search" name="q" placeholder="Hae pelaajaa tai joukkuetta" aria-label="Hae pelaajaa tai joukkuetta"></form>'
            + nxt_html + groups
            + f'<h3>Seuraa</h3><div class="mfollow">{follow}</div></div></dialog>'
            + "<script>(function(){var d=document,m=d.getElementById('mmenu');if(!m)return;"
              "function op(){if(m.showModal)m.showModal();else m.setAttribute('open','');d.documentElement.classList.add('mm-open')}"
              "function cl(){if(m.close)m.close();else m.removeAttribute('open');d.documentElement.classList.remove('mm-open')}"
              "d.querySelectorAll('[data-menu]').forEach(function(b){b.addEventListener('click',op)});"
              "m.querySelector('[data-close]').addEventListener('click',cl);"
              "m.addEventListener('click',function(e){if(e.target===m)cl()});m.addEventListener('close',function(){d.documentElement.classList.remove('mm-open')});"
              "m.querySelectorAll('a').forEach(function(a){a.addEventListener('click',function(){cl()})});"
              "var p=location.pathname;d.querySelectorAll('.mbar a[data-p]').forEach(function(a){var h=a.getAttribute('data-p');"
              "if(h===p||(h!=='/'&&p.indexOf(h)===0))a.classList.add('on')});"
              "m.querySelectorAll('.mgrid a').forEach(function(a){var h=a.getAttribute('href');if(h===p)a.classList.add('on')})})()</script>")


def footer():
    return menu_html() + ('<footer class="foot"><div class="fgrid">'
            '<div class="fbrand"><a class="brand sm" href="/"><img src="/logo-mark.svg" alt="" width="26" height="26"><span>PUNALAMPPU</span></a>'
            '<p>Yön NHL-tulokset, maalikoosteet ja suomalaiset suomeksi. Päivittyy automaattisesti joka yö ja aamu.</p></div>'
            '<div><h4>NHL</h4><a href="/">Yön tulokset</a><a href="/tulokset/">Tulokset päivittäin</a><a href="/joukkueet/">Joukkueet</a><a href="/otteluohjelma/">Otteluohjelma</a><a href="/sarjataulukko/">Sarjataulukko</a><a href="/pisteporssi/">Pistepörssi</a><a href="/pudotuspelit/">Pudotuspelitodennäköisyydet</a><a href="/ottelut/">Otteluarkisto</a></div>'
            '<div><h4>Suomalaiset</h4><a href="/suomalaiset/">Kaikki suomalaiset</a><a href="/uutiset/">Uutiset</a><a href="/koosteet/">Päivittäiset koosteet</a><a href="/#suomalaiset">Yön suomalaistilastot</a><a href="/virstanpylvaat/">Virstanpylväät</a><a href="/kaikkien-aikojen-suomalaiset/">Kaikkien aikojen suomalaiset</a><a href="/kalenteri/suomalaiset.ics">Kalenteri (.ics)</a><a href="/rss.xml">RSS-syöte</a></div>'
            '<div><h4>Katso NHL:ää</h4><a href="/nhl-tv/">NHL tv-lähetykset</a><a href="/nhl-tv/#ilmaisottelut">Ilmaisottelut</a><a href="/nhl-tapahtumat/">NHL-tapahtumat</a><a href="/nhl-helsinki-2026/">NHL Helsinki 2026</a></div>'
            '<div><h4>Sivusto</h4><a href="/tietoa.html">Tietoa sivustosta</a><a href="/yhteys.html">Ota yhteyttä</a><a href="/tietosuoja.html">Tietosuoja</a></div>'
            '</div>'
            + '<div class="ffollow"><span>Seuraa Punalamppua</span>' + "".join(
                f'<a class="fol fol-{k}" href="{h}"{_ext(h)} aria-label="{"Lisää suosikkilähteeksi Googlessa" if k == "google" else n}">{ic(k)}<span>{"Suosikkilähteeksi Googlessa" if k == "google" else n}</span></a>'
                for k, n, h in follow_list()) + '</div>'
            f'<p class="legal">{esc(CFG["siteName"])} on itsenäinen harrastussivusto, jolla ei ole yhteyttä National Hockey Leagueen (NHL) '
            'tai sen joukkueisiin. NHL ja joukkueiden nimet ovat omistajiensa tavaramerkkejä. Tulos- ja tilastotiedot: NHL.com. '
            'Edistyneet tilastot: MoneyPuck.com. Maalikoosteet: NHL.com. '
            'Sivusto käyttää tekoälyä: sivusto ja sen automaattiset koosteet on tehty tekoälyn avulla, ja ylläpitäjä tarkastaa sisällön aina sitä muutettaessa. <a href="/tietoa.html#tekoaly">Lue lisää</a>.</p></footer>')


def tname(a):
    return TEAMS.get(a, (a, a))[0]


def game_slug(gd, g):
    return f"{gd}-{g['away'].lower()}-{g['home'].lower()}"


def yt_url(gd, g):
    y, m, d = gd.split("-")
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    q = f"NHL Highlights | {TEAMS.get(g['away'], ('', g['away']))[1]} vs. {TEAMS.get(g['home'], ('', g['home']))[1]} | {months[int(m) - 1]} {d}, {y}"
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)


NHL_PLAYER = "https://players.brightcove.net/6415718365001/D3UCGynRWU_default/index.html?videoId="  # NHL.comin oma upotuslinkki ("Embed Video")


def nhl_vid(g):
    m = re.search(r"(\d{10,})/?$", g.get("recapUrl") or "")
    return m.group(1) if m else ""


def has_video(g):
    return bool(nhl_vid(g) or (g.get("videoId") and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", g["videoId"])))


def clip_btn(x, label="Video"):
    c = x.get("clip") or ""
    if not re.fullmatch(r"\d{6,16}", c):
        return ""
    return f"<button type='button' class='clipb' data-clip='{c}' onclick='kaClip(this)' aria-label='Katso maali videona (NHL.com)'>{ic('play')}{esc(label)}</button>"


CLIP_JS = ("<script>function kaClip(b){var li=b.closest('li')||b.parentNode;var n=document.createElement('div');n.className='clipv';"
           "n.innerHTML='<iframe src=\"" + NHL_PLAYER + "'+b.dataset.clip+'&autoplay=true\" title=\"Maali – NHL.com\" allow=\"autoplay; encrypted-media; picture-in-picture; fullscreen\" allowfullscreen></iframe><p class=\"mute\">Video: NHL.com</p>';"
           "li.insertAdjacentElement('afterend',n);b.remove();}</script>")


def backfill_clips(max_days=8):
    """Hakee maalivideoiden tunnisteet jo arkistoiduille otteluille (video ilmestyy usein vasta ottelun jälkeen)."""
    if FIXTURES:
        return
    adir = os.path.join(DATA, "archive")
    done = 0
    for fn in sorted(os.listdir(adir), reverse=True):
        if done >= max_days or not fn.endswith(".json"):
            continue
        path = os.path.join(adir, fn)
        a = load_json(path, {})
        need = any(("clip" not in x or (x.get("fin") and not x.get("clip"))) for g in (a.get("games") or {}).values() for x in g.get("goals") or [])
        if not need or a.get("clipTries", 0) >= 3:
            continue
        d = a.get("gameDate") or fn[:-5]
        sc = get(f"{API}/score/{d}") or {}
        done += 1
        a["clipTries"] = a.get("clipTries", 0) + 1
        idx = {}
        for g in sc.get("games") or []:
            for x in g.get("goals") or []:
                idx[(team(x.get("teamAbbrev")), x.get("timeInPeriod"), str(x.get("period") or (x.get("periodDescriptor") or {}).get("number")))] = x
        for g in (a.get("games") or {}).values():
            for x in g.get("goals") or []:
                per = "4" if x.get("p") == "JA" else x.get("p")
                src = idx.get((x.get("team"), x.get("t"), per))
                if src:
                    x["clip"] = str(src.get("highlightClip") or "")
                    x["gtd"] = src.get("goalsToDate")
                else:
                    x.setdefault("clip", "")
        save_json(path, a)
    if done:
        log("maalivideot: päivitetty", done, "päivää")


def video_block(g, gd):
    vid = g.get("videoId")
    nv = nhl_vid(g)
    if nv:
        return (f'<section id="kooste" class="yt" data-id="{nv}"><button type="button" class="play" onclick="kaNHL(this.parentNode)"><span>{ic("play")}</span>Katso maalikooste</button>'
                f'<p class="mute">Video: NHL.com (NHL:n virallinen upotussoitin). Video ladataan NHL:n palvelusta vasta painettaessa.</p></section>'
                '<script>function kaNHL(d){d.innerHTML=\'<iframe src="' + NHL_PLAYER + '\'+d.dataset.id+\'&autoplay=true" title="Maalikooste – NHL.com" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe><p class="mute">Video: NHL.com</p>\'}</script>')
    if not vid or not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
        return (f'<section id="kooste" class="yt wait"><b>{ic("clock")}Maalikooste tulossa</b>'
                '<p class="mute">Kooste ilmestyy tälle sivulle automaattisesti, kun NHL julkaisee sen – yleensä noin tunnin kuluessa ottelun päättymisestä.</p></section>')
    return (f'<section id="kooste" class="yt" data-id="{vid}"><button type="button" class="play" onclick="kaYT(this.parentNode)"><span>{ic("play")}</span>Katso maalikooste</button>'
            f'<p class="mute">Video: NHL / YouTube. Video ladataan YouTubesta vasta painettaessa (YouTube voi tällöin asettaa evästeitä).</p></section>'
            '<script>function kaYT(d){d.innerHTML=\'<iframe src="https://www.youtube-nocookie.com/embed/\'+d.dataset.id+\'?autoplay=1&rel=0&playsinline=1" title="Maalikooste – NHL / YouTube" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe><p class="mute">Video: NHL / YouTube</p>\'}</script>')


def fi_date(gd):
    y, m, d = gd.split("-")
    wd = ["maanantai", "tiistai", "keskiviikko", "torstai", "perjantai", "lauantai", "sunnuntai"][dt.date(int(y), int(m), int(d)).weekday()]
    return f"{wd} {int(d)}.{int(m)}.{y}"


def score_txt(g):
    s = f"{g['awayScore']}–{g['homeScore']}"
    return s + (f" {g['final']}" if g.get("final") else "")


def fin_table(g, slugs):
    rows = g.get("finStats") or []
    if not rows:
        return ""
    lk = lambda n: f'<a href="/suomalaiset/{slugs[n]}.html">{esc(n)}</a>' if n in slugs else esc(n)
    sk = sorted([r for r in rows if r.get("pos") != "MV"], key=lambda r: (-r.get("p", 0), -r.get("g", 0)))
    gk = [r for r in rows if r.get("pos") == "MV"]
    out = f"<h2>{FLAG}Suomalaiset ottelussa</h2>"
    if sk:
        pm = lambda v: "–" if v is None else (f"+{v}" if v > 0 else str(v))
        out += ("<div class='tw'><table class='t'><tr><th>Pelaaja</th><th>M</th><th>S</th><th>P</th><th>+/-</th><th>L</th><th>Aika</th></tr>"
                + "".join(f"<tr><td>{lk(r['name'])} <span class='mute'>{esc(r['team'])}</span></td><td>{r['g']}</td><td>{r['a']}</td><td><b>{r['p']}</b></td>"
                          f"<td>{pm(r.get('pm'))}</td><td>{r.get('sog') if r.get('sog') is not None else '–'}</td><td>{esc(r.get('toi') or '')}</td></tr>" for r in sk)
                + "</table></div>")
    if gk:
        dec = {"W": "voitto", "L": "tappio", "O": "JA-tappio"}
        out += ("<div class='tw' style='margin-top:8px'><table class='t'><tr><th>Maalivahti</th><th>Torjunnat</th><th>TO%</th><th>Tulos</th></tr>"
                + "".join(f"<tr><td>{lk(r['name'])} <span class='mute'>{esc(r['team'])}</span></td><td>{r.get('saves', '–')}/{r.get('shots', '–')}</td>"
                          f"<td><b>{(('%.3f' % (r['saves'] / r['shots'])).lstrip('0')) if r.get('shots') and r.get('saves') is not None else '–'}</b></td><td>{esc(dec.get(r.get('dec'), ''))}</td></tr>" for r in gk)
                + "</table></div>")
    return out


def render_game_page(gd, g, slugs, others=()):
    a, h = tname(g["away"]), tname(g["home"])
    title = f"{a} – {h} {score_txt(g)} ({fi_date(gd).split(' ', 1)[1]}) | {CFG['siteName']}"
    scorers = ", ".join(sorted({x['who'].split(' ')[-1] for x in g.get('goals', []) if x.get('who')}))
    desc = f"NHL {fi_date(gd)}: {a} – {h} {score_txt(g)}. Maalintekijät: {scorers or '–'}. Maalit, maalivahdit ja maalikooste."
    rows = []
    for x in g.get("goals", []):
        who = esc(x["who"])
        if x["who"] in slugs:
            who = f'<a href="/suomalaiset/{slugs[x["who"]]}.html">{who}</a> <span class="fi">FIN</span>'
        ast = f' <span class="mute">({esc(", ".join(x.get("ast") or []))})</span>' if x.get("ast") else ""
        tag = f' <span class="tag">{esc(x["tag"])}</span>' if x.get("tag") else ""
        per = "JA" if x["p"] == "JA" else f"{x['p']}. erä"
        rows.append(f"<li class='grow'><span class='gt'>{per}<br>{esc(x['t'])}</span>{tbadge(x['team'], 'mini')}<span>{who}{tag}{ast}</span>{clip_btn(x)}</li>")
    stars = "".join(f"<li class='grow'><span class='gt'>{s.get('star') or 1}. tähti</span>{tbadge(s['team'], 'mini')}<span>{esc(s['name'])} <span class='mute'>– {esc(star_line(s))}</span></span></li>" for s in g.get("threeStars", []))
    aw = (g.get("awayScore") or 0) > (g.get("homeScore") or 0)
    fin = "Päättyi" + (f" · {g['final']}" if g.get("final") else "")
    body = f"""<article><header class="ghero"><p class="gdate">{esc(fi_date(gd).capitalize())}{(' · ' + ic('pin') + esc(g['venue'])) if g.get('venue') else ''}</p>
<div class="score"><div class="team">{tbadge(g['away'], 'badge lg')}<b>{esc(a)}</b><small>vieras</small></div>
<div class="mid"><div class="nums"><span class="{'' if aw else 'l'}">{g.get('awayScore')}</span>–<span class="{'l' if aw else ''}">{g.get('homeScore')}</span></div><div class="fin">{esc(fin)}</div></div>
<div class="team">{tbadge(g['home'], 'badge lg')}<b>{esc(h)}</b><small>koti</small></div></div>
<h1>{esc(a)} – {esc(h)} {esc(score_txt(g))}</h1>{f'<p class="gnote">{esc(g["note"])}</p>' if g.get('note') else ''}</header>
{video_block(g, gd)}
{fin_table(g, slugs)}
<h2>Maalit</h2><ol class="rows">{''.join(rows) or '<li class="mute">Ei maalitietoja.</li>'}</ol>{CLIP_JS if any(x.get("clip") for x in g.get("goals", [])) else ""}
{f'<h2>Maalivahdit</h2><p>{ic("goalie")}{esc(g["goalies"])}</p>' if g.get('goalies') else ''}
{f'<h2>Ottelun tähdet</h2><ul class="rows">{stars}</ul>' if stars else ''}
{('<h2>Saman yön muut ottelut</h2><ul class="rows">' + ''.join(f"<li><a class='mrow' href='/ottelut/{game_slug(gd, o)}.html'>{tbadge(o['away'], 'mini')}<span>{esc(tname(o['away']))} – {esc(tname(o['home']))}</span>{tbadge(o['home'], 'mini')}<b>{esc(score_txt(o))}</b>{ic('play', 'ic vid') if has_video(o) else ''}{ic('chev')}</a></li>" for o in others) + '</ul>') if others else ''}
</article>"""
    jsonld = {"@context": "https://schema.org", **sports_event(g, gd, desc=desc, url=CFG["baseUrl"].rstrip("/") + f"/ottelut/{game_slug(gd, g)}.html")}
    return title, desc, body, jsonld

# kotikaupungit tapahtumien rakenteiseen dataan (schema.org/SportsEvent -> location.address)
TEAM_CITY = {"ANA": ("Anaheim", "CA", "US"), "BOS": ("Boston", "MA", "US"), "BUF": ("Buffalo", "NY", "US"), "CGY": ("Calgary", "AB", "CA"),
    "CAR": ("Raleigh", "NC", "US"), "CHI": ("Chicago", "IL", "US"), "COL": ("Denver", "CO", "US"), "CBJ": ("Columbus", "OH", "US"),
    "DAL": ("Dallas", "TX", "US"), "DET": ("Detroit", "MI", "US"), "EDM": ("Edmonton", "AB", "CA"), "FLA": ("Sunrise", "FL", "US"),
    "LAK": ("Los Angeles", "CA", "US"), "MIN": ("Saint Paul", "MN", "US"), "MTL": ("Montréal", "QC", "CA"), "NSH": ("Nashville", "TN", "US"),
    "NJD": ("Newark", "NJ", "US"), "NYI": ("Elmont", "NY", "US"), "NYR": ("New York", "NY", "US"), "OTT": ("Ottawa", "ON", "CA"),
    "PHI": ("Philadelphia", "PA", "US"), "PIT": ("Pittsburgh", "PA", "US"), "SJS": ("San Jose", "CA", "US"), "SEA": ("Seattle", "WA", "US"),
    "STL": ("St. Louis", "MO", "US"), "TBL": ("Tampa", "FL", "US"), "TOR": ("Toronto", "ON", "CA"), "UTA": ("Salt Lake City", "UT", "US"),
    "VAN": ("Vancouver", "BC", "CA"), "VGK": ("Las Vegas", "NV", "US"), "WSH": ("Washington", "DC", "US"), "WPG": ("Winnipeg", "MB", "CA")}
# käsin lisätyt, vahvistetut matkatiedot (esim. kolmosmaalivahti ei näy NHL-kokoonpanossa)
TRAVEL_NOTES = {("SEA", "2026-11-12"): "Seattle kutsui maalivahti Niklas \"Nikke\" Kokon AHL:n Coachella Valley Firebirdsista mukaan Suomen-matkalle. Hän on joukkueen kolmas maalivahti, mutta ei virallisesti NHL-kokoonpanossa.",
                ("SEA", "2026-11-14"): "Seattle kutsui maalivahti Niklas \"Nikke\" Kokon AHL:n Coachella Valley Firebirdsista mukaan Suomen-matkalle. Hän on joukkueen kolmas maalivahti, mutta ei virallisesti NHL-kokoonpanossa."}
GS_EXTRA = {"SEA": [("Niklas Kokko", "maalivahti, kutsuttu AHL:stä kolmanneksi maalivahdiksi Suomen-matkalle")]}
KOKKO_SRC = "https://x.com/SeattleKrakenPR/status/2119157964577951900"
NHL_ORG = {"@type": "SportsOrganization", "name": "National Hockey League (NHL)", "url": "https://www.nhl.com"}


def sports_event(g, d, desc=None, image=None, url=None, venue=None, address=None):
    """Täydellinen SportsEvent: Googlen suosittelemat kentät mukana (endDate, image, performer, organizer, location.address, description)."""
    base = CFG["baseUrl"].rstrip("/")
    a, h = tname(g["away"]), tname(g["home"])
    start = g.get("start") or (d + "T00:00:00Z")
    try:
        sdt = dt.datetime.fromisoformat(start.replace("Z", "+00:00"))
        end = (sdt + dt.timedelta(hours=3)).isoformat().replace("+00:00", "Z")
    except Exception:
        end = start
    if address is None:
        c = TEAM_CITY.get(g["home"])
        address = {"@type": "PostalAddress", "addressLocality": c[0], "addressRegion": c[1], "addressCountry": c[2]} if c else {"@type": "PostalAddress", "addressCountry": "US"}
    st = g.get("state")
    teams = [{"@type": "SportsTeam", "name": a}, {"@type": "SportsTeam", "name": h}]
    ev = {"@type": "SportsEvent", "name": f"{a} – {h}", "sport": "Jääkiekko",
          "startDate": start, "endDate": end,
          "eventStatus": "https://schema.org/EventPostponed" if st == "PPD" else ("https://schema.org/EventCancelled" if st == "CNCL" else "https://schema.org/EventScheduled"),
          "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
          "awayTeam": teams[0], "homeTeam": teams[1], "performer": teams, "organizer": NHL_ORG,
          "location": {"@type": "Place", "name": venue or g.get("venue") or f"{h} -kotiareena", "address": address},
          "image": [image or base + "/og.png"],
          "description": desc or f"NHL-runkosarjan ottelu {a} – {h} {fi_date(d)}. Tulos, maalit ja suomalaisten tehot suomeksi Punalampussa."}
    if url:
        ev["url"] = url
    return ev



def player_og(slug, name, t, posn, tiles, gd):
    if not Image:
        return None
    try:
        p_ = f"/og/suomalaiset/{slug}.png"
        og_player(os.path.join(OUT, p_.lstrip("/")), name, t, posn, tiles, season_label(gd))
        return p_
    except Exception as e:
        log("og-kuva epäonnistui", slug, e)
        return None


TEAMDATA = {}


def build_site(data):
    try:
        backfill_clips()
    except Exception as e:
        log("maalivideoiden haku epäonnistui", e)
    TEAMDATA.update(fetch_teams(now_utc()))
    hel_today = now_utc().astimezone(HEL).date()
    ALLTIME.update(fetch_alltime(now_utc()))
    try:
        compute_milestones(data, hel_today)
    except Exception as e:
        log("virstanpylväät epäonnistuivat", e)
    try:
        ODDS.update(playoff_odds(data))
    except Exception as e:
        log("pudotuspelisimulaatio epäonnistui", e)
    resolve_short_names(data, data["games"])
    for f in data["finns"] + data["finnGoalies"]:
        MILE_HTML[f[0]] = mile_html_for(f[0])
    rh, rt, rp = build_recap(data["gameDate"], data["games"], data, True) if data["games"] else ("", "", [])
    data["recap"] = rh
    hl = headline_for(data["games"], data) if data["games"] else ""
    if hl and rt:
        first, rest = (rt.split("\n", 1) + [""])[:2]
        rt = f"{hl}{'' if hl.endswith(('!', '.')) else '.'}\n{first}\n{rest}"
    data["odds"] = {a: round(v["p"], 3) for a, v in ODDS.items()}
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(WEB, OUT)
    try:
        TEAM_OF.update({f[0]: f[1] for f in data["finns"] + data["finnGoalies"]})
        SLUG_TEAM.update({tslug(t): t for t in TEAMS})
        publish_photos(data.get("finnSlugs") or {})
    except Exception as e:
        log("kuvien julkaisu epäonnistui", e)
    base = CFG["baseUrl"].rstrip("/")
    slugs = data["finnSlugs"]
    urls = ["/", "/ottelut/", "/suomalaiset/", "/tietoa.html", "/tietosuoja.html", "/yhteys.html"]
    gd = data["gameDate"]

    # --- etusivu: esirenderöity sisältö hakukoneille, JS korvaa sen
    items = "".join(f"<li>{esc(tname(g['away']))} – {esc(tname(g['home']))} <b>{esc(score_txt(g))}</b> · "
                    f"<a href='/ottelut/{game_slug(gd, g)}.html'>maalit ja kooste</a></li>" for g in data["games"])
    ssr = (f"<h2>Yön tulokset ({esc(fi_date(gd))})</h2><ul class='ssr'>{items or '<li>Ei otteluita.</li>'}</ul>")
    desc = (f"NHL-tulokset {fi_date(gd)}: " + "; ".join(f"{g['away']}–{g['home']} {score_txt(g)}" for g in data["games"][:6])
            if data["games"] else CFG["tagline"])
    idx = open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    idx = (idx.replace("{{SITE}}", esc(CFG["siteName"])).replace("{{TAGLINE}}", esc(CFG["tagline"]))
              .replace("{{DESC}}", esc(desc[:300])).replace("{{CANONICAL}}", base + "/").replace("{{SSR}}", ssr)
              .replace("{{FOOTER}}", footer()).replace("{{ICONS}}", ICONS))
    idx = idx.replace("{{JSONLD}}", json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": CFG["siteName"],
                                                 "url": base + "/", "inLanguage": "fi"}, ensure_ascii=False))
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(idx)
    save_json(os.path.join(OUT, "data.json"), data, pretty=False)
    save_json(os.path.join(OUT, "recap.json"), {"gameDate": data["gameDate"], "text": rt, "lines": rp, "games": len(data["games"]),
                                                "pending": len(data["pending"]), "url": f"/koosteet/{data['gameDate']}/"})

    # --- tieto- ja tietosuojasivut
    for fn in ("tietoa.html", "tietosuoja.html", "404.html", "yhteys.html"):
        p = os.path.join(OUT, fn)
        if os.path.exists(p):
            s = open(p, encoding="utf-8").read()
            s = (s.replace("{{SITE}}", esc(CFG["siteName"])).replace("{{BASE}}", base)
                  .replace("{{FORMKEY}}", esc(CFG.get("contactFormKey") or ""))
                  .replace("{{OWNER}}", esc(CFG.get("ownerName") or "Punalampun ylläpitäjä"))
                  .replace("{{FOOTER}}", footer()).replace("{{HEADER}}", site_header("/" + fn)))
            s = re.sub(r"(?s)<main>(.*?)</main>", lambda m: "<main>" + boxify(m.group(1)) + "</main>", s)
            open(p, "w", encoding="utf-8").write(s)

    # --- ottelusivut arkistosta
    os.makedirs(os.path.join(OUT, "ottelut"), exist_ok=True)
    days = []
    arch_days = {}
    if Image:
        try:
            og_default(os.path.join(OUT, "og.png"))
        except Exception as e:
            log("og-oletuskuva epäonnistui", e)
    for di, fn in enumerate(sorted(os.listdir(os.path.join(DATA, "archive")), reverse=True)):
        if not fn.endswith(".json"):
            continue
        a = load_json(os.path.join(DATA, "archive", fn), {})
        d = a.get("gameDate") or fn[:-5]
        glist = {}
        for g in (a.get("games") or {}).values():  # sama ottelu vain kerran (rikkaimmat tiedot)
            k = game_slug(d, g)
            if k not in glist or len(g.get("finStats") or []) + len(g.get("goals") or []) > len(glist[k].get("finStats") or []) + len(glist[k].get("goals") or []):
                glist[k] = g
        glist = list(glist.values())
        resolve_short_names(data, glist)
        arch_days[d] = glist
        lis = []
        for g in glist:
            title, desc_g, body, jl = render_game_page(d, g, slugs, [o for o in {game_slug(d, x): x for x in glist}.values() if game_slug(d, o) != game_slug(d, g)])
            path = f"/ottelut/{game_slug(d, g)}.html"
            ogp = None
            if Image and di < 4:
                try:
                    ogp = f"/og/ottelut/{game_slug(d, g)}.png"
                    og_game(os.path.join(OUT, ogp.lstrip("/")), d, g)
                except Exception as e:
                    log("og-kuva epäonnistui", path, e)
                    ogp = None
            if ogp:
                jl["image"] = [CFG["baseUrl"].rstrip("/") + ogp]
            open(os.path.join(OUT, path.lstrip("/")), "w", encoding="utf-8").write(page(title, desc_g, path, body, jl, ogp))
            urls.append(path)
            lis.append(f"<li><a class='mrow' href='{path}'>{tbadge(g['away'], 'mini')}<span>{esc(tname(g['away']))} – {esc(tname(g['home']))}</span>{tbadge(g['home'], 'mini')}<b>{esc(score_txt(g))}</b>{ic('chev')}</a></li>")
        if lis:
            days.append(f"<h2>{esc(fi_date(d).capitalize())}</h2><ul>{''.join(lis)}</ul><p class='small'><a href='/tulokset/{d}/'>Kaikki yön tulokset ja suomalaiset {ic('chev')}</a></p>")
    open(os.path.join(OUT, "ottelut", "index.html"), "w", encoding="utf-8").write(
        page(f"NHL-ottelut ja tulokset | {CFG['siteName']}", "Kaikki NHL-ottelut, tulokset, maalintekijät ja maalikoosteet suomeksi.",
             "/ottelut/", "<h1>NHL-ottelut ja tulokset</h1>" + ("".join(days) or "<p>Ei vielä otteluita.</p>")))

    # --- suomalaisten sivut
    os.makedirs(os.path.join(OUT, "suomalaiset"), exist_ok=True)
    rows = []
    for f in data["finns"]:
        name, t, pos, gp, g_, a_, p_ = f
        path = f"/suomalaiset/{slugs[name]}.html"
        title, desc_p, body, jl = render_player(name, t, pos, f, False, data, gd, slugs)
        body = body.replace("<p class='lead'>", photo_figure(name) + "<p class='lead'>", 1)
        if photo_ld(name):
            jl["@graph"][0]["image"] = photo_ld(name)
        ogp = photo_og(name) or player_og(slugs[name], name, t, {"P": "puolustaja", "H": "hyökkääjä"}.get(pos, pos), [("Ottelut", gp), ("Maalit", g_), ("Syötöt", a_), ("Pisteet", p_)], gd)
        open(os.path.join(OUT, path.lstrip("/")), "w", encoding="utf-8").write(page(title, desc_p, path, body, jl, ogp))
        urls.append(path)
        rows.append(f"<tr><td><a href='{path}'>{esc(name)}</a></td><td>{esc(t)}</td><td>{gp}</td><td>{g_}</td><td>{a_}</td><td><b>{p_}</b></td></tr>")
    for f in data["finnGoalies"]:
        name, t = f[0], f[1]
        path = f"/suomalaiset/{slugs[name]}.html"
        title, desc_p, body, jl = render_player(name, t, "MV", f, True, data, gd, slugs)
        body = body.replace("<p class='lead'>", photo_figure(name) + "<p class='lead'>", 1)
        if photo_ld(name):
            jl["@graph"][0]["image"] = photo_ld(name)
        ogp = photo_og(name) or player_og(slugs[name], name, t, "maalivahti", [("Ottelut", f[2]), ("V–H–JA", f"{f[3]}–{f[4]}–{f[5]}"), ("TO%", f[6]), ("PMK", f[7])], gd)
        open(os.path.join(OUT, path.lstrip("/")), "w", encoding="utf-8").write(page(title, desc_p, path, body, jl, ogp))
        urls.append(path)
    open(os.path.join(OUT, "suomalaiset", "index.html"), "w", encoding="utf-8").write(page(
        f"Suomalaiset NHL:ssä {season_label(gd)} – pisteet ja tilastot | {CFG['siteName']}",
        f"Kaikki suomalaiset NHL-pelaajat kaudella {season_label(gd)}: pisteet, maalit ja maalivahtitilastot päivittäin.",
        "/suomalaiset/",
        f"<h1>Suomalaiset NHL:ssä {season_label(gd)}</h1>" + cal_box("suomalaiset.ics", "Kaikki suomalaisten ottelut kalenteriin")
        + "<p class='small'><a href='/virstanpylvaat/'>Lähestyvät virstanpylväät</a> · <a href='/kaikkien-aikojen-suomalaiset/'>Kaikkien aikojen suomalaiset</a></p>"
        + f"<h2>Kenttäpelaajat</h2><div class='tw'><table class='t'><tr><th>Pelaaja</th><th>Joukkue</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>{''.join(rows)}</table></div>"
        + "<h2>Maalivahdit</h2><ul>" + "".join(f"<li><a href='/suomalaiset/{slugs[f[0]]}.html'>{esc(f[0])}</a> ({esc(f[1])}) {f[2]} ott., TO% {esc(f[6])}</li>" for f in data["finnGoalies"]) + "</ul>"))

    # --- hakusanojen mukaiset koostesivut
    sl = season_label(gd)

    def write(path, title, desc_, body):
        os.makedirs(os.path.join(OUT, path.strip("/")), exist_ok=True)
        open(os.path.join(OUT, path.strip("/"), "index.html"), "w", encoding="utf-8").write(page(title, desc_, path, body))
        urls.append(path)

    def plrow(i, p):
        nm = esc(p[0])
        if p[0] in slugs:
            nm = f"<a href='/suomalaiset/{slugs[p[0]]}.html'>{nm}</a> <span class='fi'>FIN</span>"
        return f"<tr><td>{i}. {nm}</td><td>{tbadge(p[1], 'mini')}</td><td>{p[2]}</td><td>{p[3]}</td><td>{p[4]}</td><td><b>{p[5]}</b></td></tr>"
    head = "<tr><th>Pelaaja</th><th>Joukkue</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>"
    sk = data["skaters"]
    by_g = sorted(sk, key=lambda x: (-x[3], -x[5]))[:20]
    top3 = ", ".join(f"{p[0]} {p[5]} p" for p in sk[:3])
    write("/pisteporssi/", f"NHL-pistepörssi {sl} – pisteet, maalit ja syötöt | {CFG['siteName']}",
          f"NHL:n pistepörssi kaudella {sl} päivittäin päivitettynä. Kärjessä: {top3}. Myös maalipörssi, syöttöpörssi ja suomalaiset.",
          f"<h1>NHL-pistepörssi {sl}</h1><p class='mute'>Päivitetty {esc(data['updated'][:10])}. Suomalaisten oma pörssi: <a href='/suomalaiset/'>suomalaiset NHL:ssä</a>.</p>"
          f"<h2>Pistepörssi – top 50</h2><div class='tw'><table class='t'>{head}{''.join(plrow(i + 1, p) for i, p in enumerate(sk[:50]))}</table></div>"
          f"<h2>Maalipörssi</h2><div class='tw'><table class='t'>{head}{''.join(plrow(i + 1, p) for i, p in enumerate(by_g))}</table></div>")
    srows = ""
    for dv in data["standings"]:
        tl = sorted(dv["teams"], key=lambda t: (-t[5], t[1]))
        srows += (f"<h2>{esc(dv['name'])} ({esc(dv['conf'])})</h2><table class='t'><tr><th>Joukkue</th><th>O</th><th>V</th><th>H</th><th>JA</th><th>P</th></tr>"
                  + "".join(f"<tr><td>{i + 1}. {esc(tname(t[0]))}</td><td>{t[1]}</td><td>{t[2]}</td><td>{t[3]}</td><td>{t[4]}</td><td><b>{t[5]}</b></td></tr>" for i, t in enumerate(tl))
                  + "</table>")
    write("/sarjataulukko/", f"NHL-sarjataulukko {sl} – divisioonat ja konferenssit | {CFG['siteName']}",
          f"NHL:n sarjataulukko kaudella {sl}: Atlantic, Metropolitan, Central ja Pacific. Päivittyy jokaisen ottelupäivän jälkeen.",
          f"<h1>NHL-sarjataulukko {sl}</h1><p class='mute'>Päivitetty {esc(data['updated'][:10])}. Villit kortit ja oma joukkue: <a href='/#sarjataulukko'>interaktiivinen taulukko</a>.</p>{srows}")
    days = {}
    for u in data["upcoming"]:
        days.setdefault(u["day"], []).append(u)
    orows = ""
    for d, lst in sorted(days.items()):
        orows += f"<h2>{esc(fi_date(d).capitalize())}</h2><ul>" + "".join(
            f"<li><b>{esc(fi_time(u['start']))}</b> {esc(tname(u['away']))} – {esc(tname(u['home']))}{(' · ' + esc(u['venue'])) if u.get('venue') else ''}"
            + (f" <span class='fins'>{FLAG}{esc(', '.join(short_name(n) for n in finn_by_team(data, u['away'], u['home'])))}</span>" if finn_by_team(data, u['away'], u['home']) else "")
            + "</li>" for u in sorted(lst, key=lambda x: x["start"] or "")) + "</ul>"
    # --- NHL tv-lähetykset ja ilmaisottelut
    free = data.get("freeTv") or []
    def frow(e):
        when = ""
        if e.get("start"):
            st_ = dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone(HEL)
            when = f"{['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su'][st_.weekday()]} {st_.day}.{st_.month}. klo {st_:%H.%M}"
        else:
            d_ = dt.date.fromisoformat(e["date"])
            when = f"{['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su'][d_.weekday()]} {d_.day}.{d_.month}."
        fins = finn_by_team(data, e["away"], e["home"])
        right = f"<b class='fsc'>{esc(e['score'])}</b>" if e.get("score") else ""
        inner = (f"<div class='ftop'><span class='gt'>{esc(when)}</span><span class='chan'>{esc(e['ch'])}</span></div>"
                 f"<div class='fmid'><span class='tm'>{tbadge(e['away'], 'mini')}{esc(tname(e['away']))}</span><span class='mute'>–</span><span class='tm'>{tbadge(e['home'], 'mini')}{esc(tname(e['home']))}</span>{right}</div>"
                 + (f"<div class='fins2'>{FLAG}{esc(', '.join(short_name(n) for n in fins))}</div>" if fins and e["status"] == "upcoming" else ""))
        return (f"<li class='frow'><a href='/ottelut/{e['slug']}.html'>{inner}</a></li>" if e.get("slug") else f"<li class='frow'>{inner}</li>")
    up_ = [e for e in free if e["status"] == "upcoming"]
    past_ = [e for e in free if e["status"] != "upcoming"][::-1]
    tv = CFG.get("tvInfo") or {}
    srcs = " · ".join(f"<a href='{esc(u)}' rel='noopener'>{esc(n)}</a>" for n, u in CFG.get("freeGamesSources") or [])
    nxt_free = up_[0] if up_ else None
    lead_free = (f"Seuraava ilmaisottelu: {tname(nxt_free['away'])} – {tname(nxt_free['home'])} ({nxt_free['ch']})." if nxt_free else "")
    faq_tv = [
        ("Mistä NHL näkyy Suomessa?", "Kaudella 2026–27 suurin osa otteluista näkyy Viaplayssa (noin 1 150 runkosarjaottelua). Disney+ näyttää 160 runkosarjaottelua ESPN:n lähetyksinä. Ilmaiskanavista MTV Sub näyttää yhden ottelun viikossa, yleensä sunnuntaisin, ja Star Channel valikoituja Disney+:n otteluita."),
        ("Näkyykö NHL ilmaiseksi?", "Kyllä, osa otteluista. MTV Sub näyttää NHL-ottelun lähes joka sunnuntai, ja Star Channel sekä Viaplay TV näyttävät yksittäisiä otteluita ilmaiseksi. Tulevat ilmaisottelut näet tältä sivulta."),
        ("Mistä näkee kaikki NHL-ottelut?", "Yksikään palvelu ei näytä Suomessa kaikkia otteluita. Viaplay näyttää suurimman osan, ja Disney+ näyttää 160 runkosarjaottelua yksinoikeudella."),
        ("Mihin aikaan NHL-ottelut alkavat Suomessa?", "Useimmat ottelut alkavat Suomen aikaa yöllä klo 1.30–5.00. Viikonloppuisin osa otteluista pelataan Suomen aikaa jo iltapäivällä tai illalla."),
    ]
    tvrows = "".join(f"<li><b>{esc(n)}</b><span>{esc(t)}</span></li>" for n, t in tv.get("items") or [])
    body_tv = (f"<h1>NHL tv-lähetykset Suomessa {esc(tv.get('season', ''))}</h1>"
               f"<p class='lead'>Missä NHL näkyy ja mitkä ottelut näkee ilmaiseksi? Kokosimme kauden lähetysoikeudet ja ilmaiskanavien ottelut samalle sivulle. {esc(lead_free)}</p>"
               f"<h2>Missä NHL näkyy</h2><ul class='tvlist'>{tvrows}</ul><p class='mute small'>{esc(tv.get('note', ''))}</p>"
               + (f"<p class='small'><a href='{esc(tv['more'][1])}' rel='noopener'>{esc(tv['more'][0])} {ic('chev')}</a></p>" if tv.get("more") else "")
               + f"<h2 id='ilmaisottelut'>Tulevat ilmaisottelut</h2>"
               + (f"<ul class='rows'>{''.join(frow(e) for e in up_)}</ul>" if up_ else "<p>Ei tiedossa olevia tulevia ilmaisotteluita.</p>")
               + f"<p class='mute small'>Kellonajat Suomen aikaa. Aika näkyy, kun NHL on vahvistanut ottelun aloitusajan. {esc(CFG.get('freeGamesNote', ''))}</p>"
               + (f"<h2>Kauden ilmaisottelut tähän mennessä</h2><ul class='rows'>{''.join(frow(e) for e in past_)}</ul>" if past_ else "")
               + "<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in faq_tv)
               + (f"<h2>Lähteet</h2><p class='small'>{srcs}</p>" if srcs else ""))
    tv_jl = {"@context": "https://schema.org", "@type": "FAQPage",
             "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq_tv]}
    os.makedirs(os.path.join(OUT, "nhl-tv"), exist_ok=True)
    open(os.path.join(OUT, "nhl-tv", "index.html"), "w", encoding="utf-8").write(page(
        f"NHL tv-lähetykset Suomessa {tv.get('season', '')} – missä NHL näkyy ja ilmaisottelut | {CFG['siteName']}",
        f"Missä NHL näkyy Suomessa kaudella {tv.get('season', '')}? Viaplay, Disney+ (ESPN), MTV Sub ja Star Channel. Katso myös tulevat NHL-ilmaisottelut kellonaikoineen.",
        "/nhl-tv/", body_tv, tv_jl))
    urls.append("/nhl-tv/")

    # --- NHL Helsinki 2026 (Global Series Finland)
    gs = [e for e in free if e["date"] in ("2026-11-12", "2026-11-14") and {e["away"], e["home"]} == {"CAR", "SEA"}]
    if gs:
        sk_by = {f[0]: f for f in data["finns"]}
        gk_by = {f[0]: f for f in data["finnGoalies"]}
        def finlist(t):
            out = []
            for n in finn_by_team(data, t):
                f = sk_by.get(n) or gk_by.get(n)
                line = (f"{f[3]} ott., {f[4]}+{f[5]}={f[6]}" if n in sk_by else f"maalivahti, {f[2]} ott., TO% {f[6]}") if f else ""
                link = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
                out.append(f"<li><div class='mrow'>{tbadge(t, 'mini')}<span>{link}</span><span class='mute'>{esc(line)}</span></div></li>")
            have = set(finn_by_team(data, t))
            for n, line in GS_EXTRA.get(t, []):
                if n not in have:
                    link = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
                    out.append(f"<li><div class='mrow'>{tbadge(t, 'mini')}<span>{link}</span><span class='mute'>{esc(line)} · <a href='{KOKKO_SRC}' rel='noopener nofollow'>lähde: Seattle Kraken PR</a></span></div></li>")
            return "".join(out)
        def gsrow(i, e):
            when = "to 12.11. klo 19.00" if e["date"] == "2026-11-12" else "la 14.11. klo 20.00"
            if e.get("start"):
                st_ = dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone(HEL)
                when = f"{['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su'][st_.weekday()]} {st_.day}.{st_.month}. klo {st_:%H.%M}"
            res = f"<b class='fsc'>{esc(e['score'])}</b>" if e.get("score") else ""
            inner = (f"<div class='ftop'><span class='gt'>Ottelu {i} · {esc(when)}</span><span class='chan'>Viaplay TV (ilmainen)</span></div>"
                     f"<div class='fmid'><span class='tm'>{tbadge(e['away'], 'mini')}{esc(tname(e['away']))}</span><span class='mute'>–</span>"
                     f"<span class='tm'>{tbadge(e['home'], 'mini')}{esc(tname(e['home']))}</span>{res}</div>"
                     + ("<div class='fins2'>Tulos, maalit ja maalikooste ottelusivulla →</div>" if e.get("slug") else ""))
            return f"<li class='frow'><a href='/ottelut/{e['slug']}.html'>{inner}</a></li>" if e.get("slug") else f"<li class='frow'>{inner}</li>"
        faq_h = [
            ("Milloin NHL pelaa Helsingissä 2026?", "NHL Global Series Finland pelataan Helsingin Veikkaus Arenalla torstaina 12.11.2026 klo 19.00 ja lauantaina 14.11.2026 klo 20.00 Suomen aikaa. Vastakkain ovat Carolina Hurricanes ja Seattle Kraken."),
            ("Missä Helsingin NHL-ottelut näkyvät tv:ssä?", "Molemmat ottelut näkyvät suorina ja ilmaiseksi Viaplay TV -kanavalla (kanavapaikka 21) studiolähetyksen kera sekä Viaplayssa."),
            ("Ketkä suomalaiset pelaavat Helsingin NHL-otteluissa?", "Carolinan riveissä pelaavat " + ", ".join(finn_by_team(data, "CAR")) + " ja Seattlen riveissä " + ", ".join(finn_by_team(data, "SEA")) + " (kokoonpanotilanne päivittyy automaattisesti). Lisäksi Seattle kutsui AHL:stä Niklas Kokon kolmanneksi maalivahdiksi Suomen-matkalle. Hän ei ole virallisesti joukkueen NHL-kokoonpanossa."),
            ("Mistä saa liput NHL Helsinki -otteluihin?", "Liput myydään Ticketmasterissa (ticketmaster.fi)."),
            ("Onko NHL pelannut Helsingissä aiemmin?", "On. Veikkaus Arena (entinen Hartwall Arena) on isännöinyt aiemmin seitsemää NHL:n runkosarjaottelua, viimeksi vuonna 2018, kun Florida Panthers ja Winnipeg Jets pelasivat kaksi ottelua. Suomessa NHL on pelannut myös Tampereella vuosina 2022 ja 2025."),
        ]
        body_h = ("<h1>NHL Helsinki 2026 – Global Series Finland</h1>"
                  "<p class='lead'>Carolina Hurricanes ja Seattle Kraken pelaavat kaksi NHL:n runkosarjaottelua Helsingin Veikkaus Arenalla 12. ja 14. marraskuuta 2026. "
                  "Kokosimme tälle sivulle otteluajat, tv-lähetykset, suomalaispelaajat ja otteluiden jälkeen tulokset ja maalikoosteet.</p>"
                  f"<h2>Ottelut</h2><ul class='rows'>{''.join(gsrow(i + 1, e) for i, e in enumerate(sorted(gs, key=lambda e: e['date'])))}</ul>"
                  "<p class='mute small'>Kellonajat Suomen aikaa. Paikka: Veikkaus Arena, Areenankuja 1, Helsinki.</p>"
                  "<h2>Tv-lähetykset</h2><p>Molemmat ottelut näkyvät <b>ilmaiseksi Viaplay TV -kanavalla</b> (kanavapaikka 21) studiolähetyksen kera sekä Viaplayssa. "
                  "<a href='/nhl-tv/'>Katso kaikki NHL:n tv-lähetykset ja ilmaisottelut</a>.</p>"
                  f"<h2>Suomalaiset Carolina Hurricanesissa</h2><ul class='rows'>{finlist('CAR') or '<li>Ei suomalaisia kokoonpanossa.</li>'}</ul>"
                  f"<h2>Suomalaiset Seattle Krakenissa</h2><ul class='rows'>{finlist('SEA') or '<li>Ei suomalaisia kokoonpanossa.</li>'}</ul>"
                  "<p class='mute small'>Kauden tilastot ja kokoonpanot päivittyvät automaattisesti NHL:n tiedoista.</p>"
                  "<h2>Liput</h2><p>Liput myy Live Nation Finland Ticketmasterissa: <a href='https://www.ticketmaster.fi/artist/nhl-global-series-lippuja/1197393' rel='noopener'>ticketmaster.fi</a>. "
                  "Hinnat ovat 119,90–489,00 euroa. Hinnat sisältävät käsittelykulut, ja lisäksi tulee kahden euron tilausmaksu.</p>"
                  "<div class='tw'><table class='t'><thead><tr><th>Katsomo</th><th>Hinta</th></tr></thead><tbody>"
                  "<tr><td>Alakatsomo, pitkä sivu</td><td>329,90–489,00 €</td></tr>"
                  "<tr><td>Alakatsomo, kaarre</td><td>329,90–489,00 €</td></tr>"
                  "<tr><td>Alakatsomo, pääty</td><td>279,90–439,00 €</td></tr>"
                  "<tr><td>Yläkatsomo, pitkä sivu</td><td>229,90–489,00 €</td></tr>"
                  "<tr><td>Yläkatsomo, kaarre</td><td>149,90–359,00 €</td></tr>"
                  "<tr><td>Yläkatsomo, pääty</td><td>119,90–199,00 €</td></tr>"
                  "<tr><td>Pyörätuolipaikat</td><td>alkaen 119,90 €</td></tr></tbody></table></div>"
                  "<p class='mute small'>Yhdellä asiakastilillä voi ostaa enintään kymmenen lippua. Liput ovat mobiililippuja. Hinnat Ticketmasterin mukaan, tarkista ajantasainen tilanne myyjältä.</p>"
                  "<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in faq_h)
                  + "<h2>Lähteet</h2><p class='small'><a href='https://www.nhl.com/news/carolina-seattle-to-play-in-2026-global-series-finland' rel='noopener'>NHL.com</a> · "
                  "<a href='https://www.nhl.com/fi/news/nhl-global-series-huipentaa-helsingin-kiekkoviikon' rel='noopener'>NHL.com/fi</a></p>")
        ev = []
        for e in sorted(gs, key=lambda e: e["date"]):
            e2 = dict(e, start=e.get("start") or (e["date"] + ("T19:00:00+02:00" if e["date"].endswith("12") else "T20:00:00+02:00")))
            se = sports_event(e2, e["date"], venue="Veikkaus Arena",
                              address={"@type": "PostalAddress", "streetAddress": "Areenankuja 1", "postalCode": "00240", "addressLocality": "Helsinki", "addressCountry": "FI"},
                              desc=f"NHL Global Series Finland: {tname(e['away'])} – {tname(e['home'])} Veikkaus Arenalla Helsingissä {fi_date(e['date'])}. Runkosarjan ottelu, joka näytetään Suomessa ilmaiseksi.",
                              url=CFG["baseUrl"].rstrip("/") + "/nhl-helsinki-2026/")
            se["name"] += " (NHL Global Series Finland)"
            se["offers"] = {"@type": "AggregateOffer", "url": "https://www.ticketmaster.fi/artist/nhl-global-series-lippuja/1197393",
                            "priceCurrency": "EUR", "lowPrice": "119.90", "highPrice": "489.00",
                            "seller": {"@type": "Organization", "name": "Live Nation Finland Oy"}}
            ev.append(se)
        jl_h = {"@context": "https://schema.org", "@graph": ev + [{"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq_h]}]}
        os.makedirs(os.path.join(OUT, "nhl-helsinki-2026"), exist_ok=True)
        open(os.path.join(OUT, "nhl-helsinki-2026", "index.html"), "w", encoding="utf-8").write(page(
            f"NHL Helsinki 2026 – ottelut, ajat, tv ja suomalaiset | {CFG['siteName']}",
            "NHL Global Series Helsinki 12.11. ja 14.11.2026: Carolina Hurricanes – Seattle Kraken Veikkaus Arenalla. Otteluajat, ilmainen tv-lähetys, suomalaiset ja tulokset.",
            "/nhl-helsinki-2026/", body_h, jl_h))
        urls.append("/nhl-helsinki-2026/")

    # --- tapahtumasivut (config.json: events) ja tapahtumakalenteri
    WD = ["ma", "ti", "ke", "to", "pe", "la", "su"]
    sk_by_e = {f[0]: f for f in data["finns"]}
    gk_by_e = {f[0]: f for f in data["finnGoalies"]}
    free_ch = {(e["date"], frozenset((e["away"], e["home"]))): e["ch"] for e in data.get("freeTv") or []}

    def ev_finrows(t):
        out = []
        for n in finn_by_team(data, t):
            f = sk_by_e.get(n) or gk_by_e.get(n)
            line = (f"{f[3]} ott., {f[4]}+{f[5]}={f[6]}" if n in sk_by_e else f"maalivahti, {f[2]} ott., TO% {f[6]}") if f else ""
            link = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
            out.append(f"<li><div class='mrow'>{tbadge(t, 'mini')}<span>{link}</span><span class='mute'>{esc(line)}</span></div></li>")
        return "".join(out)

    def ev_when(e):
        if e.get("start"):
            st_ = dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone(HEL)
            if st_.hour or st_.minute:
                return f"{WD[st_.weekday()]} {st_.day}.{st_.month}.{st_.year} klo {st_:%H.%M}"
        return e.get("label") or fi_date(e["date"])

    ev_list = []
    for ev in data.get("events") or []:
        path_e = f"/{ev['slug']}/"
        rows = []
        for i, e in enumerate(ev["games"]):
            ch = free_ch.get((e["date"], frozenset((e["away"], e["home"]))))
            res = f"<b class='fsc'>{esc(e['score'])}</b>" if e.get("score") else ""
            inner = (f"<div class='ftop'><span class='gt'>{'Ottelu ' + str(i + 1) + ' · ' if len(ev['games']) > 1 else ''}{esc(ev_when(e))}</span>"
                     + (f"<span class='chan'>{esc(ch)} (ilmainen)</span>" if ch else "") + "</div>"
                     f"<div class='fmid'><span class='tm'>{tbadge(e['away'], 'mini')}{esc(tname(e['away']))}</span><span class='mute'>–</span>"
                     f"<span class='tm'>{tbadge(e['home'], 'mini')}{esc(tname(e['home']))}</span>{res}</div>"
                     + ("<div class='fins2'>Tulos, maalit ja maalikooste ottelusivulla →</div>" if e.get("slug") else ""))
            rows.append(f"<li class='frow'><a href='/ottelut/{e['slug']}.html'>{inner}</a></li>" if e.get("slug") else f"<li class='frow'>{inner}</li>")
        eill = illu_for(ev["slug"], ev.get("teams") or [])
        body_e = f"<h1>{esc(ev['h1'])}</h1>{illu_figure(eill)}<p class='lead'>{esc(ev['lead'])}</p>"
        if rows:
            body_e += (f"<h2>Ottelu{'t' if len(rows) > 1 else ''}</h2><ul class='rows'>{''.join(rows)}</ul>"
                       f"<p class='mute small'>Kellonajat Suomen aikaa, kun NHL on vahvistanut aloitusajan. Paikka: {esc(ev['venue'])}, {esc(ev['city'])}.</p>")
            chs = [free_ch.get((e["date"], frozenset((e["away"], e["home"])))) for e in ev["games"]]
            body_e += ("<h2>Tv-lähetys</h2><p>" + (f"Ottelu näkyy ilmaiseksi kanavalla <b>{esc(chs[0])}</b>. " if chs and all(chs) and len(set(chs)) == 1 else
                       "Tv-kanava päivittyy tälle sivulle, kun lähetysoikeuksien haltija vahvistaa sen. ")
                       + "<a href='/nhl-tv/'>Katso NHL:n tv-oikeudet ja ilmaisottelut Suomessa</a>.</p>")
        for t in ev.get("teams") or []:
            fr = ev_finrows(t)
            body_e += f"<h2>Suomalaiset: {esc(tname(t))}</h2><ul class='rows'>{fr or '<li>Ei suomalaisia NHL-kokoonpanossa.</li>'}</ul>"
        if ev.get("teams"):
            body_e += "<p class='mute small'>Kokoonpanot ja kauden tilastot päivittyvät automaattisesti NHL:n tiedoista.</p>"
        if ev.get("finland"):
            top = sorted(data["finns"], key=lambda f: (-(f[6] or 0), -(f[4] or 0)))[:9]
            tg = sorted([g for g in data["finnGoalies"] if isinstance(g[2], int) and g[2] >= 5], key=lambda g: -float(str(g[6]).replace(",", ".") or 0))[:3]
            def prow(f, gk=False):
                link = f"<a href='/suomalaiset/{slugs[f[0]]}.html'>{esc(f[0])}</a>" if f[0] in slugs else esc(f[0])
                line = f"maalivahti, {f[2]} ott., TO% {f[6]}" if gk else f"{f[3]} ott., {f[4]}+{f[5]}={f[6]}"
                return f"<li><div class='mrow'>{tbadge(f[1], 'mini')}<span>{link}</span><span class='mute'>{esc(line)}</span></div></li>"
            body_e += ("<h2>Suomen joukkue</h2><p>Suomen joukkueeseen valitaan 11 pelaajaa: yhdeksän kenttäpelaajaa ja kaksi maalivahtia. "
                       "NHL ja pelaajayhdistys nimeävät 30 ehdokasta, joista yleisö äänestää kahdeksan. Äänestys avautuu joulukuussa, ja päivitämme ehdokkaat tälle sivulle.</p>"
                       "<h3>Kauden pisteykköset suomalaisista</h3><p class='mute small'>Tilastojen kärki, ei virallinen ehdokaslista.</p>"
                       f"<ul class='rows'>{''.join(prow(f) for f in top)}</ul>"
                       + (f"<h3>Suomalaismaalivahdit torjuntaprosentin mukaan</h3><p class='mute small'>Vähintään viisi ottelua pelanneet.</p><ul class='rows'>{''.join(prow(g, True) for g in tg)}</ul>" if tg else ""))
        body_e += "<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in ev.get("faq") or [])
        others = [x for x in data.get("events") or [] if x["slug"] != ev["slug"]]
        body_e += ("<h2>Muut NHL-tapahtumat</h2><ul class='rows'>" + "".join(
            f"<li><a class='mrow' href='/{x['slug']}/'><span>{esc(x['short'])}</span><span class='mute'>{esc(fi_date(x['start']))}</span>{ic('chev')}</a></li>" for x in others)
            + "<li><a class='mrow' href='/nhl-tapahtumat/'><span>Kaikki NHL-tapahtumat</span>" + ic('chev') + "</a></li></ul>")
        if ev.get("sources"):
            body_e += "<h2>Lähteet</h2><p class='small'>" + " · ".join(f"<a href='{esc(u)}' rel='noopener'>{esc(l)}</a>" for l, u in ev["sources"]) + "</p>"
        base_e = CFG["baseUrl"].rstrip("/")
        addr = {"@type": "PostalAddress", "addressLocality": ev["city"], "addressCountry": ev["country"]}
        graph = []
        for e in ev["games"]:
            e2 = dict(e, start=e.get("start") or (ev["start"] + "T00:00:00Z"))
            se = sports_event(e2, e["date"], venue=ev["venue"], address=addr, url=base_e + path_e,
                              desc=f"{ev['short']}: {tname(e['away'])} – {tname(e['home'])}, {ev['venue']}, {ev['city']}.")
            se["name"] += f" ({ev['short']})"
            graph.append(se)
        if not ev["games"]:
            graph.append({"@type": "SportsEvent", "name": ev["short"], "sport": "Jääkiekko", "startDate": ev["start"], "endDate": ev["end"],
                          "eventStatus": "https://schema.org/EventScheduled", "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                          "organizer": NHL_ORG, "location": {"@type": "Place", "name": ev["venue"], "address": addr},
                          "image": [base_e + "/og.png"], "description": ev["desc"], "url": base_e + path_e})
        graph.append({"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in ev.get("faq") or []]})
        os.makedirs(os.path.join(OUT, ev["slug"]), exist_ok=True)
        open(os.path.join(OUT, ev["slug"], "index.html"), "w", encoding="utf-8").write(page(
            f"{ev['title']} | {CFG['siteName']}", ev["desc"], path_e, body_e, {"@context": "https://schema.org", "@graph": graph},
            f"{eill['base']}-169.jpg" if eill and eill.get("base") else None))
        urls.append(path_e)
        ev_list.append((ev["start"], ev["end"], ev["short"], path_e, ev["venue"] + ", " + ev["city"]))
    # tapahtumakalenteri
    ev_list.append(("2026-11-12", "2026-11-14", "NHL Helsinki 2026", "/nhl-helsinki-2026/", "Veikkaus Arena, Helsinki"))
    tod = now_utc().astimezone(HEL).date().isoformat()
    up_e = sorted(x for x in ev_list if x[1] >= tod)
    past_e = sorted((x for x in ev_list if x[1] < tod), reverse=True)
    def evrow(x):
        days = (dt.date.fromisoformat(x[0]) - dt.date.fromisoformat(tod)).days
        when = fi_date(x[0]) + ("" if x[0] == x[1] else f" – {fi_date(x[1])}")
        cd = f" · {days} päivää" if days > 1 else (" · huomenna" if days == 1 else (" · tänään" if x[0] <= tod <= x[1] else ""))
        return f"<li><a class='mrow' href='{x[3]}'><span><b>{esc(x[2])}</b><br><span class='mute small'>{esc(when)}{cd} · {esc(x[4])}</span></span>{ic('chev')}</a></li>"
    write("/nhl-tapahtumat/", f"NHL-tapahtumat 2026–27 – Global Series, Winter Classic, All-Star ja Stadium Series | {CFG['siteName']}",
          "Kauden 2026–27 NHL-erikoistapahtumat yhdellä sivulla: Euroopan ottelut, ulkoilmaottelut ja All-Star-viikonloppu Suomen aikaa. Mukana suomalaiset ja tv-tiedot.",
          "<h1>NHL-tapahtumat kaudella 2026–27</h1><p class='lead'>Kauden erikoistapahtumat yhdellä sivulla: ottelut Euroopassa, ulkoilmaottelut ja All-Star-viikonloppu. "
          "Jokaisella tapahtumalla on oma sivu, jolle päivittyvät otteluajat Suomen aikaa, suomalaispelaajat ja tulokset.</p>"
          + (f"<h2>Tulevat tapahtumat</h2><ul class='rows'>{''.join(evrow(x) for x in up_e)}</ul>" if up_e else "")
          + (f"<h2>Pelatut tapahtumat</h2><ul class='rows'>{''.join(evrow(x) for x in past_e)}</ul>" if past_e else ""))

    write("/otteluohjelma/", f"NHL-otteluohjelma – tulevat ottelut Suomen aikaa | {CFG['siteName']}",
          "NHL:n otteluohjelma seuraavalle viikolle Suomen ajassa. Näet myös, missä otteluissa suomalaiset pelaavat.",
          f"<h1>NHL-otteluohjelma Suomen aikaa</h1>{cal_box('suomalaiset.ics', 'Suomalaisten ottelut kalenteriin')}<p class='mute'>Kellonajat Suomen aikaa. Otsikon päivä on NHL:n pelipäivä Pohjois-Amerikassa; ottelut pelataan Suomessa seuraavana yönä.</p>{tv_html(data)}{orows or '<p>Ei tulevia otteluita tiedossa.</p>'}")

    # --- pelipäivien tulossivut
    build_day_pages(data, arch_days, urls)

    # --- joukkuesivut, kalenterit, virstanpylväät, pudotuspelit
    try:
        build_calendars(data, urls)
    except Exception as e:
        log("kalenterit epäonnistuivat", e)
    build_team_pages(data, arch_days, urls)
    build_alltime_pages(data, urls)
    build_odds_page(data, urls)

    # --- automaattiset uutiset
    try:
        build_news(data, arch_days, urls)
    except Exception as e:
        log("uutiset epäonnistuivat", e)

    # etusivun "Tuoreimmat uutiset" – data.json kirjoitetaan uudelleen uutislistan kanssa
    data["news"] = [{"t": t, "u": u, "k": k, "d": p[:10]} for p, t, u, k, ld in (NEWS.get("items") or [])[:6]]
    save_json(os.path.join(OUT, "data.json"), data, pretty=False)

    # --- RSS-syöte
    build_rss()

    # --- sitemap & robots
    today = now_utc().astimezone(HEL).date().isoformat()
    sm = "".join(f"<url><loc>{base}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    # Google News -sivukartta: viimeisen kahden vuorokauden koosteet
    cut = (now_utc().astimezone(HEL).date() - dt.timedelta(days=2)).isoformat()
    news = []
    for d, nice, h, ld in KOOSTEET:
        pubd = (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
        if pubd >= cut:
            news.append(f"<url><loc>{base}/koosteet/{d}/</loc><news:news><news:publication><news:name>Punalamppu</news:name>"
                        f"<news:language>fi</news:language></news:publication><news:publication_date>{pubd}T07:00:00+02:00</news:publication_date>"
                        f"<news:title>{html.escape(h)}</news:title></news:news></url>")
    for p, t, u, k, ld in (NEWS.get("items") or []):
        if k != "Kooste" and p[:10] >= cut:
            news.append(f"<url><loc>{base}{u}</loc><news:news><news:publication><news:name>Punalamppu</news:name>"
                        f"<news:language>fi</news:language></news:publication><news:publication_date>{p}</news:publication_date>"
                        f"<news:title>{html.escape(t)}</news:title></news:news></url>")
    open(os.path.join(OUT, "news-sitemap.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">' + "".join(news) + "</urlset>")
    open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8").write(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\nSitemap: {base}/news-sitemap.xml\n")
    domain = re.sub(r"^https?://", "", base).split("/")[0]
    if not domain.endswith("github.io"):
        open(os.path.join(OUT, "CNAME"), "w").write(domain + "\n")
    log("valmis:", len(urls), "sivua,", len(data["games"]), "ottelua,", len(data["pending"]), "kesken")


WD_SHORT = ["ma", "ti", "ke", "to", "pe", "la", "su"]


def tslug(a):
    return slugify(tname(a))


def fi_dshort(d):
    x = dt.date.fromisoformat(d)
    return f"{WD_SHORT[x.weekday()]} {x.day}.{x.month}."


def hel_when(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(HEL)
    return f"{WD_SHORT[t.weekday()]} {t.day}.{t.month}. klo {t:%H.%M}"


def write_page(path, title, desc, body, jl=None, og=None, urls=None):
    os.makedirs(os.path.join(OUT, path.strip("/")), exist_ok=True)
    open(os.path.join(OUT, path.strip("/"), "index.html"), "w", encoding="utf-8").write(page(title, desc, path, body, jl, og))
    if urls is not None:
        urls.append(path)


def crumbs(items):
    base = CFG["baseUrl"].rstrip("/")
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": base + u} for i, (n, u) in enumerate(items)]}


def scorers_line(g, slugs):
    """Maalintekijät lyhyesti: "Aho 2, Kakko" – suomalaiset lihavoituna."""
    cnt = {}
    for x in g.get("goals") or []:
        if x.get("p") == "JA" and x.get("tag") == "VL":
            continue
        cnt.setdefault(x["who"], [0, x.get("fin")])
        cnt[x["who"]][0] += 1
    parts = []
    for n, (c, fin) in cnt.items():
        t = esc(short_name(n)) + (f" {c}" if c > 1 else "")
        parts.append(f"<b class='fi-n'>{t}</b>" if fin or n in slugs else t)
    return ", ".join(parts)


FEED = []
KOOSTEET = []


def build_rss():
    base = CFG["baseUrl"].rstrip("/")
    items = []
    for e in sorted(FEED, key=lambda x: x["date"], reverse=True)[:30]:
        x = dt.date.fromisoformat(e["date"])
        pub = dt.datetime(x.year, x.month, x.day, 9, 0, tzinfo=HEL) + dt.timedelta(days=1)
        link = f"{base}/koosteet/{e['date']}/"
        body = (f"<p><b>{html.escape(e.get('lead') or '')}</b></p>" if e.get("lead") else "") + (("<p>" + "</p><p>".join(html.escape(t) for t in e["plain"]) + "</p>") if e["plain"] else f"<p>{html.escape(e['desc'])}</p>")
        body += f'<p><a href="{base}/tulokset/{e["date"]}/">Kaikki tulokset, tehot ja maalikoosteet</a></p>'
        items.append((pub.isoformat(), f"<item><title>{html.escape(e.get('title') or 'Suomalaiset yön NHL-kierroksella ' + e['nice'])}</title><link>{link}</link><guid isPermaLink=\"true\">{link}</guid>"
                     f"<pubDate>{pub.strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate><description>{html.escape(body)}</description></item>"))
    for p, t, u, k, ld in (NEWS.get("items") or []):
        if k == "Kooste":
            continue
        pub = dt.datetime.fromisoformat(p)
        items.append((p, f"<item><title>{html.escape(t)}</title><link>{base}{u}</link><guid isPermaLink=\"true\">{base}{u}</guid>"
                         f"<pubDate>{pub.strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate><category>{html.escape(k)}</category>"
                         f"<description>{html.escape('<p>' + html.escape(ld) + '</p>')}</description></item>"))
    items = [x[1] for x in sorted([x if isinstance(x, tuple) else ("", x) for x in items], key=lambda x: x[0], reverse=True)][:40]
    xml = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
           f"<title>Punalamppu – NHL-uutiset ja suomalaiset</title><link>{base}/</link>"
           f'<atom:link href="{base}/rss.xml" rel="self" type="application/rss+xml"/>'
           "<description>Joka aamu: suomalaisten tehot yön NHL-otteluista, tulokset ja maalikoosteet.</description><language>fi</language>"
           + "".join(items) + "</channel></rss>")
    open(os.path.join(OUT, "rss.xml"), "w", encoding="utf-8").write(xml)


def build_day_pages(data, arch_days, urls):
    slugs = data["finnSlugs"]
    ds = sorted(d for d, gl in arch_days.items() if gl)
    links = []
    for i, d in enumerate(ds):
        gl = sorted(arch_days[d], key=lambda g: g.get("start") or "")
        x = dt.date.fromisoformat(d)
        nice = f"{x.day}.{x.month}.{x.year}"
        cards = []
        finrows = []
        for g in gl:
            slug = game_slug(d, g)
            sc = scorers_line(g, slugs)
            cards.append(f"<li class='frow'><a href='/ottelut/{slug}.html'>"
                         f"<div class='ftop'><span class='gt'>{esc(hel_when(g['start'])) if g.get('start') else ''}</span>"
                         + (f"<span class='chan'>{ic('play')}Kooste</span>" if has_video(g) else "") + "</div>"
                         f"<div class='fmid'><span class='tm'>{tbadge(g['away'], 'mini')}{esc(tname(g['away']))}</span><span class='mute'>–</span>"
                         f"<span class='tm'>{tbadge(g['home'], 'mini')}{esc(tname(g['home']))}</span><b class='fsc'>{esc(score_txt(g))}</b></div>"
                         + (f"<div class='fins2 sc'>Maalit: {sc}</div>" if sc else "") + "</a></li>")
            for f in g.get("finStats") or []:
                nm = f"<a href='/suomalaiset/{slugs[f['name']]}.html'>{esc(f['name'])}</a>" if f["name"] in slugs else esc(f["name"])
                if f.get("pos") == "MV":
                    line = f"{f.get('saves', '–')}/{f.get('shots', '–')} torjuntaa" + (" · voitto" if f.get("dec") == "W" else "")
                    finrows.append((-1, f"<tr><td>{tbadge(f['team'], 'mini')} {nm}</td><td colspan='4' class='mute'>MV · {esc(line)}</td></tr>"))
                else:
                    pm = f"{f['pm']:+d}" if isinstance(f.get("pm"), int) else "–"
                    finrows.append((f.get("p", 0) * 10 + f.get("g", 0), f"<tr><td>{tbadge(f['team'], 'mini')} {nm}</td><td>{f.get('g', 0)}</td><td>{f.get('a', 0)}</td><td><b>{f.get('p', 0)}</b></td><td>{pm}</td></tr>"))
        prev_ = f"<a href='/tulokset/{ds[i - 1]}/'>‹ {esc(fi_dshort(ds[i - 1]))}</a>" if i > 0 else "<span></span>"
        next_ = f"<a href='/tulokset/{ds[i + 1]}/'>{esc(fi_dshort(ds[i + 1]))} ›</a>" if i + 1 < len(ds) else "<span></span>"
        fin_pts = sorted([f for g in gl for f in g.get("finStats") or [] if f.get("p")], key=lambda f: -f.get("p", 0))
        best = "; ".join(f"{short_name(f['name'])} {f.get('g', 0)}+{f.get('a', 0)}" for f in fin_pts[:3])
        desc = (f"NHL-tulokset {nice}: " + ", ".join(f"{g['away']}–{g['home']} {g.get('awayScore')}–{g.get('homeScore')}" for g in gl[:5])
                + (f". Suomalaiset: {best}." if best else "."))[:300]
        rec_html, _, rec_plain = build_recap(d, gl, data, d == data["gameDate"])
        body = (f"<h1>NHL-tulokset {esc(fi_date(d))}</h1>"
                f"<p class='lead'>{len(gl)} ottelua. Kellonajat Suomen aikaa. Avaa ottelu nähdäksesi maalit, ottelun tähdet ja maalikoosteen.</p>"
                f"<nav class='daynav'>{prev_}<a href='/tulokset/'>Kaikki päivät</a>{next_}</nav>"
                + (f"<h2>{FLAG}Suomalaisten tehot</h2><table class='t'><tr><th>Pelaaja</th><th>M</th><th>S</th><th>P</th><th>+/-</th></tr>{''.join(r for _, r in sorted(finrows, key=lambda x: -x[0]))}</table>" if finrows else "")
                + (f"<p class='kref'><a href='/koosteet/{d}/'>Lue yön suomalaiskooste →</a></p>" if rec_html else "")
                + f"<h2>Tulokset</h2><ul class='rows'>{''.join(cards)}</ul>")
        FEED.append({"date": d, "nice": nice, "html": rec_html, "plain": rec_plain, "desc": desc})
        if rec_html:
            kdesc = (" ".join(rec_plain[:3]) or desc)[:300]
            res_list = "".join(f"<li><a class='mrow' href='/ottelut/{game_slug(d, g)}.html'>{tbadge(g['away'], 'mini')}<span>{esc(tname(g['away']))} – {esc(tname(g['home']))}</span>{tbadge(g['home'], 'mini')}<b>{esc(score_txt(g))}</b>{ic('chev')}</a></li>" for g in gl)
            kprev = f"<a href='/koosteet/{ds[i - 1]}/'>‹ {esc(fi_dshort(ds[i - 1]))}</a>" if i > 0 else "<span></span>"
            knext = f"<a href='/koosteet/{ds[i + 1]}/'>{esc(fi_dshort(ds[i + 1]))} ›</a>" if i + 1 < len(ds) else "<span></span>"
            pubd = (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
            ahead, alead, abody = build_article(d, gl, data, d == data["gameDate"])
            htitle = ahead if ahead != "Suomalaiset yön NHL-kierroksella" else f"Suomalaiset yön NHL-kierroksella {nice}"
            kdesc = (alead or desc)[:300]
            kbody = (f"<p class='kdate'>Suomalaiset yön NHL-kierroksella {nice} · Julkaistu {esc(fi_date(pubd))}</p>"
                     f"<h1>{esc(htitle)}</h1>"
                     f"<p class='byline'>Punalamppu · Automaattinen kooste NHL:n tilastoista · tekoälyn avulla tehty, ihmisen tarkastamat tekstipohjat</p>"
                     f"<nav class='daynav'>{kprev}<a href='/koosteet/'>Kaikki koosteet</a>{knext}</nav>"
                     f"<div class='art'>{abody or rec_html}</div>{CLIP_JS if 'kaClip' in (abody or '') else ''}"
                     f"<h2>Yön tulokset</h2><ul class='rows'>{res_list}</ul>"
                     f"<p class='small'><a href='/tulokset/{d}/'>Suomalaisten tehotaulukko ja kaikki yön ottelut {ic('chev')}</a></p>")
            kjl = {"@context": "https://schema.org", "@graph": [
                {"@type": "NewsArticle", "headline": htitle[:110], "datePublished": f"{pubd}T07:00:00+02:00",
                 "dateModified": now_utc().isoformat(timespec="minutes"), "inLanguage": "fi", "description": kdesc,
                 "author": {"@type": "Organization", "name": CFG["siteName"], "url": CFG["baseUrl"]},
                 "publisher": {"@type": "Organization", "name": CFG["siteName"], "logo": {"@type": "ImageObject", "url": CFG["baseUrl"].rstrip("/") + "/icon-512.png"}},
                 "mainEntityOfPage": CFG["baseUrl"].rstrip("/") + f"/koosteet/{d}/", "image": CFG["baseUrl"].rstrip("/") + "/og.png"},
                crumbs([("Punalamppu", "/"), ("Koosteet", "/koosteet/"), (nice, f"/koosteet/{d}/")])]}
            hp = headline_pick(gl)
            kstar = hp[2]["name"] if hp else None
            kog = (photo_og(kstar) or star_og(data, kstar)) if kstar else None
            if kstar and photo_ld(kstar):
                kjl["@graph"][0]["image"] = photo_ld(kstar)
            elif kog:
                kjl["@graph"][0]["image"] = CFG["baseUrl"].rstrip("/") + kog
            kill = None if (kstar and kstar in PHOTOS) else illu_for("kooste-" + d, [hp[2]["team"]] if hp else [], True)
            if kill and kill.get("base"):
                kog = f"{kill['base']}-169.jpg"
                kjl["@graph"][0]["image"] = illu_ld(kill)
            kfig = photo_figure(kstar) if (kstar and kstar in PHOTOS) else illu_figure(kill)
            if kfig:
                kbody = kbody.replace("</p><nav class='daynav'>", "</p>" + kfig + "<nav class='daynav'>", 1)
            write_page(f"/koosteet/{d}/", f"{htitle} – suomalaiset NHL:ssä {nice} | {CFG['siteName']}" if htitle != f"Suomalaiset yön NHL-kierroksella {nice}" else f"{htitle} | {CFG['siteName']}", kdesc, kbody, kjl, og=kog, urls=urls)
            KOOSTEET.append((d, nice, htitle, alead))
            FEED[-1]["title"] = htitle
            FEED[-1]["lead"] = alead
        ev = [sports_event(g, d, url=CFG["baseUrl"].rstrip("/") + f"/ottelut/{game_slug(d, g)}.html",
                           image=CFG["baseUrl"].rstrip("/") + f"/og/ottelut/{game_slug(d, g)}.png" if os.path.exists(os.path.join(OUT, "og", "ottelut", game_slug(d, g) + ".png")) else None) for g in gl]
        jl = {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("NHL-tulokset", "/tulokset/"), (nice, f"/tulokset/{d}/")])] + ev}
        write_page(f"/tulokset/{d}/", f"NHL-tulokset {nice} – maalit, suomalaiset ja koosteet | {CFG['siteName']}", desc, body, jl, urls=urls)
        links.append((d, len(gl), best))
    klist = "".join(f"<li><a class='krow' href='/koosteet/{d}/'><span class='gt'>Suomalaiset yön NHL-kierroksella {esc(n)}</span><b>{esc(h)}</b>"
                    f"<span class='mute'>{esc(ld)}</span></a></li>" for d, n, h, ld in reversed(KOOSTEET))
    write_page("/koosteet/", f"Suomalaiset NHL:ssä – päivittäiset koosteet | {CFG['siteName']}",
               "Joka aamu uusi kooste: miten suomalaisilla meni yön NHL-otteluissa. Maalit, syötöt, torjunnat ja virstanpylväät suomeksi.",
               "<h1>Koosteet</h1><p class='lead'>Joka aamu uusi kooste siitä, miten suomalaisilla meni yön NHL-otteluissa. Koosteet tuotetaan automaattisesti NHL:n tilastoista tekoälyn avulla. "
               "Koosteet voi tilata myös <a href='/rss.xml'>RSS-syötteenä</a> tai <a href='https://t.me/punalamppu' rel='noopener'>Telegramissa</a>.</p>"
               f"<h2>Uusimmat koosteet</h2><ul class='rows'>{klist or '<li>Ei vielä koosteita.</li>'}</ul>",
               {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Koosteet", "/koosteet/")])]}, urls=urls)
    rows = "".join(f"<li><a class='mrow' href='/tulokset/{d}/'><span>{esc(fi_date(d).capitalize())}</span><span class='mute'>{n} ottelua{(' · ' + esc(b)) if b else ''}</span>{ic('chev')}</a></li>" for d, n, b in reversed(links))
    write_page("/tulokset/", f"NHL-tulokset päivittäin – kaikki pelipäivät | {CFG['siteName']}",
               "NHL-tulokset pelipäivittäin suomeksi: kaikki ottelut, maalintekijät, suomalaisten tehot ja maalikoosteet.",
               "<h1>NHL-tulokset päivittäin</h1><p class='lead'>Jokaisen NHL-yön tulokset omalla sivullaan. Uusin ensin. Tuoreimmat tulokset löytyvät myös <a href='/'>etusivulta</a>.</p>"
               f"<h2>Pelipäivät</h2><ul class='rows'>{rows or '<li>Ei vielä tuloksia.</li>'}</ul>", urls=urls)


def build_team_pages(data, arch_days, urls):
    slugs = data["finnSlugs"]
    tdata = (TEAMDATA.get("teams") or {})
    stand = {}
    for dv in data["standings"]:
        tl = sorted(dv["teams"], key=lambda t: (-t[5], t[1]))
        for i, t in enumerate(tl):
            stand[t[0]] = (dv, i + 1, t)
    free = {(e["date"], frozenset((e["away"], e["home"]))): e["ch"] for e in data.get("freeTv") or []}
    have = set(urls)
    sk_by = {f[0]: f for f in data["finns"]}
    gk_by = {f[0]: f for f in data["finnGoalies"]}
    # arkiston ottelut varalle (jos joukkueen otteluohjelmaa ei saatu)
    arch_by_team = {}
    for d, gl in arch_days.items():
        for g in gl:
            for a in (g["away"], g["home"]):
                arch_by_team.setdefault(a, []).append((d, g))
    grid_divs = []
    for dv in data["standings"]:
        grid_divs.append((dv["name"], dv["conf"], [t[0] for t in sorted(dv["teams"], key=lambda t: (-t[5], t[1]))]))
    if not grid_divs:
        grid_divs = [("NHL", "", sorted(TEAMS, key=lambda a: tname(a)))]

    def tlink(a, on=False):
        return f"<a class='tchip{' on' if on else ''}' href='/joukkueet/{tslug(a)}/'>{tbadge(a, 'mini')}<span>{esc(TEAMS[a][1])}</span></a>"

    sl = season_label(data["gameDate"])
    for a in TEAMS:
        nm = tname(a)
        td = tdata.get(a) or {}
        games = td.get("games") or []
        # menneet ottelut
        past = []
        if games:
            for g in games:
                if g.get("state") in ("OFF", "FINAL") and g.get("as") is not None:
                    past.append(g)
        else:
            for d, g in sorted(arch_by_team.get(a, []), key=lambda x: x[0]):
                past.append({"date": d, "start": g.get("start"), "away": g["away"], "home": g["home"], "as": g.get("awayScore"), "hs": g.get("homeScore"),
                             "last": {"JA": "OT", "VL": "SO"}.get(g.get("final"), g.get("final") or "")})
        chart = team_chart(a, nm, sorted(past, key=lambda g: (g.get("date") or "", g.get("start") or "")))
        past = past[-10:][::-1]
        if games:
            up = [g for g in games if g.get("state") in NOT_STARTED][:8]
        else:
            up = [{"date": u["day"], "start": u.get("start"), "away": u["away"], "home": u["home"]} for u in data["upcoming"] if a in (u["away"], u["home"])][:8]

        def res_row(g):
            home = g["home"] == a
            opp = g["away"] if home else g["home"]
            my, their = (g["hs"], g["as"]) if home else (g["as"], g["hs"])
            win = my > their
            ext = {"OT": " JA", "SO": " VL"}.get(g.get("last") or "", "")
            slug = f"/ottelut/{g['date']}-{g['away'].lower()}-{g['home'].lower()}.html"
            inner = (f"<span class='wl {'w' if win else 'l'}'>{'V' if win else ('JA' if ext else 'H')}</span>"
                     f"<span class='gt'>{esc(fi_dshort(g['date']))}</span>{tbadge(opp, 'mini')}<span>{'vs.' if home else '@'} {esc(tname(opp))}</span>"
                     f"<b>{my}–{their}{ext}</b>")
            return f"<li><a class='mrow' href='{slug}'>{inner}{ic('chev')}</a></li>" if slug in have else f"<li><div class='mrow'>{inner}</div></li>"

        def up_row(g):
            home = g["home"] == a
            opp = g["away"] if home else g["home"]
            when = hel_when(g["start"]) if g.get("start") else fi_dshort(g["date"])
            pair = frozenset((g["away"], g["home"]))
            ch = free.get((g["date"], pair)) or free.get(((dt.date.fromisoformat(g["date"]) + dt.timedelta(days=1)).isoformat(), pair))
            return (f"<li><div class='mrow'><span class='gt wide'>{esc(when)}</span>{tbadge(opp, 'mini')}<span>{'vs.' if home else '@'} {esc(tname(opp))}"
                    + (f"<br><a class='chan' href='/nhl-tv/#ilmaisottelut'>Ilmaiseksi: {esc(ch)}</a>" if ch else "") + "</span></div></li>")

        st = stand.get(a)
        tiles = ""
        sub = "NHL-joukkue"
        if st:
            dv, rank, t = st
            gp, w, l, otl, pts, gf, ga = t[1], t[2], t[3], t[4], t[5], t[6], t[7]
            sub = f"{esc(dv['name'])}-divisioona · {rank}. sija"
            tiles = ("<div class='tiles'>" + "".join(f"<div class='tile'><b>{v}</b><small>{k}</small></div>" for k, v in
                     [("Ottelut", gp), ("Pisteet", pts), ("V–H–JA", f"{w}–{l}–{otl}"),
                      ("Pudotuspelit", pct_txt(ODDS[a]["p"])) if a in ODDS else ("Maalit", f"{gf}–{ga}")]) + "</div>")
        streak = ""
        if past:
            last5 = past[:5]
            streak = "".join(f"<span class='wl {'w' if ((g['hs'] > g['as']) if g['home'] == a else (g['as'] > g['hs'])) else 'l'}'>"
                             f"{'V' if ((g['hs'] > g['as']) if g['home'] == a else (g['as'] > g['hs'])) else ('JA' if g.get('last') in ('OT', 'SO') else 'H')}</span>" for g in last5)
        fins = finn_by_team(data, a)
        finrows = []
        for n in fins:
            link = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
            if n in sk_by:
                f = sk_by[n]
                finrows.append(f"<tr><td>{link}</td><td>{esc({'P': 'puolustaja', 'H': 'hyökkääjä'}.get(f[2], f[2]))}</td><td>{f[3]}</td><td>{f[4]}</td><td>{f[5]}</td><td><b>{f[6]}</b></td></tr>")
            elif n in gk_by:
                f = gk_by[n]
                finrows.append(f"<tr><td>{link}</td><td>maalivahti</td><td>{f[2]}</td><td colspan='3' class='mute'>{f[3]}–{f[4]}–{f[5]}, TO% {esc(f[6])}, PMK {esc(f[7])}</td></tr>")
        sk = sorted(td.get("skaters") or [], key=lambda r: (-r[5], -r[3], r[2]))[:15]
        def nmk(n):
            return (f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a> <span class='fi'>FIN</span>" if n in slugs else esc(n))
        skrows = "".join(f"<tr><td>{i + 1}. {nmk(r[0])}</td><td>{esc(r[1])}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td><b>{r[5]}</b></td><td>{r[6]:+d}</td></tr>" for i, r in enumerate(sk))
        gkrows = "".join(f"<tr><td>{nmk(r[0])}</td><td>{r[1]}</td><td>{r[2]}–{r[3]}–{r[4]}</td><td>{fmt_sv(r[5]) if r[5] is not None else '–'}</td><td>{fmt_gaa(r[6]) if r[6] is not None else '–'}</td><td>{r[7]}</td></tr>"
                         for r in sorted(td.get("goalies") or [], key=lambda r: -r[1]))
        divtab = ""
        if st:
            dv = st[0]
            tl = sorted(dv["teams"], key=lambda t: (-t[5], t[1]))
            divtab = (f"<h2>{esc(dv['name'])}-divisioona</h2><table class='t'><tr><th>Joukkue</th><th>O</th><th>V</th><th>H</th><th>JA</th><th>P</th></tr>"
                      + "".join(f"<tr{' class=me' if t[0] == a else ''}><td>{i + 1}. <a href='/joukkueet/{tslug(t[0])}/'>{esc(tname(t[0]))}</a></td><td>{t[1]}</td><td>{t[2]}</td><td>{t[3]}</td><td>{t[4]}</td><td><b>{t[5]}</b></td></tr>" for i, t in enumerate(tl))
                      + f"</table><p class='small'><a href='/sarjataulukko/'>Koko NHL:n sarjataulukko {ic('chev')}</a></p>")
        nxt = up[0] if up else None
        nxt_txt = ""
        if nxt:
            opp = nxt["away"] if nxt["home"] == a else nxt["home"]
            nxt_txt = f" Seuraava ottelu: {tname(opp)} {'kotona' if nxt['home'] == a else 'vieraissa'}" + (f" {hel_when(nxt['start'])} Suomen aikaa." if nxt.get("start") else ".")
        fin_txt = (f"Joukkueen suomalaiset: {', '.join(fins)}." if fins else "Joukkueessa ei tällä hetkellä pelaa suomalaisia.")
        rec_txt = ""
        if st:
            t = st[2]
            rec_txt = f"{nm} on {st[0]['name']}-divisioonassa sijalla {st[1]} ({t[5]} pistettä {t[1]} ottelusta, {t[2]}–{t[3]}–{t[4]})."
            if a in ODDS:
                rec_txt += f" Todennäköisyys pudotuspelipaikkaan on Punalampun laskelmassa {pct_txt(ODDS[a]['p'])}."
        hero = (f"<header class='phero' style='--tc:{COLORS.get(a, '#2a3646')}'>{tbadge(a, 'badge lg')}<div><h1>{esc(nm)}</h1>"
                f"<p class='sub'>{sub}</p>" + (f"<p class='streak'>{streak}</p>" if streak else "") + "</div></header>" + tiles)
        faq = [(f"Pelaako {nm} -joukkueessa suomalaisia?", fin_txt + " Kokoonpano päivittyy automaattisesti NHL:n tiedoista."),
               (f"Milloin {nm} pelaa seuraavaksi?", (nxt_txt.strip() or "Seuraavaa ottelua ei ole vielä tiedossa.") + " Kaikki ottelut näet tämän sivun otteluohjelmasta."),
               (f"Missä {nm} -ottelut näkyvät Suomessa?", "Useimmat NHL-ottelut näkyvät Suomessa Viaplayssa. Disney+ näyttää osan otteluista, ja MTV Sub, Star Channel ja Viaplay TV näyttävät valikoituja otteluita ilmaiseksi.")]
        body = ("<!--fold-->" + hero
                + f"<p class='lead'>{esc(rec_txt)} {esc(fin_txt)}{esc(nxt_txt)}</p>"
                + chart
                + (f"<h2>{FLAG}Suomalaiset</h2><table class='t'><tr><th>Pelaaja</th><th>Pelipaikka</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>{''.join(finrows)}</table>" if finrows else "")
                + (f"<h2>Viimeisimmät tulokset</h2><ul class='rows'>{''.join(res_row(g) for g in past)}</ul>" if past else "")
                + (f"<h2>Tulevat ottelut</h2><ul class='rows'>{''.join(up_row(g) for g in up)}</ul><p class='mute small'>Kellonajat Suomen aikaa.</p>" + cal_box(tslug(a) + ".ics", f"{nm}: koko kauden ottelut kalenteriin") if up else "")
                + (f"<h2>Joukkueen pistepörssi {sl}</h2><table class='t'><tr><th>Pelaaja</th><th>Pp</th><th>O</th><th>M</th><th>S</th><th>P</th><th>+/-</th></tr>{skrows}</table>" if skrows else "")
                + (f"<h2>Maalivahdit</h2><table class='t'><tr><th>Maalivahti</th><th>O</th><th>V–H–JA</th><th>TO%</th><th>PMK</th><th>NP</th></tr>{gkrows}</table>" if gkrows else "")
                + divtab
                + "<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(x)}</p>" for q, x in faq)
                + "<h2>Muut NHL-joukkueet</h2><div class='tgrid'>" + "".join(tlink(x) for x in sorted(TEAMS, key=lambda x: tname(x)) if x != a) + "</div>")
        jl = {"@context": "https://schema.org", "@graph": [
            {"@type": "SportsTeam", "name": nm, "sport": "Jääkiekko", "memberOf": {"@type": "SportsOrganization", "name": "National Hockey League"},
             "athlete": [{"@type": "Person", "name": n} for n in fins]},
            crumbs([("Punalamppu", "/"), ("Joukkueet", "/joukkueet/"), (nm, f"/joukkueet/{tslug(a)}/")]),
            {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in faq]}]}
        desc = f"{nm}: tulokset, otteluohjelma Suomen aikaa, sarjatilanne ja pistepörssi {sl}. {fin_txt}"[:300]
        write_page(f"/joukkueet/{tslug(a)}/", f"{nm} – tulokset, otteluohjelma ja suomalaiset | {CFG['siteName']}", desc, body, jl, urls=urls)
    idx = "".join(f"<h2>{esc(n)}{(' · ' + esc(c)) if c else ''}</h2><div class='tgrid'>{''.join(tlink(a) for a in tl)}</div>" for n, c, tl in grid_divs)
    write_page("/joukkueet/", f"NHL-joukkueet – kaikki 32 joukkuetta | {CFG['siteName']}",
               "Kaikki 32 NHL-joukkuetta: tulokset, otteluohjelma Suomen aikaa, suomalaiset pelaajat ja joukkueiden pistepörssit.",
               "<h1>NHL-joukkueet</h1><p class='lead'>Valitse joukkue: tulokset, otteluohjelma Suomen aikaa, suomalaiset ja joukkueen pistepörssi. Joukkueet divisioonittain sarjatilanteen mukaisessa järjestyksessä.</p>" + idx,
               {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Joukkueet", "/joukkueet/")])]}, urls=urls)


# ---------------------------------------------------------------- kaikkien aikojen suomalaiset ja virstanpylväät
def fetch_alltime(now):
    path = os.path.join(DATA, "alltime.json")
    cache = load_json(path, {})
    try:
        age = (now - dt.datetime.fromisoformat(cache.get("_fetched"))).total_seconds() / 3600
    except Exception:
        age = 1e9
    if age < 20 and cache.get("points"):
        return cache
    q = urllib.parse.quote('gameTypeId=2 and nationalityCode="FIN"')
    def rows(kind, prop, limit):
        s = urllib.parse.quote(json.dumps([{"property": prop, "direction": "DESC"}]))
        d = get(f"{STATS}/{kind}/summary?isAggregate=true&isGame=false&sort={s}&start=0&limit={limit}&cayenneExp={q}")
        return (d or {}).get("data") or []
    out = {"_fetched": now.isoformat(timespec="minutes")}
    for key, kind, prop, lim in (("points", "skater", "points", 50), ("goals", "skater", "goals", 25), ("games", "skater", "gamesPlayed", 25), ("wins", "goalie", "wins", 15)):
        r = rows(kind, prop, lim)
        if kind == "skater":
            out[key] = [[fixname(x.get("skaterFullName")), x.get("playerId"), x.get("gamesPlayed", 0), x.get("goals", 0), x.get("assists", 0), x.get("points", 0), x.get("positionCode")] for x in r]
        else:
            out[key] = [[fixname(x.get("goalieFullName")), x.get("playerId"), x.get("gamesPlayed", 0), x.get("wins", 0), x.get("shutouts", 0), x.get("savePct"), x.get("goalsAgainstAverage")] for x in r]
    if not out.get("points"):
        return cache
    save_json(path, out, pretty=False)
    log("kaikkien aikojen suomalaiset haettu")
    return out


ALLTIME = {}
MILES = {"upcoming": [], "reached": [], "ranks": []}
MILE_HTML = {}


def _steps(stat, v):
    if stat == "goals":
        return 50 if v < 300 else 100
    if stat == "shutouts":
        return 10
    if stat == "wins":
        return 50
    return 100


STAT_FI = {"gamesPlayed": ("ottelua", "ottelun", 10), "points": ("pistettä", "pisteen", 6), "goals": ("maalia", "maalin", 4),
           "assists": ("syöttöä", "syötön", 5), "wins": ("voittoa", "voiton", 4), "shutouts": ("nollapeliä", "nollapelin", 1)}


def compute_milestones(data, hel_today):
    path = os.path.join(DATA, "milestones.json")
    st = load_json(path, {"last": {}, "reached": [], "ranks": {}})
    last = st.get("last") or {}
    reached = st.get("reached") or []
    up = []
    off = set(data.get("finnOff") or [])
    people = [(f[0], f[1], False) for f in data["finns"]] + [(f[0], f[1], True) for f in data["finnGoalies"]]
    for name, t, gk in people:
        pr = PROFILES.get(FINN_PID.get(name)) or {}
        ct = ((pr.get("careerTotals") or {}).get("regularSeason")) or {}
        if not ct:
            continue
        stats = ("gamesPlayed", "wins", "shutouts") if gk else ("gamesPlayed", "points", "goals", "assists")
        for s in stats:
            v = ct.get(s) or 0
            step = _steps(s, v)
            key = f"{name}|{s}"
            prev = last.get(key)
            if prev is not None and prev < v <= prev + 8:  # isompi hyppy = tietovirhe tai seurasiirto, ei virstanpylväs
                for m in range(prev // step * step + step, v // step * step + step, step):
                    if prev < m <= v:
                        reached.append({"date": hel_today.isoformat(), "name": name, "team": t, "stat": s, "value": m})
            last[key] = v
            nxt = (v // step + 1) * step
            need = nxt - v
            if need <= STAT_FI[s][2] and t and name not in off and nxt >= 100 or (s == "shutouts" and need <= 1 and t):
                up.append({"name": name, "team": t, "stat": s, "value": nxt, "need": need, "now": v})
    # kaikkien aikojen sijoitukset (pisteet)
    ranks = st.get("ranks") or {}
    rank_moves = []
    for i, r in enumerate(ALLTIME.get("points") or []):
        nm, rk = r[0], i + 1
        if nm in {p[0] for p in people}:
            old = ranks.get(nm)
            if old and rk < old:
                passed = [x[0] for x in (ALLTIME.get("points") or [])[rk:old]]
                rank_moves.append({"date": hel_today.isoformat(), "name": nm, "rank": rk, "from": old, "passed": passed})
            ranks[nm] = rk
    reached = [x for x in reached if x["date"] >= (hel_today - dt.timedelta(days=60)).isoformat()]
    moves = [x for x in (st.get("moves") or []) if x["date"] >= (hel_today - dt.timedelta(days=60)).isoformat()] + rank_moves
    st = {"last": last, "reached": reached, "ranks": ranks, "moves": moves}
    save_json(path, st, pretty=False)
    up.sort(key=lambda x: (x["need"] / STAT_FI[x["stat"]][2], -x["value"]))
    MILES.update({"upcoming": up, "reached": sorted(reached, key=lambda x: x["date"], reverse=True), "moves": sorted(moves, key=lambda x: x["date"], reverse=True)})


DONE_FI = {"gamesPlayed": "pelasi {v}. NHL-runkosarjaottelunsa", "points": "ylsi {v} NHL-runkosarjapisteeseen",
           "goals": "ylsi {v} NHL-runkosarjamaaliin", "assists": "ylsi {v} syöttöpisteeseen NHL:n runkosarjassa",
           "wins": "ylsi {v} NHL-voittoon", "shutouts": "ylsi {v} nollapeliin NHL:ssä"}


NUM_NOM = {1: "yksi", 2: "kaksi", 3: "kolme", 4: "neljä", 5: "viisi", 6: "kuusi", 7: "seitsemän", 8: "kahdeksan", 9: "yhdeksän", 10: "kymmenen"}
NUM_GEN = {1: "yhden", 2: "kahden", 3: "kolmen", 4: "neljän", 5: "viiden", 6: "kuuden", 7: "seitsemän", 8: "kahdeksan", 9: "yhdeksän", 10: "kymmenen"}


NUM_INE = {1: "yhdessä", 2: "kahdessa", 3: "kolmessa", 4: "neljässä", 5: "viidessä", 6: "kuudessa", 7: "seitsemässä", 8: "kahdeksassa", 9: "yhdeksässä", 10: "kymmenessä"}


def nwi(n):
    return NUM_INE.get(n, str(n))


def nw(n):
    return NUM_NOM.get(n, str(n))


def nwg(n):
    return NUM_GEN.get(n, str(n))


def mile_txt(m, done=False):
    w = STAT_FI[m["stat"]]
    if done:
        return f"{m['name']} " + DONE_FI[m["stat"]].format(v=m["value"])
    if m["stat"] == "gamesPlayed":
        return (f"{m['name']} pelaa {m['value']}. NHL-ottelunsa {nwg(m['need'])} ottelun päästä" if m["need"] > 1
                else f"{m['name']} pelaa seuraavaksi {m['value']}. NHL-ottelunsa")
    amount = f"yhden {w[1]}" if m["need"] == 1 else f"{nw(m['need'])} {w[0]}"
    return f"{m['name']} tarvitsee {amount} {m['value']} {w[1]} rajaan"


def mile_short(m):
    w = STAT_FI[m["stat"]]
    if m["stat"] == "gamesPlayed":
        return f"{m['value']}. NHL-ottelu {nwg(m['need'])} ottelun päästä" if m["need"] > 1 else f"{m['value']}. NHL-ottelu seuraavaksi"
    return f"{m['value']} {w[0]}: puuttuu {nw(m['need'])}"


# joukkueen nimi lyhyessä tekstissä (paikkakunta; New Yorkin joukkueet lempinimellä)
PLACE = {"NYR": "Rangers", "NYI": "Islanders", "LAK": "Los Angeles", "TBL": "Tampa Bay", "NJD": "New Jersey", "SJS": "San Jose", "STL": "St. Louis",
         "VGK": "Vegas", "UTA": "Utah", "MTL": "Montreal", "CBJ": "Columbus"}


def place(a):
    if a in PLACE:
        return PLACE[a]
    full, nick = TEAMS.get(a, (a, a))
    return full[: -len(nick)].strip() if full.endswith(nick) and full != nick else full


def team_result(g, t):
    home = g["home"] == t
    my, th = (g["homeScore"], g["awayScore"]) if home else (g["awayScore"], g["homeScore"])
    ext = g.get("final") or ""
    win = my > th
    how = {"JA": " jatkoajalla", "VL": " voittolaukauskilpailussa"}.get(ext, "")
    return win, f"{'voitti' if win else 'hävisi'}{how} {my}–{th}"


def gwg_scorer(g):
    if g.get("final") == "VL":
        return None
    aw = g["awayScore"] > g["homeScore"]
    wt = g["away"] if aw else g["home"]
    lose = min(g["awayScore"], g["homeScore"])
    wg = [x for x in g.get("goals") or [] if x["team"] == wt]
    return wg[lose]["who"] if len(wg) > lose else None


def _act(gg, aa):
    pp = gg + aa
    if gg >= 3:
        s = "teki hattutempun"
    elif gg == 2:
        s = "teki kaksi maalia"
    elif gg == 1:
        s = "teki maalin"
    else:
        return "antoi syötön" if aa == 1 else f"antoi {nw(aa)} syöttöä"
    if pp >= 4 or (pp == 3 and gg < 3):
        return f"keräsi {nw(pp)} pistettä ({gg}+{aa})"
    return s + (" ja syötön" if aa == 1 else f" ja {nw(aa)} syöttöä" if aa > 1 else "")


def build_recap(d, gl, data, latest):
    """Palauttaa (html, lyhyt teksti, rivit) – lyhyin lausein, yksi rivi pelaajaa kohden."""
    slugs = data["finnSlugs"]
    if not gl:
        return "", "", []
    def nm(n):
        return f"<a href='/suomalaiset/{slugs[n]}.html'><b>{esc(n)}</b></a>" if n in slugs else f"<b>{esc(n)}</b>"
    rows = [(g, f) for g in gl for f in g.get("finStats") or []]
    sk = sorted([(g, f) for g, f in rows if f.get("pos") != "MV"], key=lambda x: (-(x[1].get("p") or 0), -(x[1].get("g") or 0), x[1]["name"]))
    gk = [(g, f) for g, f in rows if f.get("pos") == "MV"]
    items, plain, short = [], [], []
    seen = set()
    for g, f in sk:
        gg, aa = f.get("g") or 0, f.get("a") or 0
        if not gg + aa:
            continue
        t = f["team"]
        win, res = team_result(g, t)
        dec = gg and gwg_scorer(g) == f["name"]
        same = (g["id"], t) in seen
        sent = [f"{_act(gg, aa).capitalize()}{' samassa ottelussa' if same and not dec else ''}."]
        if dec:
            sent.append("Maali ratkaisi ottelun jatkoajalla." if g.get("final") == "JA" else "Maali jäi voittomaaliksi.")
        if (g["id"], t) not in seen:
            sent.append(f"{place(t)} {res}.")
        seen.add((g["id"], t))
        txt = " ".join(sent)
        items.append(f"<li>{tbadge(t, 'mini')}<span>{nm(f['name'])} {esc(txt[0].lower() + txt[1:])}</span></li>")
        plain.append(f"{f['name']} {txt[0].lower() + txt[1:]}")
        short.append(f"{short_name(f['name'])} {gg}+{aa}")
    for g, f in gk:
        sv, sa = f.get("saves"), f.get("shots")
        if sv is None or not sa:
            continue
        t = f["team"]
        win, res = team_result(g, t)
        if sa == sv and win:
            txt = f"pelasi nollapelin ({sv} torjuntaa). {place(t)} {res}."
            short.append(f"{short_name(f['name'])} nollapeli")
        else:
            txt = f"torjui {sv}/{sa} ({f'{sv / sa:.3f}'.lstrip('0')}). {place(t)} {res}."
            short.append(f"{short_name(f['name'])} {sv}/{sa}")
        items.append(f"<li>{tbadge(t, 'mini')}<span>{nm(f['name'])} {esc(txt)}</span></li>")
        plain.append(f"{f['name']} {txt}")
    zero = [f["name"] for g, f in sk if not f.get("p")]
    html_ = f"<p class='rintro'>Yöllä pelattiin {esc(nw(len(gl)) if len(gl) <= 10 else len(gl))} ottelua. Suomalaisia pelasi {esc(nw(len(rows)) if len(rows) <= 10 else len(rows))}.</p>"
    if items:
        html_ += f"<ul class='rlist'>{''.join(items)}</ul>"
    if zero:
        html_ += "<p class='rzero'><span>Ilman pisteitä:</span> " + ", ".join(esc(short_name(n)) for n in zero) + ".</p>"
    if latest:
        extra = []
        nxt_d = (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
        for m in MILES.get("reached") or []:
            if m["date"] in (d, nxt_d):
                extra.append(("🎉", mile_txt(m, True) + "."))
        for m in MILES.get("moves") or []:
            if m["date"] in (d, nxt_d):
                extra.append(("📈", f"{m['name']} nousi suomalaisten kaikkien aikojen pistepörssissä sijalle {m['rank']}."))
        for m in (MILES.get("upcoming") or [])[:2]:
            extra.append(("⏳", mile_txt(m) + "."))
        top = data["finns"][:3]
        if top:
            extra.append(("🏆", "Suomalaisten pistepörssi: " + ", ".join(f"{short_name(p[0])} {p[6]}" for p in top) + "."))
        if extra:
            html_ += "<ul class='rnotes'>" + "".join(f"<li><span>{e}</span>{esc(t)}</li>" for e, t in extra) + "</ul>"
        for e, t in extra:
            if e == "🎉":
                short.append("🎉 " + t.rstrip("."))
    x = dt.date.fromisoformat(d)
    txt = f"Suomalaiset yön NHL-kierroksella {x.day}.{x.month}. 🇫🇮\n" + (", ".join(short) if short else "Ei suomalaisten tehopisteitä.")
    return html_, txt, plain

# ---------------------------------------------------------------- uutismuotoinen kooste
GEN = {"ANA": "Anaheimin", "BOS": "Bostonin", "BUF": "Buffalon", "CAR": "Carolinan", "CBJ": "Columbuksen", "CGY": "Calgaryn", "CHI": "Chicagon",
       "COL": "Coloradon", "DAL": "Dallasin", "DET": "Detroitin", "EDM": "Edmontonin", "FLA": "Floridan", "LAK": "Los Angelesin", "MIN": "Minnesotan",
       "MTL": "Montrealin", "NJD": "New Jerseyn", "NSH": "Nashvillen", "NYI": "Islandersin", "NYR": "Rangersin", "OTT": "Ottawan", "PHI": "Philadelphian",
       "PIT": "Pittsburghin", "SEA": "Seattlen", "SJS": "San Josen", "STL": "St. Louisin", "TBL": "Tampa Bayn", "TOR": "Toronton", "UTA": "Utahin",
       "VAN": "Vancouverin", "VGK": "Vegasin", "WPG": "Winnipegin", "WSH": "Washingtonin"}
TAG_FI = {"YV": "ylivoimalla", "AV": "alivoimalla", "TM": "tyhjään maaliin"}


def last_name(n):
    return n.split()[-1] if n else n


def per_fi(p):
    return "jatkoajalla" if p == "JA" else f"{p}. erässä"


def toi_fi(t):
    return (t or "").replace(":", ".").lstrip("0") or "–"


MILE_PRIO = {"points": 0, "goals": 1, "wins": 2, "shutouts": 3, "assists": 4, "gamesPlayed": 5}


def star_og(data, name):
    """Pelaajan oma 1200x630-jakokuva (Discover/some), jos se on rakennettu."""
    slug = (data.get("finnSlugs") or {}).get(name)
    p_ = f"/og/suomalaiset/{slug}.png" if slug else None
    return p_ if p_ and os.path.isfile(os.path.join(OUT, p_.lstrip("/"))) else None


def resolve_short_names(data, games):
    """NHL lyhentää nimen ("K. Kapanen"), kun samalla sukunimellä on useampi pelaaja. Palautetaan koko nimi suomalaislistoista."""
    known = [f[0] for f in (data.get("finns") or []) + (data.get("finnGoalies") or [])]
    cache = {}

    def fix(n):
        if not n or not re.match(r"^[A-ZÅÄÖ]\. ", n):
            return n
        if n not in cache:
            ini, sur = n[0], n[3:]
            c = [k for k in known if k.endswith(" " + sur) and k[0] == ini]
            cache[n] = c[0] if len(c) == 1 else n
        return cache[n]
    for g in games:
        for f in g.get("finStats") or []:
            f["name"] = fix(f["name"])
        for x in g.get("goals") or []:
            x["who"] = fix(x.get("who"))
            if x.get("ast"):
                x["ast"] = [fix(a) for a in x["ast"]]


def headline_pick(gl):
    """Valitsee yön suomalaisuutisen kärjen: (laji, ottelu, pelaajarivi) tai None."""
    rows = [(g, f) for g in gl for f in g.get("finStats") or []]
    sk = sorted([(g, f) for g, f in rows if f.get("pos") != "MV" and (f.get("p") or 0) > 0],
                key=lambda x: (-(x[1].get("p") or 0), -(x[1].get("g") or 0)))
    gk = [(g, f) for g, f in rows if f.get("pos") == "MV" and f.get("shots")]
    shut = [(g, f) for g, f in gk if f.get("saves") == f.get("shots") and f.get("dec") == "W"]
    shut = [(g, f) for g, f in shut if min(g["awayScore"], g["homeScore"]) == 0]
    if shut:
        return ("nolla",) + shut[0]
    if sk:
        g, f = sk[0]
        if (f.get("g") or 0) >= 3:
            return ("hattu", g, f)
        if (f.get("p") or 0) >= 2 or (f.get("g") or 0) >= 1:
            return ("piste", g, f)
    big = sorted(gk, key=lambda x: -(x[1].get("saves") or 0))
    if big and (big[0][1].get("saves") or 0) >= 30:
        return ("torjunta",) + big[0]
    return None


def headline_for(gl, data):
    """Iltapäivälehtimäinen mutta tosiasioihin perustuva otsikko. Ei kysymyksiä, ei arvioita joita tilastot eivät tue."""
    pick = headline_pick(gl)
    return headline_one(*pick) if pick else ""


def player_kind(f):
    """Pelaajarivin uutisarvo: (laji, pisteet) tai None, jos suoritus ei riitä omaan juttuun."""
    if f.get("pos") == "MV":
        sv, sa = f.get("saves") or 0, f.get("shots") or 0
        if not sa:
            return None
        if sv == sa and f.get("dec") == "W" and sa >= 15:
            return ("nolla", 100 + sv)
        if sv >= 30 and sv / sa >= .920:
            return ("torjunta", 40 + sv)
        return None
    gg, pp = f.get("g") or 0, f.get("p") or 0
    if gg >= 3:
        return ("hattu", 95 + pp)
    if gg >= 1 or pp >= 2:
        return ("piste", pp * 10 + gg * 4)
    return None


def _vari(key, opts):
    """Valitsee otsikkovaihtoehdon pysyvästi (sama juttu saa aina saman otsikon)."""
    import hashlib
    return opts[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(opts)]


def headline_one(kind, g, f):
    """Discover-henkinen otsikko (Yle Urheilu / Jatkoaika -tyyli): värikäs verbi, nimi kärjessä,
    lopputulos ja tarkat luvut jätetään ingressiin. Vain tilastojen tukemia väitteitä, ei kysymyksiä."""
    n = f["name"]
    t = f["team"]
    opp = g["home"] if g["away"] == t else g["away"]
    tg, tn, og = GEN.get(t, place(t)), place(t), GEN.get(opp, place(opp))
    win, _ = team_result(g, t)
    gg, aa, pp = f.get("g") or 0, f.get("a") or 0, f.get("p") or 0
    ot = g.get("final") == "JA"
    gwg = bool(gg) and gwg_scorer(g) == n
    v = lambda *o: _vari(f"{n}|{g.get('id', '')}|{kind}", o)
    if kind == "nolla":
        return v(f"{n} sulki maalinsa – {tn} kaatoi {og} nollapelillä",
                 f"Mikään ei mennyt läpi: {n} pelasi nollapelin",
                 f"{n} oli läpäisemätön – {og} hyökkäys jäi nollille")
    if gwg and ot:
        return v(f"{n} nousi sankariksi jatkoajalla",
                 f"{n} ratkaisi jatkoajalla – {tn} kaatoi {og}",
                 f"Jatkoajan ratkaisija oli {n}")
    if kind == "hattu":
        return v(f"{n} räjäytti hattutempun",
                 f"Hattutemppu! {n} tykitti {nw(gg)} maalia",
                 f"{n} oli pysäyttämätön – {og} maaliin upposi {nw(gg)} kiekkoa")
    if pp >= 4:
        return v(f"{n} villissä vireessä – {nw(pp)} pistettä yhdessä yössä",
                 f"{n} oli yön ykkönen: {nw(pp)} tehopistettä",
                 f"{n} repi {og} puolustuksen riekaleiksi")
    if gwg:
        return v(f"{n} nousi {tg} sankariksi",
                 f"{n} iski ratkaisun – {tn} kaatoi {og}",
                 f"{n} vei {tg} voittoon")
    if pp == 3:
        return (v(f"{n} kantoi {tg} voittoon", f"{n} liekeissä – {tn} kaatoi {og}", f"{n} jyräsi {og} kustannuksella")
                if win else v(f"{n} loisti, mutta {tn} kaatui", f"{n} teki kaikkensa – kolme pistettä ei riittänyt"))
    if gg == 2:
        return (v(f"{n} tuplasi – {tn} kaatoi {og}", f"{n} iski kahdesti {og} verkkoon", f"Kaksi maalia! {n} piti {tg} vauhdissa")
                if win else v(f"{n} iski kahdesti, mutta se ei riittänyt", f"{n} tuplasi turhaan – {tn} kaatui"))
    if gg == 1:
        return (v(f"{n} pääsi maalinteon makuun – {tn} kaatoi {og}", f"{n} osui, {tn} juhli", f"{n} sinkosi kiekon {og} verkkoon")
                if win else v(f"{n} osui, mutta {tn} kaatui", f"{n} sinkosi kiekon {og} verkkoon – tappio silti"))
    if kind == "piste":
        return (v(f"{n} jakoi herkkuja – {nw(aa)} syöttöpistettä", f"{n} pelinrakentajana: {tn} kaatoi {og}", f"{n} veti {tg} hyökkäyksen lankoja")
                if win else v(f"{n} syötti {nw(aa)} kertaa, mutta {tn} kaatui", f"{n} jakoi kiekkoja – {tn} jäi silti ilman voittoa"))
    sv = f.get("saves") or 0
    if win:
        return v(f"{n} oli muuri – {og} hyökkäys ei pärjännyt", f"{n} torjui {tg} voittoon", f"{n} sulki {og} paikat")
    return v(f"{n} teki kaikkensa, mutta {tn} kaatui", f"{n} torjui {sv} kertaa – silti tappio")


def build_article(d, gl, data, latest):
    """Uutismuotoinen kooste: otsikko, ingressi, väliotsikot. Vain tilastoista tarkistettavia tosiasioita."""
    slugs = data["finnSlugs"]
    def nm(n):
        return f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
    rows = [(g, f) for g in gl for f in g.get("finStats") or []]
    if not rows:
        return "", "", ""
    sk_all = [(g, f) for g, f in rows if f.get("pos") != "MV"]
    sk = sorted([x for x in sk_all if (x[1].get("p") or 0) > 0], key=lambda x: (-(x[1].get("p") or 0), -(x[1].get("g") or 0), x[1]["name"]))
    gk = [(g, f) for g, f in rows if f.get("pos") == "MV" and f.get("shots")]
    season = {f[0]: f for f in data["finns"]} if latest else {}
    gseason = {f[0]: f for f in data["finnGoalies"]} if latest else {}
    tot_g = sum(f.get("g") or 0 for g, f in sk_all)
    tot_p = sum(f.get("p") or 0 for g, f in sk_all)
    head = headline_for(gl, data) or "Suomalaiset yön NHL-kierroksella"
    # ingressi
    lead = f"Suomalaisia pelasi NHL-yönä {nw(len(rows)) if len(rows) <= 10 else len(rows)} {'ottelussa' if False else ''}".strip()
    lead = (f"NHL-yönä pelattiin {nw(len(gl)) if len(gl) <= 10 else len(gl)} ottelua, ja niissä pelasi {nw(len(rows)) if len(rows) <= 10 else len(rows)} suomalaista. "
            + (f"Suomalaiset tekivät yhteensä {nw(tot_g) if tot_g <= 10 else tot_g} maalia ja {nw(tot_p) if tot_p <= 10 else tot_p} tehopistettä." if tot_p
               else "Suomalaiset jäivät yöllä ilman tehopisteitä."))
    if sk:
        g, f = sk[0]
        win, res = team_result(g, f["team"])
        lead += f" Eniten pisteitä keräsi {f['name']}: {f.get('g') or 0}+{f.get('a') or 0}."
    parts = [f"<p class='ingressi'>{esc(lead)}</p>"]

    def goal_details(g, f):
        mine = [x for x in g.get("goals") or [] if x.get("who") == f["name"]]
        bits = []
        for x in mine:
            b = f"{per_fi(x['p'])} ajassa {toi_fi(x['t'])}"
            if x.get("tag") in TAG_FI:
                b += f" {TAG_FI[x['tag']]}"
            bits.append(b)
        if not bits:
            return ""
        return ("Maali syntyi " + bits[0] + "." if len(bits) == 1 else "Maalit syntyivät " + ", ".join(bits[:-1]) + " ja " + bits[-1] + ".")

    def assist_details(g, f):
        sc = [x["who"] for x in g.get("goals") or [] if f["name"] in (x.get("ast") or [])]
        if not sc:
            return ""
        return (f"Syöttöpiste tuli maaliin, jonka teki {sc[0]}." if len(sc) == 1
                else f"Syöttöpisteet tulivat maaleihin, jotka tekivät {', '.join(sc[:-1])} ja {sc[-1]}.")

    def player_para(g, f):
        gg, aa = f.get("g") or 0, f.get("a") or 0
        t = f["team"]
        win, res = team_result(g, t)
        opp = g["home"] if g["away"] == t else g["away"]
        s = [f"<b>{nm(f['name'])}</b> {esc(_act(gg, aa))}, kun {esc(tname(t))} kohtasi {esc(tname(opp))} -joukkueen."]
        gd_ = goal_details(g, f)
        if gd_:
            s.append(esc(gd_))
        if gg and gwg_scorer(g) == f["name"]:
            s.append("Maali ratkaisi ottelun jatkoajalla." if g.get("final") == "JA" else "Maali jäi ottelun voittomaaliksi.")
        if aa:
            ad = assist_details(g, f)
            if ad:
                s.append(esc(ad))
        s.append(esc(f"{place(t)} {res}."))
        extra = []
        if f.get("toi"):
            extra.append(f"peliaika {toi_fi(f['toi'])}")
        if f.get("sog") is not None:
            extra.append(f"laukaukset {f['sog']}")
        if isinstance(f.get("pm"), int):
            extra.append(f"+/− {f['pm']:+d}")
        if f["name"] in season:
            x = season[f["name"]]
            extra.append(f"kausi {x[4]}+{x[5]}={x[6]} ({x[3]} ott.)")
        mine = [x for x in g.get("goals") or [] if x.get("who") == f["name"] and x.get("clip")]
        clips = "".join(clip_btn(x, "Katso maali" if len(mine) == 1 else f"Maali {i + 1}") for i, x in enumerate(mine))
        return ("<div class='pblock'><p>" + " ".join(s) + "</p>" + (f"<p class='pstat'>{esc(' · '.join(extra))}</p>" if extra else "")
                + (f"<p class='clips'>{clips}</p>" if clips else "") + "</div>")

    if sk:
        parts.append("<h2>Pistemiehet</h2>")
        parts += [player_para(g, f) for g, f in sk]
    if gk:
        parts.append("<h2>Maalivahdit</h2>")
        for g, f in gk:
            t = f["team"]
            win, res = team_result(g, t)
            opp = g["home"] if g["away"] == t else g["away"]
            sv, sa = f.get("saves") or 0, f.get("shots") or 0
            s = [f"<b>{nm(f['name'])}</b> torjui {sv} laukausta {sa}:stä ({esc(f'{sv / sa:.3f}'.lstrip('0'))}), kun {esc(tname(t))} kohtasi {esc(tname(opp))} -joukkueen."]
            if sa == sv and win:
                s.append("Hän pelasi nollapelin.")
            s.append(esc(f"{place(t)} {res}."))
            st_line = ""
            if f["name"] in gseason:
                x = gseason[f["name"]]
                st_line = f"kausi {x[2]} ott. · {x[3]}–{x[4]}–{x[5]} · TO% {x[6]} · PMK {x[7]}"
            parts.append("<div class='pblock'><p>" + " ".join(s) + "</p>" + (f"<p class='pstat'>{esc(st_line)}</p>" if st_line else "") + "</div>")
    zero = [f for g, f in sk_all if not f.get("p")]
    if zero:
        parts.append("<h2>Ilman pisteitä</h2><p>" + ", ".join(
            f"{nm(f['name'])} ({esc(tname(f['team']))}" + (f", {esc(toi_fi(f.get('toi')))}" if f.get("toi") else "") + ")" for f in zero) + ".</p>"
            "<p class='mute small'>Suluissa joukkue ja peliaika.</p>")
    if latest:
        mil = []
        nxt_d = (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
        mil += [esc(mile_txt(m, True)) + "." for m in MILES.get("reached") or [] if m["date"] in (d, nxt_d)]
        mil += [esc(f"{m['name']} nousi suomalaisten kaikkien aikojen NHL-pistepörssissä sijalle {m['rank']}.") for m in MILES.get("moves") or [] if m["date"] in (d, nxt_d)]
        up = [esc(mile_txt(m)) + "." for m in (MILES.get("upcoming") or [])[:4]]
        if mil or up:
            parts.append("<h2>Virstanpylväät</h2>" + "".join(f"<p>{x}</p>" for x in mil)
                         + (("<p><b>Lähellä:</b></p><ul>" + "".join(f"<li>{x}</li>" for x in up) + "</ul>") if up else "")
                         + "<p class='small'><a href='/virstanpylvaat/'>Kaikki virstanpylväät</a></p>")
        top = data["finns"][:5]
        if top:
            parts.append("<h2>Suomalaisten pistepörssi</h2><table class='t'><tr><th>Pelaaja</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>"
                         + "".join(f"<tr><td>{i + 1}. {tbadge(p[1], 'mini')} {nm(p[0])}</td><td>{p[3]}</td><td>{p[4]}</td><td>{p[5]}</td><td><b>{p[6]}</b></td></tr>" for i, p in enumerate(top))
                         + "</table><p class='small'><a href='/suomalaiset/'>Kaikki suomalaiset</a></p>")
        # seuraava kierros
        later = sorted([u for u in data["upcoming"] if u["day"] > d and u.get("start")], key=lambda u: u["start"])
        if later:
            nd = later[0]["day"]
            nxt = [u for u in later if u["day"] == nd and finn_by_team(data, u["away"], u["home"])]
            if nxt:
                parts.append("<h2>Seuraavaksi</h2><p>Suomalaisia nähdään seuraavalla NHL-kierroksella näissä otteluissa (Suomen aikaa):</p><ul>"
                             + "".join(f"<li><b>klo {esc(fi_time(u['start']).lstrip('0'))}</b> {esc(tname(u['away']))} – {esc(tname(u['home']))}: "
                                       f"{esc(', '.join(finn_by_team(data, u['away'], u['home'])))}</li>" for u in nxt)
                             + "</ul><p class='small'><a href='/otteluohjelma/'>Koko otteluohjelma</a> · <a href='/nhl-tv/'>Missä ottelut näkyvät</a></p>")
    parts.append("<h2>Lähteet ja tekotapa</h2><p class='small'>Kooste perustuu NHL:n virallisiin ottelutilastoihin (NHL.com). "
                 "Kooste on tuotettu automaattisesti tekoälyn avulla laaditulla ohjelmalla, joka kirjoittaa tekstin suoraan tilastoista. "
                 "Ylläpitäjä tarkastaa koosteiden tekstipohjat, säännöt ja sanavalinnat aina, kun niitä muutetaan. "
                 "Yksittäiset aamun koosteet julkaistaan automaattisesti ilman erillistä tarkastusta. Tekstissä ei ole arvioita eikä lainauksia. "
                 "<a href='/tietoa.html#tekoaly'>Näin Punalamppu käyttää tekoälyä</a>. "
                 "Tiedot päivittyvät, jos NHL korjaa tilastojaan. Huomasitko virheen? <a href='/yhteys.html'>Ilmoita siitä meille</a>, niin korjaamme sen.</p>")
    return head, lead, "".join(parts)


# ---------------------------------------------------------------- kalenterit (.ics)
def ics_escape(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_write(path, name, events):
    now = now_utc().strftime("%Y%m%dT%H%M%SZ")
    base = CFG["baseUrl"].rstrip("/")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Punalamppu//NHL//FI", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
           f"X-WR-CALNAME:{ics_escape(name)}", "X-WR-TIMEZONE:Europe/Helsinki", "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    for e in events:
        st = dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone(dt.timezone.utc)
        out += ["BEGIN:VEVENT", f"UID:{e['uid']}@punalamppu.com", f"DTSTAMP:{now}", f"DTSTART:{st:%Y%m%dT%H%M%SZ}", "DURATION:PT2H45M",
                f"SUMMARY:{ics_escape(e['title'])}", f"DESCRIPTION:{ics_escape(e.get('desc', ''))}", f"URL:{base}{e.get('url', '/')}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    lines = []
    for ln in out:  # rivitys 75 tavuun
        b = ln.encode("utf-8")
        while len(b) > 74:
            cut = 74
            while (b[cut] & 0xC0) == 0x80:
                cut -= 1
            lines.append(b[:cut].decode("utf-8"))
            b = b" " + b[cut:]
        lines.append(b.decode("utf-8"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="").write("\r\n".join(lines) + "\r\n")


def build_calendars(data, urls):
    tdata = TEAMDATA.get("teams") or {}
    free = {(e["date"], frozenset((e["away"], e["home"]))): e["ch"] for e in data.get("freeTv") or []}
    allg = {}
    for a in TEAMS:
        games = [g for g in (tdata.get(a) or {}).get("games") or [] if g.get("start")]
        if not games:
            games = [{"id": f"{u['day']}-{u['away']}-{u['home']}", "date": u["day"], "start": u["start"], "away": u["away"], "home": u["home"], "state": "FUT"}
                     for u in data["upcoming"] if a in (u["away"], u["home"]) and u.get("start")]
        evs = []
        for g in games:
            allg[g["id"]] = g
            fins = finn_by_team(data, g["away"], g["home"])
            pair = frozenset((g["away"], g["home"]))
            ch = free.get((g["date"], pair)) or free.get(((dt.date.fromisoformat(g["date"]) + dt.timedelta(days=1)).isoformat(), pair))
            title = f"🏒 {g['away']} – {g['home']}"
            if g.get("as") is not None and g.get("state") in ("OFF", "FINAL"):
                title += f" {g['as']}–{g['hs']}"
            evs.append({"uid": f"{g['id']}-{a}", "start": g["start"], "title": title + (f" (ilmaiseksi: {ch})" if ch else ""),
                        "desc": f"{tname(g['away'])} – {tname(g['home'])}" + (f"\nSuomalaiset: {', '.join(fins)}" if fins else "") + "\nTulokset ja maalikoosteet: punalamppu.com",
                        "url": f"/joukkueet/{tslug(a)}/"})
        ics_write(os.path.join(OUT, "kalenteri", f"{tslug(a)}.ics"), f"{tname(a)} (Punalamppu)", evs)
    # suomalaisten ottelut: kaikki tulevat ottelut, joissa pelaa suomalainen
    today = now_utc() - dt.timedelta(days=2)
    evs = []
    for g in sorted(allg.values(), key=lambda g: g["start"]):
        if dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00")) < today:
            continue
        fins = finn_by_team(data, g["away"], g["home"])
        if not fins:
            continue
        pair = frozenset((g["away"], g["home"]))
        ch = free.get((g["date"], pair)) or free.get(((dt.date.fromisoformat(g["date"]) + dt.timedelta(days=1)).isoformat(), pair))
        evs.append({"uid": f"{g['id']}-fin", "start": g["start"], "title": f"🇫🇮 {g['away']} – {g['home']}: " + ", ".join(short_name(n) for n in fins) + (f" (ilmaiseksi: {ch})" if ch else ""),
                    "desc": f"{tname(g['away'])} – {tname(g['home'])}\nSuomalaiset: {', '.join(fins)}\nTulokset ja maalikoosteet: punalamppu.com", "url": "/suomalaiset/"})
    ics_write(os.path.join(OUT, "kalenteri", "suomalaiset.ics"), "Suomalaisten NHL-ottelut (Punalamppu)", evs[:400])


def cal_box(file, label):
    base = re.sub(r"^https?://", "", CFG["baseUrl"].rstrip("/"))
    return (f"<div class='calbox'>{ic('cal')}<div><b>{esc(label)}</b><span>Ottelut päivittyvät puhelimen kalenteriin automaattisesti Suomen ajassa.</span></div>"
            f"<a class='btn' href='webcal://{base}/kalenteri/{file}'>Lisää kalenteriin</a>"
            f"<a class='small' href='/kalenteri/{file}' download>.ics</a></div>")


# ---------------------------------------------------------------- pudotuspelitodennäköisyydet (oma simulaatio)
ODDS = {}
PO_CUT = {}  # konferenssi -> {"lo","mid","hi"}: viimeisen pudotuspelipaikan pistemäärä simulaatioissa


def playoff_odds(data, sims=2000):
    import random
    tdata = TEAMDATA.get("teams") or {}
    if not data["standings"] or len(tdata) < 30:
        return {}
    info = {}
    for dv in data["standings"]:
        for t in dv["teams"]:
            info[t[0]] = {"div": dv["name"], "conf": dv["conf"], "gp": t[1], "w": t[2], "pts": t[5]}
    if len(info) < 32:
        return {}
    rem = {}
    for a, td in tdata.items():
        for g in td.get("games") or []:
            if g.get("state") in NOT_STARTED and g["away"] in info and g["home"] in info:
                rem[g["id"]] = (g["away"], g["home"])
    rem = list(rem.values())
    def strength(a):
        i = info[a]
        return (i["pts"] + 28) / (2 * (i["gp"] + 28))  # tasoitus: 28 "keskiverto-ottelua" (pistetahti vaihtelee paljon)
    pr = []
    for aw, hm in rem:
        pa, ph = strength(aw), strength(hm)
        p = 0.5 + 0.75 * (ph * (1 - pa) / (ph * (1 - pa) + pa * (1 - ph)) - 0.5) + 0.035
        pr.append((aw, hm, min(0.8, max(0.2, p))))
    rnd = random.Random(data["gameDate"] + str(sum(i["pts"] for i in info.values())))
    made = {a: 0 for a in info}
    pts_sum = {a: 0 for a in info}
    cuts = {"Itä": [], "Länsi": []}
    teams = list(info)
    for _ in range(sims):
        pts = {a: info[a]["pts"] for a in teams}
        wins = {a: info[a]["w"] for a in teams}
        for aw, hm, p in pr:
            ot = rnd.random() < 0.23
            if rnd.random() < p:
                pts[hm] += 2; wins[hm] += 1
                if ot: pts[aw] += 1
            else:
                pts[aw] += 2; wins[aw] += 1
                if ot: pts[hm] += 1
        for c in ("Itä", "Länsi"):
            ct = [a for a in teams if info[a]["conf"] == c]
            key = lambda a: (pts[a], wins[a], rnd.random())
            qual = set()
            for dvn in {info[a]["div"] for a in ct}:
                qual |= set(sorted([a for a in ct if info[a]["div"] == dvn], key=key, reverse=True)[:3])
            rest = sorted([a for a in ct if a not in qual], key=key, reverse=True)[:2]
            for a in qual | set(rest):
                made[a] += 1
            if c in cuts:
                cuts[c].append(min(pts[a] for a in qual | set(rest)))
        for a in teams:
            pts_sum[a] += pts[a]
    for c, lst in cuts.items():
        if lst:
            lst.sort()
            PO_CUT[c] = {"lo": lst[len(lst) // 10], "mid": lst[len(lst) // 2], "hi": lst[len(lst) * 9 // 10]}
    return {a: {"p": made[a] / sims, "xp": pts_sum[a] / sims, "conf": info[a]["conf"], "div": info[a]["div"], "pts": info[a]["pts"], "gp": info[a]["gp"]} for a in teams}


def pct_txt(p):
    if p >= 0.995:
        return "yli 99 %"
    if p <= 0.005:
        return "alle 1 %"
    return f"{round(p * 100)} %"


def mile_html_for(name):
    up = [m for m in MILES.get("upcoming") or [] if m["name"] == name]
    done = [m for m in MILES.get("reached") or [] if m["name"] == name][:3]
    rank = next((i + 1 for i, r in enumerate(ALLTIME.get("points") or []) if r[0] == name), None)
    items = [f"<li>{esc(mile_short(m))}</li>" for m in up] + [f"<li>Saavutettu {esc(fi_dshort(m['date']))}: {esc(DONE_FI[m['stat']].format(v=m['value']))}</li>" for m in done]
    if rank:
        items.append(f"<li>Suomalaisten kaikkien aikojen NHL-pistepörssissä sijalla <b>{rank}</b> (<a href='/kaikkien-aikojen-suomalaiset/'>katso lista</a>)</li>")
    return ("<h3>Virstanpylväät</h3><ul>" + "".join(items) + "</ul>") if items else ""


def build_alltime_pages(data, urls):
    slugs = data["finnSlugs"]
    active = {f[0] for f in data["finns"] + data["finnGoalies"]}
    def nm(n):
        x = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
        return x + (" <span class='fi'>NYT</span>" if n in active else "")
    at = ALLTIME
    body = ""
    if not at.get("points"):
        log("kaikkien aikojen tilastoja ei saatu")
    if at.get("points"):
        body += ("<h2>Pistepörssi – top 50</h2><table class='t'><tr><th>Pelaaja</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>"
                 + "".join(f"<tr{' class=me' if r[0] in active else ''}><td>{i + 1}. {nm(r[0])}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td><b>{r[5]}</b></td></tr>" for i, r in enumerate(at["points"])) + "</table>")
    if at.get("goals"):
        body += ("<h2>Maalipörssi – top 25</h2><table class='t'><tr><th>Pelaaja</th><th>O</th><th>M</th></tr>"
                 + "".join(f"<tr{' class=me' if r[0] in active else ''}><td>{i + 1}. {nm(r[0])}</td><td>{r[2]}</td><td><b>{r[3]}</b></td></tr>" for i, r in enumerate(at["goals"])) + "</table>")
    if at.get("games"):
        body += ("<h2>Eniten otteluita – top 25</h2><table class='t'><tr><th>Pelaaja</th><th>O</th><th>P</th></tr>"
                 + "".join(f"<tr{' class=me' if r[0] in active else ''}><td>{i + 1}. {nm(r[0])}</td><td><b>{r[2]}</b></td><td>{r[5]}</td></tr>" for i, r in enumerate(at["games"])) + "</table>")
    if at.get("wins"):
        body += ("<h2>Maalivahdit: eniten voittoja</h2><table class='t'><tr><th>Maalivahti</th><th>O</th><th>V</th><th>NP</th><th>TO%</th></tr>"
                 + "".join(f"<tr{' class=me' if r[0] in active else ''}><td>{i + 1}. {nm(r[0])}</td><td>{r[2]}</td><td><b>{r[3]}</b></td><td>{r[4]}</td><td>{fmt_sv(r[5])}</td></tr>" for i, r in enumerate(at["wins"])) + "</table>")
    top = (at.get("points") or [])
    lead = (f"Suomalaisten kaikkien aikojen NHL-pistepörssiä johtaa {top[0][0]} {top[0][5]} pisteellä ennen pelaajaa {top[1][0]} ({top[1][5]} p). "
            if len(top) > 1 else "")
    best_act = next(((i + 1, r) for i, r in enumerate(top) if r[0] in active), None)
    if best_act:
        lead += f"Nykypelaajista korkeimmalla on {best_act[1][0]}, sijalla {best_act[0]} ({best_act[1][5]} p). "
    faq = []
    if len(top) > 1:
        faq.append(("Kuka on kaikkien aikojen paras suomalainen NHL-pistemies?", f"{top[0][0]} on tehnyt NHL:n runkosarjassa eniten pisteitä suomalaisista: {top[0][5]} pistettä {top[0][2]} ottelussa. Toisena on {top[1][0]} {top[1][5]} pisteellä."))
    if at.get("goals"):
        g0 = at["goals"][0]
        faq.append(("Kuka suomalainen on tehnyt eniten maaleja NHL:ssä?", f"{g0[0]} on tehnyt suomalaisista eniten NHL-runkosarjamaaleja: {g0[3]} maalia."))
    if at.get("wins"):
        w0 = at["wins"][0]
        faq.append(("Kuka suomalainen maalivahti on voittanut eniten NHL:ssä?", f"{w0[0]} on suomalaismaalivahdeista voittanut eniten NHL-runkosarjaotteluita: {w0[3]} voittoa."))
    body_full = (f"<h1>Kaikkien aikojen suomalaiset NHL:ssä</h1><p class='lead'>{esc(lead)}Tilastot ovat NHL:n runkosarjasta ja päivittyvät automaattisesti. "
                 "Nykyiset pelaajat on korostettu.</p>" + body
                 + ("<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in faq) if faq else "")
                 + "<p class='small mute'>Lähde: NHL.com (runkosarjatilastot, kansalaisuus Suomi). <a href='/virstanpylvaat/'>Lähestyvät virstanpylväät</a></p>")
    jl = {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Kaikkien aikojen suomalaiset", "/kaikkien-aikojen-suomalaiset/")])]
          + ([{"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}] if faq else [])}
    if at.get("points"):
      write_page("/kaikkien-aikojen-suomalaiset/", f"Kaikkien aikojen suomalaiset NHL:ssä – pistepörssi ja ennätykset | {CFG['siteName']}",
               (lead or "Suomalaisten kaikkien aikojen NHL-pistepörssi, maalipörssi, ottelumäärät ja maalivahtien voitot.")[:300], body_full, jl, urls=urls)
    # virstanpylväät
    up = MILES.get("upcoming") or []
    done = MILES.get("reached") or []
    moves = MILES.get("moves") or []
    def mrow(m, txt):
        return f"<li><div class='mrow'>{tbadge(m['team'], 'mini') if m.get('team') else ''}<span>{txt}</span></div></li>"
    b = ("<h1>Suomalaisten NHL-virstanpylväät</h1><p class='lead'>Ketkä suomalaiset ovat lähellä uransa merkkipaaluja? Lista päivittyy joka yö pelaajien NHL-runkosarjauran tilastoista.</p>"
         "<h2>Lähestyvät virstanpylväät</h2>" + (f"<ul class='rows'>{''.join(mrow(m, esc(mile_txt(m)) + '.') for m in up)}</ul>" if up else "<p>Kukaan ei ole juuri nyt aivan virstanpylvään tuntumassa.</p>")
         + ("<h2>Hiljattain saavutetut</h2><ul class='rows'>" + "".join(mrow(m, f"<span class='gt'>{esc(fi_dshort(m['date']))}</span> " + esc(mile_txt(m, True)) + ".") for m in done[:20]) + "</ul>" if done else "")
         + ("<h2>Nousut kaikkien aikojen pistepörssissä</h2><ul class='rows'>" + "".join(mrow(m, f"<span class='gt'>{esc(fi_dshort(m['date']))}</span> " + esc(f"{m['name']} nousi sijalle {m['rank']}" + (f" ohi pelaajan {m['passed'][-1]}" if m.get('passed') else "")) + ".") for m in moves[:20]) + "</ul>" if moves else "")
         + "<p class='small'><a href='/kaikkien-aikojen-suomalaiset/'>Kaikkien aikojen suomalaiset NHL:ssä " + ic('chev') + "</a></p>")
    write_page("/virstanpylvaat/", f"Suomalaisten NHL-virstanpylväät – lähestyvät merkkipaalut | {CFG['siteName']}",
               "Lähestyvät ja hiljattain saavutetut suomalaisten NHL-virstanpylväät: 100 ottelun, pisteen ja maalin rajat. Päivittyy automaattisesti.", b,
               {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Virstanpylväät", "/virstanpylvaat/")])]}, urls=urls)


def build_odds_page(data, urls):
    if not ODDS:
        return
    sl = season_label(data["gameDate"])
    body = (f"<!--fold--><h1>Kuka pääsee NHL:n pudotuspeleihin? Todennäköisyydet {sl}</h1><p class='lead'>Mikä on kunkin joukkueen todennäköisyys päästä pudotuspeleihin? "
            "Punalampun oma laskelma simuloi kauden jäljellä olevat ottelut 2 000 kertaa joukkueiden tähänastisen pistetahdin perusteella. Päivittyy joka päivä. "
            "<a href='#laskuri'>Kokeile myös pudotuspelilaskuria</a>.</p>")
    for c in ("Itä", "Länsi"):
        ts = sorted([a for a in ODDS if ODDS[a]["conf"] == c], key=lambda a: (-ODDS[a]["p"], -ODDS[a]["pts"]))
        body += (f"<h2>{'Itäinen' if c == 'Itä' else 'Läntinen'} konferenssi</h2><table class='t odds'><tr><th>Joukkue</th><th>P</th><th>Ennuste</th><th>Pudotuspelit</th></tr>"
                 + "".join(f"<tr><td><a href='/joukkueet/{tslug(a)}/'>{esc(tname(a))}</a> <span class='mute small'>{esc(ODDS[a]['div'])}</span></td><td>{ODDS[a]['pts']}</td><td>{round(ODDS[a]['xp'])}</td>"
                           f"<td><div class='bar'><i style='width:{max(1, round(ODDS[a]['p'] * 100))}%'></i><b>{pct_txt(ODDS[a]['p'])}</b></div></td></tr>" for a in ts)
                 + "</table>")
    # interaktiivinen laskuri
    if PO_CUT:
        cdata = {"t": {a: [tname(a), ODDS[a]["conf"], ODDS[a]["pts"], ODDS[a]["gp"], round(ODDS[a]["xp"]), round(ODDS[a]["p"] * 100)] for a in ODDS},
                 "c": PO_CUT}
        opts = "".join(f"<optgroup label='{'Itäinen' if c == 'Itä' else 'Läntinen'} konferenssi'>"
                       + "".join(f"<option value='{a}'{' selected' if a == 'CAR' else ''}>{esc(tname(a))}</option>" for a in sorted([x for x in ODDS if ODDS[x]['conf'] == c], key=tname))
                       + "</optgroup>" for c in ("Itä", "Länsi"))
        body += ("<h2 id='laskuri'>Pudotuspelilaskuri: paljonko pisteitä tarvitaan?</h2>"
                 "<div class='calc'><label class='calc-l' for='pc-t'>Joukkue</label><select id='pc-t'>" + opts + "</select>"
                 "<p class='calc-now' id='pc-now'></p>"
                 "<label class='calc-l' for='pc-r'>Pisteitä jäljellä olevista otteluista: <b id='pc-rv'></b></label>"
                 "<input type='range' id='pc-r' min='0' max='100' value='50'>"
                 "<div class='calc-out'><div><small>Loppupisteet</small><b id='pc-fin'></b></div><div><small>Arvioitu raja</small><b id='pc-cut'></b></div><div><small>Tilanne</small><b id='pc-v'></b></div></div>"
                 "<p id='pc-need' class='calc-need'></p>"
                 "<p class='mute small'>Raja on Punalampun simulaation arvio konferenssin viimeisen pudotuspelipaikan pistemäärästä. Väli kertoo, missä raja oli neljässä simulaatiossa viidestä. Laskuri on suuntaa antava, sillä divisioonapaikat ja tasapisteiden ratkaisut voivat muuttaa tilannetta.</p></div>"
                 "<script>(function(){var D=" + json.dumps(cdata, ensure_ascii=False).replace("</", "<\\/") + ";"
                 "var $=function(i){return document.getElementById(i)},T=$('pc-t'),R=$('pc-r');"
                 "function pct(x){return Math.round(x*100)+' %'}"
                 "function team(){var t=D.t[T.value],rem=Math.max(0,82-t[3]);R.max=2*rem;R.value=Math.max(0,Math.min(2*rem,t[4]-t[2]));upd()}"
                 "function upd(){var t=D.t[T.value],c=D.c[t[1]],rem=Math.max(0,82-t[3]),add=+R.value,fin=t[2]+add,need=c.mid-t[2];"
                 "$('pc-now').textContent=t[0]+': nyt '+t[2]+' pistettä '+t[3]+' ottelusta (pisteprosentti '+(t[3]?pct(t[2]/(2*t[3])):'–')+'). Jäljellä '+rem+' ottelua. Simulaation todennäköisyys pudotuspelipaikkaan: '+(t[5]>99?'yli 99 %':t[5]<1?'alle 1 %':t[5]+' %')+'.';"
                 "$('pc-rv').textContent=add+' / '+(2*rem)+(rem?' ('+pct(add/(2*rem))+')':'');"
                 "$('pc-fin').textContent=fin;$('pc-cut').textContent=c.mid+' ('+c.lo+'–'+c.hi+')';"
                 "var v=fin>=c.hi?['Riittää lähes varmasti','ok']:fin>=c.mid+2?['Todennäköisesti riittää','ok']:fin>=c.mid-2?['Rajoilla','mid']:fin>=c.lo?['Ei todennäköisesti riitä','no']:['Ei riitä','no'];"
                 "var e=$('pc-v');e.textContent=v[0];e.className='v-'+v[1];"
                 "$('pc-need').textContent=need<=0?t[0]+' on jo arvioidun rajan yläpuolella.':need>2*rem?'Arvioitu raja ei ole enää pistemäärällisesti saavutettavissa.':'Arvioidun rajan saavuttaminen vaatii '+need+' pistettä '+rem+' ottelusta eli pisteprosentin '+pct(need/(2*rem))+'. Se on esimerkiksi '+Math.ceil(need/2)+' voittoa.';}"
                 "T.onchange=team;R.oninput=upd;team()})()</script>")
    body += ("<h2>Miten laskelma tehdään?</h2><p>Jokaiselle jäljellä olevalle runkosarjaottelulle lasketaan voittotodennäköisyys joukkueiden pisteprosentista (alkukauden tulokset tasoitettuna) "
             "ja kotietu huomioiden. Noin 23 % otteluista ratkeaa jatkoajalla, jolloin häviäjä saa pisteen. Pudotuspeleihin pääsee kunkin divisioonan kolme parasta ja konferenssin kaksi parasta muuta (villit kortit). "
             "Ennuste-sarake on joukkueen keskimääräinen loppupistemäärä simulaatioissa. Kyse on tilastollisesta arviosta, ei vedonlyöntikertoimista.</p>"
             "<p class='small'><a href='/sarjataulukko/'>NHL-sarjataulukko " + ic('chev') + "</a></p>")
    write_page("/pudotuspelit/", f"NHL-pudotuspelitodennäköisyydet {sl} – kuka pääsee playoffeihin? | {CFG['siteName']}",
               f"NHL-joukkueiden todennäköisyys päästä pudotuspeleihin kaudella {sl}: oma simulaatio jäljellä olevista otteluista, päivittyy päivittäin.", body,
               {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Pudotuspelit", "/pudotuspelit/")])]}, urls=urls)


# ---------------------------------------------------------------- automaattiset uutiset
NEWS = {"articles": []}


def _art_slug(a):
    return f"/uutiset/{a['slug']}/"


def news_upsert(st, art):
    arts = st.setdefault("articles", [])
    for i, a in enumerate(arts):
        if a["id"] == art["id"]:
            if a.get("frozen"):
                return False
            if art.get("type") in ("pelaaja", "ennakko"):
                art["published"] = min(a["published"], art["published"])
            if art.get("type") == "pelaaja":
                if dt.datetime.fromisoformat(art["published"]) < now_utc() - dt.timedelta(hours=12):
                    art["frozen"] = True
            arts[i] = art
            return True
    arts.append(art)
    return True


def preview_article(data, D, now, arch_days=None):
    """Päivän ennakko: illan/yön ottelut Suomen aikaa, suomalaiset, ilmaiset lähetykset."""
    start = dt.datetime(D.year, D.month, D.day, 15, 0, tzinfo=HEL)
    end = start + dt.timedelta(hours=18)
    games = []
    for u in data["upcoming"]:
        if not u.get("start"):
            continue
        t = dt.datetime.fromisoformat(u["start"].replace("Z", "+00:00")).astimezone(HEL)
        if start <= t < end:
            games.append((t, u))
    games.sort(key=lambda x: x[0])
    if not games:
        return None
    slugs = data["finnSlugs"]
    sk = {f[0]: f for f in data["finns"]}
    gkd = {f[0]: f for f in data["finnGoalies"]}
    free = {(e["date"], frozenset((e["away"], e["home"]))): e["ch"] for e in data.get("freeTv") or []}
    def nm(n):
        return f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
    def stat(n):
        if n in sk:
            f = sk[n]
            return f"{f[4]}+{f[5]}={f[6]} ({f[3]} ott.)"
        if n in gkd:
            f = gkd[n]
            return f"MV, TO% {f[6]}"
        return ""
    # kuka pelasi joukkueensa edellisessä ottelussa (arkistosta)
    last_game = {}
    for d in sorted(arch_days or {}):
        for g in arch_days[d]:
            if g.get("state") not in (None, "OFF", "FINAL") and not g.get("finStats"):
                continue
            for t in (g["away"], g["home"]):
                last_game[t] = {f["name"] for f in g.get("finStats") or [] if f.get("team") == t}
    def split(team):
        names = finn_by_team(data, team)
        if team not in last_game:
            return names, []
        return [n for n in names if n in last_game[team]], [n for n in names if n not in last_game[team]]
    fin_games, others, n_fin, faceoffs, frees = [], [], 0, [], []
    for t, u in games:
        fa, fa_x = split(u["away"])
        fh, fh_x = split(u["home"])
        ch = free.get((t.date().isoformat(), frozenset((u["away"], u["home"])))) or free.get(((t.date() - dt.timedelta(days=1)).isoformat(), frozenset((u["away"], u["home"]))))
        if ch:
            frees.append((t, u, ch))
        if fa or fh or fa_x or fh_x:
            n_fin += len(fa) + len(fh)
            if fa and fh:
                faceoffs.append(u)
            fin_games.append((t, u, fa, fh, ch, fa_x + fh_x))
        else:
            others.append((t, u, ch))
    when = lambda t: f"klo {t:%H.%M}".replace("klo 0", "klo ")
    dd = f"{D.day}.{D.month}."
    def best(names):
        return sorted(names, key=lambda n: -(sk[n][6] if n in sk else 0))[0]
    fo = []
    for t, u, fa, fh, ch, extra in fin_games:
        if fa and fh:
            fo.append(((100 if ch else 0) + len(fa) + len(fh), u, fa, fh, ch))
    likely_now = {n for _, _, fa, fh, _, _ in fin_games for n in fa + fh}
    near = sorted([m for m in (MILES.get("upcoming") or []) if m["name"] in likely_now and m.get("need") == 1],
                  key=lambda m: (MILE_PRIO.get(m["stat"], 9), -m["value"]))
    if near:
        m = near[0]
        w = STAT_FI[m["stat"]]
        if m["stat"] == "gamesPlayed":
            title = f"Merkkipaalu tänä yönä: {m['name']} pelaa {m['value']}. NHL-ottelunsa"
        else:
            title = f"Enää yksi! {m['name']} jahtaa {m['value']} {w[1]} rajaa tänä yönä"
    elif fo:
        fo.sort(key=lambda x: -x[0])
        _, u, fa, fh, ch = fo[0]
        title = f"Suomalaiset vastakkain yöllä: {best(fa)} vs. {best(fh)}" + (f" – näet ilmaiseksi ({ch})" if ch else "")
    elif frees:
        t, u, ch = frees[0]
        title = f"Tämän näet ilmaiseksi: {place(u['away'])} haastaa {GEN.get(u['home'], place(u['home']))} yöllä"
    elif fin_games:
        top = sorted({n for _, _, fa, fh, _, _ in fin_games for n in fa + fh}, key=lambda n: -(sk[n][6] if n in sk else 0))
        title = (f"{top[0]} johtaa suomalaisjoukkoa – tässä yön NHL-ottelut" if len(top) > 1
                 else f"{top[0]} yksin suomalaisena jäällä – tässä yön NHL-ottelut") if top else "Suomalaiset jäällä – tässä yön NHL-ottelut"
    else:
        title = f"NHL-yö {dd}: ottelut ja lähetykset"
    lead = (f"NHL:ssä pelataan tänä yönä {nw(len(games)) if len(games) <= 10 else len(games)} ottelua. "
            + (f"Suomalaisia on joukkueiden kokoonpanoissa {nwi(len(fin_games))} ottelussa. " if fin_games else "Yhdessäkään illan ottelussa ei ole suomalaisia kokoonpanoissa. ")
            + ("Ilmaiseksi näkyy yksi ottelu." if len(frees) == 1 else f"Ilmaiseksi näkyy {nw(len(frees))} ottelua." if frees else ""))
    body = [f"<p class='ingressi'>{esc(lead.strip())}</p>"]
    if fin_games:
        body.append("<h2>Suomalaisten ottelut</h2>")
        for t, u, fa, fh, ch, extra in fin_games:
            ppl = [(n, u["away"]) for n in fa] + [(n, u["home"]) for n in fh]
            body.append(f"<div class='pblock'><p><b>{esc(when(t))}</b> {esc(tname(u['away']))} – {esc(tname(u['home']))}"
                        + (f" · <a href='/nhl-tv/#ilmaisottelut'>ilmaiseksi: {esc(ch)}</a>" if ch else "") + "</p>"
                        + ("<p class='pstat'>" + " · ".join(f"{nm(n)} {esc(stat(n))}" for n, _ in ppl) + "</p>" if ppl else "")
                        + (f"<p class='pstat'>Kokoonpanossa, mutta ei pelannut joukkueen edellistä ottelua: {', '.join(nm(n) for n in extra)}</p>" if extra else "")
                        + "".join(f"<p class='pstat'>{esc(TRAVEL_NOTES[(tm, t.astimezone(HEL).date().isoformat())])} <a href='{KOKKO_SRC}' rel='noopener nofollow'>Lähde</a></p>" for tm in (u["away"], u["home"]) if (tm, t.astimezone(HEL).date().isoformat()) in TRAVEL_NOTES)
                        + "</div>")
        body.append("<p class='small mute'>Pelaajat ovat joukkueidensa NHL-kokoonpanoissa ja pelasivat joukkueensa edellisessä ottelussa, ellei toisin mainita. "
                    "Lopulliset kokoonpanot varmistuvat vasta juuri ennen ottelua, joten muutokset ovat mahdollisia.</p>")
    likely = {n for _, _, fa, fh, _, _ in fin_games for n in fa + fh}
    ups = [m for m in (MILES.get("upcoming") or []) if m["name"] in likely]
    if ups:
        body.append("<h2>Virstanpylväät lähellä</h2><ul>" + "".join(f"<li>{esc(mile_txt(m))}.</li>" for m in ups[:5]) + "</ul>")
    if others:
        body.append("<h2>Muut ottelut</h2><ul>" + "".join(f"<li><b>{esc(when(t))}</b> {esc(tname(u['away']))} – {esc(tname(u['home']))}"
                                                      + (f" (ilmaiseksi: {esc(ch)})" if ch else "") + "</li>" for t, u, ch in others) + "</ul>")
    body.append("<p class='small'>Kellonajat Suomen aikaa. <a href='/otteluohjelma/'>Koko otteluohjelma</a> · <a href='/nhl-tv/'>Missä NHL näkyy</a> · "
                "<a href='/kalenteri/suomalaiset.ics'>Suomalaisten ottelut kalenteriin</a></p>")
    first = games[0][0]
    return {"id": f"p-{D.isoformat()}", "type": "ennakko", "slug": f"{D.isoformat()}-nhl-tana-yona", "date": D.isoformat(),
            "published": min(now, first - dt.timedelta(minutes=1)).isoformat(timespec="minutes") if now < first else first.isoformat(timespec="minutes"),
            "title": title, "lead": lead.strip(), "html": "".join(body), "frozen": now >= first}


def milestone_article(m, data):
    slugs = data["finnSlugs"]
    w = STAT_FI[m["stat"]]
    title = "Merkkipaalu! " + mile_txt(m, True)
    pr = PROFILES.get(FINN_PID.get(m["name"])) or {}
    ct = ((pr.get("careerTotals") or {}).get("regularSeason")) or {}
    parts = []
    if ct:
        if m["stat"] in ("wins", "shutouts") or "wins" in ct and m["stat"] == "gamesPlayed" and ct.get("wins") is not None and ct.get("points") is None:
            parts.append(f"Uralla hänellä on nyt {ct.get('gamesPlayed', 0)} NHL-runkosarjaottelua, {ct.get('wins', 0)} voittoa ja {ct.get('shutouts', 0)} nollapeliä.")
        else:
            parts.append(f"Uralla hänellä on nyt {ct.get('gamesPlayed', 0)} NHL-runkosarjaottelussa {ct.get('goals', 0)} maalia ja {ct.get('assists', 0)} syöttöä, yhteensä {ct.get('points', 0)} pistettä.")
    rank = next((i + 1 for i, r in enumerate(ALLTIME.get("points") or []) if r[0] == m["name"]), None)
    if rank:
        parts.append(f"Suomalaisten kaikkien aikojen NHL-pistepörssissä hän on sijalla {rank}.")
    team = tname(m["team"]) if m.get("team") else ""
    lead = f"{mile_txt(m, True)}." + (f" Hän edustaa {team} -joukkuetta." if team else "")
    link = f"<a href='/suomalaiset/{slugs[m['name']]}.html'>{esc(m['name'])}</a>" if m["name"] in slugs else esc(m["name"])
    body = (f"<p class='ingressi'>{esc(lead)}</p><p>{link} saavutti merkkipaalun {esc(fi_date(m['date']))} päivitetyissä tilastoissa. {esc(' '.join(parts))}</p>"
            "<p class='small'><a href='/virstanpylvaat/'>Lähestyvät virstanpylväät</a> · <a href='/kaikkien-aikojen-suomalaiset/'>Kaikkien aikojen suomalaiset</a></p>")
    slug = f"{m['date']}-{slugify(m['name'])}-{m['value']}-{slugify(w[0])}"
    return {"id": f"m-{m['name']}-{m['stat']}-{m['value']}", "type": "virstanpylväs", "slug": slug, "date": m["date"],
            "published": dt.datetime.fromisoformat(m["date"]).replace(hour=9, tzinfo=HEL).isoformat(timespec="minutes"),
            "title": title, "lead": lead, "html": body, "frozen": True}


def roster_articles(st, data, D):
    """Kokoonpanomuutokset: vertaa suomalaisten NHL-kokoonpanoja edelliseen päivään."""
    cur = load_json(os.path.join(DATA, "rosters.json"), {})
    if cur.get("date") != D.isoformat() or not cur.get("players"):
        return []
    now_map = {str(p["id"]): {"team": p["team"], "name": p["name"]} for p in cur["players"]}
    prev = st.get("roster_prev")
    out = []
    if FIXTURES:
        return []
    # turvatarkistukset: jos haku on epäonnistunut osittain tai muutoksia on epäuskottavan paljon, ei uutisoida
    if prev and len(now_map) < 0.85 * len(prev):
        log("kokoonpanot: liian vähän pelaajia, ei uutisoida", len(now_map), len(prev))
        return []
    changed = [pid for pid in now_map if pid not in prev or prev[pid]["team"] != now_map[pid]["team"]] + [pid for pid in prev if pid not in now_map] if prev else []
    if len(changed) > 5:
        log("kokoonpanot: epäuskottavan monta muutosta, ei uutisoida", len(changed))
        st["roster_prev"] = now_map
        st["roster_date"] = D.isoformat()
        return []
    if prev and st.get("roster_date") != D.isoformat():
        slugs = data["finnSlugs"]
        def link(n):
            return f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
        for pid, p in now_map.items():
            o = prev.get(pid)
            if not o:
                title = f"Paikka aukesi: {p['name']} nousi {GEN.get(p['team'], place(p['team']))} kokoonpanoon"
                lead = f"{p['name']} on lisätty {tname(p['team'])} -joukkueen NHL-kokoonpanoon."
                kind = "nousu"
            elif o["team"] != p["team"]:
                title = f"{p['name']} vaihtoi maisemaa – uusi seura on {place(p['team'])}"
                lead = f"{p['name']} kuuluu nyt {tname(p['team'])} -joukkueen NHL-kokoonpanoon. Aiemmin hän oli {tname(o['team'])} -joukkueen kokoonpanossa."
                kind = "siirto"
            else:
                continue
            body = (f"<p class='ingressi'>{esc(lead)}</p><p>Tieto perustuu NHL:n julkaisemiin joukkueiden kokoonpanoihin ({esc(fi_date(D.isoformat()))}). "
                    f"Muutoksen syy, esimerkiksi nosto farmista, kauppa tai siirtolista, ei käy ilmi kokoonpanotiedoista.</p>"
                    f"<p class='small'>{link(p['name'])} · <a href='/joukkueet/{tslug(p['team'])}/'>{esc(tname(p['team']))}</a></p>")
            out.append({"id": f"r-{D.isoformat()}-{pid}", "type": "kokoonpano", "slug": f"{D.isoformat()}-{slugify(p['name'])}-{kind}",
                        "date": D.isoformat(), "published": dt.datetime(D.year, D.month, D.day, 12, 0, tzinfo=HEL).isoformat(timespec="minutes"),
                        "title": title, "lead": lead, "html": body, "frozen": True})
        for pid, o in prev.items():
            if pid not in now_map:
                title = f"Karvas käänne: {o['name']} putosi {GEN.get(o['team'], place(o['team']))} kokoonpanosta"
                lead = f"{o['name']} on poistunut {tname(o['team'])} -joukkueen NHL-kokoonpanosta."
                body = (f"<p class='ingressi'>{esc(lead)}</p><p>Tieto perustuu NHL:n julkaisemiin joukkueiden kokoonpanoihin ({esc(fi_date(D.isoformat()))}). "
                        "Muutoksen syy, esimerkiksi siirto farmiin, kauppa tai loukkaantuminen, ei käy ilmi kokoonpanotiedoista.</p>")
                out.append({"id": f"r-{D.isoformat()}-{pid}-out", "type": "kokoonpano", "slug": f"{D.isoformat()}-{slugify(o['name'])}-pois-kokoonpanosta",
                            "date": D.isoformat(), "published": dt.datetime(D.year, D.month, D.day, 12, 0, tzinfo=HEL).isoformat(timespec="minutes"),
                            "title": title, "lead": lead, "html": body, "frozen": True})
    if st.get("roster_date") != D.isoformat():
        st["roster_prev"] = now_map
        st["roster_date"] = D.isoformat()
    return out


def weekly_article(data, arch_days, D):
    """Maanantain viikkokatsaus: edellisen seitsemän pelipäivän suomalaistehot."""
    days = sorted(d for d in arch_days if d <= (D - dt.timedelta(days=1)).isoformat())[-7:]
    if len(days) < 3:
        return None
    pts, gks, games = {}, {}, 0
    for d in days:
        for g in arch_days[d]:
            games += 1
            for f in g.get("finStats") or []:
                if f.get("pos") == "MV":
                    x = gks.setdefault(f["name"], [f["team"], 0, 0, 0, 0])
                    x[1] += 1; x[2] += f.get("saves") or 0; x[3] += f.get("shots") or 0; x[4] += 1 if f.get("dec") == "W" else 0
                else:
                    x = pts.setdefault(f["name"], [f["team"], 0, 0, 0, 0])
                    x[1] += 1; x[2] += f.get("g") or 0; x[3] += f.get("a") or 0; x[4] += f.get("p") or 0
    top = sorted(pts.items(), key=lambda kv: (-kv[1][4], -kv[1][2], kv[0]))
    if not top:
        return None
    wk = D.isocalendar()[1]
    a, b = dt.date.fromisoformat(days[0]), dt.date.fromisoformat(days[-1])
    rng = f"{a.day}.{a.month}.–{b.day}.{b.month}."
    best = top[0]
    title = f"Kukaan ei pystynyt parempaan: {best[0]} oli viikon kovin suomalainen"
    lead = f"Viikolla {rng} pelattiin {games} NHL-ottelua. Suomalaisista eniten pisteitä keräsi {best[0]}: {best[1][2]}+{best[1][3]}={best[1][4]} {best[1][1]} ottelussa."
    slugs = data["finnSlugs"]
    def nm(n):
        return f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
    body = [f"<p class='ingressi'>{esc(lead)}</p><h2>Viikon pistemiehet</h2><table class='t'><tr><th>Pelaaja</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>"
            + "".join(f"<tr><td>{i + 1}. {tbadge(v[0], 'mini')} {nm(n)}</td><td>{v[1]}</td><td>{v[2]}</td><td>{v[3]}</td><td><b>{v[4]}</b></td></tr>" for i, (n, v) in enumerate(top[:10]) if v[4]) + "</table>"]
    if gks:
        body.append("<h2>Viikon maalivahdit</h2><table class='t'><tr><th>Maalivahti</th><th>O</th><th>V</th><th>TO%</th></tr>"
                    + "".join(f"<tr><td>{tbadge(v[0], 'mini')} {nm(n)}</td><td>{v[1]}</td><td>{v[4]}</td><td>{(f'{v[2] / v[3]:.3f}'.lstrip('0')) if v[3] else '–'}</td></tr>"
                              for n, v in sorted(gks.items(), key=lambda kv: -kv[1][1])) + "</table>")
    wm = [m for m in MILES.get("reached") or [] if days[0] <= m["date"] <= D.isoformat()]
    if wm:
        body.append("<h2>Viikon virstanpylväät</h2><ul>" + "".join(f"<li>{esc(mile_txt(m, True))}.</li>" for m in wm) + "</ul>")
    body.append("<p class='small'><a href='/koosteet/'>Päivittäiset koosteet</a> · <a href='/suomalaiset/'>Kauden tilastot</a></p>")
    return {"id": f"w-{D.isocalendar()[0]}-{wk}", "type": "viikkokatsaus", "slug": f"{D.isoformat()}-suomalaisten-nhl-viikko-{wk}", "date": D.isoformat(),
            "published": dt.datetime(D.year, D.month, D.day, 10, 0, tzinfo=HEL).isoformat(timespec="minutes"),
            "title": title, "lead": lead, "html": "".join(body), "frozen": True}


PKIND_SLUG = {"nolla": "nollapeli", "hattu": "hattutemppu", "torjunta": "torjunnat"}


def player_articles(data, arch_days, now):
    """Omat jutut yön parhaista suomalaissuorituksista, kun kaikki ottelut ovat päättyneet."""
    d = data.get("gameDate")
    if not d or data.get("pending") or not data.get("games"):
        return []
    gl = arch_days.get(d) or data["games"]
    if not all(g.get("goals") is not None for g in gl):
        return []
    slugs = data.get("finnSlugs") or {}
    season = {f[0]: f for f in data.get("finns") or []}
    gseason = {f[0]: f for f in data.get("finnGoalies") or []}
    cands = []
    for g in gl:
        for f in g.get("finStats") or []:
            k = player_kind(f)
            if k:
                bonus = (12 if g.get("final") == "JA" else 5) if (f.get("g") and gwg_scorer(g) == f["name"]) else 0
                cands.append((k[1] + bonus, k[0], g, f))
    cands.sort(key=lambda x: -x[0])
    out = []
    for _, kind, g, f in cands[:5]:
        n, t = f["name"], f["team"]
        opp = g["home"] if g["away"] == t else g["away"]
        win, res = team_result(g, t)
        ps = slugs.get(n) or re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")
        nlink = f"<a href='/suomalaiset/{slugs[n]}.html'>{esc(n)}</a>" if n in slugs else esc(n)
        title = headline_one(kind, g, f)
        if f.get("pos") == "MV":
            sv, sa = f.get("saves") or 0, f.get("shots") or 0
            lead = (f"{n} torjui {sv} laukausta {sa}:stä, kun {tname(t)} kohtasi {tname(opp)} -joukkueen NHL:ssä. "
                    f"{place(t)} {res}." + (" Ottelu oli hänelle nollapeli." if kind == "nolla" else ""))
            paras = [f"Torjuntaprosentti oli {f'{sv / sa:.3f}'.lstrip('0')}."]
            if n in gseason:
                x = gseason[n]
                paras.append(f"Kaudella hänellä on {x[2]} ottelua, voitot–tappiot–jatkoaikatappiot {x[3]}–{x[4]}–{x[5]}, torjuntaprosentti {x[6]} ja päästettyjen maalien keskiarvo {x[7]}.")
        else:
            gg, aa = f.get("g") or 0, f.get("a") or 0
            lead = f"{n} {_act(gg, aa)}, kun {tname(t)} kohtasi {tname(opp)} -joukkueen NHL:ssä. {place(t)} {res}."
            paras = []
            mine = [x for x in g.get("goals") or [] if x.get("who") == n]
            for i, x in enumerate(mine):
                b = f"{'Maali' if len(mine) == 1 else f'{i + 1}. maali'} syntyi {per_fi(x['p'])} ajassa {toi_fi(x['t'])}"
                if x.get("tag") in TAG_FI:
                    b += f" {TAG_FI[x['tag']]}"
                if x.get("ast"):
                    b += (", syöttäjinä " if len(x["ast"]) > 1 else ", syöttäjänä ") + " ja ".join(x["ast"])
                if x.get("gtd"):
                    b += f". Se oli hänen kauden {x['gtd']}. maalinsa"
                paras.append(b + ".")
            if gg and gwg_scorer(g) == n:
                paras.append("Maali ratkaisi ottelun jatkoajalla." if g.get("final") == "JA" else "Hänen maalinsa jäi ottelun voittomaaliksi.")
            sc = [x["who"] for x in g.get("goals") or [] if n in (x.get("ast") or [])]
            if sc:
                paras.append(f"Syöttöpiste tuli {'maaliin, jonka teki ' + sc[0] if len(sc) == 1 else 'maaleihin, jotka tekivät ' + ', '.join(sc[:-1]) + ' ja ' + sc[-1]}.")
            ex = []
            if f.get("toi"):
                ex.append(f"peliaikaa kertyi {toi_fi(f['toi'])}")
            if f.get("sog") is not None:
                ex.append(f"laukauksia {f['sog']}")
            if isinstance(f.get("pm"), int):
                ex.append(f"plusmiinus {f['pm']:+d}")
            if ex:
                paras.append("Ottelussa " + ", ".join(ex) + ".")
            if n in season:
                x = season[n]
                paras.append(f"Kaudella hänellä on {x[3]} ottelussa {x[4]} maalia ja {x[5]} syöttöä, yhteensä {x[6]} pistettä.")
        clips = "".join(clip_btn(x, "Katso maali") for x in g.get("goals") or [] if x.get("who") == n and x.get("clip"))
        html_ = (f"<p class='ingressi'>{esc(lead)}</p>" + "".join(f"<p>{esc(x)}</p>" for x in paras)
                 + (f"<p class='clips'>{clips}</p>" if clips else "")
                 + f"<p class='small'><a href='/ottelut/{game_slug(d, g)}.html'>Ottelun maalit ja tilastot</a> · "
                 + f"<a href='/koosteet/{d}/'>Kaikki suomalaiset yöllä</a> · {nlink}: kaikki tilastot</p>")
        out.append({"id": f"s-{d}-{ps}", "type": "pelaaja", "slug": f"{d}-{ps}-{PKIND_SLUG.get(kind) or ('maali' if (f.get('g') or 0) == 1 else 'maalit' if f.get('g') else 'pisteet')}", "date": d,
                    "published": now.isoformat(timespec="minutes"), "title": title, "lead": lead, "html": html_, "frozen": False})
    return out


TYPE_FI = {"pelaaja": "Pelaaja", "ennakko": "Ennakko", "virstanpylväs": "Virstanpylväs", "kokoonpano": "Kokoonpano", "viikkokatsaus": "Viikkokatsaus", "kooste": "Kooste"}


def build_news(data, arch_days, urls):
    path = os.path.join(DATA, "news.json")
    st = load_json(path, {"articles": []})
    now = now_utc().astimezone(HEL)
    D = now.date()
    try:
        if now.hour >= 10:
            p = preview_article(data, D, now, arch_days)
            if p:
                news_upsert(st, p)
    except Exception as e:
        log("ennakko epäonnistui", e)
    try:
        for m in MILES.get("reached") or []:
            news_upsert(st, milestone_article(m, data))
    except Exception as e:
        log("virstanpylväsuutinen epäonnistui", e)
    try:
        for a in roster_articles(st, data, D):
            news_upsert(st, a)
    except Exception as e:
        log("kokoonpanouutiset epäonnistuivat", e)
    try:
        if 5 <= now.hour < 23:
            for a in player_articles(data, arch_days, now):
                news_upsert(st, a)
    except Exception as e:
        log("pelaajauutiset epäonnistuivat", e)
    try:
        if D.weekday() == 0 and now.hour >= 9 and not data["pending"]:
            w = weekly_article(data, arch_days, D)
            if w:
                news_upsert(st, w)
    except Exception as e:
        log("viikkokatsaus epäonnistui", e)
    # vain viimeiset 120 päivää
    cut = (D - dt.timedelta(days=120)).isoformat()
    st["articles"] = [a for a in st["articles"] if a["date"] >= cut]
    save_json(path, st, pretty=False)
    arts = sorted(st["articles"], key=lambda a: a["published"], reverse=True)
    base = CFG["baseUrl"].rstrip("/")
    for a in arts:
        url = _art_slug(a)
        pub = dt.datetime.fromisoformat(a["published"])
        star = next((n for n in sorted(data.get("finnSlugs") or {}, key=len, reverse=True) if n in a["title"] and (n in PHOTOS or star_og(data, n))), None)
        if a["type"] == "ennakko" and not star:
            star = next((n for n in sorted(PHOTOS, key=len, reverse=True) if n in a.get("html", "")), None)
        ateams = [SLUG_TEAM.get(t, t) for t in re.findall(r"/joukkueet/([a-z-]+)/", a.get("html", ""))]
        if star and TEAM_OF.get(star):
            ateams = [TEAM_OF[star]]
        elif not ateams:
            ateams = [t for t, v in TEAMS.items() if v[0] in a["title"]]
        if not ateams:
            ateams = [TEAM_OF[n] for n in sorted(TEAM_OF, key=lambda n: a.get("html", "").find(n)) if n in a.get("html", "")][:1]
        ill = None if (star and star in PHOTOS) else illu_for(a["id"], ateams, True)
        aog = (photo_og(star) if star else None) or (f"{ill['base']}-169.jpg" if ill and ill.get("base") else None) or (star_og(data, star) if star else None)
        fig = photo_figure(star) if (star and star in PHOTOS) else illu_figure(ill)
        body = (f"<p class='kdate'>{esc(TYPE_FI.get(a['type'], 'Uutinen'))} · Julkaistu {esc(fi_date(pub.date().isoformat()))} klo {pub:%H.%M}</p>"
                f"<h1>{esc(a['title'])}</h1><p class='byline'>Punalamppu · Automaattinen uutinen NHL:n tilastoista · tekoälyn avulla tehty, ihmisen tarkastamat tekstipohjat</p>"
                f"{fig}<div class='art'>{a['html']}</div>"
                "<h2>Lähteet ja tekotapa</h2><p class='small'>Uutinen perustuu NHL:n virallisiin tilastoihin ja kokoonpanotietoihin (NHL.com). "
                "Se on tuotettu automaattisesti tekoälyn avulla laaditulla ohjelmalla, joka kirjoittaa tekstin suoraan tilastoista. "
                "Ylläpitäjä tarkastaa tekstipohjat ja säännöt aina, kun niitä muutetaan. Yksittäisiä uutisia ei tarkasteta ennen julkaisua. "
                "Tekstissä ei ole arvioita eikä lainauksia. Huomasitko virheen? <a href='/yhteys.html'>Ilmoita siitä meille</a>, niin korjaamme sen. "
                "<a href='/tietoa.html#tekoaly'>Näin Punalamppu käyttää tekoälyä</a>.</p>"
                "<p class='small'><a href='/uutiset/'>Kaikki uutiset</a></p>")
        jl = {"@context": "https://schema.org", "@graph": [
            {"@type": "NewsArticle", "headline": a["title"][:110], "datePublished": a["published"], "dateModified": a["published"] if a.get("frozen") else now.isoformat(timespec="minutes"),
             "inLanguage": "fi", "description": a["lead"][:300], "author": {"@type": "Organization", "name": CFG["siteName"], "url": CFG["baseUrl"]},
             "publisher": {"@type": "Organization", "name": CFG["siteName"], "logo": {"@type": "ImageObject", "url": base + "/icon-512.png"}},
             "mainEntityOfPage": base + url, "image": (photo_ld(star) if star else None) or illu_ld(ill) or [base + (aog or "/og.png")]},
            crumbs([("Punalamppu", "/"), ("Uutiset", "/uutiset/"), (a["title"][:60], url)])]}
        write_page(url, f"{a['title']} | {CFG['siteName']}", a["lead"][:300], body, jl, og=aog, urls=urls)
    # hakemisto: uutiset ja koosteet yhdessä
    items = [(a["published"], a["title"], _art_slug(a), TYPE_FI.get(a["type"], "Uutinen"), a["lead"]) for a in arts]
    for d, nice, h, ld in KOOSTEET:
        pubd = (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
        items.append((f"{pubd}T07:00+02:00", h, f"/koosteet/{d}/", "Kooste", ld))
    items.sort(key=lambda x: x[0], reverse=True)
    lis = "".join(f"<li><a class='krow' href='{u}'><span class='gt'>{esc(k)} · {esc(fi_dshort(p[:10]))}</span><b>{esc(t)}</b><span class='mute'>{esc(ld[:160])}</span></a></li>"
                  for p, t, u, k, ld in items[:80])
    write_page("/uutiset/", f"NHL-uutiset suomeksi – suomalaiset, ennakot ja koosteet | {CFG['siteName']}",
               "Automaattiset NHL-uutiset suomeksi: päivän ennakot, yön suomalaiskoosteet, virstanpylväät, kokoonpanomuutokset ja viikkokatsaukset.",
               "<h1>Uutiset</h1><p class='lead'>Päivän ennakot, yön suomalaiskoosteet, virstanpylväät, kokoonpanomuutokset ja viikkokatsaukset. "
               "Uutiset tuotetaan automaattisesti NHL:n tilastoista tekoälyn avulla. Tilaa ne <a href='/rss.xml'>RSS-syötteenä</a> tai "
               "<a href='https://t.me/punalamppu' rel='noopener'>Telegramissa</a>.</p>"
               f"<h2>Tuoreimmat</h2><ul class='rows'>{lis or '<li>Ei vielä uutisia.</li>'}</ul>",
               {"@context": "https://schema.org", "@graph": [crumbs([("Punalamppu", "/"), ("Uutiset", "/uutiset/")])]}, urls=urls)
    NEWS["items"] = items
    return items


_GOALS_CACHE = None


def recent_goals(name, limit=5):
    global _GOALS_CACHE
    if _GOALS_CACHE is None:
        _GOALS_CACHE = []
        for fn in sorted(os.listdir(os.path.join(DATA, "archive")), reverse=True)[:40]:
            a = load_json(os.path.join(DATA, "archive", fn), {})
            d = a.get("gameDate") or fn[:-5]
            for g in (a.get("games") or {}).values():
                for x in g.get("goals", []):
                    _GOALS_CACHE.append((d, g, x))
    out = []
    seen = set()
    for d, g, x in _GOALS_CACHE:
        if x.get("who") == name:
            key = (d, x.get("t"), x.get("p"))
            if key in seen:
                continue
            seen.add(key)
            opp = g["home"] if x["team"] == g["away"] else g["away"]
            nth = f"Kauden {x['gtd']}. maali" if x.get("gtd") else "Maali"
            tag = {"YV": " (ylivoima)", "AV": " (alivoima)", "TM": " (tyhjään)"}.get(x.get("tag"), "")
            out.append(f"<li class='glog'><span class='gt'>{esc(fi_short(d))}</span>{tbadge(opp, 'mini')}<span class='gtxt'><a href='/ottelut/{game_slug(d, g)}.html'>{esc(nth)}{esc(tag)}</a>"
                       f" <span class='mute'>vs {esc(tname(opp))}</span></span>{clip_btn(x)}</li>")
        if len(out) >= limit:
            break
    return "".join(out)


FI_MONTHS = ["tammikuuta", "helmikuuta", "maaliskuuta", "huhtikuuta", "toukokuuta", "kesäkuuta", "heinäkuuta", "elokuuta",
             "syyskuuta", "lokakuuta", "marraskuuta", "joulukuuta"]
TEAM_GEN = {}  # joukkueen nimi genetiivissä: "Montréal Canadiensin"


def tgen(a):
    return TEAM_GEN.get(a) or (tname(a) + ("in" if not tname(a).endswith("s") else "in"))


def season_txt(sid):
    s_ = str(sid)
    return f"{s_[:4]}–{s_[6:8]}" if len(s_) == 8 else s_

# ---------------------------------------------------------------- kaaviot (palvelimella piirretty SVG, ei JS:ää)
def line_chart(series, n, ymin, ymax, ymax_txt, ymin_txt, xlab_last, aria, note=""):
    """series: [{"vals": [...], "cls": "c1", "label": "Pisteet", "end": "21"}]. Viivat SVG:nä, tekstit HTML:nä (terävät kaikilla leveyksillä)."""
    if n < 2 or ymax <= ymin:
        return ""
    def pt(i, v):
        x = i / (n - 1) * 100
        y = 100 - (min(max(v, ymin), ymax) - ymin) / (ymax - ymin) * 100
        return f"{x:.2f},{y:.2f}"
    grid = "".join(f"<line x1='0' x2='100' y1='{y}' y2='{y}' class='ch-g'/>" for y in (0, 25, 50, 75, 100))
    lines = ""
    for se in series:
        vals = se["vals"]
        if len(vals) < 2:
            continue
        m = len(vals)
        pts = " ".join(f"{(i / (n - 1) * 100):.2f},{(100 - (min(max(v, ymin), ymax) - ymin) / (ymax - ymin) * 100):.2f}" for i, v in enumerate(vals))
        if se.get("area"):
            lines += f"<polygon class='ch-a {se['cls']}' points='0,100 {pts} {((m - 1) / (n - 1) * 100):.2f},100'/>"
        lines += f"<polyline class='ch-l {se['cls']}{' ch-d' if se.get('dash') else ''}' points='{pts}' vector-effect='non-scaling-stroke'/>"
    leg = "".join(f"<span class='ch-k {se['cls']}{' ch-d' if se.get('dash') else ''}'><i></i>{esc(se['label'])}" + (f" <b>{esc(se['end'])}</b>" if se.get("end") else "") + "</span>" for se in series)
    return (f"<figure class='chart' role='img' aria-label='{esc(aria)}'><figcaption class='ch-leg'>{leg}</figcaption>"
            f"<div class='ch-box'><span class='ch-y t'>{esc(ymax_txt)}</span><span class='ch-y b'>{esc(ymin_txt)}</span>"
            f"<svg viewBox='0 0 100 100' preserveAspectRatio='none' aria-hidden='true'>{grid}{lines}</svg></div>"
            f"<div class='ch-x'><span>1. ottelu</span><span>{esc(xlab_last)}</span></div>"
            + (f"<p class='ch-note'>{note}</p>" if note else "") + "</figure>")


def nice_max(v, step=5):
    return max(step, int((v + step - 1) // step * step) or step)


def player_chart(name, is_goalie, pr):
    gl = pr.get("gameLog") or []
    if len(gl) < 3:
        return ""
    n = len(gl)
    if is_goalie:
        sa = ga = 0
        cum = []
        for r in gl:
            sa += r[3]; ga += r[4]
            cum.append((sa - ga) / sa if sa else 0.9)
        last = cum[-1]
        lo = min(0.86, min(cum[2:] or cum) - 0.005)
        hi = max(0.94, max(cum[2:] or cum) + 0.005)
        return ("<h2>Kausi kaaviona</h2>" + line_chart(
            [{"vals": cum, "cls": "c1", "label": "Torjuntaprosentti", "end": fmt_sv(last)},
             {"vals": [0.900] * n, "cls": "c3", "label": "Vertailutaso .900", "dash": True}],
            n, lo, hi, fmt_sv(hi), fmt_sv(lo), f"{n}. ottelu",
            f"{name}: kauden torjuntaprosentti ottelu ottelulta, nyt {fmt_sv(last)}.",
            "Kumulatiivinen torjuntaprosentti eli kaikki kauden torjunnat jaettuna kaikilla laukauksilla kunkin ottelun jälkeen. Lähde: NHL.com."))
    pts, gls, p_ = [], [], 0
    g_ = 0
    for r in gl:
        p_ += r[2] + r[3]; g_ += r[2]
        pts.append(p_); gls.append(g_)
    series = [{"vals": pts, "cls": "c1", "label": "Pisteet", "end": str(p_), "area": True},
              {"vals": gls, "cls": "c2", "label": "Maalit", "end": str(g_)}]
    prev = [x for x in pr.get("seasonTotals") or [] if x.get("gameTypeId") == 2]
    note = "Pisteiden ja maalien kertymä ottelu ottelulta. Lähde: NHL.com."
    top = p_
    if len(prev) >= 2:
        sid_now = max(x.get("season") or 0 for x in prev)
        pv = [x for x in prev if x.get("season") == sid_now - 10001]
        gp = sum(x.get("gamesPlayed") or 0 for x in pv)
        pp = sum(x.get("points") or 0 for x in pv)
        if gp >= 20:
            rate = pp / gp
            pace = [rate * (i + 1) for i in range(n)]
            top = max(top, pace[-1])
            series.append({"vals": pace, "cls": "c3", "label": f"Viime kauden tahti ({pp} p / {gp} ott.)", "dash": True})
    ymax = nice_max(top + 1)
    return ("<h2>Kausi kaaviona</h2>" + line_chart(series, n, 0, ymax, str(ymax), "0", f"{n}. ottelu",
            f"{name}: {p_} pistettä ja {g_} maalia {n} ottelussa.", note))


def team_chart(a, nm, games_done):
    """games_done: kauden päättyneet ottelut aikajärjestyksessä (as/hs/last)."""
    if len(games_done) < 3:
        return ""
    n = len(games_done)
    cum, p_ = [], 0
    for g in games_done:
        home = g["home"] == a
        my, th = (g["hs"], g["as"]) if home else (g["as"], g["hs"])
        p_ += 2 if my > th else (1 if g.get("last") in ("OT", "SO") else 0)
        cum.append(p_)
    series = [{"vals": cum, "cls": "c1", "label": "Pisteet", "end": str(p_), "area": True}]
    note = "Pisteiden kertymä ottelu ottelulta (voitto 2, jatkoaika- tai voittolaukaustappio 1)."
    top = p_
    cut = (PO_CUT.get((ODDS.get(a) or {}).get("conf")) or {}).get("mid")
    if cut:
        pace = [cut / 82 * (i + 1) for i in range(n)]
        top = max(top, pace[-1])
        series.append({"vals": pace, "cls": "c3", "label": f"Pudotuspelitahti (noin {cut} p)", "dash": True})
        note += " Pudotuspelitahti on Punalampun simulaation arvio konferenssin viimeisen pudotuspelipaikan pistemäärästä, jaettuna tasaisesti 82 ottelulle."
    ymax = nice_max(top + 1)
    return ("<h2>Kausi kaaviona</h2>" + line_chart(series, n, 0, ymax, str(ymax), "0", f"{n}. ottelu",
            f"{nm}: {p_} pistettä {n} ottelusta.", note))



def born_date_txt(pr):
    try:
        bd = dt.date.fromisoformat(pr.get("birthDate") or "")
        return f"{bd.day}. {FI_MONTHS[bd.month - 1]} {bd.year}"
    except ValueError:
        return ""


FI_CLUB_FIX = {"JyP": "JYP", "Hifk": "HIFK", "Tps": "TPS", "Frolunda": "Frölunda HC", "Karpat": "Kärpät", "Assat": "Ässät", "Kettera": "Ketterä", "Jyvaskyla": "Jyväskylä", "Hameenlinna": "Hämeenlinna",
               "Jarvenpaa": "Järvenpää", "Hermes": "Hermes", "Kiekko-Vantaa": "Kiekko-Vantaa", "Pelicans": "Pelicans", "Lukko": "Lukko"}
FI_LEAGUE = {"Finland": "Liiga", "SM-liiga": "Liiga", "Liiga": "Liiga", "Fin-Jr.": "U20 SM-sarja", "Jr. A SM-liiga": "U20 SM-sarja", "U20 SM-sarja": "U20 SM-sarja",
             "Fin-U18": "U18 SM-sarja", "Jr. B SM-sarja": "U18 SM-sarja", "U18 SM-sarja": "U18 SM-sarja", "Fin-2": "Mestis", "Mestis": "Mestis",
             "Champions HL": "Mestarien liiga", "Fin-U16": "U16 SM-sarja", "Fin-U20": "U20 SM-sarja", "U20 SM-liiga": "U20 SM-sarja",
             "Finland-2": "Mestis", "Sweden": "SHL", "Sweden-2": "Allsvenskan", "Russia": "KHL", "Swiss": "NL", "Swiss-A": "NL", "Czech": "Extraliga"}
PRE_LEAGUES = {"Liiga", "Mestis", "U20 SM-sarja", "U18 SM-sarja", "SHL", "Allsvenskan", "KHL", "NL", "Extraliga", "AHL", "ECHL", "OHL", "WHL",
               "QMJHL", "USHL", "NAHL", "NCAA", "WCHA", "NCHC", "Big Ten", "Hockey East", "ECAC", "CCHA", "Atlantic Hockey", "J20 Nationell", "U20 Mestis"}


def fi_club(team_, lg):
    t = team_
    for a, b in FI_CLUB_FIX.items():
        t = re.sub(rf"\b{a}\b", b, t)
    t = re.sub(r"\s+(Akatemia|Ch)(?=\s|$)", "", t)
    t = re.sub(r"\s+U18(\s+U18)+$", " U18", t)
    t = re.sub(r"\s+(Jr\.|U20|J20)$", " U20", t)
    t = re.sub(r"\s+(U18|J18)$", " U18", t)
    lgf = FI_LEAGUE.get(lg, lg)
    if lgf == "U20 SM-sarja" and not t.endswith(" U20"):
        t += " U20"
    if lgf == "U18 SM-sarja" and not t.endswith(" U18"):
        t += " U18"
    return t, lgf


def pre_nhl(pr, is_goalie):
    """Seurajaksot ennen ensimmäistä NHL-kautta: [(kaudet, joukkue, sarja, O, M, S, P / TO%)]."""
    first = min([x.get("season") or 99999999 for x in pr.get("seasonTotals") or []] or [99999999])
    rows = {}
    for x in sorted(pr.get("preNhl") or [], key=lambda x: x.get("s") or 0):
        if (x.get("s") or 0) >= first or not x.get("team") or not x.get("gp"):
            continue
        k = fi_club(x["team"], x.get("lg") or "")
        if k[1] not in PRE_LEAGUES:
            continue
        r = rows.setdefault(k, {"s0": x["s"], "s1": x["s"], "gp": 0, "g": 0, "a": 0, "p": 0})
        r["s1"] = x["s"]
        r["gp"] += x["gp"]
        for z in ("g", "a", "p"):
            r[z] += x.get(z) or 0
    out = []
    for (tm, lg), r in sorted(rows.items(), key=lambda kv: kv[1]["s0"]):
        span = season_txt(r["s0"]) if r["s0"] == r["s1"] else f"{str(r['s0'])[:4]}–{str(r['s1'])[6:8]}"
        out.append((span, tm, lg, r["gp"], r["g"], r["a"], r["p"]))
    return out


def pre_nhl_html(pre, is_goalie):
    if not pre:
        return ""
    if is_goalie:
        rows = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td>{esc(c)}</td><td>{d}</td></tr>" for a, b, c, d, *_ in pre)
        return f"<h2>Ura ennen NHL:ää</h2><div class='tw'><table class='t'><tr><th>Kaudet</th><th>Seura</th><th>Sarja</th><th>O</th></tr>{rows}</table></div>"
    rows = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td>{esc(c)}</td><td>{d}</td><td>{e}</td><td>{f_}</td><td><b>{g}</b></td></tr>" for a, b, c, d, e, f_, g in pre)
    return (f"<h2>Ura ennen NHL:ää</h2><div class='tw'><table class='t'><tr><th>Kaudet</th><th>Seura</th><th>Sarja</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>{rows}</table></div>"
            "<p class='mute small'>Runkosarjaottelut seurajoukkueissa. Lähde: NHL.com.</p>")


def render_player(name, t, pos, f, is_goalie, data, gd, slugs):
    pr = PROFILES.get(FINN_PID.get(name)) or {}
    city = L(pr.get("birthCity")) or ""
    sl = season_label(gd)
    posn = {"P": "puolustaja", "H": "hyökkääjä", "MV": "maalivahti"}[pos]
    team_full = tname(t) if t else ""
    # syntymä ja ikä
    born, age = "", None
    if pr.get("birthDate"):
        try:
            bd = dt.date.fromisoformat(pr["birthDate"])
            today = now_utc().astimezone(HEL).date()
            age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
            city = L(pr.get("birthCity")) or ""
            country = {"FIN": "Suomi", "SWE": "Ruotsi", "USA": "Yhdysvallat", "CAN": "Kanada"}.get(pr.get("birthCountry") or "", "")
            born = f"Hän on syntynyt {bd.day}. {FI_MONTHS[bd.month - 1]} {bd.year}." + (f" Syntymäpaikka: {city}" + (f", {country}" if country else "") + "." if city else "")
        except ValueError:
            pass
    off = name in (data.get("finnOff") or [])
    lead = f"{esc(name)} on {str(age) + '-vuotias ' if age else ''}suomalainen {posn}"
    if team_full and off:
        lead += f", joka ei ole tällä hetkellä {esc(team_full)} -joukkueen NHL-kokoonpanossa (esimerkiksi farmissa). Tämän kauden NHL-ottelunsa hän on pelannut {esc(team_full)} -joukkueessa."
    else:
        lead += f", joka pelaa NHL:ssä {esc(team_full)} -joukkueessa." if team_full else "."
    if is_goalie:
        gp, w, l, otl, sv, gaa = f[2], f[3], f[4], f[5], f[6], f[7]
        season_line = (f"Kaudella {sl} hän on pelannut {gp} ottelua (voitot–tappiot–JA {w}–{l}–{otl}), torjuntaprosentti {sv} ja päästettyjen maalien keskiarvo {gaa}."
                       if gp else f"Kaudella {sl} hän ei ole vielä pelannut NHL-ottelua.")
        stat_tbl = (f"<table class='t'><tr><th>Ottelut</th><th>V-H-JA</th><th>TO%</th><th>PMK</th></tr>"
                    f"<tr><td>{gp}</td><td>{w}-{l}-{otl}</td><td><b>{esc(sv)}</b></td><td>{esc(gaa)}</td></tr></table>")
        desc_p = f"{name} ({team_full or 'NHL'}, maalivahti): kauden {sl} tilastot, torjuntaprosentti, viimeisimmät ottelut ja NHL-ura."
    else:
        gp, g_, a_, p_ = f[3], f[4], f[5], f[6]
        season_line = (f"Kaudella {sl} hän on tehnyt {gp} ottelussa {g_} maalia ja {a_} syöttöä eli {p_} pistettä."
                       if gp else f"Kaudella {sl} hän ei ole vielä pelannut NHL-ottelua.")
        sub = (((pr.get("featuredStats") or {}).get("regularSeason") or {}).get("subSeason")) or {}
        extra_h = extra_d = ""
        for k, lbl in (("plusMinus", "+/-"), ("powerPlayGoals", "YVM"), ("shots", "L")):
            if sub.get(k) is not None:
                extra_h += f"<th>{lbl}</th>"
                extra_d += f"<td>{sub[k]:+d}</td>" if k == "plusMinus" else f"<td>{sub[k]}</td>"
        stat_tbl = (f"<table class='t'><tr><th>Ottelut</th><th>Maalit</th><th>Syötöt</th><th>Pisteet</th>{extra_h}</tr>"
                    f"<tr><td>{gp}</td><td>{g_}</td><td>{a_}</td><td><b>{p_}</b></td>{extra_d}</tr></table>")
        desc_p = (f"{name} ({team_full or 'NHL'}): kaudella {sl} {gp} ottelua, {g_}+{a_}={p_} pistettä. Tilastot, viimeisimmät ottelut, maalit ja NHL-ura."
                  if gp else f"{name} ({team_full or 'NHL'}, {posn}): tilastot, NHL-ura ja ottelut kaudella {sl}.")
    dd = pr.get("draftDetails") or {}
    draft = (f"NHL-varaus: {dd.get('year')}, {esc(tname(team(dd.get('teamAbbrev'))))}, {dd.get('round')}. kierros ({dd.get('overallPick')}. kokonaisuudessaan)."
             if dd.get("year") else "")
    phys = []
    if pr.get("heightInCentimeters"):
        phys.append(f"pituus {pr['heightInCentimeters']} cm")
    if pr.get("weightInKilograms"):
        phys.append(f"paino {pr['weightInKilograms']} kg")
    if pr.get("shootsCatches"):
        phys.append(("kätisyys " if not is_goalie else "kiinniottokäsi ") + {"L": "vasen", "R": "oikea"}.get(pr["shootsCatches"], pr["shootsCatches"]))
    if pr.get("sweaterNumber"):
        phys.append(f"pelinumero {pr['sweaterNumber']}")

    # viimeisimmät ottelut
    l5 = pr.get("last5Games") or []
    l5html = ""
    if l5:
        if is_goalie:
            l5html = "<h2>Viimeisimmät ottelut</h2><table class='t'><tr><th>Pvm</th><th>Vastustaja</th><th>Tulos</th><th>Torj.</th><th>TO%</th></tr>" + "".join(
                f"<tr><td>{esc(fi_short(x.get('gameDate')))}</td><td>{esc(x.get('opponentAbbrev') or '')}</td><td>{esc({'W': 'V', 'L': 'H', 'O': 'JA'}.get(x.get('decision') or '', '–'))}</td>"
                f"<td>{(x.get('shotsAgainst') or 0) - (x.get('goalsAgainst') or 0)}/{x.get('shotsAgainst') or 0}</td><td>{fmt_sv(x.get('savePctg'))}</td></tr>" for x in l5) + "</table>"
        else:
            l5html = "<h2>Viimeisimmät ottelut</h2><table class='t'><tr><th>Pvm</th><th>Vastustaja</th><th>M</th><th>S</th><th>P</th><th>+/-</th></tr>" + "".join(
                f"<tr><td>{esc(fi_short(x.get('gameDate')))}</td><td>{esc(x.get('opponentAbbrev') or '')}</td><td>{x.get('goals', 0)}</td><td>{x.get('assists', 0)}</td>"
                f"<td><b>{x.get('points', 0)}</b></td><td>{x.get('plusMinus', 0):+d}</td></tr>" for x in l5) + "</table>"
    # NHL-ura kausittain
    st = [x for x in pr.get("seasonTotals") or [] if x.get("gameTypeId") == 2]
    career = ""
    if st:
        if is_goalie:
            career = "<h2>NHL-ura</h2><table class='t'><tr><th>Kausi</th><th>Joukkue</th><th>O</th><th>V</th><th>TO%</th><th>PMK</th></tr>" + "".join(
                f"<tr><td>{season_txt(x.get('season'))}</td><td>{esc(L(x.get('teamName')) or '')}</td><td>{x.get('gamesPlayed', 0)}</td><td>{x.get('wins', 0)}</td>"
                f"<td>{fmt_sv(x.get('savePctg'))}</td><td>{fmt_gaa(x.get('goalsAgainstAvg'))}</td></tr>" for x in reversed(st)) + "</table>"
        else:
            career = "<h2>NHL-ura</h2><table class='t'><tr><th>Kausi</th><th>Joukkue</th><th>O</th><th>M</th><th>S</th><th>P</th></tr>" + "".join(
                f"<tr><td>{season_txt(x.get('season'))}</td><td>{esc(L(x.get('teamName')) or '')}</td><td>{x.get('gamesPlayed', 0)}</td><td>{x.get('goals', 0)}</td>"
                f"<td>{x.get('assists', 0)}</td><td><b>{x.get('points', 0)}</b></td></tr>" for x in reversed(st)) + "</table>"
        ct = ((pr.get("careerTotals") or {}).get("regularSeason")) or {}
        if ct and not is_goalie:
            career += f"<p>Runkosarjaura yhteensä: <b>{ct.get('gamesPlayed', 0)}</b> ottelua, {ct.get('goals', 0)} maalia, {ct.get('assists', 0)} syöttöä, <b>{ct.get('points', 0)}</b> pistettä.</p>"
        elif ct:
            career += f"<p>Runkosarjaura yhteensä: <b>{ct.get('gamesPlayed', 0)}</b> ottelua, {ct.get('wins', 0)} voittoa, {ct.get('shutouts', 0)} nollapeliä.</p>"
        career += MILE_HTML.get(name, "")
    # seuraava ottelu
    nxt = next((u for u in sorted(data["upcoming"], key=lambda u: u.get("start") or "") if t and t in (u["away"], u["home"])), None)
    nxt_html = ""
    if nxt:
        opp = nxt["home"] if nxt["away"] == t else nxt["away"]
        st_ = dt.datetime.fromisoformat(nxt["start"].replace("Z", "+00:00")).astimezone(HEL)
        nxt_html = (f"<h2>Seuraava ottelu</h2><p>{esc(team_full)} – {esc(tname(opp))}: {['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su'][st_.weekday()]} {st_.day}.{st_.month}. klo {st_:%H.%M} Suomen aikaa"
                    + (f" ({esc(nxt['venue'])})" if nxt.get("venue") else "") + ". <a href='/otteluohjelma/'>Koko otteluohjelma</a></p>")
    mates = [n for n in finn_by_team(data, t) if n != name] if t else []
    mates_html = ("<ul class='rows'>" + "".join(f"<li><a class='mrow' href='/suomalaiset/{slugs[n]}.html'>{tbadge(t, 'mini')}<span>{esc(n)}</span>{ic('chev')}</a></li>" for n in mates if n in slugs) + "</ul>") if mates else ""
    recent = recent_goals(name, 40)
    # usein kysytyt
    faq = [(f"Missä joukkueessa {name} pelaa?",
            f"{name} kuuluu {team_full} -organisaatioon, mutta ei ole tällä hetkellä joukkueen NHL-kokoonpanossa." if team_full and off
            else f"{name} pelaa NHL:ssä {team_full} -joukkueessa." if team_full else f"{name} ei ole tällä hetkellä NHL-kokoonpanossa.")]
    faq.append((f"Paljonko {name} on tehnyt pisteitä kaudella {sl}?" if not is_goalie else f"Millaiset tilastot {name} on tehnyt kaudella {sl}?", season_line))
    if city:
        faq.append((f"Missä {name} on syntynyt?", f"{name} on syntynyt {born_date_txt(pr)}. Hänen syntymäpaikkansa on {city}."
                    if born_date_txt(pr) else f"{name} on syntynyt paikkakunnalla {city}."))
    if age:
        faq.append((f"Kuinka vanha {name} on?", f"{name} on {age}-vuotias" + (f" (syntynyt {born_date_txt(pr)})." if born_date_txt(pr) else ".")))
    if pr.get("heightInCentimeters"):
        faq.append((f"Kuinka pitkä {name} on?", f"{name} on {pr['heightInCentimeters']} cm pitkä" + (f" ja painaa {pr['weightInKilograms']} kg." if pr.get("weightInKilograms") else ".")))
    if dd.get("year"):
        faq.append((f"Milloin {name} varattiin NHL:ään?", f"{tname(team(dd.get('teamAbbrev')))} varasi hänet vuonna {dd.get('year')} {dd.get('round')}. kierroksella, {dd.get('overallPick')}. pelaajana kokonaisuudessaan."))
    elif pr:
        faq.append((f"Varattiinko {name} NHL:ään?", f"{name} ei ole NHL:n varaustilaisuudessa varattu pelaaja."))
    pre = pre_nhl(pr, is_goalie)
    if pre:
        clubs = []
        for r in pre:
            c = re.sub(r" U(18|20)$", "", r[1])
            if r[2] != "Mestarien liiga" and c not in clubs:
                clubs.append(c)
        faq.append((f"Missä seuroissa {name} pelasi ennen NHL:ää?", f"Ennen NHL:ää {name} pelasi seuroissa " + ", ".join(clubs[:-1]) + (" ja " if len(clubs) > 1 else "") + clubs[-1] + "."))
    faq_html = "<h2>Usein kysyttyä</h2>" + "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in faq)
    if is_goalie:
        tiles = [("Ottelut", f[2]), ("V–H–JA", f"{f[3]}–{f[4]}–{f[5]}"), ("TO%", f[6]), ("PMK", f[7])]
    else:
        tiles = [("Ottelut", f[3]), ("Maalit", f[4]), ("Syötöt", f[5]), ("Pisteet", f[6])]
    facts = []
    if age:
        facts.append(("Ikä", f"{age} v"))
    if pr.get("birthDate"):
        try:
            bd = dt.date.fromisoformat(pr["birthDate"])
            facts.append(("Syntynyt", f"{bd.day}.{bd.month}.{bd.year}" + (f", {L(pr.get('birthCity'))}" if L(pr.get("birthCity")) else "")))
        except ValueError:
            pass
    if pr.get("heightInCentimeters"):
        facts.append(("Pituus", f"{pr['heightInCentimeters']} cm"))
    if pr.get("weightInKilograms"):
        facts.append(("Paino", f"{pr['weightInKilograms']} kg"))
    if pr.get("shootsCatches"):
        facts.append(("Kiinniottokäsi" if is_goalie else "Kätisyys", {"L": "vasen", "R": "oikea"}.get(pr["shootsCatches"], pr["shootsCatches"])))
    if dd.get("year"):
        facts.append(("NHL-varaus", f"{dd.get('year')}, {dd.get('round')}. kierros ({dd.get('overallPick')}.), {team(dd.get('teamAbbrev')) or ''}"))
    numtxt = f" · #{pr['sweaterNumber']}" if pr.get("sweaterNumber") else ""
    hero = (f"<header class='phero' style='--tc:{COLORS.get(t, '#2a3646')}'>{tbadge(t, 'badge lg')}<div><h1>{esc(name)}</h1>"
            f"<p class='sub'>{FLAG}{esc(team_full or 'Ei NHL-joukkuetta')} · {posn}{numtxt}</p>"
            + ("<p class='offtag'>Ei tällä hetkellä NHL-kokoonpanossa</p>" if off else "") + "</div></header>"
            "<div class='tiles'>" + "".join(f"<div class='tile'><b>{v if v not in (None, '') else '–'}</b><small>{k}</small></div>" for k, v in tiles) + "</div>")
    facts_html = ("<dl class='facts'>" + "".join(f"<div><dt>{k}</dt><dd>{esc(v)}</dd></div>" for k, v in facts) + "</dl>") if facts else ""
    body = (f"<article><!--fold-->{hero}<p class='lead'>{lead} {esc(born)} {esc(season_line)}</p>{facts_html}"
            + f"<h2>Kausi {sl}</h2><div class='tw'>{stat_tbl}</div>{player_chart(name, is_goalie, pr)}{mp_block(name, FINN_PID.get(name), is_goalie, data)}{l5html}"
            + (f"<h2>Kauden maalit videoina</h2><ul class='rows glogs'>{recent}</ul><p class='mute small'>Videot: NHL.com (NHL:n virallinen upotussoitin). Video ladataan NHL:n palvelusta vasta painettaessa.</p>{CLIP_JS}" if recent else "")
            + nxt_html + career + pre_nhl_html(pre, is_goalie) + (f"<h2>Joukkuetoverit</h2>{mates_html}" if mates_html else "") + faq_html
            + "</article>")
    bio_t = ", ".join(x for x in (city, f"{age} v" if age else "") if x)
    title = (f"{name}" + (f" ({bio_t})" if bio_t else "") + (f" – tilastot, pisteet ja ura {sl}" if not is_goalie else f" – maalivahtitilastot ja ura {sl}")
             + f" | {CFG['siteName']}")
    bio_parts = []
    if age:
        bio_parts.append(f"{age}-vuotias")
    bio_parts.append(posn)
    desc_p = (f"{name}: {' '.join(bio_parts)}" + (f", syntymäpaikka {city}" if city else "")
              + (f", {pr['heightInCentimeters']} cm" if pr.get("heightInCentimeters") else "") + ". " + desc_p)
    base = CFG["baseUrl"].rstrip("/")
    person = {"@type": "Person", "name": name, "nationality": {"@type": "Country", "name": "Suomi"}, "jobTitle": f"jääkiekon {posn}",
              "url": f"{base}/suomalaiset/{slugs[name]}.html"}
    if team_full:
        person["memberOf"] = {"@type": "SportsTeam", "name": team_full, "sport": "Jääkiekko"}
    if pr.get("birthDate"):
        person["birthDate"] = pr["birthDate"]
    if L(pr.get("birthCity")):
        person["birthPlace"] = {"@type": "Place", "name": L(pr.get("birthCity"))}
    if pr.get("heightInCentimeters"):
        person["height"] = {"@type": "QuantitativeValue", "value": pr["heightInCentimeters"], "unitCode": "CMT"}
    if pr.get("weightInKilograms"):
        person["weight"] = {"@type": "QuantitativeValue", "value": pr["weightInKilograms"], "unitCode": "KGM"}
    if pre:
        person["alumniOf"] = [{"@type": "SportsTeam", "name": c} for c in dict.fromkeys(r[1] for r in pre)]
    jl = {"@context": "https://schema.org", "@graph": [
        person,
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]}
    return title, desc_p, body, jl


def short_name(n):
    w = (n or "").split()
    return n if len(w) < 2 else "-".join(x[:1] + "." for x in w[0].split("-")) + " " + " ".join(w[1:])


def fi_short(iso):
    try:
        d = dt.date.fromisoformat(str(iso)[:10])
        return f"{d.day}.{d.month}."
    except ValueError:
        return str(iso or "")


def fmt_sv(v):
    return f"{v:.3f}".lstrip("0") if isinstance(v, (int, float)) else "–"


def fmt_gaa(v):
    return f"{v:.2f}" if isinstance(v, (int, float)) else "–"


def tv_html(data):
    tv = data.get("tvInfo")
    if not tv:
        return ""
    rows = "".join(f"<li><b>{esc(n)}</b><span>{esc(t)}</span></li>" for n, t in tv["items"])
    more = f"<p class='small'><a href='{esc(tv['more'][1])}' rel='noopener'>{esc(tv['more'][0])} {ic('chev')}</a></p>" if tv.get("more") else ""
    return f"<h2>Missä NHL näkyy Suomessa {esc(tv.get('season', ''))}</h2><ul class='tvlist'>{rows}</ul><p class='mute small'>{esc(tv.get('note', ''))}</p>{more}"


def finn_by_team(data, *teams):
    off = set(data.get("finnOff") or [])
    return [f[0] for f in data["finns"] + data["finnGoalies"] if f[1] in teams and f[0] not in off]


def season_label(gd):
    y, m = int(gd[:4]), int(gd[5:7])
    s = y if m >= 7 else y - 1
    return f"{s}–{str(s + 1)[2:]}"


if __name__ == "__main__":
    data = collect()
    build_site(data)
