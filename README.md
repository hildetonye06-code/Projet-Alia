# Alia – Assistante IA vocale de bureau

Projet d'IA générative – Hilde, Borel, Cabrel.

Alia comprend une demande, génère la réponse avec un LLM (llama3.2 via Ollama, en local)
et exécute l'action sur l'ordinateur : dossiers, mails, rendez-vous.

## Structure

| Dossier / fichier | Rôle | Classe UML |
|---|---|---|
| `cerveau/agent.py` | Chef d'orchestre | AgentAlia |
| `cerveau/llm.py` | Cerveau (Ollama) | ModeleLLM |
| `cerveau/vocal.py` | Voix (à venir) | ModuleVocal |
| `cerveau/outils/` | Les outils | Outil, OutilFichiers, OutilMail, OutilAgenda |
| `data/database.py` | Historique et rendez-vous (SQLite) | Commande, Historique, RendezVous |
| `data/parametres.py` + `config.json` | Paramètres | — |
| `api/serveur.py` | Serveur local (FastAPI) | — |
| `interface/dashboard/` | Tableau de bord web | TableauDeBord |
| `main.py` | Lance tout | — |

## Installation (une seule fois)

1. Installer Python 3.12 et Ollama, puis : `ollama pull llama3.2`
2. Dans le dossier du projet :
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

## Lancer Alia

```
venv\Scripts\activate
python main.py
```
Le tableau de bord s'ouvre sur http://127.0.0.1:8000

## Répartition

- **Hilde** : agent, serveur, tableau de bord, coordination
- **Borel** : LLM, prompts, données, évaluation
- **Cabrel** : module vocal, icône flottante, tests

## Règles Git

- Toujours faire **Pull** avant de commencer à travailler.
- Une branche par fonctionnalité (`voix`, `icone`, `agenda`…), puis une Pull Request.
- Ne jamais envoyer le dossier `venv/` ni `data/alia.db`.
