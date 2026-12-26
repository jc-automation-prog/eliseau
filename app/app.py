import base64
import csv
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import streamlit as st

# --- Paden ------------------------------------------------------------------
ROOT = Path(__file__).parent
# Op de server staat alle data op een aparte, blijvende schijf (DATA_DIR); lokaal naast de app.
EXTERNE_DATA = bool(os.environ.get("DATA_DIR"))
DATA = Path(os.environ.get("DATA_DIR", ROOT))
LOGO = ROOT / "docs" / "Eliseau_logo.png"
KLANTEN = DATA / "klanten"
REGISTER = DATA / "facturen.csv"
GITHUB_BRANCH = "main"
ACQUISITIE = DATA / "acquisitie"
CONTACTENLIJST = ACQUISITIE / "Contactenlijst.csv"
E_MAILTEKST = ROOT / "acquisitie" / "E-mailtekst.txt"

# --- Vaste gegevens dienstverlener (pas hier eenmalig aan) ------------------
ELISEAU = {
    "naam": "Thuisverpleging Eliseau VOF",
    "persoon": "Nathalie Delen — zelfstandig verpleegkundige",
    "straat": "",          # bv. "Voorbeeldstraat 1"
    "postcode_gemeente": "",  # bv. "2070 Zwijndrecht"
    "kbo": "1026.586.137",
    "iban": "BE08 7380 5020 6313",
    "bic": "",
    "tel": "",
    "email": "Nathalie.delen@outlook.com · info@eliseau.com",
    "arrondissement": "Antwerpen",
}

# --- Vaste klanten ----------------------------------------------------------
KLANTEN_PRESET = {
    "Z+ Pharma": {
        "naam": "Z+ Pharma",
        "contact": "",
        "straat": "Statiestraat 131",
        "postcode_gemeente": "2070 Zwijndrecht",
        "kbo": "",
        "tel": "03 252 80 01",
        "email": "info@zpharma.be",
    },
    "Nieuwe klant…": {
        "naam": "", "contact": "", "straat": "",
        "postcode_gemeente": "", "kbo": "", "tel": "", "email": "",
    },
}

ACCENT = "#2c6d70"


# --- Helpers ----------------------------------------------------------------
def logo_data_uri() -> str:
    if LOGO.exists():
        b64 = base64.b64encode(LOGO.read_bytes()).decode()
        return f"data:image/png;base64,{b64}"
    return ""


def euro(bedrag: float) -> str:
    return f"€ {bedrag:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def veilige_mapnaam(naam: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", naam).strip() or "klant"


def volgend_nummer(prefix: str, jaar: int) -> str:
    # Hoogste bestaande nummer in klanten/ + 1
    hoogste = 0
    for f in KLANTEN.glob(f"*/{prefix}{jaar}-*.html"):
        m = re.fullmatch(rf"{re.escape(prefix)}{jaar}-(\d+)", f.stem)
        if m:
            hoogste = max(hoogste, int(m.group(1)))
    return f"{jaar}-{hoogste + 1:03d}"


REGISTER_KOLOMMEN = ["nummer", "datum", "klant", "totaal"]


def lees_register() -> list[dict]:
    if not REGISTER.exists():
        return []
    with REGISTER.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def volgend_factuurnummer(jaar: int) -> str:
    hoogste = int(volgend_nummer("Factuur-", jaar).split("-")[1]) - 1
    for r in lees_register():
        m = re.fullmatch(rf"{jaar}-(\d+)", r["nummer"].strip())
        if m:
            hoogste = max(hoogste, int(m.group(1)))
    return f"{jaar}-{hoogste + 1:03d}"


def schrijf_register(rijen: list[dict]) -> str:
    rijen = sorted(rijen, key=lambda r: r["nummer"])
    with REGISTER.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, REGISTER_KOLOMMEN, delimiter=";")
        w.writeheader()
        w.writerows(rijen)
    return REGISTER.read_text(encoding="utf-8")


def github_opslaan(pad: str, inhoud: bytes, bericht: str) -> str | None:
    """Commit een bestand naar GitHub. Geeft een foutmelding terug, of None bij succes."""
    try:
        token = st.secrets["github_token"]
        repo = st.secrets.get("github_repo", "jcoppej1/Eliseau-app")
    except Exception:
        return None if EXTERNE_DATA else "geen github_token in secrets"
    url = f"https://api.github.com/repos/{repo}/contents/{quote(pad)}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    sha = None
    try:
        req = urllib.request.Request(f"{url}?ref={GITHUB_BRANCH}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            sha = json.load(r)["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return f"GitHub-fout {e.code}"
    body = {"message": bericht, "branch": GITHUB_BRANCH,
            "content": base64.b64encode(inhoud).decode()}
    if sha:
        body["sha"] = sha
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="PUT")
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.HTTPError as e:
        return f"GitHub-fout {e.code}"
    return None


