"""Classe abstraite Outil : le modèle commun à tous les outils d'Alia."""
from abc import ABC, abstractmethod


class Outil(ABC):
    nom = "outil"

    @abstractmethod
    def actions(self):
        """Renvoie un dictionnaire {nom_action: fonction} que l'agent peut appeler."""

    def actions_sensibles(self):
        """Noms des actions qui demandent une confirmation de l'utilisateur."""
        return set()

    def executer(self, action, **parametres):
        return self.actions()[action](**parametres)
