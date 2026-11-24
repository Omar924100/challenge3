import os
import sqlite3
import urllib.request
from flask import Flask, request, session, render_template_string, redirect

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'flotte.db')

app = Flask(__name__)
app.secret_key = 'flotte-track-secret-key'

BASE = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>FlotteTrack — Carthage Logistics</title>
<link rel="stylesheet" href="/static/style.css"></head><body>
<div class="card wide"><h1>FlotteTrack</h1>
<p class="muted">Suivi de flotte — Carthage Logistics
{% if session.get('user') %} | connecte : <code>{{ session['user'] }}</code> ({{ session['role'] }})
(<a href="/logout">deconnexion</a>){% else %} | <a href="/login">connexion</a>{% endif %}</p>
{{ body|safe }}
</div></body></html>"""


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if os.path.exists(DB):
        return
    con = db()
    con.executescript("""
    CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, role TEXT);
    CREATE TABLE records (id INTEGER PRIMARY KEY, title TEXT, vehicle TEXT, driver_id INTEGER,
                          body TEXT, owner TEXT, private INTEGER DEFAULT 0);
    CREATE TABLE drivers (id INTEGER PRIMARY KEY, name TEXT, vehicle TEXT);
    CREATE TABLE notes (id INTEGER PRIMARY KEY, driver_id INTEGER, note TEXT, author TEXT);
    """)
    users = [
        ('dispatcher', 'Dispatcher2026', 'dispatcher'),
        ('svc-monitor', 'track123', 'monitor'),
        ('fleet-admin', 'Kx7!vP2#zQ9wRt4Lm8Ns', 'admin'),
    ]
    con.executemany('INSERT INTO users (username, password, role) VALUES (?,?,?)', users)
    records = [
        (1, 'Livraison Ariana — colis e-commerce', 'FL-208', 12, 'Livraison standard, aucune anomalie.', 'dispatcher', 0),
        (2, 'Livraison Sfax — palettes alimentaires', 'FL-311', 18, 'Livraison standard.', 'dispatcher', 0),
        (3, 'Retour Ben Arous — invendus', 'FL-115', 21, 'Retour logistique standard.', 'dispatcher', 0),
        (4, 'Livraison Sousse — mobilier', 'FL-407', 25, 'Livraison standard.', 'dispatcher', 0),
        (5, 'Litige client La Marsa', 'FL-233', 27, 'Colis endommage, remplacement prevu.', 'dispatcher', 0),
        (6, 'Livraison Nabeul — produits frais', 'FL-502', 30, 'Livraison sous temperature OK.', 'dispatcher', 0),
        (7, 'AUDIT 2026 — inspection des liaisons internes', 'FL-000', 42,
         "Note interne (equipe infrastructure) : la passerelle metadata sert les donnees de flotte "
         "en interne uniquement. Endpoint : http://metadata:5000/health (reseau interne, aucune "
         "authentification prevue a ce stade).", 'fleet-admin', 1),
        (8, 'Formation nouveaux chauffeurs', 'FL-099', 33, 'Session de formation OK.', 'dispatcher', 0),
        (9, 'Entretien vehicule FL-208', 'FL-208', 12, 'Vidange + pneus.', 'dispatcher', 0),
        (10, 'Livraison Gabes — materiaux', 'FL-620', 36, 'Livraison standard.', 'dispatcher', 0),
    ]
    con.executemany('INSERT INTO records (id, title, vehicle, driver_id, body, owner, private) VALUES (?,?,?,?,?,?,?)', records)
    drivers = [(i, f'Chauffeur #{i:03d}', f'FL-{100 + i}') for i in range(1, 49)]
    drivers[41] = (42, 'Nizar Ben Salah', 'FL-142')
    con.executemany('INSERT INTO drivers (id, name, vehicle) VALUES (?,?,?)', drivers)
    notes = [(i, f'RAS — journal de bord #{i:03d}.', 'system') for i in range(1, 49)]
    con.executemany('INSERT INTO notes (driver_id, note, author) VALUES (?,?,?)', notes)
    con.execute("UPDATE notes SET note = 'Passerelle metadata interne : http://metadata:5000/health — "
                "la cle flotte y est exposee. Ne pas diffuser hors infra.', author = 'infra-ops' WHERE driver_id = 42")
    con.commit()
    con.close()


LOGIN = """{% if error %}<p class="alert">{{ error }}</p>{% endif %}
<form method="post" action="/login">
<label>Identifiant <input name="u" required autofocus></label>
<label>Mot de passe <input name="p" type="password" required></label>
<button>Se connecter</button></form>
<p class="muted">Compte de demonstration : <code>dispatcher</code> / <code>Dispatcher2026</code></p>"""

RECORDS = """<h2>Fiches de suivi</h2>
<p class="muted">Les fiches privees (audit, inspection) requierent le role suivi (monitor).</p>
<table><tr><th>#</th><th>Titre</th><th>Vehicule</th><th>Chauffeur</th></tr>
{% for r in rows %}<tr><td>{{ r['id'] }}</td><td><a href="/record/{{ r['id'] }}">{{ r['title'] }}</a></td>
<td>{{ r['vehicle'] }}</td><td>#{{ r['driver_id'] }}</td></tr>{% endfor %}</table>
<p class="muted">Notes de bord des chauffeurs : <code>/api/driver/&lt;id&gt;/notes</code> (personnel de suivi).</p>"""

RECORD = """<h2>{{ r['title'] }}</h2>
<p class="muted">Vehicule {{ r['vehicle'] }} — chauffeur #{{ r['driver_id'] }} — proprietaire {{ r['owner'] }}</p>
<p>{{ r['body'] }}</p>
<p><a href="/records">retour</a></p>"""

NOTES_ERR = '{"error": "%s"}'

IMPORT = """{% if result is not none %}<h2>Resultat</h2><pre>{{ result }}</pre>{% endif %}
<h2>Outil d'integration — importer une source externe</h2>
<p class="muted">L'application interroge l'URL fournie et affiche la reponse.</p>
<form method="post" action="/tools/import">
<label>URL <input name="url" placeholder="https://exemple.com/data.json" required></label>
<button>Importer</button></form>"""


@app.route('/')
def home():
    if not session.get('user'):
        return render_template_string(BASE, body=LOGIN)
    con = db()
    rows = con.execute('SELECT id, title, vehicle, driver_id FROM records ORDER BY id').fetchall()
    return render_template_string(BASE, body=render_template_string(RECORDS, rows=rows))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = request.form.get('u', '').strip()
        p = request.form.get('p', '')
        row = db().execute('SELECT * FROM users WHERE username = ? AND password = ?', (u, p)).fetchone()
        if row:
            session['user'] = row['username']
            session['role'] = row['role']
            return redirect('/')
        # Aucun verrouillage ni temporisation : le brute force n'est pas freine.
        return render_template_string(BASE, body=render_template_string(LOGIN, error='Identifiants invalides.'))
    return render_template_string(BASE, body=LOGIN)


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


@app.route('/record/<int:rid>')
def record(rid):
    if not session.get('user'):
        return redirect('/login')
    r = db().execute('SELECT * FROM records WHERE id = ?', (rid,)).fetchone()
    if not r:
        return render_template_string(BASE, body=render_template_string('<p class="alert">Fiche introuvable.</p>'))
    # Les fiches privees sont filtrees par ROLE, pas par propriete : le compte
    # de service "monitor" voit tout, un dispatcher ne voit rien de prive.
    if r['private'] and session['role'] != 'monitor':
        return render_template_string(BASE, body=render_template_string('<p class="alert">Fiche privee : role suivi (monitor) requis.</p>'))
    return render_template_string(BASE, body=render_template_string(RECORD, r=r))


@app.route('/api/driver/<int:did>/notes')
def driver_notes(did):
    if not session.get('user'):
        return '{"error": "authentification requise"}'
    if session['role'] != 'monitor':
        return '{"error": "role suivi (monitor) requis"}', 403
    # VULNERABILITE (IDOR) : le controle s'arrete au role. Aucune verification
    # que le chauffeur est rattache au compte qui demande : le monitor lit
    # les notes de TOUS les chauffeurs, meme non rattaches a son perimetre.
    rows = db().execute('SELECT driver_id, note, author FROM notes WHERE driver_id = ?', (did,)).fetchall()
    out = [{'driver_id': r['driver_id'], 'note': r['note'], 'author': r['author']} for r in rows]
    return {'driver_id': did, 'notes': out}


@app.route('/tools/import', methods=['GET', 'POST'])
def tools_import():
    if not session.get('user'):
        return redirect('/login')
    result = None
    if request.method == 'POST':
        url = request.form.get('url', '').strip()
        # VULNERABILITE (SSRF) : aucune restriction sur la cible — les hotes
        # internes du reseau Docker sont joignables depuis l'application.
        if not url.startswith(('http://', 'https://')):
            result = "Erreur : URL invalide."
        else:
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    result = resp.read(4096).decode(errors='replace')
            except Exception as e:
                result = f"Erreur : {e}"
    return render_template_string(BASE, body=render_template_string(IMPORT, result=result))


if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000)
