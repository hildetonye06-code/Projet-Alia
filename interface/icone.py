"""Icône flottante d'Alia (PySide6).

Une petite orbe animée reste au-dessus des autres fenêtres :
- glisser : déplacer l'orbe
- clic : ouvrir/fermer la bulle pour écrire une demande
- double-clic : ouvrir le tableau de bord
- clic droit : menu (tableau de bord, quitter)
Elle parle au même serveur que le tableau de bord (api/serveur.py).
"""
import json
import math
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QVBoxLayout, QWidget)

VIOLET, BLEU = QColor("#6B3CF6"), QColor("#2C7BFF")


# ---------- Appels au serveur (dans un fil séparé pour ne pas figer l'orbe) ----------
class Messager(QObject):
    reponse = Signal(dict)


def lire(adresse, chemin, rappel):
    """GET silencieux (pour surveiller les nouvelles commandes)."""
    def travail():
        try:
            with urllib.request.urlopen(adresse + chemin, timeout=5) as r:
                rappel.emit(json.loads(r.read().decode()))
        except Exception:
            pass
    threading.Thread(target=travail, daemon=True).start()


def trouver_fenetre(nom):
    """Cherche une fenêtre Windows dont le titre contient `nom`.
    Renvoie (x, y, largeur, hauteur) en pixels physiques, ou None."""
    if not sys.platform.startswith("win") or not nom:
        return None
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    explorateur, autres = [], []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def chaque(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if not n:
            return True
        titre = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, titre, n + 1)
        if nom.lower() not in titre.value.lower():
            return True
        classe = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, classe, 256)
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left < 200:
            return True
        rect = (r.left, r.top, r.right - r.left, r.bottom - r.top)
        # CabinetWClass = fenêtre de l'Explorateur de fichiers (prioritaire)
        (explorateur if classe.value == "CabinetWClass" else autres).append(rect)
        return True

    user32.EnumWindows(chaque, 0)
    return (explorateur or autres or [None])[0]


# ---------- Voix : écoute (Whisper) et parole (pyttsx3) ----------
_modele_whisper = None
ARRET_ECOUTE = threading.Event()      # un clic sur l'orbe pendant l'écoute = fin de l'enregistrement
FICHIER_ECOUTE = Path(__file__).resolve().parent.parent / "data" / "derniere_ecoute.wav"


def _reglages_voix():
    try:
        from data import parametres
        c = parametres.charger()
        return c.get("modele_voix", "small"), c.get("micro")
    except Exception:
        return "small", None


def _choisir_micro(sd, micro):
    """micro = numéro ou morceau du nom (config.json, clé "micro"). None = micro par défaut de Windows."""
    if micro is None or micro == "":
        return None
    if isinstance(micro, int) or str(micro).isdigit():
        return int(micro)
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and str(micro).lower() in d["name"].lower():
            return i
    return None


def _enregistrer_wav(audio, taux, chemin):
    import wave
    import numpy as np
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(chemin), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(taux)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