def registreer_factuur(nummer: str, datum: str, klant: str, totaal: float,
                       bestand: Path, html: str) -> str | None:
    rijen = [r for r in lees_register() if r["nummer"].strip() != nummer]
    rijen.append({"nummer": nummer, "datum": datum, "klant": klant, "totaal": f"{totaal:.2f}"})
    csv_tekst = schrijf_register(rijen)
    fout = github_opslaan(bestand.relative_to(DATA).as_posix(), html.encode(), f"Factuur {nummer}")
    return fout or github_opslaan("facturen.csv", csv_tekst.encode(), f"Register: factuur {nummer}")


CSS = """
  :root { --accent: %ACCENT%; --line: #d5dede; --muted: #5a6a6a; --zebra: #f3f7f7; }
  @page { size: A4; margin: 0; }
  @media print { body { padding: 18mm 0; } }
  * { box-sizing: border-box; }
  body { font-family: "Segoe UI", Arial, sans-serif; color:#1e2626; font-size:11pt; line-height:1.45; margin:0; }
  .sheet { max-width: 178mm; margin: 0 auto; padding: 8px; }
  header { display:flex; justify-content:space-between; align-items:flex-start;
           border-bottom:3px solid var(--accent); padding-bottom:12px; margin-bottom:18px; }
  header img { height: 82px; }
  .doc-title { text-align:right; }
  .doc-title h1 { margin:0; font-size:22pt; color:var(--accent); letter-spacing:1px; }
  .doc-title .meta { color:var(--muted); font-size:10pt; margin-top:4px; }
  .addresses { display:flex; justify-content:space-between; gap:24px; margin-bottom:16px; }
  .addr { flex:1; } .addr .label { font-size:9pt; text-transform:uppercase; letter-spacing:.5px;
           color:var(--accent); font-weight:700; margin-bottom:4px; }
  .invoice-meta { width:100%; border-collapse:collapse; margin:6px 0 18px; }
  .invoice-meta th { background:var(--accent); color:#fff; text-align:left; padding:6px 10px; font-size:10pt; }
  .invoice-meta td { padding:6px 10px; border:1px solid var(--line); }
  table.lines { width:100%; border-collapse:collapse; margin-top:6px; }
  table.lines th { background:var(--accent); color:#fff; text-align:left; padding:8px 10px; font-size:10pt; }
  table.lines th.num, table.lines td.num { text-align:right; }
  table.lines td { padding:7px 10px; border-bottom:1px solid var(--line); }
  table.lines tbody tr:nth-child(even) { background:var(--zebra); }
  .totals { width:46%; margin-left:auto; margin-top:12px; border-collapse:collapse; }
  .totals td { padding:6px 10px; }
  .totals tr.total td { border-top:2px solid var(--accent); font-weight:700; font-size:12pt; color:var(--accent); }
  .totals td.num { text-align:right; }
  .pay { margin-top:20px; border:1px solid var(--line); border-radius:6px; padding:10px 14px; background:var(--zebra); }
  h2 { font-size:11.5pt; color:var(--accent); margin:18px 0 6px; border-bottom:1px solid var(--line); padding-bottom:3px; }
  .kv { width:100%; border-collapse:collapse; } .kv td { padding:5px 8px; border-bottom:1px solid var(--line); }
  .kv td:first-child { color:var(--muted); width:42%; }
  .sign { display:flex; gap:24px; margin-top:26px; }
  .sign > div { flex:1; } .sign .line { margin-top:40px; border-top:1px solid #333; padding-top:4px; font-size:9.5pt; color:var(--muted); }
  footer { margin-top:22px; border-top:1px solid var(--line); padding-top:8px; font-size:8.5pt; color:var(--muted); text-align:center; }
""".replace("%ACCENT%", ACCENT)


def afzender_blok(e: dict) -> str:
    return f"""
      <strong>{e['naam']}</strong><br />
      {e['persoon']}<br />
      {e['straat'] or '—'}<br />
      {e['postcode_gemeente'] or '—'}<br />
      KBO: BE {e['kbo'] or '—'}<br />
      IBAN: {e['iban']}<br />
      {e['tel'] or ''} {('· ' + e['email']) if e['email'] else ''}
    """


def klant_blok(k: dict) -> str:
    contact = f"T.a.v. {k['contact']}<br />" if k.get("contact") else ""
    return f"""
      <strong>{k['naam'] or '—'}</strong><br />
      {contact}
      {k['straat'] or '—'}<br />
      {k['postcode_gemeente'] or '—'}<br />
      {('Tel: ' + k['tel'] + '<br />') if k.get('tel') else ''}
      {('E-mail: ' + k['email'] + '<br />') if k.get('email') else ''}
      KBO: BE {k['kbo'] or '—'}
    """


