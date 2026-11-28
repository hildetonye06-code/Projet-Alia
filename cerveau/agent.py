"""AgentAlia : le chef d'orchestre.

Il envoie la demande au LLM, lit l'action en JSON, demande une confirmation
si l'action est sensible, puis appelle le bon outil. Chaque commande est
enregistrée dans l'historique (SQLite).
"""
from data import database, parametres

from .llm import ModeleLLM
from .outils.agenda import OutilAgenda
from .outils.fichiers import OutilFichiers
from .outils.mail import OutilMail
from .prompts import PROMPT_SYSTEME


class AgentAlia:
    def __init__(self):
        self.conversation = [{"role": "system", "content": PROMPT_SYSTEME}]
        self.en_attente = {}          # id_commande -> (outil, action, parametres)
        self.recharger()

    def recharger(self):
        """(Re)construit le LLM et les outils à partir des paramètres."""
        self.config = parametres.charger()
        self.llm = ModeleLLM(self.config["modele"])
        dossier = parametres.dossier_travail(self.config)
        tous = [OutilFichiers(dossier), OutilMail(dossier, self.config.get("email_expediteur", "")), OutilAgenda()]
        actifs = self.config.get("outils_actifs", {})
        self.outils = [o for o in tous if actifs.get(o.nom, True)]

    def choisir_outil(self, action):
        for outil in self.outils:
            if action in outil.actions():
                return outil
        return None

    def traiter_commande(self, texte):
        self.conversation.append({"role": "user", "content": texte})
        try:
            decision, brut = self.llm.generer(self.conversation)
        except Exception as e:
            id_c = database.ajouter_commande(texte, None, "erreur", resultat=str(e))
            return {"id": id_c, "statut": "erreur", "message": "Je n'arrive pas à joindre le modèle. Ollama est-il lancé ?"}
        self.conversation.append({"role": "assistant", "content": brut})

        action = decision.get("outil", "aucun")
        params = decision.get("parametres") or {}
        message = decision.get("message", "")
        outil = self.choisir_outil(action)

        if outil is None:
            id_c = database.ajouter_commande(texte, None, "reponse", reponse=message)
            return {"id": id_c, "statut": "reponse", "message": message}

        if action in outil.actions_sensibles():
            id_c = database.ajouter_commande(texte, action, "en_attente", reponse=message)
            self.en_attente[id_c] = (outil, action, params)
            return {"id": id_c, "statut": "en_attente", "message": message,
                    "action": action, "parametres": params}

        return self._executer(texte, outil, action, params, message)

    def confirmer(self, id_commande, accepte):
        if id_commande not in self.en_attente:
            return {"id": id_commande, "statut": "erreur", "message": "Cette action n'est plus en attente."}
        outil, action, params = self.en_attente.pop(id_commande)
        if not accepte:
            database.maj_commande(id_commande, "annulee", "Annulée par l'utilisateur")
            return {"id": id_commande, "statut": "annulee", "message": "D'accord, j'ai annulé."}
        try:
            resultat = outil.executer(action, **params)
            database.maj_commande(id_commande, "executee", resultat)
            return {"id": id_commande, "statut": "executee", "message": resultat, "action": action}
        except Exception as e:
            database.maj_commande(id_commande, "erreur", str(e))
            return {"id": id_commande, "statut": "erreur", "message": f"Erreur : {e}"}

    def _executer(self, texte, outil, action, params, message):
        try:
            resultat = outil.executer(action, **params)
            id_c = database.ajouter_commande(texte, action, "executee", message, resultat)
            return {"id": id_c, "statut": "executee", "message": message, "resultat": resultat, "action": action}
        except Exception as e:
            id_c = database.ajouter_commande(texte, action, "erreur", message, str(e))
            return {"id": id_c, "statut": "erreur", "message": "Je n'ai pas compris tous les détails, peux-tu reformuler ?"}
