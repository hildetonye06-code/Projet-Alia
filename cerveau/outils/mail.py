"""OutilMail : rédige et ENVOIE les mails (Gmail), après confirmation de l'utilisateur.

- L'adresse d'envoi est dans config.json (email_expediteur).
- Le mot de passe d'application Gmail est dans data/secret.json (jamais envoyé sur GitHub).
- Les contacts (« prof » -> adresse) sont dans config.json (contacts).
Sans mot de passe, le mail est enregistré en brouillon.
"""
import mimetypes
import shutil
import smtplib
import ssl
import tempfile
from email.message import EmailMessage
from pathlib import Path

from data import parametres

from .base import Outil
from .recherche import racines, trouver

LIMITE_MO = 24          # Gmail refuse au-delà de 25 Mo


class OutilMail(Outil):
    nom = "mail"

    def __init__(self, dossier_racine: Path, adresse_expediteur="", contacts=None):
        self.dossier_brouillons = dossier_racine / "brouillons_mail"
        self.dossiers = racines(dossier_racine)
        self.adresse_expediteur = adresse_expediteur
        self.contacts = {k.strip().lower(): v.strip() for k, v in (contacts or {}).items()}

    def actions(self):
        return {"rediger_mail": self.rediger_mail}

    def actions_sensibles(self):
        return {"rediger_mail"}

    def adresse_de(self, destinataire):
        """« mon prof » -> l'adresse enregistrée pour « prof » ; une adresse mail est gardée telle quelle."""
        d = (destinataire or "").strip()
        if "@" in d:
            return d
        cle = d.lower()
        for mot in ("mon ", "ma ", "mes ", "le ", "la ", "à ", "a "):
            if cle.startswith(mot):
                cle = cle[len(mot):]
        if cle in self.contacts:
            return self.contacts[cle]
        for nom, adresse in self.contacts.items():      # « m. tadie » trouve « tadie »
            if nom in cle or cle in nom:
                return adresse
        return None

    def preparer_piece(self, nom):
        """Trouve le fichier ou dossier à joindre. Un dossier est compressé en .zip.
        Renvoie (chemin, None) ou (None, message d'erreur)."""
        chemin = trouver(nom, self.dossiers)
        if chemin is None:
            return None, f"Je n'ai pas trouvé « {nom} » pour la pièce jointe."
        if chemin.is_dir():
            dossier_zip = Path(tempfile.mkdtemp())
            chemin = Path(shutil.make_archive(str(dossier_zip / chemin.name), "zip", chemin))
        taille = chemin.stat().st_size / (1024 * 1024)
        if taille > LIMITE_MO:
            return None, f"« {chemin.name} » fait {taille:.0f} Mo : c'est trop lourd pour Gmail (25 Mo maximum)."
        return chemin, None

    def brouillon(self, destinataire, objet, texte):
        self.dossier_brouillons.mkdir(parents=True, exist_ok=True)
        nom = "".join(c for c in objet if c.isalnum() or c in " -_")[:40].strip() or "mail"
        fichier = self.dossier_brouillons / f"{nom}.txt"
        fichier.write_text(f"À : {destinataire}\nObjet : {objet}\n\n{texte}", encoding="utf-8")
        return fichier.name

    def rediger_mail(self, destinataire, objet, texte, piece_jointe=""):
        adresse = self.adresse_de(destinataire)
        piece = None
        if piece_jointe:
            piece, erreur = self.preparer_piece(piece_jointe)
            if erreur:
                return erreur + " Le mail n'a pas été envoyé."
        mot_de_passe = parametres.secret("mot_de_passe_mail")
        if not adresse:
            f = self.brouillon(destinataire, objet, texte)
            return (f"Je n'ai pas l'adresse de « {destinataire} ». Ajoutez-la dans Outils > Contacts. "
                    f"Brouillon enregistré : {f}")
        if not self.adresse_expediteur or not mot_de_passe:
            f = self.brouillon(adresse, objet, texte + (f"\n\n[Pièce jointe : {piece}]" if piece else ""))
            return f"Envoi non configuré (Outils > Mail). Brouillon enregistré : {f}"
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.adresse_expediteur, adresse, objet
        msg.set_content(texte)
        if piece:
            type_mime = (mimetypes.guess_type(piece.name)[0] or "application/octet-stream").split("/")
            msg.add_attachment(piece.read_bytes(), maintype=type_mime[0], subtype=type_mime[1], filename=piece.name)
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
                s.login(self.adresse_expediteur, mot_de_passe)
                s.send_message(msg)
        except smtplib.SMTPAuthenticationError:
            return "Gmail a refusé la connexion : vérifiez l'adresse et le mot de passe d'application."
        except OSError:
            f = self.brouillon(adresse, objet, texte)
            return f"Pas de connexion internet : brouillon enregistré ({f})."
        return f"Mail envoyé à {adresse}" + (f" avec la pièce jointe {piece.name}." if piece else ".")
