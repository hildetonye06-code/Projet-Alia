"""AgentAlia : le chef d'orchestre.

1. Les ordres clairs (ouvrir, créer, renommer, résumer, mail…) sont reconnus directement
   par des règles : c'est rapide et fiable.
2. Le reste est confié au LLM, qui renvoie une action en JSON (ou une simple réponse).
3. Les actions sensibles (envoyer un mail, ajouter un rendez-vous) attendent la confirmation.
Chaque commande est enregistrée dans l'historique (SQLite).
"""
import re

from data import database, parametres

from .llm import ModeleLLM
from .outils.agenda import OutilAgenda
from .outils.documents import OutilDocuments
from .outils.fichiers import OutilFichiers
from .outils.mail import OutilMail
from .prompts import PROMPT_SYSTEME

DEBUT = r"(?i)^(?:alia[ ,]+)?(?:s'il te pla[iî]t[ ,]+|stp[ ,]+)?(?:est-ce que tu peux |peux-tu |pourrais-tu |tu peux |je veux que tu |j'aimerais que tu )?"
ARTICLE = r"(?:le |la |les |l'|mon |ma |mes |un |une |du |de la )?"


CORRECTIONS = [                         # erreurs fréquentes de la reconnaissance vocale
    (r"^(?:bonjour|bonsoir|salut|coucou|hello|hey)(?:\s+(?:alia|alya|allia|aliya))?[ ,.!]+(?=\S)", ""),
    (r"^(?:alia|alya|allia|alliah|a lia|halia|aliya)[ ,.!]+", ""),
    (r"\bouvert(?:e|es)?\b(?= (?:le|la|les|l'|mon|ma|mes|moi|dossier|fichier))", "ouvre"),
    (r"\bouvrez\b|\bouvrir\b|\bouvres\b|\bouvre-moi\b", "ouvre"),
    (r"\bcréé(?:e|s)?\b|\bcréez\b|\bcréer\b|\bcrées\b", "crée"),
    (r"\brenommez\b|\brenommer\b|\bre nomme\b|\bre-nomme\b", "renomme"),
    (r"^(?:résumez|résumer|resume)\b", "résume"),
    (r"\bécrivez\b|\bécrire\b|\becris\b", "écris"),
    (r"\benvoyez\b|\benvoyer\b", "envoie"),
    (r"\bdossiers?\b|\bd'ossier\b|\bdocier\b", "dossier"),
    (r"\bfichiers\b|\bfiché\b|\bfichier\b", "fichier"),
    (r"\bmèl\b|\bmel\b|\bmaille?\b|\bmail\b", "mail"),
]


