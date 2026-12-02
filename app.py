import html
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import streamlit as st

DB = Path("resellradar.db")

CATEGORIES = [
    "Hoodies", "Jacken", "Vintage", "Sneaker", "Jeans", "Trackjackets",
    "Trainingsanzüge", "Daunenjacken", "Strickpullover", "Trackpants", "Sonstiges",
]
STATUS = ["Watchlist", "Interessant", "Gekauft", "Verkauft", "Verworfen"]
CONDITIONS = ["Neu", "Sehr gut", "Gut", "Akzeptabel", "Unbekannt"]

# BEISPIELDATEN aus einem November-Bericht - NICHT als bestätigte Live-Marktdaten behandeln.
# Aufbau: (Name, Marke im Text, Wörter für Produktart, Nachfrage, Einkauf, Verkauf)
# Die erste passende Zeile gewinnt, deshalb stehen die niedrig priorisierten oben.
TRENDS = [
    ("Stone Island Sweatshirt", "stone island", ["sweatshirt", "hoodie", "pullover"], "niedrig", None, None),
    ("Ralph Lauren Polo", "ralph lauren", ["polo"], "niedrig", None, None),
    ("Carhartt Jacke", "carhartt", ["jacke", "jacket"], "niedrig", None, None),
    ("Adidas Trackjacket", "adidas", ["trackjacket", "track jacket", "trainingsjacke"], "hoch", 16.60, 39.90),
    ("Adidas Trainingsanzug", "adidas", ["trainingsanzug", "tracksuit", "track suit"], "hoch", 18.0, 49.50),
    ("Ralph Lauren Sweatshirt", "ralph lauren", ["sweatshirt", "hoodie", "pullover"], "hoch", 20.0, 35.0),
    ("Blauer Daunenjacke", "blauer", ["daune", "puffer"], "hoch", 48.0, 90.0),
    ("Sweatshirts / Hoodies", "", ["sweatshirt", "hoodie"], "hoch", None, None),
    ("Daunenjacken", "", ["daune", "puffer"], "hoch", None, None),
    ("Strickpullover", "", ["strick", "knit"], "hoch", None, None),
    ("Trackpants", "", ["trackpants", "track pants", "jogginghose"], "hoch", None, None),
]
DEMAND_POINTS = {"hoch": 20, "mittel": 10, "niedrig": 3, "unbekannt": 6}

# Suchbegriffe für die Vinted-Suche (falls der Name der Trendzeile nicht passt)
SEARCH_TERMS = {
    "Sweatshirts / Hoodies": "Hoodie",
    "Daunenjacken": "Daunenjacke",
}

# Für die Schnell-Erfassung: (Suchwort in Kleinbuchstaben, Anzeigename)
BRANDS = [
    ("adidas", "Adidas"), ("nike", "Nike"), ("ralph lauren", "Ralph Lauren"),
    ("carhartt", "Carhartt"), ("stone island", "Stone Island"), ("blauer", "Blauer"),
    ("superdry", "Superdry"), ("levi", "Levi's"), ("tommy hilfiger", "Tommy Hilfiger"),
    ("puma", "Puma"), ("north face", "The North Face"), ("lacoste", "Lacoste"),
    ("champion", "Champion"), ("fila", "Fila"), ("reebok", "Reebok"),
    ("umbro", "Umbro"), ("kappa", "Kappa"), ("diadora", "Diadora"),
    ("fred perry", "Fred Perry"), ("barbour", "Barbour"), ("moncler", "Moncler"),
    ("patagonia", "Patagonia"), ("columbia", "Columbia"),
]
CATEGORY_WORDS = [
    (["trackjacket", "track jacket", "trainingsjacke"], "Trackjackets"),
    (["trainingsanzug", "tracksuit", "track suit"], "Trainingsanzüge"),
    (["daune", "puffer"], "Daunenjacken"),
    (["strick", "knit"], "Strickpullover"),
    (["trackpants", "track pants", "jogginghose"], "Trackpants"),
    (["hoodie", "sweatshirt", "pullover"], "Hoodies"),
    (["jacke", "jacket", "mantel"], "Jacken"),
    (["sneaker", "schuhe"], "Sneaker"),
    (["jeans"], "Jeans"),
]

