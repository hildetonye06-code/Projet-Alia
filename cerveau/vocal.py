"""ModuleVocal : les oreilles (Whisper) et la bouche (synthèse vocale) d'Alia.

À faire dans une prochaine itération (responsable : Cabrel).
"""


class ModuleVocal:
    def __init__(self, langue="fr"):
        self.langue = langue

    def voix_vers_texte(self, audio):
        raise NotImplementedError("Whisper sera ajouté dans l'itération voix.")

    def texte_vers_voix(self, texte):
        raise NotImplementedError("La synthèse vocale sera ajoutée dans l'itération voix.")
