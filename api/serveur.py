"""Serveur local (FastAPI) : fait le lien entre le cerveau d'Alia et l'interface."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cerveau.agent import AgentAlia
from api.etat import demarrage
from data import database, parametres

database.initialiser()
agent = AgentAlia()
app = FastAPI(title="Alia")


class Demande(BaseModel):
    texte: str


class Confirmation(BaseModel):
    id: int
    accepte: bool


@app.get("/api/statut")
def statut():
    return {"llm_disponible": agent.llm.est_disponible(), "modele": agent.config["modele"],
            "outils": [o.nom for o in agent.outils], **database.statistiques()}


@app.post("/api/demarrer")
def demarrer():
    """Appelé par le bouton « Commencer » : fait apparaître l'orbe."""
    deja = demarrage.is_set()
    demarrage.set()
    return {"orbe": "deja_lancee" if deja else "lancee"}


@app.post("/api/commande")
def commande(demande: Demande):
    return agent.traiter_commande(demande.texte)


@app.post("/api/confirmer")
def confirmer(c: Confirmation):
    return agent.confirmer(c.id, c.accepte)


@app.get("/api/derniere")
def derniere():
    """Dernière commande : l'icône flottante l'utilise pour savoir où aller."""
    h = database.historique(1)
    return h[0] if h else {}


@app.get("/api/historique")
def historique():
    return database.historique()


@app.get("/api/rdv")
def rdv():
    return database.lister_rdv()


@app.get("/api/parametres")
def lire_parametres():
    config = parametres.charger()
    config["mot_de_passe_defini"] = bool(parametres.secret("mot_de_passe_mail"))
    return config


class Secret(BaseModel):
    mot_de_passe: str


@app.put("/api/secret")
def modifier_secret(s: Secret):
    """Mot de passe d'application Gmail : stocké dans data/secret.json, jamais renvoyé."""
    parametres.enregistrer_secret("mot_de_passe_mail", s.mot_de_passe.replace(" ", ""))
    agent.recharger()
    return {"ok": True}


@app.put("/api/parametres")
def modifier_parametres(nouveaux: dict):
    config = parametres.charger()
    nouveaux.pop("mot_de_passe_defini", None)
    config.update(nouveaux)
    parametres.enregistrer(config)
    agent.recharger()
    return config


# Le tableau de bord (fichiers HTML/CSS/JS) est servi à l'adresse "/"
DOSSIER_DASHBOARD = Path(__file__).resolve().parent.parent / "interface" / "dashboard"
app.mount("/", StaticFiles(directory=DOSSIER_DASHBOARD, html=True), name="dashboard")
