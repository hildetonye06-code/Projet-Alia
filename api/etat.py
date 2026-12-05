"""État partagé entre le serveur et main.py."""
import threading

# Déclenché quand l'utilisateur clique sur « Commencer » : main.py affiche alors l'orbe.
demarrage = threading.Event()
