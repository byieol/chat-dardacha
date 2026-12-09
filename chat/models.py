from django.db import models

class Message(models.Model):
    # Nom saisi par la personne (affiché sur le message)
    author_name = models.CharField(max_length=50)

    # Identifiant unique de la personne (vient de sa session Django)
    author_id = models.CharField(max_length=36)

    # Contenu du message
    content = models.TextField()

    # Date et heure d'envoi (remplies automatiquement à la création)
    created_at = models.DateTimeField(auto_now_add=True)

    # Date de dernière modification (vide si jamais modifié)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        # Les messages sont triés du plus ancien au plus récent
        ordering = ['created_at', 'id']

    @property
    def is_edited(self):
        # Vrai si le message a été modifié au moins une fois
        return self.edited_at is not None

    def __str__(self):
        return f"{self.author_name} : {self.content[:30]}"