def bouw_factuur(nummer, fdatum, vdatum, e, k, lijnen, mededeling) -> str:
    rijen, subtotaal = "", 0.0
    for i, r in enumerate(lijnen, 1):
        bedrag = r["uren"] * r["tarief"]
        subtotaal += bedrag
        uren = f"{r['uren']:.2f}".replace(".", ",")
        rijen += f"""
        <tr><td>{i}</td><td>{r['datum']}</td><td>{r['omschrijving']}</td>
        <td class="num">{uren}</td><td class="num">{euro(r['tarief'])}</td>
        <td class="num">{euro(bedrag)}</td></tr>"""
    return f"""<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8" />
<title>Factuur {nummer}</title><style>{CSS}</style></head><body><div class="sheet">
  <header><img src="{logo_data_uri()}" alt="Eliseau" />
    <div class="doc-title"><h1>FACTUUR</h1><div class="meta">Nr. {nummer}</div></div></header>
  <div class="addresses">
    <div class="addr"><div class="label">Van</div>{afzender_blok(e)}</div>
    <div class="addr"><div class="label">Factuur aan</div>{klant_blok(k)}</div>
  </div>
  <table class="invoice-meta"><tr><th>Factuurdatum</th><th>Vervaldatum</th><th>Klantreferentie</th></tr>
    <tr><td>{fdatum}</td><td>{vdatum}</td><td>—</td></tr></table>
  <table class="lines"><thead><tr><th style="width:5%">#</th><th style="width:14%">Datum</th>
    <th>Omschrijving</th><th class="num" style="width:12%">Uren</th>
    <th class="num" style="width:14%">Uurtarief</th><th class="num" style="width:15%">Bedrag</th></tr></thead>
    <tbody>{rijen}</tbody></table>
  <table class="totals">
    <tr><td>Subtotaal</td><td class="num">{euro(subtotaal)}</td></tr>
    <tr><td>Btw (vrijgesteld — art. 44 W.Btw)</td><td class="num">€ 0,00</td></tr>
    <tr class="total"><td>Totaal te betalen</td><td class="num">{euro(subtotaal)}</td></tr></table>
  <div class="pay"><strong style="color:{ACCENT}">Betaalinformatie</strong> — betaalbaar vóór de vervaldatum via overschrijving:<br />
    <strong>IBAN:</strong> {e['iban']} &nbsp;·&nbsp; <strong>BIC:</strong> {e['bic'] or '—'} &nbsp;·&nbsp;
    <strong>Mededeling:</strong> {mededeling}
    <p style="margin:8px 0 0; font-size:9.5pt; color:#5a6a6a;">Vrijstelling van btw voor medische verzorging
    (art. 44 W.Btw). Betaalbaar binnen 14 kalenderdagen.</p></div>
  <footer>{e['naam']} · Nathalie Delen · IBAN {e['iban']} · KBO BE {e['kbo'] or '—'} · Bedankt voor uw vertrouwen.</footer>
</div></body></html>"""


def bouw_contract(nummer, cdatum, e, k, voorwerp, plaats, start, eind, dagen, tarief, verplaatsing) -> str:
    items = "".join(f"<li>{r.strip()}</li>" for r in voorwerp.splitlines() if r.strip())
    return f"""<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8" />
<title>Overeenkomst {nummer}</title><style>{CSS}</style></head><body><div class="sheet">
  <header><img src="{logo_data_uri()}" alt="Eliseau" />
    <div class="doc-title"><h1>OVEREENKOMST</h1><div class="meta">Nr. {nummer}<br />Datum: {cdatum}</div></div></header>
  <p>Overeenkomst voor verpleegkundige dienstverlening tegen uurtarief, gesloten tussen:</p>
  <div class="addresses">
    <div class="addr"><div class="label">De Dienstverlener</div>{afzender_blok(e)}</div>
    <div class="addr"><div class="label">De Opdrachtgever</div>{klant_blok(k)}</div>
  </div>
  <h2>Artikel 1 — Voorwerp</h2>
  <p>De Dienstverlener levert als zelfstandig verpleegkundige de volgende prestaties:</p>
  <ul>{items}</ul>
  <p>De prestaties gebeuren op zelfstandige basis. Er is <strong>geen arbeidsovereenkomst</strong> noch band van ondergeschiktheid.</p>
  <h2>Artikel 2 — Plaats en periode</h2>
  <table class="kv"><tr><td>Plaats van uitvoering</td><td>{plaats or '—'}</td></tr>
    <tr><td>Startdatum</td><td>{start}</td></tr><tr><td>Einddatum</td><td>{eind}</td></tr>
    <tr><td>Voorziene dagen/uren</td><td>{dagen or '—'}</td></tr></table>
  <p>Aangegaan voor <strong>bepaalde duur</strong>; eindigt van rechtswege op de einddatum, tenzij schriftelijk verlengd.</p>
  <h2>Artikel 3 — Uurtarief</h2>
  <table class="kv"><tr><td>Uurtarief (excl. btw)</td><td>{euro(tarief)} / uur</td></tr>
    <tr><td>Verplaatsingsvergoeding</td><td>{verplaatsing or '—'}</td></tr></table>
  <h2>Artikel 4 — Facturatie en betaling</h2>
  <p>Facturatie maandelijks; betaalbaar binnen 14 kalenderdagen op {e['iban']}. Bij laattijdige betaling:
  verwijlintrest 8%/jaar + forfaitaire schadevergoeding 10% (min. € 40).</p>
  <h2>Artikel 5 — Btw</h2>
  <p>Verpleegkundige prestaties zijn <strong>vrijgesteld van btw</strong> (art. 44 W.Btw).</p>
  <h2>Artikel 6 — Verplichtingen, verzekering &amp; GDPR</h2>
  <p>De Dienstverlener beschikt over een geldig visum, werkt volgens de regels van de kunst, heeft een
  beroepsaansprakelijkheidsverzekering en respecteert het beroepsgeheim (art. 458 Sw.). Beide partijen verwerken
  patiëntgegevens conform de AVG/GDPR.</p>
  <h2>Artikel 7 — Beëindiging &amp; toepasselijk recht</h2>
  <p>Vroegtijdige beëindiging mits schriftelijke opzeg van 14 kalenderdagen. Belgisch recht; bevoegde rechtbanken:
  arrondissement {e['arrondissement']}.</p>
  <div class="sign">
    <div><strong>De Dienstverlener</strong><br />{e['naam']} — Nathalie Delen<div class="line">Handtekening &amp; datum</div></div>
    <div><strong>De Opdrachtgever</strong><br />{k['naam'] or '—'}<div class="line">Handtekening &amp; datum ("gelezen en goedgekeurd")</div></div>
  </div>
  <footer>{e['naam']} · IBAN {e['iban']} · KBO BE {e['kbo'] or '—'}</footer>
</div></body></html>"""


