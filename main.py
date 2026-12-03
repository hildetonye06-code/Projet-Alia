"""Point d'entrée : lance le serveur d'Alia, le tableau de bord et l'icône flottante."""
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
    webbrowser.open(ADRESSE)

    try:
        from interface.icone import lancer      # icône flottante (nécessite PySide6)
        lancer(ADRESSE)
    except ImportError:
        print("PySide6 n'est pas installé : pas d'icône flottante (pip install PySide6).")
        serveur.join()