ALLOWED = [
    "date_added", "title", "brand", "category", "size", "condition", "source", "url",
    "buy_price", "shipping", "fees", "repair", "other_costs", "resale_estimate",
    "confidence", "authenticity_risk", "notes", "status", "costs_estimated",
]

COLORS = {
    "grün": ("#1b8f3a", "🟢 Interessant"),
    "gelb": ("#d99a00", "🟡 Genauer prüfen"),
    "rot": ("#c62828", "🔴 Eher nicht kaufen"),
}

FORM_DEFAULTS = {
    "title": "", "brand": "", "category": CATEGORIES[0], "size": "", "condition": "Unbekannt",
    "source": "", "url": "", "buy_price": 0.0, "resale_estimate": 0.0, "confidence": 50,
    "shipping": 0.0, "fees": 0.0, "repair": 0.0, "other_costs": 0.0,
    "costs_estimated": True, "authenticity_risk": 0, "notes": "",
}
FOUND_LABELS = {
    "title": "Titel", "brand": "Marke", "category": "Kategorie", "size": "Größe",
    "condition": "Zustand", "url": "Link", "buy_price": "Preis",
}

st.set_page_config(page_title="ResellRadar", page_icon="📈", layout="centered")

st.markdown(
    """<style>
.stButton > button, .stDownloadButton > button,
[data-testid="stFormSubmitButton"] > button {min-height:3.2rem;font-size:1.1rem;width:100%;}
.block-container {padding-top:1.5rem;padding-left:1rem;padding-right:1rem;}
</style>""",
    unsafe_allow_html=True,
)

st.session_state.setdefault("nonce", 0)


def k(name):
    """Schlüssel der Formularfelder. Ändert sich nach dem Speichern, dadurch wird das Formular leer."""
    return f"nf_{name}_{st.session_state['nonce']}"