def enregistrer_micro(duree_max=15.0, micro=None, arret=None):
    """Enregistre jusqu'au clic d'arrêt (arret), ou à défaut jusqu'à un long silence. Renvoie (audio 16 kHz, durée de voix)."""
    import numpy as np
    import sounddevice as sd
    appareil = _choisir_micro(sd, micro)
    try:                                   # la plupart des micros acceptent 16 kHz directement
        taux = 16000
        sd.check_input_settings(device=appareil, samplerate=taux, channels=1)
    except Exception:                      # sinon : fréquence du micro, puis conversion en 16 kHz
        taux = int(sd.query_devices(appareil, "input")["default_samplerate"])
    bloc = int(taux * 0.1)                 # blocs de 0,1 s
    morceaux, bruit, parle, silence, voix_max, duree_voix = [], [], False, 0.0, 0.0, 0.0
    with sd.InputStream(device=appareil, samplerate=taux, channels=1, dtype="float32") as flux:
        t = 0.0
        while t < duree_max:
            if arret is not None and arret.is_set():      # l'utilisateur a cliqué : on arrête
                break
            data, _ = flux.read(bloc)
            morceaux.append(data[:, 0].copy())
            t += 0.1
            niveau = float(np.sqrt(np.mean(data ** 2)))
            if t <= 0.5:                   # 0,5 s pour mesurer le bruit de la pièce
                bruit.append(niveau)
                continue
            seuil = max(float(np.median(bruit)) * 2.5, 0.008)
            if niveau > seuil:
                parle, silence = True, 0.0
                duree_voix += 0.1
                voix_max = max(voix_max, niveau)
            elif parle:
                silence += 0.1
                if silence >= (2.5 if arret is not None else 1.2):   # long silence après la parole : on arrête
                    break
            elif t > 8 and arret is None:  # personne n'a parlé
                break
    audio = np.concatenate(morceaux)
    if taux != 16000:                      # conversion en 16 kHz pour Whisper
        x = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / taux))
        audio = np.interp(x, np.arange(len(audio)), audio).astype("float32")
    crete = float(np.max(np.abs(audio))) or 1.0
    if crete < 0.5:                        # voix trop faible : on monte le volume
        audio = (audio * min(0.9 / crete, 20)).astype("float32")
    _enregistrer_wav(audio, 16000, FICHIER_ECOUTE)    # pour réécouter ce que le micro a capté
    return audio, (duree_voix if parle else 0.0)


def transcrire(audio):
    """Transcription Whisper, réglée pour la précision en français."""
    from faster_whisper import WhisperModel
    global _modele_whisper
    if _modele_whisper is None:            # 1re fois : téléchargement du modèle puis chargement
        taille, _ = _reglages_voix()
        _modele_whisper = WhisperModel(taille, device="cpu", compute_type="int8")
    segments, _ = _modele_whisper.transcribe(
        audio, language="fr", beam_size=5, temperature=0.0, condition_on_previous_text=False,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 500},
        initial_prompt=vocabulaire())
    bons = [s.text.strip() for s in segments if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2]
    return " ".join(bons).strip()


def ecouter_micro(duree_max=30.0, arret=None):
    """Enregistre au micro (jusqu'au clic d'arrêt) puis transcrit, hors ligne. Renvoie "" si personne n'a parlé."""
    _, micro = _reglages_voix()
    audio, duree_voix = enregistrer_micro(duree_max, micro, arret)
    if duree_voix < 0.3:                   # pas de voix : on n'invente rien
        return ""
    return transcrire(audio)


def vocabulaire():
    """Phrase d'amorce pour Whisper : les commandes d'Alia et les noms de tes dossiers.
    Whisper reconnaît beaucoup mieux les mots qu'on lui donne à l'avance."""
    noms = []
    try:
        from cerveau.outils.recherche import racines
        from data import parametres
        for r in racines(parametres.dossier_travail(parametres.charger()))[:4]:
            noms += [p.stem for p in r.iterdir() if p.is_dir() and not p.name.startswith((".", "~"))][:8]
    except Exception:
        pass
    base = ("Alia, ouvre le dossier. Crée un dossier. Renomme le fichier en. Résume le document. "
            "Écris un mail à mon prof. Quels sont mes rendez-vous ? Enregistre le résumé. ")
    return base + ("Dossiers : " + ", ".join(list(dict.fromkeys(noms))[:15]) + "." if noms else "")


def dire(texte, vitesse=1.0):
    """Lit le texte à voix haute (voix de Windows, hors ligne). Silencieux si pyttsx3 manque."""
    try:
        import pyttsx3
        moteur = pyttsx3.init()
        for v in moteur.getProperty("voices"):
            if "fr" in (v.id + v.name).lower() or "french" in v.name.lower() or "hortense" in v.name.lower():
                moteur.setProperty("voice", v.id)
                break
        moteur.setProperty("rate", int(175 * vitesse))
        moteur.say(texte)
        moteur.runAndWait()
    except Exception:
        pass


