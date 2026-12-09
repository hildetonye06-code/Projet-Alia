"""Test du micro d'Alia : lancez  python test_micro.py
1. Affiche la liste des micros.  2. Enregistre votre voix.  3. La rejoue.  4. Affiche ce que Whisper a compris."""
import sys

import numpy as np
import sounddevice as sd

sys.path.insert(0, ".")
from interface.icone import FICHIER_ECOUTE, enregistrer_micro, transcrire  # noqa: E402

print("\n=== Micros disponibles ===")
for i, d in enumerate(sd.query_devices()):
    if d["max_input_channels"] > 0:
        defaut = "  <-- micro par défaut" if i == sd.default.device[0] else ""
        print(f"  {i:>2} : {d['name']}{defaut}")

choix = input("\nNuméro du micro à tester (Entrée = micro par défaut) : ").strip()
micro = int(choix) if choix.isdigit() else None

import threading  # noqa: E402

input("\nAppuyez sur Entrée pour COMMENCER, puis dites : « Ouvre le dossier Cours »")
arret, resultat = threading.Event(), {}
fil = threading.Thread(target=lambda: resultat.update(r=enregistrer_micro(30, micro, arret)))
fil.start()
input("J'écoute… Appuyez sur Entrée pour ARRÊTER quand vous avez fini de parler.")
arret.set(); fil.join()
audio, duree_voix = resultat["r"]
print(f"Voix détectée pendant {duree_voix:.1f} s  (enregistrement : {FICHIER_ECOUTE})")
if duree_voix < 0.3:
    print("-> Aucune voix détectée : mauvais micro, micro coupé, ou accès refusé par Windows.")
    print("   Paramètres Windows > Confidentialité > Microphone : autorisez les applications de bureau.")

print("\nJe rejoue ce que le micro a capté…")
sd.play(audio, 16000); sd.wait()

print("\nTranscription (la 1re fois, le modèle se télécharge : patientez)…")
print("Whisper a compris : «", transcrire(audio), "»")
if micro is not None:
    print(f"\nSi ce micro marche mieux, mettez  \"micro\": {micro}  dans config.json")