def connect():
    con = sqlite3.connect(DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS deals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date_added TEXT DEFAULT CURRENT_TIMESTAMP,
            title TEXT NOT NULL,
            brand TEXT,
            category TEXT,
            size TEXT,
            condition TEXT,
            source TEXT,
            url TEXT,
            buy_price REAL,
            shipping REAL DEFAULT 0,
            fees REAL DEFAULT 0,
            repair REAL DEFAULT 0,
            other_costs REAL DEFAULT 0,
            resale_estimate REAL,
            confidence INTEGER DEFAULT 50,
            authenticity_risk INTEGER DEFAULT 0,
            notes TEXT,
            status TEXT DEFAULT 'Watchlist',
            costs_estimated INTEGER DEFAULT 1
        )
    """)
    cols = [r[1] for r in con.execute("PRAGMA table_info(deals)")]
    if "costs_estimated" not in cols:
        con.execute("ALTER TABLE deals ADD COLUMN costs_estimated INTEGER DEFAULT 1")
    con.commit()
    return con


def num(x, default=0.0):
    try:
        v = float(x)
        return default if v != v else v
    except (TypeError, ValueError):
        return default


def clamp(x, low, high):
    return max(low, min(high, x))


def money(x):
    if x is None or x != x:
        return "–"
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def find_trend(row):
    text = " ".join(str(row.get(k_) or "") for k_ in ["title", "brand", "category"]).lower()
    for name, brand, words, demand, _buy, _sell in TRENDS:
        if brand and brand not in text:
            continue
        if any(w in text for w in words):
            return name, demand
    return None, "unbekannt"


def age_days(value):
    try:
        t = pd.to_datetime(value, utc=True)
        if pd.isna(t):
            return None
        return max(0.0, (pd.Timestamp.now(tz="UTC") - t).total_seconds() / 86400)
    except Exception:
        return None


def evaluate(row):
    """Bewertet ein Angebot. Alle Punkte sind eine Faustregel, keine Garantie."""
    buy = num(row.get("buy_price"))
    resale = num(row.get("resale_estimate"))
    items = [
        ("Versand", num(row.get("shipping"))),
        ("Gebühren", num(row.get("fees"))),
        ("Aufbereitung", num(row.get("repair"))),
        ("Sonstiges", num(row.get("other_costs"))),
    ]
    total = buy + sum(v for _, v in items)
    profit = resale - total  # Gewinn = Verkaufspreis - Einkauf - Kosten
    margin = profit / resale * 100 if resale > 0 else 0.0
    roi = profit / total * 100 if total > 0 else 0.0
    confidence = num(row.get("confidence"), 50)
    risk = num(row.get("authenticity_risk"))
    estimated = num(row.get("costs_estimated"), 1) >= 1
    trend_name, demand = find_trend(row)
    days = age_days(row.get("date_added"))
    condition = str(row.get("condition") or "").lower()

    profit_pts = clamp(profit / 40 * 35, 0, 35)
    roi_pts = clamp(roi / 150 * 15, 0, 15)
    demand_pts = DEMAND_POINTS[demand]
    cond_pts = {"neu": 10, "sehr gut": 10, "gut": 7, "akzeptabel": 3}.get(condition, 2)
    conf_pts = clamp(confidence / 100 * 10, 0, 10)
    if days is None:
        recency_pts = 0
    elif days <= 1:
        recency_pts = 10
    elif days <= 3:
        recency_pts = 7
    elif days <= 7:
        recency_pts = 4
    else:
        recency_pts = 0
    penalty = clamp(risk / 100 * 30, 0, 30)
    score = round(clamp(
        profit_pts + roi_pts + demand_pts + cond_pts + conf_pts + recency_pts - penalty, 0, 100))

    if profit <= 0 or risk >= 70:
        color = "rot"
    elif score >= 65 and risk < 40:
        color = "grün"
    elif score >= 40:
        color = "gelb"
    else:
        color = "rot"

    reasons = [
        f"Gewinn {money(profit)} bei Gesamtkosten {money(total)} "
        f"(Marge {margin:.0f} %, ROI {roi:.0f} %)."
    ]
    if profit <= 0:
        reasons.append("Kein Gewinn zu erwarten - deshalb Rot.")
    if trend_name:
        reasons.append(f"Trend (Beispieldaten): {trend_name}, Nachfrage {demand}.")
    else:
        reasons.append("Kein Treffer in der Trendliste - Nachfrage unbekannt.")
    if risk >= 70:
        reasons.append("Hohes Fälschungsrisiko - ohne gründliche Prüfung nicht kaufen.")
    elif risk >= 40:
        reasons.append("Erhöhtes Fälschungsrisiko - Echtheit vor dem Kauf prüfen.")
    else:
        reasons.append("Fälschungsrisiko laut deiner Einschätzung niedrig.")
    reasons.append(f"Zustand: {row.get('condition') or 'unbekannt'}.")
    if days is None:
        reasons.append("Erfassungszeitpunkt unbekannt.")
    elif days < 1:
        reasons.append("Heute erfasst (Aktualität = Zeitpunkt der Erfassung in dieser App).")
    else:
        reasons.append(f"Vor {int(days)} Tag(en) erfasst (Aktualität = Erfassung in dieser App).")
    reasons.append(f"Sicherheit deiner Verkaufsschätzung: {confidence:.0f} %.")

    used = [f"{n} {money(v)}" for n, v in items if v > 0]
    zero = [n for n, v in items if v == 0]
    costs_text = "Berücksichtigt: " + ", ".join([f"Einkauf {money(buy)}"] + used) + "."
    if zero:
        costs_text += " Mit 0 € angesetzt (nicht berücksichtigt): " + ", ".join(zero) + "."
    costs_text += (" Die Kosten sind nur geschätzt." if estimated
                   else " Die Kosten hast du als geprüft markiert.")

    return {
        "total": total, "profit": profit, "margin": margin, "roi": roi,
        "score": score, "color": color, "reasons": reasons, "trend": trend_name or "–",
        "demand": demand, "costs_text": costs_text, "risk": risk,
    }


def add_scores(df):
    if df.empty:
        return df
    ev = pd.DataFrame([evaluate(r) for r in df.to_dict("records")], index=df.index)
    return pd.concat([df, ev], axis=1)


def load(con):
    return pd.read_sql_query("SELECT * FROM deals ORDER BY id DESC", con)


def link_button(url, label, color="#0b6bcb"):
    st.markdown(
        f'<a href="{html.escape(url, quote=True)}" target="_blank" '
        f'style="display:block;text-align:center;padding:14px;margin:8px 0;border-radius:10px;'
        f'background:{color};color:white;font-weight:700;text-decoration:none">'
        f"{html.escape(label)}</a>",
        unsafe_allow_html=True,
    )


def vinted_url(term, max_price=0.0, newest=True):
    """Baut einen Vinted-Suchlink. Das Linkformat kann sich bei Vinted ändern."""
    params = {"search_text": term}
    if max_price > 0:
        params["price_to"] = f"{max_price:g}"
    params["order"] = "newest_first" if newest else "price_low_to_high"
    return "https://www.vinted.de/catalog?" + urlencode(params)


def parse_listing(text):
    """Liest aus eingefügtem Text Felder heraus. Das ist eine Schätzung, bitte alles prüfen."""
    t = text.strip()
    low = t.lower()
    out = {}

    m = re.search(r"https?://[^\s<>\"']+", t)
    if m:
        out["url"] = m.group(0).rstrip(".,);")

    prices = re.findall(r"(\d{1,4}(?:[.,]\d{1,2})?)\s*€|€\s*(\d{1,4}(?:[.,]\d{1,2})?)", t)
    if prices:
        raw = prices[0][0] or prices[0][1]
        try:
            out["buy_price"] = float(raw.replace(",", "."))
        except ValueError:
            pass

    for match, display in BRANDS:
        if match in low:
            out["brand"] = display
            break

    for line in t.splitlines():
        line = re.sub(r"https?://\S+", "", line).strip()
        if not line or re.fullmatch(r"[\d.,\s€]+", line):
            continue
        out["title"] = line[:80]
        break

    m = re.search(r"\b(?:größe|gr\.?|size)\s*:?\s*(XXXL|XXL|XL|XS|S|M|L|\d{2}(?:/\d{2})?)\b", t, re.I)
    if m:
        out["size"] = m.group(1).upper()
    else:
        m = re.search(r"(?:^|[\s,·|/(])(XXXL|XXL|XL|XS|S|M|L)(?=$|[\s,·|/)])", t)
        if m:
            out["size"] = m.group(1)

    if "sehr gut" in low:
        out["condition"] = "Sehr gut"
    elif "zufriedenstellend" in low:
        out["condition"] = "Akzeptabel"
    elif re.search(r"\bgut\b", low):
        out["condition"] = "Gut"
    elif re.search(r"\bneu\b", low):
        out["condition"] = "Neu"

    for words, cat in CATEGORY_WORDS:
        if any(w in low for w in words):
            out["category"] = cat
            break

    return out


def do_parse():
    """Wird beim Tippen auf 'Text auslesen' ausgeführt und füllt das Formular vor."""
    text = st.session_state.get("paste_text", "")
    found = parse_listing(text) if text.strip() else {}
    if not found:
        st.session_state["parse_msg"] = ("error", "Ich konnte nichts erkennen. Bitte Text oder Link einfügen.")
        return
    for name, val in found.items():
        st.session_state[k(name)] = val
    st.session_state[k("source")] = "Schnell-Erfassung"
    recognized = [label for key, label in FOUND_LABELS.items() if key in found]
    msg = "Erkannt: " + ", ".join(recognized) + ". Bitte alles unten prüfen. "
    msg += "Nicht erkannt werden Verkaufspreis, Versandkosten und Fälschungsrisiko - die trägst du selbst ein."
    trend_name, _ = find_trend(found)
    hint = next((s for n, _m, _w, _d, _b, s in TRENDS if n == trend_name and s), None)
    if hint:
        msg += f" Beispiel-Verkaufspreis aus der Trendliste: {money(hint)} (nur Beispiel, bitte selbst prüfen)."
    st.session_state["parse_msg"] = ("success", msg)


def show_card(r):
    color, label = COLORS[r["color"]]
    title = html.escape(str(r["title"]))
    parts = [r.get("brand"), r.get("category"), r.get("size")]
    sub = " · ".join(html.escape(str(x)) for x in parts if pd.notna(x) and str(x).strip())
    st.markdown(
        f"""<div style="border-left:8px solid {color};padding:10px 14px;margin:14px 0 4px 0;background:rgba(128,128,128,0.10);border-radius:8px">