def appeler(adresse, chemin, donnees, rappel):
    """POST au serveur dans un fil séparé (pour ne pas figer l'orbe)."""
    def travail():
        try:
            req = urllib.request.Request(adresse + chemin, data=json.dumps(donnees).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=120) as r:
                rappel.emit(json.loads(r.read().decode()))
        except Exception:
            rappel.emit({"statut": "erreur", "message": "Je n'arrive pas à joindre le serveur."})
    threading.Thread(target=travail, daemon=True).start()


class Oreille(QObject):
    texte = Signal(str)
    erreur = Signal(str)


# ---------- La bulle (réponse + champ de saisie) ----------
class Bulle(QWidget):
    def __init__(self, orbe):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.orbe = orbe
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(320)

        carte = QWidget(self)
        carte.setObjectName("carte")
        carte.setStyleSheet("""
            #carte { background: #FFFFFF; border: 1px solid #E9E4FB; border-radius: 18px; }
            QLabel#titre { color: #5B2FE0; font-weight: 700; font-size: 11px; }
            QLabel#texte { color: #19142E; font-size: 13px; }
            QLineEdit { border: 1px solid #E9E4FB; border-radius: 12px; padding: 8px 10px;
                        font-size: 13px; color: #19142E; background: #F5F2FF; }
            QPushButton { border: none; border-radius: 10px; padding: 7px 12px; font-weight: 600; }
            QPushButton#go { background: #6B3CF6; color: white; }
            QPushButton#no { background: #F5F2FF; color: #19142E; }
        """)
        titre = QLabel("ALIA"); titre.setObjectName("titre")
        self.texte = QLabel("Bonjour ! Que puis-je faire pour vous ?"); self.texte.setObjectName("texte")
        self.texte.setWordWrap(True)
        self.champ = QLineEdit(); self.champ.setPlaceholderText("Demandez à Alia… (Entrée)")
        self.champ.returnPressed.connect(self.envoyer)

        self.boutons = QWidget()
        lb = QHBoxLayout(self.boutons); lb.setContentsMargins(0, 0, 0, 0)
        self.oui = QPushButton("Je confirme"); self.oui.setObjectName("go")
        self.non = QPushButton("Annuler"); self.non.setObjectName("no")
        lb.addWidget(self.oui); lb.addWidget(self.non); lb.addStretch()
        self.oui.clicked.connect(lambda: self.confirmer(True))
        self.non.clicked.connect(lambda: self.confirmer(False))
        self.boutons.hide()

        lc = QVBoxLayout(carte); lc.setContentsMargins(16, 14, 16, 14); lc.setSpacing(8)
        for w in (titre, self.texte, self.boutons, self.champ):
            lc.addWidget(w)
        lt = QVBoxLayout(self); lt.setContentsMargins(0, 0, 0, 0); lt.addWidget(carte)

        self.id_attente = None
        self.messager = Messager(); self.messager.reponse.connect(self.recevoir)

    def placer(self):
        self.adjustSize()
        o = self.orbe.geometry()
        x = o.left() - self.width() - 8
        if x < 0:                       # pas assez de place à gauche : on passe à droite
            x = o.right() + 8
        self.move(x, max(0, o.bottom() - self.height() - 10))

    def envoyer(self):
        q = self.champ.text().strip()
        if not q:
            return
        self.champ.clear()
        self.texte.setText(f"« {q} »\n…")
        self.boutons.hide()
        self.orbe.etat = "reflechit"
        appeler(self.orbe.adresse, "/api/commande", {"texte": q}, self.messager.reponse)
        self.placer()

    def recevoir(self, r):
        message = r.get("message") or "…"
        if r.get("resultat"):
            message += "\n→ " + r["resultat"]
        self.texte.setText(message)
        if r.get("statut") == "en_attente":
            self.id_attente = r.get("id")
            self.boutons.show()
        else:
            self.boutons.hide()
        self.orbe.etat = "parle"
        QTimer.singleShot(2200, lambda: setattr(self.orbe, "etat", "repos"))
        self.show(); self.placer()
        if self.orbe.voix_active:
            threading.Thread(target=dire, args=(r.get("message") or "",), daemon=True).start()

    def confirmer(self, ok):
        self.boutons.hide()
        if self.id_attente is not None:
            self.orbe.etat = "reflechit"
            appeler(self.orbe.adresse, "/api/confirmer", {"id": self.id_attente, "accepte": ok}, self.messager.reponse)
            self.id_attente = None


