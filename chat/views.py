import json
import uuid

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Message

MAX_LENGTH = 2000


# ---------- Fonctions utilitaires ----------

def get_identity(request):
    """Renvoie (id, nom) de la personne, ou (None, None) si elle n'a pas saisi son nom."""
    user_id = request.session.get("user_id")
    user_name = request.session.get("user_name")
    if user_id and user_name:
        return user_id, user_name
    return None, None


def read_json(request):
    """Lit le corps de la requête (JSON envoyé par JavaScript)."""
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def serialize(message, user_id):
    """Transforme un message en dictionnaire prêt à être envoyé en JSON.
    On n'envoie JAMAIS author_id : seulement is_mine."""
    return {
        "id": message.id,
        "author_name": message.author_name,
        "content": message.content,
        "time": timezone.localtime(message.created_at).strftime("%H:%M"),
        "edited": message.is_edited,
        "is_mine": message.author_id == user_id,
    }


def clean_content(request):
    """Récupère et vérifie le texte d'un message. Renvoie (texte, erreur)."""
    content = str(read_json(request).get("content", "")).strip()
    if not content:
        return None, "Le message est vide."
    if len(content) > MAX_LENGTH:
        return None, f"Le message est trop long ({MAX_LENGTH} caractères maximum)."
    return content, None


# ---------- Pages HTML ----------

def index(request):
    """Page d'accueil : saisie du nom."""
    user_id, _ = get_identity(request)
    if user_id:
        return redirect("chat")

    error = ""
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        if not name:
            error = "Merci de saisir un nom."
        else:
            request.session["user_id"] = str(uuid.uuid4())
            request.session["user_name"] = name[:50]
            return redirect("chat")

    return render(request, "chat/index.html", {"error": error})


def chat_page(request):
    """Page de conversation (réservée aux personnes qui ont saisi un nom)."""
    user_id, user_name = get_identity(request)
    if not user_id:
        return redirect("index")
    return render(request, "chat/chat.html", {"user_name": user_name})


def leave(request):
    """Efface l'identité : la personne pourra choisir un autre nom."""
    request.session.flush()
    return redirect("index")


# ---------- API (réponses JSON) ----------

@require_GET
def list_messages(request):
    user_id, user_name = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    messages = Message.objects.all()
    return JsonResponse({
        "me": user_name,
        "messages": [serialize(m, user_id) for m in messages],
    })


@require_POST
def send_message(request):
    user_id, user_name = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    content, error = clean_content(request)
    if error:
        return JsonResponse({"error": error}, status=400)

    message = Message.objects.create(
        author_name=user_name,
        author_id=user_id,
        content=content,
    )
    return JsonResponse(serialize(message, user_id), status=201)


@require_POST
def edit_message(request, message_id):
    user_id, _ = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    message = get_object_or_404(Message, id=message_id)

    # Vérification côté serveur : seule l'auteure peut modifier
    if message.author_id != user_id:
        return JsonResponse({"error": "Ce message n'est pas le tien."}, status=403)

    content, error = clean_content(request)
    if error:
        return JsonResponse({"error": error}, status=400)

    message.content = content
    message.edited_at = timezone.now()
    message.save()
    return JsonResponse(serialize(message, user_id))


@require_POST
def delete_message(request, message_id):
    user_id, _ = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    message = get_object_or_404(Message, id=message_id)

    # Vérification côté serveur : seule l'auteure peut supprimer
    if message.author_id != user_id:
        return JsonResponse({"error": "Ce message n'est pas le tien."}, status=403)

    message.delete()
    return JsonResponse({"ok": True})