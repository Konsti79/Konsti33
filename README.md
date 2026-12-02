# VintageSniper

Kostenloser Streamlit-MVP für die Verwaltung und Bewertung von Vintage-Reselling-Angeboten.

## Funktionen
- Deals manuell erfassen und speichern
- Gewinn, ROI und Deal-Score berechnen
- Favoriten und Status verwalten
- Vinted-Suchen per Link öffnen
- Deals per Discord-Webhook in einen Channel senden
- CSV-Backup exportieren und importieren

## Wichtige Grenzen
Diese Version scrapt Vinted nicht, meldet sich nicht in Nutzerkonten an und führt keine automatischen Favoriten, Käufe oder Angebote aus. Dafür wäre eine offizielle/zulässige API oder eine ausdrückliche Plattformintegration erforderlich. Die App ist ein echter MVP für Deal-Erfassung, Bewertung und Benachrichtigung, kein vollautomatischer Kaufbot.

## Lokal starten
1. Python 3.10 oder neuer installieren.
2. Im Projektordner Terminal öffnen.
3. `pip install -r requirements.txt`
4. `streamlit run app.py`

## Kostenlos veröffentlichen mit GitHub + Streamlit Community Cloud
1. GitHub-Repository erstellen, z. B. `VintageSniper`.
2. `app.py`, `requirements.txt` und `README.md` hochladen.
3. Bei https://share.streamlit.io/ mit GitHub anmelden.
4. **Create app** wählen, Repository und Branch auswählen.
5. Als Main file path `app.py` eintragen.
6. **Deploy** drücken.

## Discord-Webhook
1. Discord-Server öffnen.
2. Servereinstellungen → Integrationen → Webhooks.
3. Webhook erstellen, Channel auswählen und URL kopieren.
4. In Streamlit Cloud bei der App: Manage app → Settings → Secrets.
5. Folgendes als TOML eintragen:

```toml
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/DEINE_WEBHOOK_URL"
```

6. Speichern und App neu starten.

Webhook-URL niemals in GitHub oder in öffentlichen Nachrichten veröffentlichen.

## Datenhaltung
Der MVP nutzt SQLite. Auf kostenlosen Cloud-Instanzen können lokale Dateien bei Neustarts oder Rebuilds verloren gehen. Deshalb regelmäßig CSV-Backups herunterladen. Für dauerhaft verlässliche Cloud-Daten später eine externe Datenbank anbinden.