# ---------- L'orbe ----------
class Orbe(QWidget):
    TAILLE = 120

    def __init__(self, adresse):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.adresse = adresse
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.TAILLE, self.TAILLE + 22)
        self.setToolTip("Alia : glisser pour déplacer, clic pour écrire, double-clic pour parler, clic droit pour le menu")
        self.etat = "repos"
        self.t = 0.0
        self._depart = None
        self._bouge = False
        self.voix_active = True
        self.bulle = Bulle(self)
        self.oreille = Oreille()
        self.oreille.texte.connect(self.entendu)
        self.oreille.erreur.connect(self.erreur_voix)

        ecran = QApplication.primaryScreen().availableGeometry()
        self.move(ecran.right() - self.width() - 30, ecran.bottom() - self.height() - 30)

        self.minuteur = QTimer(self); self.minuteur.timeout.connect(self.tic); self.minuteur.start(33)

        # Déplacement automatique : on surveille les nouvelles commandes du serveur
        self.maison = self.pos()           # position de repos (là où l'utilisateur l'a posée)
        self.derniere_id = None
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.valueChanged.connect(lambda _: self.bulle.isVisible() and self.bulle.placer())
        self.retour = QTimer(self); self.retour.setSingleShot(True); self.retour.timeout.connect(self.rentrer)
        self.veille = Messager(); self.veille.reponse.connect(self.nouvelle_commande)
        self.sondeur = QTimer(self); self.sondeur.timeout.connect(lambda: lire(self.adresse, "/api/derniere", self.veille.reponse))
        self.sondeur.start(1000)

    # --- l'orbe se déplace toute seule ---
    def voler(self, x, y, duree=1100):
        ecran = QApplication.primaryScreen().availableGeometry()
        x = max(ecran.left(), min(int(x), ecran.right() - self.width()))
        y = max(ecran.top(), min(int(y), ecran.bottom() - self.height()))
        self.anim.stop()
        self.anim.setDuration(duree); self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.setStartValue(self.pos()); self.anim.setEndValue(QPoint(x, y))
        self.anim.start()

    def rentrer(self):
        self.voler(self.maison.x(), self.maison.y(), 900)

    def nouvelle_commande(self, c):
        if not c or "id" not in c:
            if self.derniere_id is None:        # historique vide au démarrage
                self.derniere_id = 0
            return
        if self.derniere_id is None:            # au démarrage : on mémorise sans bouger
            self.derniere_id = c["id"]; return
        if c["id"] == self.derniere_id:
            return
        self.derniere_id = c["id"]
        if c.get("statut") != "executee":
            return
        if c.get("outil") == "ouvrir" and not str(c.get("resultat", "")).startswith("Ouvert"):
            return                                   # rien n'a été ouvert : l'orbe ne bouge pas
        self.etat = "parle"
        QTimer.singleShot(2500, lambda: setattr(self, "etat", "repos"))
        if self.anim.state() != QPropertyAnimation.Running and not self.retour.isActive():
            self.maison = self.pos()
        cible = (c.get("resultat") or "").split(":")[-1].strip()
        if c.get("outil") == "ouvrir":
            # on laisse le temps à la fenêtre de s'ouvrir, puis l'orbe va se poser dessus
            QTimer.singleShot(900, lambda: self.aller_vers(cible))
        else:
            # autre action : petit saut vers le centre de l'écran, puis retour
            e = QApplication.primaryScreen().availableGeometry()
            self.voler(e.center().x() - self.width() / 2, e.center().y() - self.height() / 2)
            self.retour.start(3500)

    def aller_vers(self, nom, essai=0):
        r = trouver_fenetre(Path(nom).stem if nom else "")
        if r is None and essai < 10:          # la fenêtre peut mettre du temps à s'ouvrir : on réessaie
            QTimer.singleShot(400, lambda: self.aller_vers(nom, essai + 1))
            return
        if r:
            ratio = QApplication.primaryScreen().devicePixelRatio()   # écran à 125 %, 150 %…
            x, y, w, h = (v / ratio for v in r)
            self.voler(x + w - self.width() - 30, y + 50)       # coin haut-droit de la fenêtre
        else:
            e = QApplication.primaryScreen().availableGeometry()
            self.voler(e.center().x() - self.width() / 2, e.center().y() - self.height() / 2)
        self.retour.start(6000)

    # --- écoute vocale (double-clic) ---
    def ecouter(self):
        if self.etat == "ecoute":
            return
        self.etat = "ecoute"
        self._debut_ecoute = time.monotonic()
        ARRET_ECOUTE.clear()
        self.bulle.texte.setText("Je vous écoute… Parlez, puis cliquez une fois sur l'orbe pour arrêter.")
        self.bulle.boutons.hide(); self.bulle.show(); self.bulle.placer()

        def travail():
            try:
                self.oreille.texte.emit(ecouter_micro(arret=ARRET_ECOUTE))
            except ImportError:
                self.oreille.erreur.emit("Pour la voix, installez : pip install faster-whisper sounddevice pyttsx3")
            except Exception as ex:
                self.oreille.erreur.emit(f"Micro indisponible : {ex}")
        threading.Thread(target=travail, daemon=True).start()

    def entendu(self, texte):
        if not texte:
            self.etat = "repos"
            self.bulle.texte.setText("Je n'ai pas entendu de voix. Double-cliquez, attendez « Je vous écoute » puis parlez près du micro.")
            return
        self.bulle.champ.setText(texte)
        self.bulle.envoyer()

    def erreur_voix(self, msg):
        self.etat = "repos"
        self.bulle.texte.setText(msg); self.bulle.show(); self.bulle.placer()

    def tic(self):
        self.t += 0.033
        self.update()

    # --- dessin ---
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.TAILLE / 2, self.TAILLE / 2)
        respire = 1 + 0.04 * math.sin(self.t * 1.6) if self.etat == "repos" else 1
        r = 34 * respire

        # anneau de barres (animation vocale)
        amp = {"repos": 0.15, "ecoute": 1.2, "reflechit": 0.5, "parle": 1.0}[self.etat]
        for i in range(48):
            a = i / 48 * 2 * math.pi
            if self.etat == "reflechit":
                f = max(0.0, math.cos(a - self.t * 4)) ** 6
            else:
                f = (math.sin(self.t * 7 + i * 1.7) * 0.5 + 0.5) * (0.5 + 0.5 * math.sin(self.t * 2.3 + i * 0.6))
            r1, long_ = r + 8, 3 + amp * f * 14
            p.setPen(QPen(BLEU if i % 2 else VIOLET, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.setOpacity(0.4 if self.etat == "repos" else 0.95)
            p.drawLine(QPointF(c.x() + math.cos(a) * r1, c.y() + math.sin(a) * r1),
                       QPointF(c.x() + math.cos(a) * (r1 + long_), c.y() + math.sin(a) * (r1 + long_)))
        p.setOpacity(1)

        # halo + sphère
        halo = QRadialGradient(c, r * 1.6)
        halo.setColorAt(0, QColor(107, 60, 246, 90)); halo.setColorAt(1, QColor(107, 60, 246, 0))
        p.setPen(Qt.NoPen); p.setBrush(halo); p.drawEllipse(c, r * 1.6, r * 1.6)
        g = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.45), r * 1.5)
        g.setColorAt(0, QColor("#FFFFFF")); g.setColorAt(0.25, QColor("#CDBEFF"))
        if self.etat == "ecoute":
            g.setColorAt(0.25, QColor("#C4DCFF")); g.setColorAt(0.65, BLEU); g.setColorAt(1, QColor("#1A44B5"))
        else:
            g.setColorAt(0.65, VIOLET); g.setColorAt(1, BLEU)
        p.setBrush(g); p.drawEllipse(c, r, r)

        # barres blanches quand Alia parle
        if self.etat == "parle":
            p.setBrush(QColor("white"))
            for i, base in enumerate((0.6, 1.0, 0.5, 0.8)):
                h = r * 0.7 * base * (0.5 + 0.5 * abs(math.sin(self.t * 8 + i)))
                p.drawRoundedRect(c.x() - 15 + i * 9, c.y() - h / 2, 5, h, 2.5, 2.5)

        # légende
        p.setPen(QColor("#5D5775")); p.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        texte = {"repos": "Alia", "ecoute": "J'écoute…", "reflechit": "Je réfléchis…", "parle": "Je parle"}[self.etat]
        p.drawText(0, self.TAILLE + 4, self.TAILLE, 16, Qt.AlignCenter, texte)

    # --- souris ---
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._depart = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._bouge = False

    def mouseMoveEvent(self, e):
        if self._depart is not None and e.buttons() & Qt.LeftButton:
            self.anim.stop(); self.retour.stop()
            self.move(e.globalPosition().toPoint() - self._depart)
            self.maison = self.pos()
            self._bouge = True
            if self.bulle.isVisible():
                self.bulle.placer()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not self._bouge:
            QTimer.singleShot(250, self._clic_simple)
        self._depart = None

    def arreter_ecoute(self):
        ARRET_ECOUTE.set()
        self.etat = "reflechit"
        self.bulle.texte.setText("J'ai fini d'écouter, je transcris…")
        self.bulle.show(); self.bulle.placer()

    def _clic_simple(self):
        if getattr(self, "_double", False):
            self._double = False
            return
        if self.etat == "ecoute":
            if time.monotonic() - getattr(self, "_debut_ecoute", 0) > 0.7:   # pas le 2e clic du double-clic
                self.arreter_ecoute()
            return
        if self.bulle.isVisible():
            self.bulle.hide()
        else:
            self.bulle.show(); self.bulle.placer(); self.bulle.champ.setFocus()
            self.bulle.activateWindow()

    def mouseDoubleClickEvent(self, e):
        self._double = True
        if self.etat == "ecoute":
            self.arreter_ecoute()
        else:
            self.ecouter()

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        menu.setStyleSheet("QMenu{background:#fff;border:1px solid #E9E4FB;border-radius:10px;padding:6px}"
                           "QMenu::item{padding:8px 16px;border-radius:6px;color:#19142E}"
                           "QMenu::item:selected{background:#6B3CF6;color:white}")
        a1 = QAction("Ouvrir le tableau de bord", menu); a1.triggered.connect(lambda: webbrowser.open(self.adresse))
        a2 = QAction("Parler à Alia (voix)", menu); a2.triggered.connect(self.ecouter)
        a4 = QAction("Écrire à Alia", menu); a4.triggered.connect(self._clic_simple)
        a5 = QAction("Couper la voix d'Alia" if self.voix_active else "Activer la voix d'Alia", menu)
        a5.triggered.connect(lambda: setattr(self, "voix_active", not self.voix_active))
        a3 = QAction("Quitter Alia", menu); a3.triggered.connect(QApplication.quit)
        for a in (a1, a2, a4, a5, a3):
            menu.addAction(a)
        menu.exec(e.globalPos())


def lancer(adresse="http://127.0.0.1:8000"):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    orbe = Orbe(adresse)
    orbe.show()
    return app.exec()


if __name__ == "__main__":
    lancer()
