"""ModeleLLM : le cerveau qui comprend et génère (via Ollama, en local)."""
import json

import threading

import ollama

GARDER = "60m"                                   # le modèle reste chargé en mémoire 1 h
RAPIDE = {"num_ctx": 2048, "num_predict": 220, "temperature": 0.3}   # réponses courtes = plus rapides


class ModeleLLM:
    def __init__(self, nom_modele="llama3.2"):
        self.nom_modele = nom_modele

    def prechauffer(self):
        """Charge le modèle en mémoire en arrière-plan, pour que la 1re réponse soit rapide."""
        def travail():
            try:
                ollama.generate(model=self.nom_modele, prompt="Bonjour", keep_alive=GARDER, options={"num_predict": 1})
            except Exception:
                pass
        threading.Thread(target=travail, daemon=True).start()

    def est_disponible(self):
        try:
            ollama.list()
            return True
        except Exception:
            return False

    def generer(self, messages):
        """Envoie la conversation au LLM et renvoie (action en dict, texte brut)."""
        reponse = ollama.chat(model=self.nom_modele, messages=messages, format="json", keep_alive=GARDER, options=RAPIDE)
        brut = reponse["message"]["content"]
        try:
            return json.loads(brut), brut
        except json.JSONDecodeError:
            return {"outil": "aucun", "parametres": {}, "message": brut}, brut

    def resumer(self, texte):
        """Résume un texte en français (texte libre, pas de JSON)."""
        consigne = ("Résume ce document en français, en 3 à 5 phrases claires, "
                    "en gardant les idées et les chiffres importants. Ne fais pas d'introduction.\n\n" + texte)
        reponse = ollama.chat(model=self.nom_modele, messages=[{"role": "user", "content": consigne}],
                              keep_alive=GARDER, options={**RAPIDE, "num_predict": 300})
        return reponse["message"]["content"].strip()

    def rediger_mail(self, destinataire, demande):
        """Rédige un mail (objet + texte) à partir de la demande de l'utilisateur."""
        consigne = (f"Rédige un mail court, poli et en français pour « {destinataire} ». "
                    f"Demande de l'utilisateur : « {demande} ». Signe « Hilde ». "
                    'Réponds UNIQUEMENT en JSON : {"objet": "...", "texte": "..."}')
        try:
            r = ollama.chat(model=self.nom_modele, messages=[{"role": "user", "content": consigne}], format="json",
                            keep_alive=GARDER, options=RAPIDE)
            d = json.loads(r["message"]["content"])
            return d.get("objet") or "Message", d.get("texte") or demande
        except Exception:
            return "Message", demande


    def ecrire_texte(self, demande):
        """Rédige un texte (message, paragraphe, lettre…) demandé par l'utilisateur."""
        consigne = ("Tu es Alia, assistante de bureau. Rédige en français le texte demandé, prêt à l'emploi, "
                    "sans introduction ni commentaire. Demande : " + demande)
        r = ollama.chat(model=self.nom_modele, messages=[{"role": "user", "content": consigne}],
                        keep_alive=GARDER, options={**RAPIDE, "num_predict": 350})
        return r["message"]["content"].strip()

    def modifier_texte(self, texte, consigne_modif):
        """Modifie le dernier texte rédigé selon la consigne (« plus court », « ajoute… »)."""
        consigne = ("Voici un texte :\n\n" + texte + "\n\nModifie-le selon cette consigne : « " + consigne_modif +
                    " ». Renvoie UNIQUEMENT le nouveau texte complet, en français, sans commentaire.")
        r = ollama.chat(model=self.nom_modele, messages=[{"role": "user", "content": consigne}],
                        keep_alive=GARDER, options={**RAPIDE, "num_predict": 400})
        return r["message"]["content"].strip()