<div style="font-size:1.1rem;font-weight:700">{title}</div>
<div style="opacity:.8">{sub}</div>
<div style="margin-top:6px;color:{color};font-weight:700">{label} · Score {r['score']}/100</div>
<div style="margin-top:6px">Einkauf {money(num(r['buy_price']))} → Verkauf ca. {money(num(r['resale_estimate']))}<br><b>Gewinn {money(r['profit'])}</b> · Marge {r['margin']:.0f} % · Status: {html.escape(str(r['status']))}</div></div>""",
        unsafe_allow_html=True,
    )
    if r["risk"] >= 40:
        st.warning("⚠️ Fälschungsrisiko beachten")
    with st.expander("Begründung, Kosten & Details"):
        for line in r["reasons"]:
            st.write("• " + line)
        st.caption(r["costs_text"])
        if pd.notna(r.get("notes")) and str(r.get("notes")).strip():
            st.write("Notizen: " + str(r["notes"]))
    url = str(r.get("url") or "").strip()
    if url.startswith(("http://", "https://")):
        link_button(url, "Zum Angebot öffnen")


con = connect()
st.title("📈 ResellRadar")
st.caption("Dein Reselling-Radar · manuell erfasste oder selbst importierte Daten")
st.info("Keine Verbindung zu Vinted: kein Scraping, kein Login, keine Auto-Käufe. "
        "Du suchst und erfasst selbst und kaufst selbst.")

if "msg" in st.session_state:
    st.success(st.session_state.pop("msg"))

tab_deals, tab_search, tab_new, tab_stock, tab_trends, tab_backup = st.tabs(
    ["🔎 Deals", "🔍 Suche", "➕ Neu", "📦 Bestand", "📈 Trends", "💾 Backup"])

# ---------------------------------------------------------------- Deals
with tab_deals:
    df = load(con)
    df["category"] = df["category"].fillna("Sonstiges")
    df["status"] = df["status"].fillna("Watchlist")
    with st.expander("Filter & Sortierung"):
        cat_options = sorted(set(CATEGORIES) | set(df["category"].unique()))
        category_filter = st.multiselect("Kategorien", cat_options, default=cat_options)
        status_filter = st.multiselect("Status", STATUS, default=["Watchlist", "Interessant", "Gekauft"])
        max_price = st.number_input("Maximaler Einkaufspreis in € (0 = keine Grenze)",
                                    min_value=0.0, value=0.0, step=5.0)
        hide_red = st.checkbox("Rote Angebote ausblenden", value=False)
        sort_label = st.selectbox("Sortierung", [
            "Beste Deals zuerst", "Neueste zuerst", "Höchster Gewinn", "Beste Gewinnmarge"])

    view = add_scores(df)
    if view.empty:
        st.write("Noch keine Angebote. Erfasse dein erstes im Tab „➕ Neu“.")
    else:
        view = view[view["category"].isin(category_filter) & view["status"].isin(status_filter)]
        if max_price > 0:
            view = view[view["buy_price"].fillna(0) <= max_price]
        if hide_red:
            view = view[view["color"] != "rot"]
        if view.empty:
            st.write("Keine Angebote passen zu deinen Filtern.")
        else:
            sort_cols = {
                "Beste Deals zuerst": ["score", "profit"],
                "Neueste zuerst": ["id"],
                "Höchster Gewinn": ["profit"],
                "Beste Gewinnmarge": ["margin"],
            }[sort_label]
            view = view.sort_values(sort_cols, ascending=False)
            c1, c2 = st.columns(2)
            c1.metric("Angebote", len(view))
            c2.metric("Davon grün", int((view["color"] == "grün").sum()))
            c3, c4 = st.columns(2)
            c3.metric("Höchster Gewinn", money(view["profit"].max()))
            c4.metric("Beste Marge", f"{view['margin'].max():.0f} %")
            risky = view[view["risk"] >= 40]
            if not risky.empty:
                st.warning("⚠️ Fälschungsrisiko bei: " + ", ".join(risky["title"].astype(str).head(5)))
            for _, r in view.head(50).iterrows():
                show_card(r)
            st.caption("Der Score ist eine Faustregel, keine Garantie und keine Echtheitsprüfung.")

# ---------------------------------------------------------------- Suche
with tab_search:
    st.subheader("Vinted-Suche öffnen")
    st.caption("Ein Tipp öffnet die Vinted-Suche mit deinen Begriffen. Die App sucht nicht selbst "
               "und meldet sich nicht von allein. Für Benachrichtigungen nutze in der Vinted-App "
               "die Funktion „Suche speichern“.")
    search_max = st.number_input("Maximaler Preis in € (0 = keine Grenze)", min_value=0.0,
                                 value=0.0, step=5.0, key="search_max")
    search_sort = st.selectbox("Sortierung", ["Neueste zuerst", "Preis aufsteigend"], key="search_sort")
    newest = search_sort == "Neueste zuerst"
    custom = st.text_input("Eigener Suchbegriff", placeholder="z. B. Adidas Trackjacket", key="search_custom")
    if custom.strip():
        link_button(vinted_url(custom.strip(), search_max, newest), f"🔍 „{custom.strip()}“ auf Vinted suchen")
    st.markdown("**Gefragte Suchen** (laut Beispieldaten)")
    for name, _m, _w, demand, _b, _s in TRENDS:
        if demand == "hoch":
            term = SEARCH_TERMS.get(name, name)
            link_button(vinted_url(term, search_max, newest), f"🔍 {term}")
    st.caption("Falls Vinted einen Filter (zum Beispiel den Höchstpreis) nicht übernimmt, "
               "stelle ihn dort selbst ein. Ich kann nicht prüfen, ob Vinted das Linkformat später ändert.")

# ---------------------------------------------------------------- Neu
with tab_new:
    st.subheader("Angebot erfassen")
    for name, val in FORM_DEFAULTS.items():
        st.session_state.setdefault(k(name), val)

    with st.expander("⚡ Schnell-Erfassung: Text einfügen", expanded=True):
        st.caption("Kopiere in Vinted den Titel, Preis und Link eines Angebots (zum Beispiel über "
                   "Teilen → Link kopieren) und füge alles hier ein. Die App rät die Felder vor. "
                   "Bitte prüfe alles, bevor du speicherst.")
        st.text_area("Text oder Link einfügen", key="paste_text", height=140)
        st.button("Text auslesen", on_click=do_parse)
        if "parse_msg" in st.session_state:
            kind, text = st.session_state["parse_msg"]
            (st.success if kind == "success" else st.error)(text)

    with st.form("new_deal"):
        title = st.text_input("Artikelname *", placeholder="z. B. Adidas Trackjacket", key=k("title"))
        brand = st.text_input("Marke", placeholder="z. B. Adidas", key=k("brand"))
        category = st.selectbox("Kategorie", CATEGORIES, key=k("category"))
        size = st.text_input("Größe", placeholder="z. B. M", key=k("size"))
        condition = st.selectbox("Zustand", CONDITIONS, key=k("condition"))
        source = st.text_input("Quelle", placeholder="z. B. selbst auf Vinted gefunden", key=k("source"))
        url = st.text_input("Link zum Angebot (https://…)", key=k("url"))
        buy_price = st.number_input("Angebotspreis (€)", min_value=0.0, step=1.0, key=k("buy_price"))
        resale_estimate = st.number_input("Geschätzter Verkaufspreis (€)", min_value=0.0, step=1.0,
                                          key=k("resale_estimate"))
        confidence = st.slider("Sicherheit der Verkaufsschätzung (%)", 0, 100, key=k("confidence"))
        st.markdown("**Kosten**")
        shipping = st.number_input("Versand (€)", min_value=0.0, step=0.5, key=k("shipping"))
        fees = st.number_input("Gebühren (€)", min_value=0.0, step=0.5, key=k("fees"))
        repair = st.number_input("Aufbereitung / Reinigung (€)", min_value=0.0, step=0.5, key=k("repair"))
        other_costs = st.number_input("Sonstige Kosten (€)", min_value=0.0, step=0.5, key=k("other_costs"))
        costs_estimated = st.checkbox("Kosten sind nur geschätzt", key=k("costs_estimated"))
        authenticity_risk = st.slider("Fälschungsrisiko (0 = niedrig, 100 = hoch)", 0, 100,
                                      key=k("authenticity_risk"))
        notes = st.text_area("Notizen", placeholder="Mängel, Maße, Echtheitsmerkmale, Vergleichspreise …",
                             key=k("notes"))
        submitted = st.form_submit_button("Angebot speichern", type="primary")
        if submitted:
            if not title.strip():
                st.error("Bitte einen Artikelnamen eingeben.")
            elif url.strip() and not url.strip().startswith(("http://", "https://")):
                st.error("Der Link muss mit https:// beginnen.")
            else:
                con.execute(
                    """INSERT INTO deals
                    (title,brand,category,size,condition,source,url,buy_price,shipping,fees,repair,
                     other_costs,resale_estimate,confidence,authenticity_risk,notes,costs_estimated)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (title.strip(), brand, category, size, condition, source, url.strip(), buy_price,
                     shipping, fees, repair, other_costs, resale_estimate, confidence,
                     authenticity_risk, notes, 1 if costs_estimated else 0),
                )
                con.commit()
                st.session_state["nonce"] += 1
                st.session_state.pop("parse_msg", None)
                st.session_state["msg"] = "Angebot gespeichert."
                st.rerun()

