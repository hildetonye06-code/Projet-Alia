"""Lecture et écriture des paramètres d'Alia (fichier config.json)."""
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
FICHIER_CONFIG = RACINE / "config.json"


def charger():
    with open(FICHIER_CONFIG, encoding="utf-8") as f:
        return json.load(f)


def enregistrer(config):
    with open(FICHIER_CONFIG, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def dossier_travail(config):
    """Renvoie le dossier où Alia a le droit de travailler (créé s'il n'existe pas)."""
    dossier = Path(config["dossier_travail"]).expanduser()
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


# ---------- Secrets (mot de passe Gmail) : data/secret.json, jamais sur GitHub ----------
FICHIER_SECRET = RACINE / "data" / "secret.json"


def secret(cle, defaut=""):
    try:
        with open(FICHIER_SECRET, encoding="utf-8") as f:
            return json.load(f).get(cle, defaut)
    except (OSError, ValueError):
        return defaut


def enregistrer_secret(cle, valeur):
    donnees = {}
    try:
        with open(FICHIER_SECRET, encoding="utf-8") as f:
            donnees = json.load(f)
    except (OSError, ValueError):
        pass
    donnees[cle] = valeur
    with open(FICHIER_SECRET, "w", encoding="utf-8") as f:
        json.dump(donnees, f)
