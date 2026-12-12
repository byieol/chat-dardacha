import json
import time
import uuid
import secrets

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Message, Room

MAX_LENGTH = 2000
# Présence : qui est actif en ce moment (gardé en mémoire par le serveur)
PRESENCE = {}
PRESENCE_TIMEOUT = 30  # secondes sans nouvelle = la personne n'est plus "en ligne"


def touch_presence(user_id, user_name, room):
    """Note que cette personne vient d'être vue."""
    now = time.time()
    PRESENCE[user_id] = {
        "name": user_name,
        "room": room.code if room else None,
        "seen": now,
    }
    # Nettoyage des très anciennes entrées
    for uid, p in list(PRESENCE.items()):
        if now - p["seen"] > PRESENCE_TIMEOUT * 10:
            PRESENCE.pop(uid, None)


def online_others(user_id, room):
    """Noms des AUTRES personnes actives dans le même salon."""
    now = time.time()
    code = room.code if room else None
    names = [
        p["name"]
        for uid, p in list(PRESENCE.items())
        if uid != user_id and p["room"] == code and now - p["seen"] <= PRESENCE_TIMEOUT
    ]
    return sorted(names, key=str.lower)
CODE_LENGTH = 6
# Alphabet sans caractères ambigus (pas de 0/O, 1/I)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


# ---------- Fonctions utilitaires ----------

def get_identity(request):
    """Renvoie (id, nom) de la personne, ou (None, None)."""
    user_id = request.session.get("user_id")
    user_name = request.session.get("user_name")
    if user_id and user_name:
        return user_id, user_name
    return None, None


def get_current_room(request, user_id):
    """Salon privé actuel de la personne, ou None (= salon général)."""
    code = request.session.get("room_code")
    if not code:
        return None
    room = Room.objects.filter(code=code).first()
    # Sécurité : la personne doit réellement faire partie du salon
    if room is None or user_id not in (room.host_id, room.guest_id):
        request.session.pop("room_code", None)
        return None
    return room


def new_code():
    """Génère un code unique de 6 caractères."""
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not Room.objects.filter(code=code).exists():
            return code


def read_json(request):
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def serialize(message, user_id):
    """Message -> dictionnaire JSON. On n'envoie JAMAIS author_id ni le texte d'un message supprimé."""
    data = {
        "id": message.id,
        "author_name": message.author_name,
        "time": timezone.localtime(message.created_at).strftime("%H:%M"),
        "is_mine": message.author_id == user_id,
        "deleted": message.is_deleted,
    }
    if message.is_deleted:
        data["content"] = ""
        data["edited"] = False
        data["deleted_at"] = (
            timezone.localtime(message.deleted_at).strftime("%d/%m/%Y %H:%M")
            if message.deleted_at else ""
        )
    else:
        data["content"] = message.content
        data["edited"] = message.is_edited
        data["deleted_at"] = ""
    return data


def clean_content(request):
    content = str(read_json(request).get("content", "")).strip()
    if not content:
        return None, "Le message est vide."
    if len(content) > MAX_LENGTH:
        return None, f"Le message est trop long ({MAX_LENGTH} caractères maximum)."
    return content, None


# ---------- Pages HTML ----------

def index(request):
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
    user_id, user_name = get_identity(request)
    if not user_id:
        return redirect("index")
    return render(request, "chat/chat.html", {"user_name": user_name})


def leave(request):
    request.session.flush()
    return redirect("index")


# ---------- API : messages ----------

@require_GET
def list_messages(request):
    user_id, user_name = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    room = get_current_room(request, user_id)
    touch_presence(user_id, user_name, room)
    messages = Message.objects.filter(room=room)  # room=None -> salon général

    room_info = None
    if room:
        room_info = {"code": room.code, "waiting": not room.guest_id}

    return JsonResponse({
        "me": user_name,
        "room": room_info,
        "others": online_others(user_id, room),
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
        room=get_current_room(request, user_id),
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

    if message.author_id != user_id:
        return JsonResponse({"error": "Ce message n'est pas le tien."}, status=403)
    if message.is_deleted:
        return JsonResponse({"error": "Ce message a été supprimé."}, status=400)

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

    if message.author_id != user_id:
        return JsonResponse({"error": "Ce message n'est pas le tien."}, status=403)

    # Suppression "douce" : on garde la ligne, on note la date, on vide le texte
    if not message.is_deleted:
        message.is_deleted = True
        message.deleted_at = timezone.now()
        message.content = ""
        message.save()
    return JsonResponse({"ok": True})


# ---------- API : salons privés ----------

@require_POST
def host_room(request):
    """Héberger : crée un salon et renvoie son code."""
    user_id, _ = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    # Si la personne héberge déjà un salon encore vide, on le réutilise
    room = Room.objects.filter(host_id=user_id, guest_id="").first()
    if room is None:
        room = Room.objects.create(code=new_code(), host_id=user_id)

    request.session["room_code"] = room.code
    return JsonResponse({"code": room.code})


@require_POST
def join_room(request):
    """Rejoindre : entre dans un salon grâce à son code."""
    user_id, _ = get_identity(request)
    if not user_id:
        return JsonResponse({"error": "Non identifié."}, status=401)

    code = str(read_json(request).get("code", "")).strip().upper()
    room = Room.objects.filter(code=code).first()
    if room is None:
        return JsonResponse({"error": "Code inconnu."}, status=404)

    if user_id in (room.host_id, room.guest_id):
        pass  # la personne fait déjà partie du salon
    elif not room.guest_id:
        room.guest_id = user_id
        room.save()
    else:
        return JsonResponse({"error": "Cette discussion est déjà complète."}, status=403)

    request.session["room_code"] = room.code
    return JsonResponse({"code": room.code})


@require_POST
def leave_room(request):
    """Retour au salon général."""
    request.session.pop("room_code", None)
    return JsonResponse({"ok": True})