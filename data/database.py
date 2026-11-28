"""Base de données SQLite d'Alia : historique des commandes et rendez-vous.

Correspond aux classes Commande, Historique et RendezVous du diagramme de classes.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

FICHIER_DB = Path(__file__).resolve().parent / "alia.db"


def connexion():
    con = sqlite3.connect(FICHIER_DB)
    con.row_factory = sqlite3.Row
    return con


def initialiser():
    with connexion() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS commandes (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            texte     TEXT NOT NULL,
            date      TEXT NOT NULL,
            outil     TEXT,
            statut    TEXT NOT NULL,     -- en_attente, executee, annulee, reponse, erreur
            reponse   TEXT,
            resultat  TEXT
        );
        CREATE TABLE IF NOT EXISTS rendezvous (
            id     INTEGER PRIMARY KEY AUTOINCREMENT,
            titre  TEXT NOT NULL,
            date   TEXT NOT NULL,
            lieu   TEXT
        );
        """)


# ---------- Commandes / Historique ----------
def ajouter_commande(texte, outil, statut, reponse="", resultat=""):
    with connexion() as con:
        cur = con.execute(
            "INSERT INTO commandes (texte, date, outil, statut, reponse, resultat) VALUES (?, ?, ?, ?, ?, ?)",
            (texte, datetime.now().isoformat(timespec="seconds"), outil, statut, reponse, resultat),
        )
        return cur.lastrowid


def maj_commande(id_commande, statut, resultat=""):
    with connexion() as con:
        con.execute("UPDATE commandes SET statut = ?, resultat = ? WHERE id = ?", (statut, resultat, id_commande))


def historique(limite=50):
    with connexion() as con:
        lignes = con.execute("SELECT * FROM commandes ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
        return [dict(l) for l in lignes]


def statistiques():
    aujourd_hui = datetime.now().date().isoformat()
    with connexion() as con:
        total = con.execute("SELECT COUNT(*) FROM commandes").fetchone()[0]
        jour = con.execute("SELECT COUNT(*) FROM commandes WHERE date LIKE ?", (aujourd_hui + "%",)).fetchone()[0]
        actions = con.execute("SELECT COUNT(*) FROM commandes WHERE statut = 'executee'").fetchone()[0]
    return {"total": total, "aujourdhui": jour, "actions_executees": actions}


# ---------- Rendez-vous ----------
def ajouter_rdv(titre, date, lieu=""):
    with connexion() as con:
        cur = con.execute("INSERT INTO rendezvous (titre, date, lieu) VALUES (?, ?, ?)", (titre, date, lieu))
        return cur.lastrowid


def lister_rdv():
    with connexion() as con:
        return [dict(l) for l in con.execute("SELECT * FROM rendezvous ORDER BY date").fetchall()]