WHATSAPP_NR = "32491455194"
WHATSAPP_LINK = f"https://wa.me/{WHATSAPP_NR}"
CONTACT_TEL = "0491 45 51 94"
CONTACT_MAIL = "info@eliseau.com"


def _svg(kleur: str, pad: str) -> str:
    return (f'<svg width="16" height="16" viewBox="0 0 24 24" fill="{kleur}" '
            f'style="vertical-align:-3px;margin-right:5px"><path d="{pad}"/></svg>')


_PAD_WA = "M12 2a10 10 0 0 0-8.6 15L2 22l5.2-1.4A10 10 0 1 0 12 2z"
_PAD_TEL = ("M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z")


def _svg_wa(bubbel: str, hoorn: str) -> str:
    return (f'<svg width="16" height="16" viewBox="0 0 24 24" style="vertical-align:-3px;margin-right:5px">'
            f'<path fill="{bubbel}" d="{_PAD_WA}"/>'
            f'<path fill="{hoorn}" transform="translate(6.4 6.2) scale(.5)" d="{_PAD_TEL}"/></svg>')


_PAD_MAIL = "M3 5h18a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zm1 2v.5l8 5 8-5V7H4zm16 2.800-8 5-8-5V17h16V9.800z"
_ICON_WA = _svg_wa("#ffffff", "#2c6d70")
_ICON_WA_GROEN = _svg_wa("#25D366", "#ffffff")
_ICON_MAIL = _svg("#ffffff", _PAD_MAIL)
_ICON_MAIL_ACCENT = _svg("#2c6d70", _PAD_MAIL)



BANDEN = {
    "Uit de omgeving": "",
    "Stage gelopen": "mijn stage",
    "Er gewerkt": "mijn tijd als medewerker",
    "Eerder samengewerkt": "onze eerdere samenwerking",
}


def persoonlijke_zin(organisatie: str, band: str, periode: str) -> str:
    """Zin voor contacten die ik al ken; de gebruiker kan de tekst nog vrij aanpassen."""
    if not band:
        return ""
    if band == "Uit de omgeving":
        regio = f" ({periode})" if periode else ""
        return (f"Ik ben zelf uit de buurt{regio} en ken jullie organisatie uiteraard, "
                "daarom neem ik graag rechtstreeks contact met jullie op.")
    waar = f" bij {organisatie}" if organisatie and band != "Eerder samengewerkt" else ""
    wanneer = f" ({periode})" if periode else ""
    return (f"Ik ken jullie nog van {BANDEN[band]}{waar}{wanneer}. Ik werkte er altijd graag, "
            "daarom neem ik ook langs deze weg contact op.")


