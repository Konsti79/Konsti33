import os
import sqlite3
from datetime import datetime, timezone
from urllib.parse import quote_plus

import pandas as pd
import requests
import streamlit as st

DB_PATH = os.getenv("DB_PATH", "vintagesniper.db")
CATEGORIES = [
    "Trackjackets", "Trainingsanzüge", "Hoodies", "Jacken", "Daunenjacken",
    "Strick", "Trackpants", "Jeans", "Sneaker", "Sonstiges"
]
CONDITIONS = ["Neu mit Etikett", "Neu ohne Etikett", "Sehr gut", "Gut", "Akzeptabel", "Unbekannt"]
STATUSES = ["Neu", "Favorit", "Prüfen", "Gekauft", "Verkauft", "Ignoriert"]

st.set_page_config(page_title="VintageSniper", page_icon="🎯", layout="wide")

st.markdown("""
<style>
:root { --ink:#f4f1eb; }
.stApp { background: linear-gradient(135deg,#101312 0%,#1b211d 55%,#111614 100%); color:var(--ink); }
.block-container { padding-top:2rem; max-width:1200px; }
[data-testid="stMetric"] { background:#202923; border:1px solid #35443a; padding:16px; border-radius:14px; }
div.stButton > button, div.stDownloadButton > button { border-radius:10px; min-height:2.7rem; }
h1,h2,h3 { letter-spacing:-.03em; }
.small-muted { color:#aab7ad; }
</style>
""", unsafe_allow_html=True)

def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("""
    CREATE TABLE IF NOT EXISTS deals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      created_at TEXT NOT NULL,
      title TEXT NOT NULL,
      brand TEXT,
      category TEXT,
      size TEXT,
      condition TEXT,
      url TEXT,
      buy_price REAL DEFAULT 0,
      shipping REAL DEFAULT 0,
      other_costs REAL DEFAULT 0,
      resale_price REAL DEFAULT 0,
      authenticity_risk INTEGER DEFAULT 0,
      notes TEXT,
      status TEXT DEFAULT 'Neu',
      is_favorite INTEGER DEFAULT 0
    )""")
    con.commit()
    return con

con = db()

def money(v):
    return f"{float(v or 0):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")

def score_deal(row):
    buy = float(row["buy_price"] or 0)
    total = buy + float(row["shipping"] or 0) + float(row["other_costs"] or 0)
    resale = float(row["resale_price"] or 0)
    profit = resale - total
    roi = (profit / total * 100) if total > 0 else 0
    risk = int(row["authenticity_risk"] or 0)
    condition = str(row["condition"] or "").lower()
    condition_points = 10 if condition.startswith(("neu", "sehr gut")) else 7 if condition == "gut" else 3
    score = max(0, min(100, round(
        max(0, min(35, profit / 40 * 35)) +
        max(0, min(20, roi / 150 * 20)) +
        condition_points + max(0, 20 - risk * .2) + 15
    )))
    if profit <= 0 or risk >= 70:
        verdict = "🔴 Eher nicht kaufen"
    elif score >= 70 and risk < 40:
        verdict = "🟢 Starker Deal"
    elif score >= 45:
        verdict = "🟡 Prüfen"
    else:
        verdict = "🔴 Schwacher Deal"
    return score, profit, roi, verdict, total

def send_discord(message):
    webhook = st.secrets.get("DISCORD_WEBHOOK_URL", os.getenv("DISCORD_WEBHOOK_URL", ""))
    if not webhook:
        return False, "Kein Discord-Webhook eingerichtet."
    try:
        response = requests.post(webhook, json={"content": message[:1900]}, timeout=10)
        response.raise_for_status()
        return True, "Discord-Nachricht gesendet."
    except Exception as exc:
        return False, f"Discord-Fehler: {exc}"

def vinted_search_url(term, max_price=None):
    query = quote_plus(term)
    url = f"https://www.vinted.de/catalog?search_text={query}"
    if max_price and max_price > 0:
        url += f"&price_to={int(max_price)}"
    return url

st.title("🎯 VintageSniper")
st.caption("Dein persönliches Vintage-Deal-Dashboard · kostenloser MVP")
st.info("Hinweis: Diese Version bewertet gespeicherte Angebote und sendet Discord-Benachrichtigungen. Sie loggt sich nicht bei Vinted ein und führt keine Likes, Käufe oder Angebote automatisch aus.")

all_rows = pd.read_sql_query("SELECT * FROM deals ORDER BY id DESC", con)
if not all_rows.empty:
    scored = all_rows.copy()
    scored[["score","profit","roi","verdict","total_cost"]] = scored.apply(
        lambda r: pd.Series(score_deal(r)), axis=1
    )
else:
    scored = all_rows.copy()