def corriger_transcription(texte):
    t = texte.strip()
    for motif, remplacement in CORRECTIONS:
        t = re.sub(motif, remplacement, t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()


def nettoyer(n):
    return n.strip(" «»\"'.,!?").strip()


class AgentAlia:
    def __init__(self):
        self.conversation = [{"role": "system", "content": PROMPT_SYSTEME}]
        self.en_attente = {}          # id_commande -> (outil, action, parametres)
        self.dernier_texte = ""       # dernier texte rédigé (pour « modifie-le », « enregistre-le »)
        self.recharger()

    def recharger(self):
        """(Re)construit le LLM et les outils à partir des paramètres."""
        self.config = parametres.charger()
        self.llm = ModeleLLM(self.config.get("modele", "llama3.2"))
        self.llm.prechauffer()
        dossier = parametres.dossier_travail(self.config)
        self.documents = OutilDocuments(dossier, self.llm)
        tous = [OutilFichiers(dossier), self.documents,
                OutilMail(dossier, self.config.get("email_expediteur", ""), self.config.get("contacts", {})),
                OutilAgenda()]
        actifs = self.config.get("outils_actifs", {})
        self.outils = [o for o in tous if actifs.get(o.nom, True)]

    def choisir_outil(self, action):
        for outil in self.outils:
            if action in outil.actions():
                return outil
        return None

    # ------------------------------------------------------------------ règles
    def regles_simples(self, texte):
        t = corriger_transcription(texte).rstrip(".!?").strip()

        # Écrire / envoyer un mail : « écris un mail à mon prof pour lui envoyer le rapport »
        m = re.match(DEBUT + r"(?:écris|ecris|écrire|envoie|envoyer|rédige|rediger|rédiger)(?:-lui)?\s+" + ARTICLE +
                     r"(?:mail|e-mail|email|courriel|message)\s+(?:à|a|pour)\s+(.+?)(?:\s+(?:pour|pour lui|qui dit|en disant|afin de|lui disant|disant)\s+(.+))?$", t)
        if m:
            piece = ""
            # « … avec le fichier Rapport en pièce jointe », « … et joins le dossier Projet », « … en joignant … »
            pj = re.search(r"(?i)(?:,?\s*(?:avec|et joins|et joint|en joignant|joins-y|et ajoute)\s+" + ARTICLE +
                           r"(?:fichier|dossier|document)?\s*(.+?)(?:\s+en (?:pièce|piece)s? jointes?)?|"
                           r",?\s*en (?:pièce|piece) jointe\s*:?\s*" + ARTICLE + r"(?:fichier|dossier|document)?\s*(.+))$", t)
            if pj:
                piece = nettoyer(pj.group(1) or pj.group(2) or "")
                t = t[:pj.start()].strip()
                m = re.match(DEBUT + r"(?:écris|ecris|écrire|envoie|envoyer|rédige|rediger|rédiger)(?:-lui)?\s+" + ARTICLE +
                             r"(?:mail|e-mail|email|courriel|message)\s+(?:à|a|pour)\s+(.+?)(?:\s+(?:pour|pour lui|qui dit|en disant|afin de|lui disant|disant)\s+(.+))?$", t)
            dest = nettoyer(m.group(1))
            demande = (m.group(2) or t) + (f" (la pièce jointe « {piece} » est ajoutée au mail)" if piece else "")
            objet, corps = self.llm.rediger_mail(dest, demande)
            params = {"destinataire": dest, "objet": objet, "texte": corps}
            if piece:
                params["piece_jointe"] = piece
            return {"outil": "rediger_mail", "parametres": params,
                    "message": f"Voici le mail pour {dest}" + (f", avec « {piece} » en pièce jointe" if piece else "") + ". Je l'envoie ?"}

        # Enregistrer le dernier résumé ou texte : « enregistre le texte dans un fichier lettre »
        m = re.match(DEBUT + r"(?:enregistre|sauvegarde|sauve|garde|mets)(?:-le|-la)?\s+(?:le |ce |la |cette )?(résumé|texte|message|lettre)?(?:\s+dans\s+" + ARTICLE + r"(?:fichier\s+|document\s+)?(.+))?$", t)
        if m and (m.group(1) or m.group(2)):
            quoi = (m.group(1) or "texte").lower()
            contenu = self.documents.dernier_resume if quoi == "résumé" else (self.dernier_texte or self.documents.dernier_resume)
            nom = nettoyer(m.group(2) or quoi)
            return {"outil": "creer_fichier", "parametres": {"nom": nom, "contenu": contenu},
                    "message": f"J'enregistre le {quoi} dans « {nom} »."}

        # Créer un fichier : « crée un fichier notes avec acheter du pain »
        m = re.match(DEBUT + r"(?:crée|créer|cree|creer|crées|fais|ajoute|enregistre)\s+(?:un |le )?(?:nouveau )?(?:fichier|document|note)\s+(?:nommé |appelé )?(.+?)(?:\s+(?:avec|contenant|qui contient|où tu écris|et écris)\s+(.+))?$", t)
        if m and nettoyer(m.group(1)):
            nom = nettoyer(m.group(1))
            return {"outil": "creer_fichier", "parametres": {"nom": nom, "contenu": (m.group(2) or "").strip()},
                    "message": f"Je crée le fichier « {nom} »."}

        # Créer un dossier
        m = re.match(DEBUT + r"(?:crée|créer|cree|creer|crées|fais|ajoute)\s+(?:un |le )?(?:nouveau )?dossier\s+(?:nommé |appelé )?(.+)$", t)
        if m and nettoyer(m.group(1)):
            nom = nettoyer(m.group(1))
            return {"outil": "creer_dossier", "parametres": {"nom": nom}, "message": f"Je crée le dossier « {nom} »."}

        # Renommer : « renomme le dossier Cours en Cours 2026 »
        m = re.match(DEBUT + r"(?:renomme|renommer|renommes|change le nom d[eu'])\s*" + ARTICLE +
                     r"(?:dossier|fichier|document)?\s*(.+?)\s+(?:en|par|comme)\s+(.+)$", t)
        if m and nettoyer(m.group(1)) and nettoyer(m.group(2)):
            a, b = nettoyer(m.group(1)), nettoyer(m.group(2))
            return {"outil": "renommer", "parametres": {"ancien": a, "nouveau": b}, "message": f"Je renomme « {a} » en « {b} »."}

        # Résumer un document
        m = re.match(DEBUT + r"(?:résume|résumer|resume|resumer|fais(?:-moi)? un résumé d[eu']|donne(?:-moi)? un résumé d[eu'])\s*(?:-moi\s+)?" +
                     ARTICLE + r"(?:fichier|document|texte|pdf)?\s*(.+)$", t)
        if m and nettoyer(m.group(1)):
            nom = nettoyer(m.group(1))
            return {"outil": "resumer", "parametres": {"nom": nom}, "message": f"Je lis « {nom} » et je le résume."}

        # Lister un dossier : « qu'y a-t-il dans le dossier Cours ? »
        m = re.search(r"(?i)(?:qu'y a-t-il|qu'est-ce qu'il y a|que contient|liste|contenu)\s.*?(?:dossier\s+(.+))?$", t)
        if m and re.search(r"(?i)dossier|fichiers", t):
            nom = nettoyer(m.group(1) or "")
            return {"outil": "lister_fichiers", "parametres": {"nom": nom}, "message": "Voici le contenu."}

        # Ouvrir : « ouvre le dossier divertissement », « ouvre-moi le fichier rapport »
        m = re.match(DEBUT + r"(?:ouvre|ouvrir|ouvres|affiche|montre|lance)(?:-moi)?\s+" + ARTICLE +
                     r"(dossier|fichier|répertoire|document)?\s*(.+)$", t)
        if m and nettoyer(m.group(2)):
            nom = nettoyer(m.group(2))
            genre = {"dossier": "dossier", "répertoire": "dossier", "fichier": "fichier", "document": "fichier"}.get((m.group(1) or "").lower())
            return {"outil": "ouvrir", "parametres": {"nom": nom, "type": genre}, "message": f"J'ouvre « {nom} »."}

        # Rendez-vous : « quels sont mes rendez-vous ? »
        if re.search(r"(?i)(quels?|mes|liste|lis).*(rendez-vous|rdv|agenda)", t) and not re.search(r"(?i)ajoute|crée|note", t):
            return {"outil": "lister_rdv", "parametres": {}, "message": "Voici vos rendez-vous."}
        return None

    # ------------------------------------------------------------------ conversation
    CAPACITES = ("Je suis Alia, votre assistante de bureau. Je peux ouvrir, créer, renommer et lister vos dossiers "
                 "et fichiers, résumer un document, rédiger un texte ou un mail (avec pièce jointe), "
                 "et gérer vos rendez-vous. Que puis-je faire pour vous ?")
    MOTS_TRAVAIL = (r"dossier|fichier|document|mail|courriel|message|lettre|texte|résum|rendez|rdv|agenda|réunion|"
                    r"rapport|projet|bureau|alia|ouvr|crée|renomm|envoi|écri|rédig|enregistr|historique|pièce jointe|cours")

    def conversation_simple(self, texte):
        """Salutations, remerciements, présentation, et refus poliment des questions hors sujet.
        Renvoie la réponse (texte) ou None si la phrase n'est pas de ce type."""
        t = corriger_transcription(texte).lower().strip(" .!?")
        brut = texte.lower().strip(" .!?")
        if re.fullmatch(r"(bonjour|bonsoir|salut|coucou|hello|hey)(\s+(alia|alya|allia|aliya))?", brut):
            return "Bonjour ! Que puis-je faire pour vous ?"
        if re.fullmatch(r"(merci|merci beaucoup|merci alia|super|parfait|génial|ok|d'accord)(\s+(alia|beaucoup))?", t):
            return "Avec plaisir ! Autre chose ?"
        if re.search(r"(ça va|ca va|comment vas-tu|comment tu vas|tu vas bien)", t):
            return "Très bien, merci ! Je suis prête à vous aider."
        if re.search(r"(qui es-tu|tu es qui|qui êtes-vous|présente-toi|que sais-tu faire|tu sais faire quoi|que peux-tu faire|aide-moi|aide$|help)", t):
            return self.CAPACITES
        if re.search(r"(au revoir|bonne nuit|à plus|a plus|bye)", t):
            return "Au revoir ! À bientôt."
        # Question générale sans rapport avec le travail de bureau : « que veut dire couscous ? »
        question = re.search(r"^(que veut dire|qu'est-ce que|qu'est ce que|c'est quoi|qui est|qui était|quelle est|quel est|"
                             r"quels sont|quelles sont|comment (?:on )?(?:fait|faire|cuisine|prépare)|pourquoi|combien|où se trouve|"
                             r"quand (?:a|est)|définis|définition|explique|raconte|donne-moi (?:la|une) (?:définition|recette|blague))", t)
        if question and not re.search(self.MOTS_TRAVAIL, t):
            return ("Désolée, je suis une assistante de bureau : je ne réponds pas aux questions générales. "
                    "Je peux par contre ouvrir, créer, renommer ou résumer vos fichiers, rédiger un texte ou un mail.")
        return None

    def texte_libre(self, texte):
        """Rédiger un texte (« écris-moi un message pour… ») ou modifier le dernier (« rends-le plus court »).
        Renvoie un dict de réponse, ou None."""
        t = corriger_transcription(texte).strip()
        m = re.match(DEBUT + r"(?:écris|rédige|ecris|redige|compose|prépare)(?:-moi|-nous)?\s+(.+)$", t, re.IGNORECASE)
        if m and not re.search(r"(?i)\b(mail|e-mail|email|courriel)\b", t):
            self.dernier_texte = self.llm.ecrire_texte(m.group(1))
            return self._repondre(texte, "ecrire_texte", self.dernier_texte)
        if self.dernier_texte:
            m = re.match(DEBUT + r"(?:modifie|corrige|change|améliore|ameliore|raccourcis|rallonge|reformule|réécris|"
                         r"traduis|rends|rajoute|ajoute|enlève|supprime|remplace|mets)(?:-le|-la|-lui)?\b(.*)$", t, re.IGNORECASE)
            agenda = r"(?i)\b(dossier|fichier|rendez-vous|rdv|agenda|réunion|soutenance|demain|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|\d+\s?h)\b"
            sur_le_texte = re.search(r"(?i)\b(phrase|paragraphe|ligne|mot|passage|conclusion|introduction|signature|formule|-le|-la|texte|plus court|plus long|plus poli|plus formel)\b", t)
            if m and (sur_le_texte or not re.search(agenda, t)):
                self.dernier_texte = self.llm.modifier_texte(self.dernier_texte, t)
                return self._repondre(texte, "modifier_texte", self.dernier_texte)
        return None

    def _repondre(self, texte, action, reponse):
        id_c = database.ajouter_commande(texte, action, "reponse", reponse=reponse)
        return {"id": id_c, "statut": "reponse", "message": reponse, "action": action}

    # ------------------------------------------------------------------ traitement
    def traiter_commande(self, texte):
        reponse = self.conversation_simple(texte)
        if reponse:
            return self._repondre(texte, None, reponse)
        try:
            decision = self.regles_simples(texte)
        except Exception:
            decision = None
        if decision is not None:
            outil = self.choisir_outil(decision["outil"])
            if outil is None:
                id_c = database.ajouter_commande(texte, decision["outil"], "erreur", resultat="Outil désactivé")
                return {"id": id_c, "statut": "erreur", "message": "Cet outil est désactivé. Activez-le dans Outils."}
            self.conversation += [{"role": "user", "content": texte}, {"role": "assistant", "content": decision["message"]}]
            return self._lancer(texte, outil, decision["outil"], decision["parametres"], decision["message"])

        # Rédiger / modifier un texte
        try:
            r = self.texte_libre(texte)
        except Exception as e:
            id_c = database.ajouter_commande(texte, None, "erreur", resultat=str(e))
            return {"id": id_c, "statut": "erreur", "message": "Je n'arrive pas à joindre le modèle. Ollama est-il lancé ?"}
        if r:
            return r

        # Sinon : le LLM décide
        from datetime import datetime
        jour = datetime.now().strftime("%A %d/%m/%Y %H:%M")
        self.conversation.append({"role": "user", "content": f"[Aujourd'hui : {jour}] {texte}"})
        self.conversation = self.conversation[:1] + self.conversation[-6:]      # mémoire courte
        try:
            decision, brut = self.llm.generer(self.conversation)
        except Exception as e:
            id_c = database.ajouter_commande(texte, None, "erreur", resultat=str(e))
            return {"id": id_c, "statut": "erreur", "message": "Je n'arrive pas à joindre le modèle. Ollama est-il lancé ?"}
        self.conversation.append({"role": "assistant", "content": brut})
        action = decision.get("outil", "aucun")
        outil = self.choisir_outil(action)
        message = decision.get("message", "")
        if outil is None:
            id_c = database.ajouter_commande(texte, None, "reponse", reponse=message)
            return {"id": id_c, "statut": "reponse", "message": message}
        return self._lancer(texte, outil, action, decision.get("parametres") or {}, message)

    def _lancer(self, texte, outil, action, params, message):
        if action in outil.actions_sensibles():
            id_c = database.ajouter_commande(texte, action, "en_attente", reponse=message)
            self.en_attente[id_c] = (outil, action, params)
            return {"id": id_c, "statut": "en_attente", "message": message, "action": action, "parametres": params}
        r = self._executer(texte, outil, action, params, message)
        res = str(r.get("resultat", ""))
        # Résumé, contenu, introuvable… : le résultat devient la réponse (affichée et lue à voix haute)
        if action in ("resumer", "lister_fichiers", "lister_rdv") or res.startswith(("Je n'ai trouvé", "Impossible", "«")):
            r["message"], r["resultat"] = res, ""
        return r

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
            return {"id": id_c, "statut": "erreur", "message": f"Je n'ai pas réussi : {e}"}