def bouw_voorstelling(naam_contact: str = "", persoonlijk: str = "") -> str:
    """Freelance-voorstelling (A4): kort, professioneel, met klikbare contactknoppen."""
    aanhef = f"Beste {naam_contact}," if naam_contact else "Beste,"
    pers = f'<p class="pers">{persoonlijk}</p>' if persoonlijk else ""
    wa_tekst = quote("Dag Nathalie, ik neem contact op naar aanleiding van uw voorstelling.")
    css = f"""
  @page {{ size: A4; margin: 16mm; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family:"Segoe UI",Arial,sans-serif; color:#1e2626; font-size:11pt; line-height:1.55; }}
  .sheet {{ max-width:178mm; margin:0 auto; }}
  .top {{ display:flex; justify-content:space-between; align-items:center;
          border-bottom:3px solid {ACCENT}; padding-bottom:12px; margin-bottom:20px; }}
  .top img {{ height:78px; }}
  .top .who {{ text-align:right; }}
  .top .who h1 {{ margin:0; font-size:19pt; color:{ACCENT}; letter-spacing:.5px; }}
  .top .who div {{ color:#5a6a6a; font-size:10pt; margin-top:3px; }}
  p {{ margin:0 0 10px; }}
  .pers {{ border-left:4px solid {ACCENT}; background:#f3f7f7; padding:9px 14px; border-radius:0 6px 6px 0; }}
  h2 {{ color:{ACCENT}; font-size:12pt; margin:20px 0 8px; text-transform:uppercase; letter-spacing:1px; }}
  .chips span {{ display:inline-block; border:1px solid {ACCENT}; color:{ACCENT}; border-radius:20px;
                 padding:3px 13px; margin:0 6px 7px 0; font-size:10pt; font-weight:600; }}
  ul {{ margin:4px 0 0; padding-left:1.2em; columns:2; }}
  li {{ margin-bottom:3px; break-inside:avoid; }}
  .contact {{ margin-top:24px; background:{ACCENT}; color:#fff; border-radius:8px; padding:16px 20px; }}
  .contact h3 {{ margin:0 0 8px; font-size:12pt; }}
  .contact a {{ color:#fff; text-decoration:none; }}
  .contact .row {{ margin:4px 0; }}
  .btn {{ display:inline-block; background:#fff; color:{ACCENT} !important; font-weight:700; border-radius:20px;
          padding:5px 16px; margin:8px 8px 0 0; }}
  footer {{ margin-top:22px; padding-top:8px; border-top:1px solid #d5dede; color:#5a6a6a; font-size:9pt; text-align:center; }}
"""
    return f"""<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8" />
<title>Voorstelling — Nathalie Delen, freelance verpleegkundige</title><style>{css}</style></head>
<body><div class="sheet">
  <div class="top"><img src="{logo_data_uri()}" alt="Eliseau" />
    <div class="who"><h1>Freelance verpleegkundige</h1><div>Nathalie Delen — Eliseau VOF</div></div></div>
  <p>{aanhef}</p>
  {pers}
  <p>Ik ben zelfstandig verpleegkundige en werk vast deeltijds in de thuiszorg. Op mijn overige dagen kan ik
  bij u aan de slag.</p>
  <h2>Ervaring</h2>
  <p>Thuiszorg, rusthuizen, prikcentra en vaccinaties.</p>
  <h2>Wat ik kan doen</h2>
  <ul>
    <li>Verpleegkundige zorg</li><li>Wondzorg</li><li>Diabeteszorg en -begeleiding</li>
    <li>Medicatietoediening</li><li>Opvolging chronische aandoeningen</li><li>Persoonlijke verzorging</li>
  </ul>
  <h2>Beschikbaarheid</h2>
  <p>Volledige dagen of een langere periode, in overleg.</p>
  <div class="contact">
    <h3>Contact</h3>
    <div class="row">{_ICON_WA} Tel / WhatsApp: {CONTACT_TEL}</div>
    <div class="row">{_ICON_MAIL} E-mail: <a href="mailto:{CONTACT_MAIL}">{CONTACT_MAIL}</a></div>
    <div class="row">Website: <a href="https://www.eliseau.com">www.eliseau.com</a></div>
    <a class="btn" href="{WHATSAPP_LINK}?text={wa_tekst}">{_ICON_WA_GROEN} WhatsApp</a>
    <a class="btn" href="mailto:{CONTACT_MAIL}">{_ICON_MAIL_ACCENT} E-mail</a>
  </div>
  <footer>Eliseau VOF — Nathalie Delen, zelfstandig verpleegkundige — Btw vrijgesteld art. 44 W.Btw</footer>
</div></body></html>"""


def laad_contacten() -> pd.DataFrame:
    kolommen = ["Naam", "Organisatie", "Email", "Telefoon", "Status", "Datum laatste contact", "Notities"]
    if CONTACTENLIJST.exists():
        df = pd.read_csv(CONTACTENLIJST, dtype=str).fillna("")
        for k in kolommen:
            if k not in df.columns:
                df[k] = ""
        return df[kolommen]
    return pd.DataFrame([{k: "" for k in kolommen}])


def bewaar_contacten(df: pd.DataFrame) -> None:
    ACQUISITIE.mkdir(parents=True, exist_ok=True)
    df.to_csv(CONTACTENLIJST, index=False)