c1,c2,c3,c4 = st.columns(4)
c1.metric("Gespeicherte Deals", len(all_rows))
c2.metric("Favoriten", int((all_rows["is_favorite"] == 1).sum()) if not all_rows.empty else 0)
c3.metric("Starke Deals", int((scored["verdict"] == "🟢 Starker Deal").sum()) if not scored.empty else 0)
c4.metric("Geschätztes Gewinnpotenzial", money(scored["profit"].clip(lower=0).sum()) if not scored.empty else "0,00 €")

tab_dash, tab_add, tab_search, tab_discord, tab_backup = st.tabs(
    ["📊 Dashboard", "➕ Deal hinzufügen", "🔎 Suche", "💬 Discord", "💾 Backup"]
)

with tab_dash:
    st.subheader("Deal-Übersicht")
    if scored.empty:
        st.write("Noch keine Deals gespeichert. Füge deinen ersten Artikel hinzu.")
    else:
        f1,f2,f3 = st.columns(3)
        verdict_filter = f1.selectbox("Bewertung", ["Alle", "🟢 Starker Deal", "🟡 Prüfen", "🔴 Schwacher Deal", "🔴 Eher nicht kaufen"])
        status_filter = f2.selectbox("Status", ["Alle"] + STATUSES)
        favorites_only = f3.toggle("Nur Favoriten")
        view = scored.copy()
        if verdict_filter != "Alle":
            view = view[view["verdict"] == verdict_filter]
        if status_filter != "Alle":
            view = view[view["status"] == status_filter]
        if favorites_only:
            view = view[view["is_favorite"] == 1]
        st.dataframe(
            view[["id","title","brand","category","buy_price","resale_price","profit","roi","score","verdict","status","is_favorite"]],
            use_container_width=True, hide_index=True,
            column_config={
                "buy_price": st.column_config.NumberColumn("Einkauf", format="%.2f €"),
                "resale_price": st.column_config.NumberColumn("Verkauf", format="%.2f €"),
                "profit": st.column_config.NumberColumn("Gewinn", format="%.2f €"),
                "roi": st.column_config.NumberColumn("ROI", format="%.1f %%"),
                "is_favorite": st.column_config.CheckboxColumn("Favorit")
            }
        )
        st.divider()
        ids = view["id"].tolist()
        if ids:
            chosen = st.selectbox("Deal auswählen, um ihn zu bearbeiten", ids,
                format_func=lambda x: f"#{x} – {view.loc[view.id == x, 'title'].iloc[0]}")
            chosen_row = all_rows[all_rows.id == chosen].iloc[0]
            a,b,c = st.columns(3)
            if a.button("⭐ Favorit umschalten", use_container_width=True):
                con.execute("UPDATE deals SET is_favorite = CASE WHEN is_favorite=1 THEN 0 ELSE 1 END, status=CASE WHEN is_favorite=1 THEN status ELSE 'Favorit' END WHERE id=?", (int(chosen),))
                con.commit(); st.rerun()
            new_status = b.selectbox("Status setzen", STATUSES, index=STATUSES.index(chosen_row["status"]) if chosen_row["status"] in STATUSES else 0)
            if c.button("Status speichern", use_container_width=True):
                con.execute("UPDATE deals SET status=? WHERE id=?", (new_status, int(chosen)))
                con.commit(); st.rerun()
            row = scored[scored.id == chosen].iloc[0]
            st.markdown(f"**{row['title']}** · {row['verdict']} · Score **{row['score']}/100**")
            st.write(f"Gesamtkosten: **{money(row['total_cost'])}** · Erwarteter Gewinn: **{money(row['profit'])}** · ROI: **{row['roi']:.1f}%**")
            if row["url"]:
                st.link_button("Angebot öffnen", row["url"])
            offer = max(0, float(row["buy_price"]) * 0.85)
            st.caption(f"Orientierungswert für ein erstes Angebot (15 % unter Artikelpreis): {money(offer)}. Kein Angebot wurde versendet.")
            if st.button("📨 Deal an Discord senden", use_container_width=False):
                ok,msg = send_discord(f"🎯 **VintageSniper Deal**\n{row['title']} ({row['brand']})\nPreis: {money(row['buy_price'])} · geschätzter Gewinn: {money(row['profit'])}\nScore: {row['score']}/100 – {row['verdict']}\n{row['url']}")
                (st.success if ok else st.warning)(msg)

