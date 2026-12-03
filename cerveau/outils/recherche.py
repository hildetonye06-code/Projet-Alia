"""Recherche de dossiers et fichiers sur le PC.

Alia cherche dans le dossier autorisé, puis sur le Bureau, dans Documents et Téléchargements
(y compris les versions OneDrive). La recherche ignore les majuscules et les accents.
"""
import difflib
import os
import time
import unicodedata
from pathlib import Path

IGNORES = {"venv", ".git", "node_modules", "__pycache__", "AppData", "$Recycle.Bin", ".vscode"}
PROFONDEUR = 4          # nombre de sous-dossiers explorés


def simplifier(texte):
    """« Divertissement.TXT » -> « divertissement.txt » ; « Réunion » -> « reunion »."""
    t = unicodedata.normalize("NFD", str(texte).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def racines(dossier_travail: Path):
    """Les dossiers où Alia a le droit de chercher, sans doublons, dans l'ordre."""
    maison = Path.home()
    candidats = [dossier_travail]
    for nom in ("Desktop", "Bureau", "Documents", "Downloads", "Téléchargements"):
        candidats += [maison / nom, maison / "OneDrive" / nom]
    vus, sortie = set(), []
    for c in candidats:
        try:
            r = c.resolve()
        except OSError:
            continue
        if r.is_dir() and r not in vus:
            vus.add(r)
            sortie.append(r)
    return sortie


# ---------- Index en mémoire : on parcourt le disque une fois, puis on cherche dans la liste ----------
_cache = {}             # clé = dossiers ; valeur = (date, [(chemin, est_dossier, rang_racine)])
DUREE_CACHE = 60        # secondes


def index(dossiers, forcer=False):
    cle = tuple(str(d) for d in dossiers)
    maintenant = time.time()
    if not forcer and cle in _cache and maintenant - _cache[cle][0] < DUREE_CACHE:
        return _cache[cle][1]
    entrees = []
    for rang, racine in enumerate(dossiers):
        base = len(racine.parts)
        for dossier, sous, fichiers in os.walk(racine):
            p = Path(dossier)
            if len(p.parts) - base >= PROFONDEUR:
                sous[:] = []
            sous[:] = [d for d in sous if d not in IGNORES and not d.startswith(".")]
            entrees += [(p / d, True, rang) for d in sous]
            entrees += [(p / f, False, rang) for f in fichiers if not f.startswith("~$")]
            if len(entrees) > 20000:
                break
    _cache[cle] = (maintenant, entrees)
    return entrees


def _chercher(cible, cible_sans_ext, entrees, type_voulu, extensions):
    meilleurs = []
    for chemin, est_dossier, rang in entrees:
        if (type_voulu == "dossier" and not est_dossier) or (type_voulu == "fichier" and est_dossier):
            continue
        if extensions and not est_dossier and chemin.suffix.lower() not in extensions:
            continue
        n = simplifier(chemin.name)
        n_sans_ext = n if est_dossier else simplifier(chemin.stem)
        if n == cible or n_sans_ext == cible_sans_ext:
            score = 0
        elif n_sans_ext.startswith(cible_sans_ext):
            score = 1
        elif cible_sans_ext in n_sans_ext:
            score = 2
        else:
            continue
        meilleurs.append((score, rang, len(chemin.parts), str(chemin)))
    if not meilleurs:
        return None
    meilleurs.sort()
    return Path(meilleurs[0][3])


def trouver(nom, dossiers, type_voulu=None, extensions=None):
    """Renvoie le meilleur chemin correspondant à `nom`, ou None.
    type_voulu : "dossier", "fichier" ou None. extensions : ex. {".txt", ".docx"}."""
    cible = simplifier(Path(str(nom)).name)
    cible_sans_ext = simplifier(Path(str(nom)).stem)
    if not cible:
        return None
    for forcer in (False, True):           # 2e essai : on relit le disque (fichier tout juste créé/renommé)
        entrees = index(dossiers, forcer)
        r = _chercher(cible, cible_sans_ext, entrees, type_voulu, extensions) or \
            _proche(cible_sans_ext, entrees, type_voulu, extensions)
        if r is not None and r.exists():
            return r
    return None


def noms_connus(dossiers, type_voulu=None, extensions=None, limite=3000):
    """Noms de dossiers/fichiers connus (pour Whisper)."""
    sortie = []
    for chemin, est_dossier, _ in index(dossiers):
        if (type_voulu == "dossier" and not est_dossier) or (type_voulu == "fichier" and est_dossier):
            continue
        if extensions and not est_dossier and chemin.suffix.lower() not in extensions:
            continue
        sortie.append(chemin)
        if len(sortie) >= limite:
            break
    return sortie


def _proche(cible, entrees, type_voulu=None, extensions=None):
    """Recherche approximative : « divertisement » trouve « Divertissement »."""
    noms = {}
    for chemin, est_dossier, _ in entrees:
        if (type_voulu == "dossier" and not est_dossier) or (type_voulu == "fichier" and est_dossier):
            continue
        if extensions and not est_dossier and chemin.suffix.lower() not in extensions:
            continue
        noms.setdefault(simplifier(chemin.name if est_dossier else chemin.stem), chemin)
    resultat = difflib.get_close_matches(cible, list(noms), n=1, cutoff=0.72)
    if not resultat:            # essai mot par mot (« dossier divertis » -> « divertissement »)
        for mot in sorted(cible.split(), key=len, reverse=True):
            if len(mot) >= 4:
                resultat = difflib.get_close_matches(mot, list(noms), n=1, cutoff=0.75) or \
                           [n for n in noms if n.startswith(mot)][:1]
                if resultat:
                    break
    return noms[resultat[0]] if resultat else None


def prechauffer(dossiers):
    """Construit l'index en arrière-plan au démarrage."""
    import threading
    threading.Thread(target=index, args=(dossiers,), daemon=True).start()
