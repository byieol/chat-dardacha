(function () {
    const app = document.getElementById("app");
    const csrf = app.dataset.csrf;
    const me = app.dataset.me;
    const URLS = {
        list: app.dataset.urlList,
        send: app.dataset.urlSend,
        edit: app.dataset.urlEdit,
        del: app.dataset.urlDelete,
        host: app.dataset.urlHost,
        join: app.dataset.urlJoin,
        leaveRoom: app.dataset.urlLeaveRoom,
        home: app.dataset.urlHome,
    };

    const box = document.getElementById("messages");
    const form = document.getElementById("composer");
    const input = document.getElementById("input");
    const statusEl = document.getElementById("status");
    const roomMsg = document.getElementById("room-msg");
    const hostBtn = document.getElementById("host-btn");
    const hostResult = document.getElementById("host-result");
    const hostCode = document.getElementById("host-code");
    const joinForm = document.getElementById("join-form");
    const joinInput = document.getElementById("join-input");
    const leaveRoomBtn = document.getElementById("leave-room-btn");
    const chatSub = document.getElementById("chat-sub");

    let messages = [];
    let currentRoom = null;   // {code, waiting} ou null (salon général)
    let lastSignature = "";
    let lastUpdate = Date.now();
    let editingId = null;
    let sending = false;

    // ---------- Requêtes vers Django ----------
    async function postJSON(url, data, silent) {
        const response = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
            body: JSON.stringify(data || {}),
        });
        if (response.status === 401) {
            window.location.href = URLS.home;
            return null;
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) {
            if (silent) {
                roomMsg.textContent = body.error || "Une erreur est survenue.";
            } else {
                alert(body.error || "Une erreur est survenue.");
            }
            return null;
        }
        return body;
    }

    async function refresh(forceScroll) {
        if (editingId !== null) return;
        try {
            const response = await fetch(URLS.list, { headers: { Accept: "application/json" } });
            if (response.status === 401) {
                window.location.href = URLS.home;
                return;
            }
            const data = await response.json();
            lastUpdate = Date.now();
            const signature = JSON.stringify([data.room, data.messages]);
            if (signature !== lastSignature) {
                lastSignature = signature;
                messages = data.messages;
                currentRoom = data.room;
                render(forceScroll);
            } else if (forceScroll) {
                scrollToBottom();
            }
        } catch (error) {
            // réseau coupé : on réessaie dans 2 secondes
        }
    }

    // Après un changement de salon, on repart de zéro
    function resetAndRefresh() {
        editingId = null;
        lastSignature = "";
        refresh(true);
    }

    // ---------- Affichage ----------
    function scrollToBottom() {
        box.scrollTop = box.scrollHeight;
    }

    function initial(name) {
        return (name || "?").trim().charAt(0).toUpperCase();
    }

    function makeAvatar(name, isMe) {
        const el = document.createElement("div");
        el.className = "avatar" + (isMe ? " me" : "");
        el.textContent = initial(name);
        return el;
    }

    function otherNames() {
        const names = [];
        messages.forEach((m) => {
            if (!m.is_mine && !names.includes(m.author_name)) names.push(m.author_name);
        });
        return names;
    }

    function renderRoomInfo() {
        if (currentRoom) {
            chatSub.textContent =
                "Discussion privée · code " + currentRoom.code +
                (currentRoom.waiting ? " · en attente de l'autre personne" : "");
            leaveRoomBtn.hidden = false;
        } else {
            chatSub.textContent = "Salon général";
            leaveRoomBtn.hidden = true;
        }
    }

    function renderSidebarAndHeader() {
        const others = otherNames();

        document.getElementById("me-avatar").textContent = initial(me);

        const people = document.getElementById("people");
        people.innerHTML = "";
        const everyone = [{ name: me + " (vous)", avatarName: me, me: true }].concat(
            others.map((n) => ({ name: n, avatarName: n, me: false }))
        );
        everyone.forEach((p) => {
            const li = document.createElement("li");
            li.appendChild(makeAvatar(p.avatarName, p.me));
            const info = document.createElement("div");
            const name = document.createElement("div");
            name.textContent = p.name;
            const online = document.createElement("span");
            online.className = "online";
            online.textContent = "● en ligne";
            info.appendChild(name);
            info.appendChild(online);
            li.appendChild(info);
            people.appendChild(li);
        });

        const avatars = document.getElementById("header-avatars");
        avatars.innerHTML = "";
        avatars.appendChild(makeAvatar(me, true));
        if (others.length > 0) avatars.appendChild(makeAvatar(others[0], false));

        document.getElementById("chat-title").textContent =
            others.length > 0 ? me + " et " + others[0] : me;
    }

    function buildMessage(m) {
        const row = document.createElement("div");
        row.className = "msg " + (m.is_mine ? "mine" : "theirs");

        const bubble = document.createElement("div");
        bubble.className = "bubble" + (m.deleted ? " deleted" : "");

        const author = document.createElement("div");
        author.className = "author";
        author.textContent = m.author_name;
        bubble.appendChild(author);

        // ----- Message supprimé : on affiche une mention, sans le texte -----
        if (m.deleted) {
            const text = document.createElement("div");
            text.className = "text";
            text.textContent = "🚫 Ce message a été supprimé";
            bubble.appendChild(text);

            const meta = document.createElement("div");
            meta.className = "meta";
            meta.textContent = m.deleted_at ? "supprimé le " + m.deleted_at : "supprimé";
            bubble.appendChild(meta);

            row.appendChild(bubble);
            return row;
        }

        if (m.id === editingId) {
            const editBox = document.createElement("div");
            editBox.className = "edit-box";
            const field = document.createElement("input");
            field.type = "text";
            field.value = m.content;
            field.maxLength = 2000;
            const save = document.createElement("button");
            save.type = "button";
            save.textContent = "Enregistrer";
            const cancel = document.createElement("button");
            cancel.type = "button";
            cancel.textContent = "Annuler";

            const doSave = async () => {
                const result = await postJSON(URLS.edit.replace("/0/", "/" + m.id + "/"), {
                    content: field.value,
                });
                if (result) {
                    editingId = null;
                    refresh(false);
                }
            };
            save.addEventListener("click", doSave);
            cancel.addEventListener("click", () => {
                editingId = null;
                render(false);
                refresh(false);
            });
            field.addEventListener("keydown", (e) => {
                if (e.key === "Enter") { e.preventDefault(); doSave(); }
                if (e.key === "Escape") cancel.click();
            });

            editBox.appendChild(field);
            editBox.appendChild(save);
            editBox.appendChild(cancel);
            bubble.appendChild(editBox);
            setTimeout(() => field.focus(), 0);
        } else {
            const text = document.createElement("div");
            text.className = "text";
            text.textContent = m.content;
            bubble.appendChild(text);

            const meta = document.createElement("div");
            meta.className = "meta";
            meta.textContent = m.time + (m.edited ? " · modifié" : "");
            bubble.appendChild(meta);
        }
        row.appendChild(bubble);

        if (m.is_mine && m.id !== editingId) {
            const actions = document.createElement("div");
            actions.className = "actions";

            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.textContent = "✎ Modifier";
            editBtn.addEventListener("click", () => {
                editingId = m.id;
                render(false);
            });

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "danger";
            delBtn.textContent = "🗑 Supprimer";
            delBtn.addEventListener("click", async () => {
                if (!confirm("Supprimer ce message ?")) return;
                const result = await postJSON(URLS.del.replace("/0/", "/" + m.id + "/"), {});
                if (result) refresh(false);
            });

            actions.appendChild(editBtn);
            actions.appendChild(delBtn);
            row.appendChild(actions);
        }
        return row;
    }

    function render(forceScroll) {
        const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;

        box.innerHTML = "";
        const day = document.createElement("div");
        day.className = "day";
        day.textContent = "Aujourd'hui";
        box.appendChild(day);

        if (messages.length === 0) {
            const empty = document.createElement("div");
            empty.className = "empty";
            empty.textContent = currentRoom && currentRoom.waiting
                ? "En attente de l'autre personne… Donne-lui le code " + currentRoom.code + "."
                : "Aucun message pour l'instant. Écris le premier !";
            box.appendChild(empty);
        }
        messages.forEach((m) => box.appendChild(buildMessage(m)));

        renderRoomInfo();
        renderSidebarAndHeader();
        if (forceScroll || nearBottom) scrollToBottom();
    }

    // ---------- Envoi d'un message ----------
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const content = input.value.trim();
        if (!content || sending) return;
        sending = true;
        const result = await postJSON(URLS.send, { content: content });
        sending = false;
        if (result) {
            input.value = "";
            await refresh(true);
        }
    });

    // ---------- Héberger / Rejoindre / Quitter ----------
    hostBtn.addEventListener("click", async () => {
        roomMsg.textContent = "";
        const result = await postJSON(URLS.host, {}, true);
        if (result) {
            hostCode.textContent = result.code;
            hostResult.hidden = false;
            roomMsg.textContent = "Donne ce code à l'autre personne.";
            resetAndRefresh();
        }
    });

    joinForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        roomMsg.textContent = "";
        const code = joinInput.value.trim();
        if (!code) {
            roomMsg.textContent = "Entre un code.";
            return;
        }
        const result = await postJSON(URLS.join, { code: code }, true);
        if (result) {
            joinInput.value = "";
            hostResult.hidden = true;
            roomMsg.textContent = "Tu as rejoint la discussion " + result.code + ".";
            resetAndRefresh();
        }
    });

    leaveRoomBtn.addEventListener("click", async () => {
        const result = await postJSON(URLS.leaveRoom, {}, true);
        if (result) {
            roomMsg.textContent = "Retour au salon général.";
            resetAndRefresh();
        }
    });

    // ---------- Indicateur « Actualisé il y a X s » ----------
    setInterval(() => {
        const seconds = Math.floor((Date.now() - lastUpdate) / 1000);
        statusEl.textContent = "Actualisé il y a " + seconds + " s";
    }, 1000);

    // ---------- Actualisation automatique toutes les 2 secondes ----------
    refresh(true);
    setInterval(() => refresh(false), 2000);
})();