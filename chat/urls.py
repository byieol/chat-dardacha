from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("chat/", views.chat_page, name="chat"),
    path("quitter/", views.leave, name="leave"),
    path("api/messages/", views.list_messages, name="list_messages"),
    path("api/messages/envoyer/", views.send_message, name="send_message"),
    path("api/messages/<int:message_id>/modifier/", views.edit_message, name="edit_message"),
    path("api/messages/<int:message_id>/supprimer/", views.delete_message, name="delete_message"),
    path("api/salon/heberger/", views.host_room, name="host_room"),
    path("api/salon/rejoindre/", views.join_room, name="join_room"),
    path("api/salon/quitter/", views.leave_room, name="leave_room"),
]