def mailtekst_voor(naam: str, persoonlijk: str = "") -> str:
    tekst = (E_MAILTEKST.read_text(encoding="utf-8") if E_MAILTEKST.exists() else "").replace("\r\n", "\n")
    tekst = tekst.replace("[naam / contactpersoon]", f"Beste {naam}," if naam else "Beste,")
    if persoonlijk:
        return tekst.replace("[persoonlijke zin]", persoonlijk)
    return tekst.replace("[persoonlijke zin]\n\n", "")


def parse_prompt(tekst: str):
    """Eenvoudige 'prompt' -> uren, tarief, datum uit vrije tekst halen."""
    uren = tarief = None
    dat = None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:u|uur|uren)", tekst, re.I)
    if m:
        uren = float(m.group(1).replace(",", "."))
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:euro|eur|€)", tekst, re.I)
    if m:
        tarief = float(m.group(1).replace(",", "."))
    m = re.search(r"(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)", tekst)
    if m:
        dat = m.group(1).replace("-", "/")
    return uren, tarief, dat


# --- UI ---------------------------------------------------------------------
st.set_page_config(page_title="Eliseau — Documenten", page_icon="🩺", layout="centered")


def check_wachtwoord() -> bool:
    """Simpel wachtwoordscherm; vereist st.secrets['app_password']."""
    if st.session_state.get("ingelogd"):
        return True

    st.title("🩺 Eliseau — Documenten")
    wachtwoord = st.text_input("Wachtwoord", type="password")
    if st.button("Inloggen"):
        juist = st.secrets.get("app_password", "")
        if juist and wachtwoord == juist:
            st.session_state["ingelogd"] = True
            st.rerun()
        else:
            st.error("Fout wachtwoord.")
    return False


if not check_wachtwoord():
    st.stop()

