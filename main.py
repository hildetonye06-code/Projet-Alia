"""Point d'entrée : lance le serveur, ouvre la page d'accueil, puis l'orbe après « Commencer »."""
import threading
import time
import webbrowser

import uvicorn

ADRESSE = "http://127.0.0.1:8000"


def demarrer_serveur():
    config = uvicorn.Config("api.serveur:app", host="127.0.0.1", port=8000, log_level="warning")
    uvicorn.Server(config).run()


if __name__ == "__main__":
    print(f"Alia démarre sur {ADRESSE}  (fermez cette fenêtre ou Ctrl+C pour arrêter)")
    serveur = threading.Thread(target=demarrer_serveur, daemon=True)
    serveur.start()
    time.sleep(1.5)
    webbrowser.open(ADRESSE + "/bienvenue.html")

    # L'orbe n'apparaît qu'après le clic sur « Commencer » dans la page d'accueil
    from api.etat import demarrage
    print("Page d'accueil ouverte. Cliquez sur « Commencer » pour lancer Alia.")
    try:
        while not demarrage.wait(0.5):          # attente (Ctrl+C reste possible)
            pass
    except KeyboardInterrupt:
        raise SystemExit

    try:
        from interface.icone import lancer      # icône flottante (nécessite PySide6)
        lancer(ADRESSE)
    except ImportError:
        print("PySide6 n'est pas installé : pas d'icône flottante (pip install PySide6).")
        serveur.join()
