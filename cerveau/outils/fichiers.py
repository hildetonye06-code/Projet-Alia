"""OutilFichiers : créer, ouvrir, renommer, enregistrer, lister et rechercher des dossiers et fichiers."""
import os
import subprocess
import sys
from pathlib import Path

from .base import Outil
from .recherche import prechauffer, racines, trouver


def _afficher(chemin: Path):
    """Ouvre le chemin avec l'application par défaut (Explorateur, Word, Bloc-notes…)."""
    if sys.platform.startswith("win"):
        os.startfile(str(chemin))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(chemin)])
    else:
        subprocess.Popen(["xdg-open", str(chemin)])


class OutilFichiers(Outil):
    nom = "fichiers"

    def __init__(self, dossier_racine: Path):
        self.dossier_racine = dossier_racine          # où Alia crée les nouveaux dossiers/fichiers
        self.dossiers = racines(dossier_racine)       # où Alia cherche (dossier autorisé, Bureau, Documents…)
        prechauffer(self.dossiers)                    # l'index des fichiers se construit dès le démarrage

    def actions(self):
        return {
            "creer_dossier": self.creer_dossier,
            "creer_fichier": self.creer_fichier,
            "ouvrir": self.ouvrir,
            "renommer": self.renommer,
            "lister_fichiers": self.lister_fichiers,
            "rechercher": self.rechercher,
        }

    def _introuvable(self, nom):
        return (f"Je n'ai trouvé aucun dossier ou fichier nommé « {nom} » sur le Bureau, "
                "dans Documents, Téléchargements ou le dossier autorisé.")

    def creer_dossier(self, nom):
        chemin = self.dossier_racine / Path(nom).name
        chemin.mkdir(exist_ok=True)
        return f"Dossier créé : {chemin.name} (dans {self.dossier_racine.name})"

    def creer_fichier(self, nom, contenu=""):
        """Crée (ou enregistre) un fichier texte dans le dossier autorisé."""
        nom = Path(nom).name
        if not Path(nom).suffix:
            nom += ".txt"
        chemin = self.dossier_racine / nom
        chemin.write_text(contenu or "", encoding="utf-8")
        return f"Fichier enregistré : {chemin.name} (dans {self.dossier_racine.name})"

    def ouvrir(self, nom="", type=None):
        if not nom:
            cible = self.dossier_racine
        else:
            cible = trouver(nom, self.dossiers, type) if type else trouver(nom, self.dossiers)
            if cible is None and type:
                cible = trouver(nom, self.dossiers)
            if cible is None:
                return self._introuvable(nom)
        _afficher(cible)
        return f"Ouvert à l'écran : {cible.name}"

    def renommer(self, ancien, nouveau):
        cible = trouver(ancien, self.dossiers)
        if cible is None:
            return self._introuvable(ancien)
        nouveau = Path(nouveau).name.strip()
        if cible.is_file() and not Path(nouveau).suffix:
            nouveau += cible.suffix                    # on garde l'extension (.docx, .pdf…)
        dest = cible.with_name(nouveau)
        if dest.exists():
            return f"« {nouveau} » existe déjà, je ne l'écrase pas."
        try:
            cible.rename(dest)
        except PermissionError:
            return f"Impossible de renommer « {cible.name} » : il est peut-être ouvert. Fermez-le et réessayez."
        return f"Renommé : {cible.name} → {dest.name}"

    def lister_fichiers(self, nom=""):
        dossier = trouver(nom, self.dossiers, "dossier") if nom else self.dossier_racine
        if dossier is None:
            return self._introuvable(nom)
        elements = sorted(p.name for p in dossier.iterdir())
        return f"Dans {dossier.name} : " + (", ".join(elements[:30]) if elements else "(vide)")

    def rechercher(self, nom):
        cible = trouver(nom, self.dossiers)
        return f"Trouvé : {cible}" if cible else self._introuvable(nom)