with tab_add:
    st.subheader("Neuen Artikel erfassen")
    with st.form("add_deal", clear_on_submit=True):
        title = st.text_input("Artikelname *", placeholder="z. B. Adidas Equipment Trackjacket")
        col1,col2 = st.columns(2)
        brand = col1.text_input("Marke")
        category = col2.selectbox("Kategorie", CATEGORIES)
        col3,col4 = st.columns(2)
        size = col3.text_input("Größe")
        condition = col4.selectbox("Zustand", CONDITIONS)
        url = st.text_input("Angebotslink (optional)")
        col5,col6,col7 = st.columns(3)
        buy = col5.number_input("Kaufpreis (€)", min_value=0.0, step=1.0)
        shipping = col6.number_input("Versand (€)", min_value=0.0, step=.5)
        other = col7.number_input("Weitere Kosten (€)", min_value=0.0, step=.5)
        col8,col9 = st.columns(2)
        resale = col8.number_input("Geschätzter Wiederverkauf (€)", min_value=0.0, step=1.0)
        risk = col9.slider("Fälschungsrisiko", 0, 100, 10)
        notes = st.text_area("Notizen / Mängel / Echtheitsprüfung")
        submitted = st.form_submit_button("Deal speichern", type="primary", use_container_width=True)
    if submitted:
        if not title.strip():
            st.error("Bitte einen Artikelnamen eingeben.")
        elif url.strip() and not url.startswith(("https://","http://")):
            st.error("Der Link muss mit http:// oder https:// beginnen.")
        else:
            con.execute("""INSERT INTO deals
            (created_at,title,brand,category,size,condition,url,buy_price,shipping,other_costs,resale_price,authenticity_risk,notes)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (datetime.now(timezone.utc).isoformat(),title.strip(),brand,category,size,condition,url.strip(),buy,shipping,other,resale,risk,notes))
            con.commit()
            st.success("Deal gespeichert.")
            st.rerun()

with tab_search:
    st.subheader("Vintage-Suchen öffnen")
    st.write("Diese Schaltflächen öffnen die Suche auf Vinted. Die App ruft keine privaten Konten oder geschützten Suchdaten ab.")
    term = st.text_input("Suchbegriff", placeholder="z. B. Adidas Trackjacket")
    max_price = st.number_input("Maximalpreis (€), 0 = ohne Limit", min_value=0, value=0, step=5)
    if term.strip():
        st.link_button("🔎 Auf Vinted suchen", vinted_search_url(term.strip(), max_price))
    st.markdown("**Schnellzugriff**")
    quick_terms = ["Adidas Trackjacket", "Adidas Trainingsanzug", "Nike Vintage", "Ralph Lauren Sweatshirt", "Carhartt Jacke", "The North Face Daunenjacke"]
    cols = st.columns(3)
    for i,t in enumerate(quick_terms):
        cols[i%3].link_button(t, vinted_search_url(t, max_price), use_container_width=True)

with tab_discord:
    st.subheader("Discord verbinden")
    st.write("Du kannst einen Discord-Webhook verwenden, um Deals aus der App in einen eigenen Channel zu posten.")
    st.markdown("1. Discord-Server öffnen → **Servereinstellungen** → **Integrationen** → **Webhooks**.\n2. Webhook für den gewünschten Channel erstellen und URL kopieren.\n3. In Streamlit Cloud unter **App settings → Secrets** eintragen:")
    st.code('DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/DEINE_WEBHOOK_URL"', language="toml")
    st.warning("Behandle die Webhook-URL wie ein Passwort. Poste sie niemals öffentlich und lade sie nicht in GitHub hoch.")
    if st.button("Testnachricht an Discord senden"):
        ok,msg = send_discord("✅ VintageSniper ist mit diesem Discord-Channel verbunden.")
        (st.success if ok else st.warning)(msg)
    st.caption("Die Discord-Anbindung sendet Benachrichtigungen. Sie erstellt keinen vollständigen Discord-Bot und kann keine Aktionen in Vinted ausführen.")

with tab_backup:
    st.subheader("Daten sichern")
    if not all_rows.empty:
        st.download_button("Deals als CSV herunterladen", all_rows.to_csv(index=False).encode("utf-8-sig"),
                           file_name="vintagesniper_backup.csv", mime="text/csv")
    uploaded = st.file_uploader("CSV-Backup importieren", type=["csv"])
    if uploaded is not None and st.button("CSV importieren"):
        try:
            data = pd.read_csv(uploaded)
            required = {"title","buy_price","resale_price"}
            if not required.issubset(data.columns):
                st.error("CSV benötigt mindestens title, buy_price und resale_price.")
            else:
                allowed = ["created_at","title","brand","category","size","condition","url","buy_price","shipping","other_costs","resale_price","authenticity_risk","notes","status","is_favorite"]
                data = data[[x for x in allowed if x in data.columns]]
                data.to_sql("deals", con, if_exists="append", index=False)
                st.success(f"{len(data)} Zeilen importiert.")
                st.rerun()
        except Exception as e:
            st.error(f"Import fehlgeschlagen: {e}")

st.divider()
st.caption("VintageSniper · kostenlose Community-/Reselling-Verwaltung · keine offizielle Verbindung zu Vinted")