# ---------------------------------------------------------------- Bestand
with tab_stock:
    st.subheader("Bestand und Status")
    inv = pd.read_sql_query(
        "SELECT id,title,brand,category,buy_price,resale_estimate,status FROM deals ORDER BY id DESC", con)
    if inv.empty:
        st.write("Dein Bestand ist noch leer.")
    else:
        st.dataframe(inv, use_container_width=True, hide_index=True)
        selected_id = st.selectbox(
            "Angebot auswählen", inv["id"].tolist(),
            format_func=lambda x: f"#{x} – {inv.loc[inv.id == x, 'title'].iloc[0]}")
        new_status = st.selectbox("Neuer Status", STATUS)
        if st.button("Status aktualisieren"):
            con.execute("UPDATE deals SET status=? WHERE id=?", (new_status, int(selected_id)))
            con.commit()
            st.session_state["msg"] = "Status aktualisiert."
            st.rerun()
        with st.expander("Statistik"):
            scored = add_scores(load(con))
            bought = scored[scored["status"].isin(["Gekauft", "Verkauft"])]
            st.metric("Investiertes Kapital (erfasst)", money(bought["total"].sum()))
            st.metric("Geschätztes Gewinnpotenzial", money(bought["profit"].sum()))
            st.metric("Verkaufte Artikel", int((scored["status"] == "Verkauft").sum()))
            st.bar_chart(scored.groupby("category")["profit"].sum())
            st.caption("Für echte Zahlen bitte tatsächliche Verkaufspreise und Kosten pflegen. "
                       "Hier werden noch Schätzungen verwendet.")

