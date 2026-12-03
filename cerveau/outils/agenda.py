"""OutilAgenda : gère les rendez-vous (enregistrés dans SQLite)."""
from data import database

from .base import Outil


class OutilAgenda(Outil):
    nom = "agenda"

    def actions(self):
        return {"ajouter_rdv": self.ajouter_rdv, "lister_rdv": self.lister_rdv}

    def actions_sensibles(self):
        return {"ajouter_rdv"}

    def ajouter_rdv(self, titre, date, lieu=""):
        database.ajouter_rdv(titre, date, lieu)
        return f"Rendez-vous ajouté : {titre} le {date}"

    def lister_rdv(self):
        rdvs = database.lister_rdv()
        if not rdvs:
            return "Aucun rendez-vous."
        return "Rendez-vous : " + " ; ".join(f"{r['titre']} ({r['date']})" for r in rdvs)
