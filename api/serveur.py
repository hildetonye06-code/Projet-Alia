"""Serveur local (FastAPI) : fait le lien entre le cerveau d'Alia et l'interface."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cerveau.agent import AgentAlia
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


@app.post("/api/commande")
def commande(demande: Demande):
    return agent.traiter_commande(demande.texte)


@app.post("/api/confirmer")
def confirmer(c: Confirmation):
    return agent.confirmer(c.id, c.accepte)


@app.get("/api/historique")
def historique():
    return database.historique()


@app.get("/api/rdv")
def rdv():
    return database.lister_rdv()


@app.get("/api/parametres")
def lire_parametres():
    return parametres.charger()


@app.put("/api/parametres")
def modifier_parametres(nouveaux: dict):
    config = parametres.charger()
    config.update(nouveaux)
    parametres.enregistrer(config)
    agent.recharger()
    return config


# Le tableau de bord (fichiers HTML/CSS/JS) est servi à l'adresse "/"
DOSSIER_DASHBOARD = Path(__file__).resolve().parent.parent / "interface" / "dashboard"
app.mount("/", StaticFiles(directory=DOSSIER_DASHBOARD, html=True), name="dashboard")