# ---------------------------------------------------------------- Trends
with tab_trends:
    st.subheader("Gefragte Produkte")
    st.warning("Beispieldaten aus einem November-Bericht. Nicht unabhängig bestätigt "
               "und keine Live-Marktdaten.")
    trend_df = pd.DataFrame([
        {"Produkt": n, "Nachfrage": d, "Einkauf (Beispiel)": money(b) if b else "–",
         "Verkauf (Beispiel)": money(s) if s else "–"}
        for n, _m, _w, d, b, s in TRENDS
    ])
    st.dataframe(trend_df, use_container_width=True, hide_index=True)
    st.caption("Die Liste steht oben in der Datei app.py unter TRENDS und kann dort angepasst werden.")
    all_scored = add_scores(load(con))
    if not all_scored.empty:
        st.subheader("Deine erfassten Marken")
        brands = all_scored.assign(brand=all_scored["brand"].fillna("ohne Marke").replace("", "ohne Marke"))
        st.dataframe(
            brands.groupby("brand").agg(Anzahl=("id", "count"), Score=("score", "mean"))
            .round(0).sort_values("Anzahl", ascending=False),
            use_container_width=True)
        st.subheader("Deine erfassten Produktarten")
        st.dataframe(
            all_scored.groupby("category").agg(Anzahl=("id", "count"), Score=("score", "mean"))
            .round(0).sort_values("Anzahl", ascending=False),
            use_container_width=True)

