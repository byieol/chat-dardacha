from django.db import models


class Room(models.Model):
    """Une discussion privée à deux, accessible avec un code."""
    code = models.CharField(max_length=6, unique=True)
    host_id = models.CharField(max_length=36)                      # la personne qui héberge
    guest_id = models.CharField(max_length=36, blank=True, default="")  # la personne qui rejoint
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Salon {self.code}"


class Message(models.Model):
    # Salon du message (vide = salon général)
    room = models.ForeignKey(
        Room, null=True, blank=True, on_delete=models.CASCADE, related_name="messages"
    )

    author_name = models.CharField(max_length=50)
    author_id = models.CharField(max_length=36)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    # Suppression "douce" : le message reste en base mais est marqué supprimé
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at', 'id']

    @property
    def is_edited(self):
        return self.edited_at is not None

    def __str__(self):
        return f"{self.author_name} : {self.content[:30]}"