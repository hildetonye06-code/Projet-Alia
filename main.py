"""Point d'entrée : lance le serveur d'Alia et ouvre le tableau de bord."""
import threading
import time
import webbrowser

import uvicorn

ADRESSE = "http://127.0.0.1:8000"


def ouvrir_navigateur():
    time.sleep(1.5)
    webbrowser.open(ADRESSE)


if __name__ == "__main__":
    print(f"Alia démarre sur {ADRESSE}  (Ctrl+C pour arrêter)")
    threading.Thread(target=ouvrir_navigateur, daemon=True).start()
    uvicorn.run("api.serveur:app", host="127.0.0.1", port=8000)
