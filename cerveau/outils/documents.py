"""OutilDocuments : lit et résume les documents (.txt, .md, .docx, .pdf)."""
from pathlib import Path

from .base import Outil
from .recherche import racines, trouver

LIMITE = 6000          # nombre de caractères envoyés au modèle (llama3.2 est petit)
LISIBLES = {".txt", ".md", ".csv", ".docx", ".pdf"}


def lire_texte(chemin: Path) -> str:
    ext = chemin.suffix.lower()
    if ext in (".txt", ".md", ".csv"):
        return chemin.read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        try:
            import docx
        except ImportError:
            raise RuntimeError("Pour lire les fichiers Word, installez : pip install python-docx")
        return "\n".join(p.text for p in docx.Document(chemin).paragraphs)
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise RuntimeError("Pour lire les PDF, installez : pip install pypdf")
        return "\n".join((page.extract_text() or "") for page in PdfReader(chemin).pages)
    raise RuntimeError(f"Je ne sais pas encore lire les fichiers {ext}.")


class OutilDocuments(Outil):
    nom = "fichiers"          # activé/désactivé avec l'outil Fichiers

    def __init__(self, dossier_racine: Path, llm):
        self.dossiers = racines(dossier_racine)
        self.llm = llm
        self.dernier_resume = ""

    def actions(self):
        return {"resumer": self.resumer}

    def resumer(self, nom):
        chemin = trouver(nom, self.dossiers, "fichier", LISIBLES)
        if chemin is None:
            return f"Je n'ai trouvé aucun document nommé « {nom} » (.txt, .docx ou .pdf)."
        try:
            texte = lire_texte(chemin).strip()
        except RuntimeError as e:
            return str(e)
        if not texte:
            return f"Le document « {chemin.name} » est vide ou illisible (PDF scanné ?)."
        self.dernier_resume = self.llm.resumer(texte[:LIMITE])
        return self.dernier_resume