# ---------------------------------------------------------------- Backup
with tab_backup:
    st.subheader("Backup")
    st.warning("Auf Streamlit Cloud kann die lokale Datenbank bei einem Neustart verloren gehen. "
               "Lade deshalb regelmäßig ein Backup herunter.")
    full = pd.read_sql_query("SELECT * FROM deals", con).drop(columns=["id"])
    st.download_button("Backup als CSV herunterladen", full.to_csv(index=False).encode("utf-8-sig"),
                       file_name="resellradar_backup.csv", mime="text/csv")
    st.divider()
    st.subheader("CSV importieren / wiederherstellen")
    st.caption("Mindestens nötige Spalten: title, buy_price, resale_estimate. "
               "Backup-Dateien von hier funktionieren direkt.")
    uploaded = st.file_uploader("CSV-Datei auswählen", type=["csv"])
    replace = st.checkbox("Vorhandene Angebote vorher löschen (nur zur Wiederherstellung)")
    if uploaded is not None and st.button("CSV importieren"):
        try:
            new = pd.read_csv(uploaded)
            missing = {"title", "buy_price", "resale_estimate"} - set(new.columns)
            if missing:
                st.error("Es fehlen Spalten: " + ", ".join(sorted(missing)))
            else:
                new = new[[c for c in ALLOWED if c in new.columns]]
                new = new[new["title"].notna() & (new["title"].astype(str).str.strip() != "")]
                if replace:
                    con.execute("DELETE FROM deals")
                new.to_sql("deals", con, if_exists="append", index=False)
                con.commit()
                st.session_state["msg"] = f"{len(new)} Angebote importiert."
                st.rerun()
        except Exception as e:
            con.rollback()
            st.error(f"Import fehlgeschlagen: {e}")

st.divider()
st.caption("ResellRadar · lokale SQLite-Datenbank · keine Verbindung zu Vinted")