if LOGO.exists():
    st.logo(str(LOGO), size="large")
    st.markdown(
        f"""
        <style>
        [data-testid="stHeader"] {{ background: transparent; }}
        .block-container {{ background: transparent; padding-top: 0.2rem; }}

        /* --- Eliseau header banner --- */
        .eliseau-hero {{
            display: flex; align-items: center; gap: 16px;
            background: linear-gradient(135deg, {ACCENT} 0%, #1e4d4f 100%);
            border-radius: 14px;
            padding: 18px 24px;
            margin-bottom: 1.5rem;
            box-shadow: 0 8px 24px rgba(44, 109, 112, 0.25);
            animation: eliseau-fade-in 0.6s ease-out;
        }}
        .eliseau-hero img {{
            height: 48px; width: 48px; border-radius: 50%;
            background: #fff; padding: 6px; object-fit: contain;
            box-shadow: 0 2px 8px rgba(0,0,0,0.25);
        }}
        .eliseau-hero .eliseau-title {{ color: #fff; }}
        .eliseau-hero .eliseau-title h1 {{
            margin: 0; font-size: 1.5rem; font-weight: 600; letter-spacing: 0.02em;
        }}
        .eliseau-hero .eliseau-title p {{
            margin: 2px 0 0; font-size: 0.85rem; font-weight: 300; opacity: 0.85;
        }}
        @keyframes eliseau-fade-in {{
            from {{ opacity: 0; transform: translateY(-8px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        /* --- Subtiele interactie-effecten --- */
        div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button {{
            border-radius: 999px !important;
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }}
        div[data-testid="stButton"] button:hover, div[data-testid="stDownloadButton"] button:hover {{
            transform: translateY(-2px);
            box-shadow: 0 6px 16px rgba(44, 109, 112, 0.3);
        }}
        div[data-testid="stMetric"] {{
            background: #f3f7f7;
            border-left: 4px solid {ACCENT};
            border-radius: 8px;
            padding: 10px 14px;
        }}

        /* --- Invulvelden met meer eigen stijl --- */
        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input,
        div[data-testid="stTextArea"] textarea,
        div[data-testid="stDateInput"] input {{
            border: 1.5px solid var(--line, #d5dede) !important;
            border-radius: 10px !important;
            background: #fff !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        div[data-testid="stTextInput"] input:focus,
        div[data-testid="stNumberInput"] input:focus,
        div[data-testid="stTextArea"] textarea:focus,
        div[data-testid="stDateInput"] input:focus {{
            border-color: {ACCENT} !important;
            box-shadow: 0 0 0 3px rgba(44, 109, 112, 0.15) !important;
        }}
        div[data-baseweb="select"] > div {{
            border: 1.5px solid #d5dede !important;
            border-radius: 10px !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        div[data-baseweb="select"]:focus-within > div {{
            border-color: {ACCENT} !important;
            box-shadow: 0 0 0 3px rgba(44, 109, 112, 0.15) !important;
        }}
        label[data-testid="stWidgetLabel"] p {{
            font-weight: 600 !important;
            color: #1e4d4f !important;
            font-size: 0.85rem !important;
            letter-spacing: 0.01em;
        }}
        div[data-testid="stExpander"] {{
            border: 1px solid #d5dede !important;
            border-radius: 12px !important;
            overflow: hidden;
        }}
        div[data-testid="stExpander"] summary {{
            background: #f3f7f7;
        }}
        section[data-testid="stSidebar"] {{
            background: linear-gradient(180deg, #f4f8f8 0%, #e9f1f0 100%);
            border-right: 1px solid #d5dede;
        }}
        div[data-testid="stRadio"] label {{
            border-radius: 8px;
            padding: 2px 6px;
            transition: background 0.15s ease;
        }}
        div[data-testid="stRadio"] label:hover {{
            background: rgba(44, 109, 112, 0.08);
        }}
        </style>
        <div class="eliseau-hero">
            <img src="{logo_data_uri()}" alt="Eliseau logo" />
            <div class="eliseau-title">
                <h1>Eliseau — Documenten</h1>
                <p>Contracten &amp; facturen genereren</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.title("Eliseau — Documenten")


soort = st.sidebar.radio("Documenttype", ["Factuur", "Contract", "Contacten (freelance)"])
st.sidebar.markdown("---")
st.sidebar.caption("Eigen gegevens pas je bovenaan in `app.py` aan (adres, KBO, RIZIV, BIC…).")

vandaag = date.today()

if soort in ("Factuur", "Contract"):
    keuze = st.selectbox("Klant", list(KLANTEN_PRESET.keys()))
    preset = dict(KLANTEN_PRESET[keuze])

    with st.expander("Klantgegevens", expanded=(keuze == "Nieuwe klant…")):
        preset["naam"] = st.text_input("Naam / handelsnaam", preset["naam"])
        preset["contact"] = st.text_input("Contactpersoon", preset["contact"])
        preset["straat"] = st.text_input("Straat + nummer", preset["straat"])
        preset["postcode_gemeente"] = st.text_input("Postcode + gemeente", preset["postcode_gemeente"])
        preset["tel"] = st.text_input("Telefoon", preset["tel"])
        preset["email"] = st.text_input("E-mail", preset["email"])
        preset["kbo"] = st.text_input("KBO-nummer", preset["kbo"])

if soort == "Factuur":
    st.subheader("Factuurgegevens")
    p_uren = p_tarief = p_datum = None

    c1, c2 = st.columns(2)
    nummer = c1.text_input("Factuurnummer", volgend_factuurnummer(vandaag.year))
    fdatum = c2.date_input("Factuurdatum", vandaag)
    vervald = fdatum + timedelta(days=14)

    st.markdown("**Prestatielijnen**")
    n = st.number_input("Aantal lijnen", 1, 10, 1)
    lijnen = []
    for i in range(int(n)):
        a, b, c, d = st.columns([2, 4, 1.3, 1.5])
        datum = a.text_input(f"Datum {i+1}", p_datum or "", key=f"d{i}")
        oms = b.text_input(f"Omschrijving {i+1}", "Verpleegkundige prestaties (prikken / bloedafnames)", key=f"o{i}")
        uren = c.number_input(f"Uren {i+1}", 0.0, 24.0, float(p_uren or 0.0), 0.25, key=f"u{i}")
        tarief = d.number_input(f"Tarief {i+1}", 0.0, 500.0, float(p_tarief or 65.0), 1.0, key=f"t{i}")
        lijnen.append({"datum": datum, "omschrijving": oms, "uren": uren, "tarief": tarief})

    totaal = sum(r["uren"] * r["tarief"] for r in lijnen)
    st.metric("Totaal te betalen", euro(totaal))

    if st.button("Genereer factuur", type="primary"):
        html = bouw_factuur(nummer, fdatum.strftime("%d/%m/%Y"),
                            vervald.strftime("%d/%m/%Y"), ELISEAU, preset, lijnen,
                            f"Factuur {nummer}")
        map_ = KLANTEN / veilige_mapnaam(preset["naam"] or keuze)
        map_.mkdir(parents=True, exist_ok=True)
        bestand = map_ / f"Factuur-{nummer}.html"
        bestand.write_text(html, encoding="utf-8")
        fout = registreer_factuur(nummer, fdatum.strftime("%d/%m/%Y"),
                                  preset["naam"] or keuze, totaal, bestand, html)
        st.success(f"Opgeslagen: {bestand.relative_to(DATA)}")
        if fout:
            st.warning(f"Niet naar GitHub opgeslagen ({fout}). Nummer wordt enkel lokaal onthouden.")
        st.download_button("Download HTML (om te printen)", html, file_name=bestand.name, mime="text/html")
        st.components.v1.html(html, height=900, scrolling=True)

elif soort == "Contract":
    st.subheader("Contractgegevens")
    c1, c2 = st.columns(2)
    nummer = c1.text_input("Overeenkomstnummer", "OVK-" + volgend_nummer("Contract-OVK-", vandaag.year))
    cdatum = c2.date_input("Opmaakdatum", vandaag)
    voorwerp = st.text_area("Voorwerp (één prestatie per lijn)",
                            "Bloedafnames (prikken)\nInspuitingen (subcutaan / intramusculair)\nWondzorg")
    plaats = st.text_input("Plaats van uitvoering", preset["straat"])
    s1, s2 = st.columns(2)
    start = s1.date_input("Startdatum", vandaag)
    eind = s2.date_input("Einddatum", date(vandaag.year, 12, 31))
    dagen = st.text_input("Voorziene dagen/uren", "elke weekdag, in overleg")
    tarief = st.number_input("Uurtarief (€)", 0.0, 500.0, 65.0, 1.0)
    verplaatsing = st.text_input("Verplaatsingsvergoeding", "in overleg")

    if st.button("Genereer contract", type="primary"):
        html = bouw_contract(nummer, cdatum.strftime("%d/%m/%Y"), ELISEAU, preset, voorwerp,
                             plaats, start.strftime("%d/%m/%Y"), eind.strftime("%d/%m/%Y"),
                             dagen, tarief, verplaatsing)
        map_ = KLANTEN / veilige_mapnaam(preset["naam"] or keuze)
        map_.mkdir(parents=True, exist_ok=True)
        bestand = map_ / f"Contract-{nummer}.html"
        bestand.write_text(html, encoding="utf-8")
        st.success(f"Opgeslagen: {bestand.relative_to(DATA)}")
        st.download_button("Download HTML (om te printen)", html, file_name=bestand.name, mime="text/html")
        st.components.v1.html(html, height=1000, scrolling=True)

else:
    st.subheader("Contactenlijst — freelance acquisitie")
    st.caption("Beheer je contacten en genereer per contact een persoonlijke voorstelling + e-mail.")

    contacten = laad_contacten()
    bewerkt = st.data_editor(contacten, num_rows="dynamic", width="stretch", key="contacten_editor")
    if st.button("Contactenlijst opslaan"):
        bewaar_contacten(bewerkt)
        st.success(f"Opgeslagen: {CONTACTENLIJST.relative_to(DATA)}")

    st.markdown("---")
    st.markdown("**Voorstelling genereren voor een contact**")

    namen = [n for n in bewerkt["Naam"].tolist() if n]
    gekozen_naam = st.selectbox("Contact", ["(geen — algemeen)"] + namen)
    rij = bewerkt[bewerkt["Naam"] == gekozen_naam].iloc[0] if gekozen_naam in namen else None
    contact_naam = rij["Naam"] if rij is not None else ""
    contact_email = rij["Email"] if rij is not None else ""
    contact_org = rij["Organisatie"] if rij is not None else ""

    kent = st.checkbox("Ik ken deze organisatie al (persoonlijke zin toevoegen)")
    persoonlijk = ""
    if kent:
        band = st.radio("Hoe ken ik hen?", list(BANDEN), horizontal=True)
        periode = st.text_input("Regio, periode of afdeling (optioneel)",
                                placeholder="bv. Lokeren (omgeving) of 2019, geriatrie (stage/werk)")
        persoonlijk = persoonlijke_zin(contact_org, band, periode)
        persoonlijk = st.text_area("Persoonlijke zin (vrij aanpasbaar, of volledig zelf schrijven)",
                                   persoonlijk, height=90)

    if st.button("Genereer voorstelling", type="primary"):
        html = bouw_voorstelling(contact_naam, persoonlijk)
        bestand = ACQUISITIE / f"Voorstelling-{veilige_mapnaam(contact_naam or 'algemeen')}.html"
        ACQUISITIE.mkdir(parents=True, exist_ok=True)
        bestand.write_text(html, encoding="utf-8")
        st.success(f"Opgeslagen: {bestand.relative_to(DATA)}")
        st.download_button("Download", html, file_name=bestand.name, mime="text/html")

        mailtekst = mailtekst_voor(contact_naam, persoonlijk)
        st.markdown("**E-mailtekst (klaar om te kopiëren of te mailen)**")
        st.text_area("E-mailtekst", mailtekst, height=320)

        onderwerp = "Verpleegkundige beschikbaar voor opdrachten - Nathalie Delen"
        body = mailtekst.split("\n\n", 1)[-1] if mailtekst.startswith("Onderwerp:") else mailtekst
        mailto = f"mailto:{contact_email}?subject={quote(onderwerp)}&body={quote(body)}"
        st.link_button("✉️ Open e-mail in mailprogramma", mailto)
        st.caption(
            "📎 Bijlagen toevoegen kan niet automatisch via mailto. Doe dit handmatig in je mailprogramma: "
            "1) open het hierboven gedownloade HTML-bestand in de browser, 2) druk Ctrl+P → 'Opslaan als PDF', "
            "3) voeg die PDF toe als bijlage (en je CV als je die ook wil meesturen)."
        )
