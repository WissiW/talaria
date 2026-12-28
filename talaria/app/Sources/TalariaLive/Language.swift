import Foundation

/// The app's own words, in the language of the Hermes page when it told us, else the Mac's. French is the key;
/// a language we do not have yet reads English.
enum Language {
    static let known = ["fr", "en", "es", "de"]
    private static let key = "language"
    private(set) static var code = pick()

    private static func pick() -> String {
        for wanted in [Kept[key]].compactMap({ $0 }) + Locale.preferredLanguages {
            return known.first { wanted.lowercased().hasPrefix($0) } ?? "en"
        }
        return "en"
    }

    /// The Hermes page gives its full language ("pt-BR"): the voice speaks it even when our own words are in English.
    static func use(_ wanted: String) {
        guard wanted.range(of: "^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$", options: .regularExpression) != nil else { return }
        Kept[key] = wanted
        code = pick()
        export()
    }

    /// For the Hermes commands the app starts: the language the voice falls back to.
    static func export() {
        setenv("TALARIA_LANG", Kept[key] ?? Locale.preferredLanguages.first ?? "en", 1)
    }
}

func L(_ french: String, _ values: String...) -> String {
    var text = french
    if let row = words[french] {
        switch Language.code {
        case "en": text = row.en
        case "es": text = row.es
        case "de": text = row.de
        default: break
        }
    }
    // Cut first: a value may hold « %@ » itself, the next one does not go there.
    let parts = text.components(separatedBy: "%@")
    return parts.dropFirst().enumerated().reduce(parts[0]) { $0 + ($1.offset < values.count ? values[$1.offset] : "%@") + $1.element }
}

private let words: [String: (en: String, es: String, de: String)] = [
    "Hermes n'a pas gardé ce choix. Réessaie.":
        ("Hermes did not keep this choice. Try again.", "Hermes no guardó esta elección. Inténtalo de nuevo.", "Hermes hat diese Auswahl nicht gespeichert. Versuch es noch einmal."),
    "Arrêté.":
        ("Stopped.", "Detenido.", "Beendet."),
    "Arrêté (Échap).":
        ("Stopped (Esc).", "Detenido (Esc).", "Beendet (Esc)."),
    "Arrêté avant la fin.":
        ("Stopped before the end.", "Detenido antes de terminar.", "Vor dem Ende gestoppt."),
    "Terminé.":
        ("Finished.", "Terminado.", "Fertig."),
    "Mac en veille":
        ("Mac asleep", "Mac en reposo", "Mac im Ruhezustand"),
    "Je vérifie…":
        ("Checking…", "Comprobando…", "Ich prüfe…"),
    "Ton agent a fini":
        ("Your agent is done", "Tu agente ha terminado", "Dein Agent ist fertig"),
    "La voix ne répond pas. Vérifie ta connexion, puis réessaie.":
        ("The voice is not answering. Check your connection, then try again.", "La voz no responde. Comprueba tu conexión y vuelve a intentarlo.", "Die Stimme antwortet nicht. Prüfe deine Verbindung und versuche es dann erneut."),
    "Talaria a été mis à jour : lance « hermes talaria app » pour mettre l'app à jour (%@ → %@).":
        ("Talaria was updated: run “hermes talaria app” to update the app (%@ → %@).", "Talaria se ha actualizado: ejecuta «hermes talaria app» para actualizar la app (%@ → %@).", "Talaria wurde aktualisiert: Führe „hermes talaria app“ aus, um die App zu aktualisieren (%@ → %@)."),
    "Connexion…":
        ("Connecting…", "Conectando…", "Verbinden…"),
    "C'est fait.":
        ("Done.", "Hecho.", "Erledigt."),
    "Voilà.":
        ("There you go.", "Listo.", "Bitte schön."),
    "%@ est ouvert.":
        ("%@ is open.", "%@ está abierto.", "%@ ist geöffnet."),
    "%@ s'ouvre.":
        ("%@ is opening.", "%@ se está abriendo.", "%@ wird geöffnet."),
    "J'ouvre les réglages":
        ("I'm opening the settings", "Abro los ajustes", "Ich öffne die Einstellungen"),
    "Les réglages s'ouvrent.":
        ("The settings are opening.", "Los ajustes se están abriendo.", "Die Einstellungen werden geöffnet."),
    "Les réglages sont ouverts.":
        ("The settings are open.", "Los ajustes están abiertos.", "Die Einstellungen sind offen."),
    "Voilà les réglages du son.":
        ("Here are the sound settings.", "Aquí tienes los ajustes de sonido.", "Hier sind die Einstellungen für den Ton."),
    "Voilà les réglages du Wi-Fi.":
        ("Here are the Wi-Fi settings.", "Aquí tienes los ajustes del Wi-Fi.", "Hier sind die WLAN-Einstellungen."),
    "Voilà les réglages du Bluetooth.":
        ("Here are the Bluetooth settings.", "Aquí tienes los ajustes de Bluetooth.", "Hier sind die Bluetooth-Einstellungen."),
    "Voilà les réglages de l'écran.":
        ("Here are the display settings.", "Aquí tienes los ajustes de la pantalla.", "Hier sind die Einstellungen für den Bildschirm."),
    "D'accord.":
        ("Okay.", "Vale.", "Okay."),
    "Le moteur audio s'est arrêté.":
        ("The audio engine stopped.", "El motor de audio se ha detenido.", "Die Audio-Engine wurde beendet."),
    "La voix n'a pas de réseau. Vérifie ta connexion Internet. Si elle marche, autorise Talaria Live pour le Micro et le Réseau local (Réglages Système → Confidentialité et sécurité), puis relance.":
        ("The voice has no network. Check your Internet connection. If it works, allow Talaria Live for Microphone and Local Network (System Settings → Privacy & Security), then start again.", "La voz no tiene red. Comprueba tu conexión a Internet. Si funciona, permite a Talaria Live el Micrófono y la Red local (Ajustes del Sistema → Privacidad y seguridad) y vuelve a empezar.", "Die Stimme hat kein Netz. Prüfe deine Internetverbindung. Wenn sie funktioniert, erlaube Talaria Live Mikrofon und lokales Netzwerk (Systemeinstellungen → Datenschutz & Sicherheit) und starte neu."),
    "Connexion GPT-Live perdue.":
        ("GPT-Live connection lost.", "Conexión con GPT-Live perdida.", "GPT-Live-Verbindung verloren."),
    "Connexion GPT-Live fermée.":
        ("GPT-Live connection closed.", "Conexión con GPT-Live cerrada.", "GPT-Live-Verbindung geschlossen."),
    "Session GPT-Live terminée (%@).":
        ("GPT-Live session ended (%@).", "Sesión de GPT-Live terminada (%@).", "GPT-Live-Sitzung beendet (%@)."),
    "Erreur GPT-Live":
        ("GPT-Live error", "Error de GPT-Live", "GPT-Live-Fehler"),
    "Adresse Gemini Live invalide.":
        ("Invalid Gemini Live address.", "Dirección de Gemini Live no válida.", "Ungültige Gemini-Live-Adresse."),
    "Jeton Gemini Live refusé.":
        ("Gemini Live token refused.", "Token de Gemini Live rechazado.", "Gemini-Live-Token abgelehnt."),
    "Ton écran est en veille ou verrouillé : réveille-le, puis relance Talaria.":
        ("Your screen is asleep or locked: wake it, then start Talaria again.", "Tu pantalla está en reposo o bloqueada: actívala y vuelve a iniciar Talaria.", "Dein Bildschirm schläft oder ist gesperrt: Wecke ihn und starte Talaria neu."),
    "Aucun écran à partager.":
        ("No screen to share.", "No hay pantalla que compartir.", "Kein Bildschirm zum Teilen."),
    "Le cerveau de Talaria s'est arrêté (code %@)":
        ("Talaria's brain stopped (code %@)", "El cerebro de Talaria se ha detenido (código %@)", "Talarias Gehirn wurde beendet (Code %@)"),
    "Le cerveau de Talaria : %@":
        ("Talaria's brain: %@", "El cerebro de Talaria: %@", "Talarias Gehirn: %@"),
    "D'accord, j'arrête.":
        ("Okay, stopping.", "Vale, paro.", "Okay, ich höre auf."),
    "(réponse sur l'agenda)":
        ("(an answer about the calendar)", "(respuesta sobre el calendario)", "(eine Antwort zum Kalender)"),
    "Dis son numéro ou son nom, ou clique.":
        ("Say its number or its name, or click.", "Di su número o su nombre, o haz clic.", "Sag die Nummer oder den Namen, oder klick."),
    "Clique, ou rouvre le micro pour répondre.":
        ("Click one, or turn the mic on to answer.", "Haz clic, o enciende el micrófono para responder.", "Klick darauf, oder schalte zum Antworten das Mikrofon ein."),
    "Je n'ai pas bien entendu, tu peux répéter ?":
        ("I didn't quite catch that, can you say it again?", "No te he oído bien, ¿puedes repetirlo?", "Ich habe dich nicht gut verstanden, kannst du das wiederholen?"),
    "D'accord, j'annule.":
        ("Okay, cancelling.", "Vale, lo cancelo.", "Okay, ich breche ab."),
    "Je ne peux pas faire ça ici.":
        ("I can't do that here.", "No puedo hacer eso aquí.", "Das kann ich hier nicht tun."),
    "C'est une fenêtre protégée : je n'y touche pas.":
        ("This window is protected: I won't touch it.", "Es una ventana protegida: no la toco.", "Dieses Fenster ist geschützt: Ich fasse es nicht an."),
    "Je n'y arrive pas : %@.":
        ("I can't do it: %@.", "No lo consigo: %@.", "Das klappt nicht: %@."),
    "erreur":
        ("error", "error", "Fehler"),
    "Reconnexion…":
        ("Reconnecting…", "Reconectando…", "Verbindung wird erneuert…"),
    "À l'écoute":
        ("Listening", "Escuchando", "Hört zu"),
    "Micro coupé":
        ("Mic off", "Micrófono apagado", "Mikrofon aus"),
    "à venir":
        ("to come", "pendiente", "steht an"),
    "en cours":
        ("under way", "en curso", "läuft"),
    "fait":
        ("done", "hecho", "erledigt"),
    "sauté":
        ("skipped", "omitido", "übersprungen"),
    "pas vérifié":
        ("not checked", "sin comprobar", "nicht geprüft"),
    "raté":
        ("failed", "fallido", "fehlgeschlagen"),
    "La voix ne passe pas sur ce réseau.":
        ("The voice cannot get through on this network.", "La voz no pasa por esta red.", "Die Stimme kommt in diesem Netz nicht durch."),
    "Je n'ai pas pu parler. Vérifie ta connexion et la voix dans Hermes, ou redémarre l'ordinateur. Mes réponses restent à l'écran.":
        ("I could not speak. Check your connection and the voice in Hermes, or restart the computer. My answers stay on the screen.",
         "No he podido hablar. Revisa tu conexión y la voz en Hermes, o reinicia el ordenador. Mis respuestas siguen en la pantalla.",
         "Ich konnte nicht sprechen. Prüfe deine Verbindung und die Stimme in Hermes, oder starte den Computer neu. Meine Antworten stehen weiter auf dem Bildschirm."),
    "En attendant, écris-moi ta demande.":
        ("Meanwhile, type your request.", "Mientras tanto, escríbeme lo que necesitas.", "Schreib mir so lange deine Anfrage."),
    "Je n'ai pas accès au micro : autorise-le dans Réglages Système → Confidentialité et sécurité → Microphone.":
        ("I cannot use the microphone: allow it in System Settings → Privacy & Security → Microphone.",
         "No tengo acceso al micrófono: permítelo en Ajustes del Sistema → Privacidad y seguridad → Micrófono.",
         "Ich habe keinen Zugriff auf das Mikrofon: Erlaube es in Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon."),
    "Clique sur + sous la liste.": ("Click + under the list.", "Haz clic en + debajo de la lista.", "Klicke unter der Liste auf +."),
    "Choisis Talaria Live. Elle n'y est pas ? « Choisir une app… », puis cherche « Talaria ».":
        ("Pick Talaria Live. Not there? “Choose App…”, then search for “Talaria”.",
         "Elige Talaria Live. ¿No aparece? «Seleccionar app…» y busca «Talaria».",
         "Wähle Talaria Live. Nicht dabei? „App auswählen …“, dann such nach „Talaria“."),
    "« Ignorer les protections du système », puis confirme.":
        ("“Bypass System Protections”, then confirm.", "«Eludir las protecciones del sistema» y confirma.", "„Systemschutz umgehen“, dann bestätigen."),
    "Talaria Live est déjà dans la liste ? Retire-la avec −.":
        ("Talaria Live already in the list? Remove it with −.", "¿Talaria Live ya está en la lista? Quítala con −.",
         "Talaria Live steht schon in der Liste? Entferne sie mit −."),
    "Active Talaria Live dans la liste. Elle l'est déjà ? Retire-la avec −.":
        ("Turn on Talaria Live in the list. Already on? Remove it with −.", "Activa Talaria Live en la lista. ¿Ya lo está? Quítala con −.",
         "Aktiviere Talaria Live in der Liste. Schon aktiv? Entferne sie mit −."),
    "Elle n'y est pas ? Glisse son icône dedans.":
        ("Not there? Drag its icon into the list.", "¿No aparece? Arrastra su icono a la lista.", "Nicht dabei? Zieh das Symbol in die Liste."),
    "Elle n'y est pas ? Clique sur +, puis cherche « Talaria ».":
        ("Not there? Click +, then search for “Talaria”.", "¿No aparece? Haz clic en + y busca «Talaria».",
         "Nicht dabei? Klicke auf +, dann such nach „Talaria“."),
    "Confirme avec ton mot de passe ou Touch ID.": ("Confirm with your password or Touch ID.", "Confirma con tu contraseña o Touch ID.", "Bestätige mit Passwort oder Touch ID."),
    "macOS propose de la rouvrir : accepte.": ("macOS offers to reopen it: accept.", "macOS propone volver a abrirla: acepta.", "macOS bietet an, sie neu zu öffnen: Stimme zu."),
    "Pour cliquer et écrire à ta place, il lui faut une autorisation de macOS. Je te montre où.":
        ("To click and type for you, it needs a macOS permission. Here is where.", "Para hacer clic y escribir por ti, necesita un permiso de macOS. Te muestro dónde.",
         "Um für dich zu klicken und zu tippen, braucht sie eine Erlaubnis von macOS. Ich zeige dir, wo."),
    "Ouvrir les Réglages": ("Open System Settings", "Abrir Ajustes", "Einstellungen öffnen"),
    "Glisse-moi": ("Drag me", "Arrástrame", "Zieh mich"),
    "Tu peux lui parler : %@.": ("You can talk to it: %@.", "Ya puedes hablarle: %@.", "Du kannst mit ihr sprechen: %@."),
    "Espace": ("Space", "Espacio", "Leertaste"),
    "Talaria a besoin de ton accord": ("Talaria needs your permission", "Talaria necesita tu permiso", "Talaria braucht deine Erlaubnis"),
    "Laisser Talaria agir": ("Let Talaria act", "Dejar actuar a Talaria", "Talaria handeln lassen"),
    "Laisser Talaria voir l'écran": ("Let Talaria see the screen", "Dejar que Talaria vea la pantalla", "Talaria den Bildschirm sehen lassen"),
    "C'est bon !": ("All set!", "¡Listo!", "Geschafft!"),
    "Bonjour !":
        ("Hello!", "¡Hola!", "Hallo!"),
    "Je m'en occupe…":
        ("On it…", "Me encargo…", "Wird erledigt…"),
    "Je regarde…":
        ("Looking…", "Miro…", "Ich schaue…"),
    "Je prépare…":
        ("Getting it ready…", "Lo preparo…", "Ich bereite es vor…"),
    "Je reprends…":
        ("Resuming…", "Continúo…", "Es geht weiter…"),
    "Tu as la main. Je reprends quand tu t'arrêtes.":
        ("You have the controls. I'll go on when you stop.", "Tienes el control. Sigo cuando pares.", "Du hast die Kontrolle. Ich mache weiter, wenn du aufhörst."),
    "Annulé":
        ("Cancelled", "Cancelado", "Abgebrochen"),
    "Annuler":
        ("Cancel", "Cancelar", "Abbrechen"),
    "Échap pour annuler":
        ("Esc to cancel", "Esc para cancelar", "Esc zum Abbrechen"),
    "Écrire une demande":
        ("Type a request", "Escribir una petición", "Anfrage eingeben"),
    "Écris ta demande":
        ("Type your request", "Escribe tu petición", "Schreib deine Anfrage"),
    "Couper le micro":
        ("Turn the mic off", "Apagar el micrófono", "Mikrofon ausschalten"),
    "Rouvrir le micro":
        ("Turn the mic on", "Encender el micrófono", "Mikrofon einschalten"),
    "Arrêter Talaria (%@)":
        ("Stop Talaria (%@)", "Detener Talaria (%@)", "Talaria beenden (%@)"),
    "Couper la voix (Échap)":
        ("Stop the voice (Esc)", "Cortar la voz (Esc)", "Stimme stoppen (Esc)"),
    "Arrêter la tâche (Échap)":
        ("Stop the task (Esc)", "Detener la tarea (Esc)", "Aufgabe stoppen (Esc)"),
    "Fermer":
        ("Close", "Cerrar", "Schließen"),
    "Micro indisponible : %@":
        ("Mic unavailable: %@", "Micrófono no disponible: %@", "Mikrofon nicht verfügbar: %@"),
    "aucun micro trouvé":
        ("no microphone found", "no se encontró ningún micrófono", "kein Mikrofon gefunden"),
    "Partage d'écran refusé. Autorise Talaria Live dans Réglages Système → Confidentialité et sécurité → Enregistrement de l'écran.":
        ("Screen access refused. Allow Talaria Live in System Settings → Privacy & Security → Screen Recording.", "Acceso a la pantalla denegado. Autoriza Talaria Live en Ajustes del Sistema → Privacidad y seguridad → Grabación de pantalla.", "Bildschirmzugriff verweigert. Erlaube Talaria Live in Systemeinstellungen → Datenschutz & Sicherheit → Bildschirmaufnahme."),
    "Connexion perdue":
        ("Connection lost", "Conexión perdida", "Verbindung verloren"),
    "Talaria ne regarde pas cette fenêtre (protégée).":
        ("Talaria is not looking at this window (protected).", "Talaria no mira esta ventana (protegida).", "Talaria sieht dieses Fenster nicht an (geschützt)."),
    "Je prépare la lecture de l'écran. En attendant, je travaille sans image.":
        ("I'm getting ready to read the screen. Until then I work without a picture.", "Me estoy preparando para leer la pantalla. Mientras tanto, trabajo sin imagen.", "Ich bereite das Lesen des Bildschirms vor. Bis dahin arbeite ich ohne Bild."),
    "Le cerveau de Talaria n'a pas démarré : %@":
        ("Talaria's brain did not start: %@", "El cerebro de Talaria no arrancó: %@", "Talarias Gehirn ist nicht gestartet: %@"),
    "Le cerveau de Talaria ne répond pas. Réessaie dans un instant.":
        ("Talaria's brain isn't answering. Try again in a moment.", "El cerebro de Talaria no responde. Inténtalo de nuevo en un momento.",
         "Talarias Gehirn antwortet nicht. Versuch es gleich noch einmal."),
    "GPT-Live ne répond pas. Réessaie dans un instant.":
        ("GPT-Live is not answering. Try again in a moment.", "GPT-Live no responde. Inténtalo de nuevo en un momento.", "GPT-Live antwortet nicht. Versuche es gleich noch einmal."),
    "La session GPT-Live s'est terminée.":
        ("The GPT-Live session ended.", "La sesión de GPT-Live ha terminado.", "Die GPT-Live-Sitzung wurde beendet."),
    "GPT-Live a refusé la session.":
        ("GPT-Live refused the session.", "GPT-Live rechazó la sesión.", "GPT-Live hat die Sitzung abgelehnt."),
    "Hermes introuvable. Indique son chemin dans les réglages de Talaria (hermesPath).":
        ("Hermes not found. Set its path in Talaria's settings (hermesPath).", "No se encuentra Hermes. Indica su ruta en los ajustes de Talaria (hermesPath).", "Hermes nicht gefunden. Gib den Pfad in Talarias Einstellungen an (hermesPath)."),
    "Le profil « %@ » de Hermes n'existe plus : rattache Talaria à un autre depuis sa page dans Hermes.":
        ("Hermes's “%@” profile no longer exists: attach Talaria to another one from its page in Hermes.", "El perfil «%@» de Hermes ya no existe: vincula Talaria a otro desde su página en Hermes.", "Das Hermes-Profil „%@“ gibt es nicht mehr: Verbinde Talaria über seine Seite in Hermes mit einem anderen."),
    "Hermes introuvable.":
        ("Hermes not found.", "No se encuentra Hermes.", "Hermes nicht gefunden."),
    "Hermes n'a pas répondu à « hermes talaria token ». Le plugin Talaria est-il activé ?":
        ("Hermes did not answer “hermes talaria token”. Is the Talaria plugin on?", "Hermes no respondió a «hermes talaria token». ¿Está activado el plugin Talaria?", "Hermes hat auf „hermes talaria token“ nicht geantwortet. Ist das Talaria-Plugin aktiviert?"),
    "Hermes a refusé de démarrer Talaria Live.":
        ("Hermes refused to start Talaria Live.", "Hermes se negó a iniciar Talaria Live.", "Hermes hat den Start von Talaria Live abgelehnt."),
    "Arrêter Talaria":
        ("Stop Talaria", "Detener Talaria", "Talaria beenden"),
    "Démarrer Talaria":
        ("Start Talaria", "Iniciar Talaria", "Talaria starten"),
    " (raccourci indisponible)":
        (" (shortcut unavailable)", " (atajo no disponible)", " (Kurzbefehl nicht verfügbar)"),
    "Mode guidé (curseur lent)":
        ("Guided mode (slow cursor)", "Modo guiado (cursor lento)", "Geführter Modus (langsamer Zeiger)"),
    "Ouvrir avec le Mac":
        ("Open when the Mac starts", "Abrir al encender el Mac", "Beim Start des Mac öffnen"),
    "Je m'ouvre maintenant avec ton Mac.":
        ("I now start with your Mac.", "Ahora me abro al encender tu Mac.", "Ich starte jetzt zusammen mit deinem Mac."),
    "Tu peux l'enlever sur ma page dans Hermes.":
        ("You can turn that off on my page in Hermes.", "Puedes quitarlo en mi página de Hermes.", "Abschalten kannst du das auf meiner Seite in Hermes."),
    "Autorisations…":
        ("Permissions…", "Permisos…", "Berechtigungen…"),
    "Ouvrir les réglages":
        ("Open settings", "Abrir los ajustes", "Einstellungen öffnen"),
    "Quitter Talaria Live":
        ("Quit Talaria Live", "Salir de Talaria Live", "Talaria Live beenden"),
    "Je clique":
        ("I'm clicking", "Hago clic", "Ich klicke"),
    "Je clique sur « %@ »":
        ("I'm clicking “%@”", "Hago clic en «%@»", "Ich klicke auf „%@“"),
    "Je double-clique":
        ("I'm double-clicking", "Hago doble clic", "Ich doppelklicke"),
    "Je double-clique sur « %@ »":
        ("I'm double-clicking “%@”", "Hago doble clic en «%@»", "Ich doppelklicke auf „%@“"),
    "Je fais un clic droit":
        ("I'm right-clicking", "Hago clic derecho", "Ich klicke rechts"),
    "Je fais un clic droit sur « %@ »":
        ("I'm right-clicking “%@”", "Hago clic derecho en «%@»", "Ich klicke rechts auf „%@“"),
    "J'ouvre %@":
        ("I'm opening %@", "Abro %@", "Ich öffne %@"),
    "Je cherche « %@ »":
        ("I'm searching for “%@”", "Busco «%@»", "Ich suche nach „%@“"),
    "l'app":
        ("the app", "la app", "die App"),
    "la page":
        ("the page", "la página", "die Seite"),
    "J'écris":
        ("I'm typing", "Escribo", "Ich schreibe"),
    "J'appuie sur %@":
        ("I'm pressing %@", "Pulso %@", "Ich drücke %@"),
    "une touche":
        ("a key", "una tecla", "eine Taste"),
    "Je remonte":
        ("I'm scrolling up", "Subo", "Ich scrolle nach oben"),
    "Je descends":
        ("I'm scrolling down", "Bajo", "Ich scrolle nach unten"),
    "Je fais défiler":
        ("I'm scrolling", "Me desplazo", "Ich scrolle"),
    "Je fais glisser":
        ("I'm dragging", "Arrastro", "Ich ziehe"),
    "Je fais glisser « %@ »":
        ("I'm dragging “%@”", "Arrastro «%@»", "Ich ziehe „%@“"),
    "Je te montre « %@ »":
        ("Here is “%@”", "Aquí está «%@»", "Hier ist „%@“"),
    "Je te montre à l'écran":
        ("I'm showing you on the screen", "Te lo muestro en la pantalla", "Ich zeige es dir auf dem Bildschirm"),
    "J'affiche un message":
        ("I'm showing a message", "Muestro un mensaje", "Ich zeige eine Nachricht"),
    "Je n'arrive pas à lire le texte : je l'envoie à %@ ?":
        ("I can't read the text: shall I send it to %@?", "No consigo leer el texto: ¿lo envío a %@?", "Ich kann den Text nicht lesen: Soll ich ihn an %@ senden?"),
    "Je n'arrive pas à lire le texte : je l'envoie dans « %@ » ?":
        ("I can't read the text: shall I send it in “%@”?", "No consigo leer el texto: ¿lo envío en «%@»?", "Ich kann den Text nicht lesen: Soll ich ihn in „%@“ senden?"),
    "Je ne vois pas à qui : j'envoie « %@ » ?":
        ("I can't see who it goes to: shall I send “%@”?", "No veo a quién va: ¿envío «%@»?", "Ich sehe nicht, an wen es geht: Soll ich „%@“ senden?"),
    "Je ne vois ni le texte, ni à qui : j'envoie ?":
        ("I can't see the text or who it goes to: shall I send it?", "No veo ni el texto ni a quién va: ¿lo envío?", "Ich sehe weder den Text noch, an wen er geht: Soll ich ihn senden?"),
    "J'envoie à %@ : « %@ » ?":
        ("Shall I send this to %@: “%@”?", "¿Envío esto a %@: «%@»?", "Soll ich das an %@ senden: „%@“?"),
    "J'envoie dans « %@ » : « %@ » ?":
        ("Shall I send this in “%@”: “%@”?", "¿Envío esto en «%@»: «%@»?", "Soll ich das in „%@“ senden: „%@“?"),
    "Je publie dans « %@ » : « %@ » ?":
        ("Shall I publish this in “%@”: “%@”?", "¿Publico esto en «%@»: «%@»?", "Soll ich das in „%@“ veröffentlichen: „%@“?"),
    "Je publie : « %@ » ?":
        ("Shall I publish this: “%@”?", "¿Publico esto: «%@»?", "Soll ich das veröffentlichen: „%@“?"),
    "Ce message n'est pas parti : ton texte est toujours là.":
        ("This message was not sent: your text is still there.", "Este mensaje no ha salido: tu texto sigue ahí.", "Diese Nachricht ist nicht rausgegangen: dein Text ist noch da."),
    "Sans réponse de ta part, ce message n'est pas parti : ton texte est toujours là.":
        ("You didn't answer, so this message was not sent: your text is still there.", "No has respondido, así que este mensaje no ha salido: tu texto sigue ahí.", "Du hast nicht geantwortet, also ist diese Nachricht nicht rausgegangen: dein Text ist noch da."),
    "J'envoie le message":
        ("I'm sending the message", "Envío el mensaje", "Ich sende die Nachricht"),
    "« %@ » est protégé : Talaria n'y touche pas. L'utilisateur le fait lui-même.":
        ("“%@” is protected: Talaria does not touch it. The user does it themselves.", "«%@» está protegido: Talaria no lo toca. Lo hace el usuario.", "„%@“ ist geschützt: Talaria fasst es nicht an. Das macht der Nutzer selbst."),
    "« %@ » est protégé : Talaria ne l'ouvre pas.":
        ("“%@” is protected: Talaria does not open it.", "«%@» está protegido: Talaria no lo abre.", "„%@“ ist geschützt: Talaria öffnet es nicht."),
    "Talaria ne tape jamais %@. L'utilisateur le saisit lui-même.":
        ("Talaria never types %@. The user enters it themselves.", "Talaria nunca escribe %@. Lo introduce el usuario.", "Talaria tippt niemals %@. Das gibt der Nutzer selbst ein."),
    "« [masqué] » remplace un numéro que tu ne vois pas : Talaria ne l'écrit jamais. L'utilisateur le saisit lui-même.":
        ("“[masqué]” stands for a number you cannot see: Talaria never writes it. The user enters it themselves.", "«[masqué]» sustituye a un número que no ves: Talaria nunca lo escribe. Lo introduce el usuario.", "„[masqué]“ steht für eine Nummer, die du nicht siehst: Talaria schreibt das nie. Das gibt der Nutzer selbst ein."),
    "(numéro masqué)":
        ("(hidden number)", "(número oculto)", "(verdeckte Nummer)"),
    "un numéro de carte":
        ("a card number", "un número de tarjeta", "eine Kartennummer"),
    "un IBAN":
        ("an IBAN", "un IBAN", "eine IBAN"),
    "%@ est protégé : Talaria n'y va pas.":
        ("%@ is protected: Talaria doesn't go there.", "%@ está protegido: Talaria no va ahí.", "%@ ist geschützt: Talaria geht dort nicht hin."),
    "Le quota de ta clé Gemini est atteint. Attends qu'il se renouvelle, ou vérifie la facturation sur aistudio.google.com.":
        ("Your Gemini key has reached its quota. Wait for it to renew, or check billing at aistudio.google.com.", "Tu clave de Gemini ha alcanzado su cuota. Espera a que se renueve o revisa la facturación en aistudio.google.com.", "Das Kontingent deines Gemini-Schlüssels ist erreicht. Warte, bis es sich erneuert, oder prüfe die Abrechnung auf aistudio.google.com."),
    "Oui":
        ("Yes", "Sí", "Ja"),
    "Non":
        ("No", "No", "Nein"),
    "Arrêter ton agent":
        ("Stop your agent", "Detener a tu agente", "Deinen Agenten stoppen"),
    "Je supprime « %@ » ?":
        ("Shall I delete “%@”?", "¿Borro «%@»?", "Soll ich „%@“ löschen?"),
    "Je paie « %@ » ?":
        ("Shall I pay “%@”?", "¿Pago «%@»?", "Soll ich „%@“ bezahlen?"),
    "%@ J'autorise ?":
        ("%@ Shall I allow this?", "%@ ¿Lo autorizo?", "%@ Soll ich das erlauben?"),
    "« %@ » : j'autorise ?":
        ("“%@”: shall I allow this?", "«%@»: ¿lo autorizo?", "„%@“: Soll ich das erlauben?"),
    "Je lance le paiement ?":
        ("Shall I make the payment?", "¿Hago el pago?", "Soll ich die Zahlung auslösen?"),
    "Je clique sur « %@ » ?":
        ("Shall I click “%@”?", "¿Hago clic en «%@»?", "Soll ich auf „%@“ klicken?"),
    "Je supprime ce qui est sélectionné ?":
        ("Shall I delete what is selected?", "¿Borro lo seleccionado?", "Soll ich die Auswahl löschen?"),
    "J'appuie sur %@ pour supprimer ?":
        ("Shall I press %@ to delete?", "¿Pulso %@ para borrar?", "Soll ich zum Löschen %@ drücken?"),
    "Je vide la corbeille ?":
        ("Shall I empty the Trash?", "¿Vacío la papelera?", "Soll ich den Papierkorb leeren?"),
    "Je n'ai pas eu ton accord, alors je ne l'ai pas fait. Tu veux toujours que je le fasse ?":
        ("You didn't answer, so I left it alone. Do you still want it?", "No me has dado permiso, así que no lo he hecho. ¿Todavía quieres que lo haga?", "Du hast nicht geantwortet, also habe ich nichts gemacht. Willst du es noch?"),
    "Quelque chose a changé entre-temps, alors je n'ai rien fait. Je recommence ?":
        ("Something changed in the meantime, so I did nothing. Shall I try again?", "Algo ha cambiado mientras tanto, así que no he hecho nada. ¿Lo intento otra vez?", "Inzwischen hat sich etwas geändert, also habe ich nichts gemacht. Soll ich es noch einmal versuchen?"),
    "Regarde l'écran : je le fais ?":
        ("Look at the screen: shall I?", "Mira la pantalla: ¿lo hago?", "Schau auf den Bildschirm: Soll ich das machen?"),
    "J'appuie sur %@ pour envoyer ?":
        ("Shall I press %@ to send?", "¿Pulso %@ para enviar?", "Soll ich zum Senden %@ drücken?"),
    "Ça peut cliquer sur « %@ » : j'appuie sur Entrée ?":
        ("This may click “%@”: shall I press Enter?", "Esto puede hacer clic en «%@»: ¿pulso Intro?", "Das kann auf „%@“ klicken: Soll ich Enter drücken?"),
    "J'ouvre « %@ » ?":
        ("Shall I open “%@”?", "¿Abro «%@»?", "Soll ich „%@“ öffnen?"),
    "Dans le terminal : %@":
        ("In the terminal: %@", "En el terminal: %@", "Im Terminal: %@"),
    "Je lance « %@ » ?":
        ("Shall I run “%@”?", "¿Ejecuto «%@»?", "Soll ich „%@“ ausführen?"),
    "Je tape « %@ » et j'appuie sur Entrée ?":
        ("Shall I type “%@” and press Enter?", "¿Escribo «%@» y pulso Intro?", "Soll ich „%@“ eintippen und Enter drücken?"),
    "Je colle ce qui a été copié ?":
        ("Shall I paste what was copied?", "¿Pego lo que se ha copiado?", "Soll ich das Kopierte einfügen?"),
    "C'est trop long pour te le montrer en entier, alors je ne l'ai pas fait.":
        ("This is too long to show you in full, so I did not do it.", "Es demasiado largo para enseñártelo entero, así que no lo he hecho.", "Das ist zu lang, um es dir ganz zu zeigen, also habe ich es nicht gemacht."),
    "Je colle dans le terminal ce qui est sélectionné ?":
        ("Shall I paste what is selected into the terminal?", "¿Pego en el terminal lo que está seleccionado?", "Soll ich das Ausgewählte ins Terminal einfügen?"),
    "Je lance ce qui est écrit à l'écran ?":
        ("Shall I run what is written on the screen?", "¿Ejecuto lo que está escrito en la pantalla?", "Soll ich ausführen, was auf dem Bildschirm steht?"),
    "Je colle dans le terminal ce qui a été copié ?":
        ("Shall I paste what was copied into the terminal?", "¿Pego en el terminal lo que se ha copiado?", "Soll ich das Kopierte ins Terminal einfügen?"),
    "Ce que j'allais taper était écrit à l'écran ou sur une page, alors je ne le fais pas de moi-même. Redis-le-moi mot pour mot si tu le veux.":
        ("What I was about to type was written on the screen or on a page, so I am not doing it on my own. Say it to me word for word if you want it.", "Lo que iba a escribir estaba en la pantalla o en una página, así que no lo hago por mi cuenta. Dímelo palabra por palabra si lo quieres.", "Was ich eintippen wollte, stand auf dem Bildschirm oder auf einer Seite, also mache ich es nicht von mir aus. Sag es mir Wort für Wort, wenn du es willst."),
    "Je n'ai rien collé dans le terminal. Dis-moi « colle » si tu le veux.":
        ("I pasted nothing into the terminal. Say “paste” if you want it.", "No he pegado nada en el terminal. Dime «pega» si lo quieres.", "Ich habe nichts ins Terminal eingefügt. Sag „füg es ein“, wenn du es willst."),
    "J'ajoute %@":
        ("Adding %@", "Añado a %@", "Ich füge %@ hinzu"),
    "Je confie ça à ton agent ?":
        ("Shall I hand this to your agent?", "¿Se lo encargo a tu agente?", "Soll ich das deinem Agenten geben?"),
    "Je confie ça à ton agent":
        ("Handing this to your agent", "Se lo encargo a tu agente", "Ich gebe das deinem Agenten"),
    "Arrêter":
        ("Stop", "Detener", "Stoppen"),
    "C'est arrêté.":
        ("Stopped.", "Detenido.", "Gestoppt."),
    "Relâche quand tu as fini.":
        ("Let go when you're done.", "Suelta cuando termines.", "Lass los, wenn du fertig bist."),
    "J'écris ce que tu as dit…":
        ("Writing down what you said…", "Escribo lo que has dicho…", "Ich schreibe auf, was du gesagt hast…"),
    "le raccourci":
        ("the shortcut", "el atajo", "das Tastenkürzel"),
    "Je n'ai rien entendu. Tiens %@ pendant que tu parles.":
        ("I didn't hear anything. Hold %@ while you talk.", "No he oído nada. Mantén %@ mientras hablas.", "Ich habe nichts gehört. Halte %@ gedrückt, während du sprichst."),
    "La touche est restée enfoncée. Je n'ai rien gardé.":
        ("The key stayed down. I kept nothing.", "La tecla se ha quedado pulsada. No he guardado nada.", "Die Taste blieb gedrückt. Ich habe nichts behalten."),
    "Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande.":
        ("I can't listen to you this way yet. Type your request instead.", "Todavía no puedo escucharte así. Escríbeme lo que necesitas.", "So kann ich dir noch nicht zuhören. Schreib mir deine Anfrage."),
    "La Dictée est éteinte sur ton Mac. Allume-la dans Réglages Système → Clavier, ou écris ta demande.":
        ("Dictation is off on your Mac. Turn it on in System Settings → Keyboard, or type your request.", "El Dictado está desactivado en tu Mac. Actívalo en Ajustes del Sistema → Teclado, o escribe lo que necesitas.",
         "Die Diktierfunktion ist auf deinem Mac aus. Schalte sie in Systemeinstellungen → Tastatur ein, oder schreib deine Anfrage."),
    "Autorise-moi dans Réglages Système → Confidentialité et sécurité → Reconnaissance vocale, ou écris ta demande.":
        ("Allow me in System Settings → Privacy & Security → Speech Recognition, or type your request.", "Autorízame en Ajustes del Sistema → Privacidad y seguridad → Reconocimiento de voz, o escribe lo que necesitas.",
         "Erlaube es mir in Systemeinstellungen → Datenschutz & Sicherheit → Spracherkennung, oder schreib deine Anfrage."),
    "Je regarde ta fenêtre…":
        ("I'm looking at your window…", "Miro tu ventana…", "Ich sehe mir dein Fenster an…"),
    "Je m'en occupe : « %@ »":
        ("I'm on it: “%@”", "Estoy en ello: «%@»", "Ich bin dran: „%@“"),
    "Ton agent travaille : « %@ »":
        ("Your agent is working: “%@”", "Tu agente está trabajando: «%@»", "Dein Agent arbeitet: „%@“"),
    "Ton agent travaille depuis %@ min : « %@ »":
        ("Your agent has been working for %@ min: “%@”", "Tu agente lleva %@ min trabajando: «%@»", "Dein Agent arbeitet seit %@ min: „%@“"),
    "La suite est dans Hermes.":
        ("The rest is in Hermes.", "El resto está en Hermes.", "Der Rest steht in Hermes."),
    "Ton agent a fini. Clique pour lire sa réponse.":
        ("Your agent is done. Click to read its answer.", "Tu agente ha terminado. Haz clic para leer su respuesta.", "Dein Agent ist fertig. Klick, um seine Antwort zu lesen."),
    "J'ai ta réponse. Clique pour la lire.":
        ("I have your answer. Click to read it.", "Tengo tu respuesta. Haz clic para leerla.", "Ich habe deine Antwort. Klick, um sie zu lesen."),
    "J'ai besoin de l'écran quelques secondes.":
        ("I need the screen for a few seconds.", "Necesito la pantalla unos segundos.", "Ich brauche den Bildschirm ein paar Sekunden."),
    "Tu veux dire %@ ?":
        ("Do you mean %@?", "¿Quieres decir %@?", "Meinst du %@?"),
    "D'ici, je n'ai pas accès à tes mails. Je regarde à l'écran ?":
        ("I can't reach your mail from here. Shall I look on the screen?", "Desde aquí no puedo ver tus correos. ¿Miro en la pantalla?", "Von hier komme ich nicht an deine Mails. Soll ich am Bildschirm nachsehen?"),
    "D'ici, je n'ai pas accès à tes messages. Je regarde à l'écran ?":
        ("I can't reach your messages from here. Shall I look on the screen?", "Desde aquí no puedo ver tus mensajes. ¿Miro en la pantalla?", "Von hier komme ich nicht an deine Nachrichten. Soll ich am Bildschirm nachsehen?"),
    "Ton agenda, je ne le lis que devant toi. Je le fais ?":
        ("I only read your calendar in front of you. Shall I?", "Tu calendario solo lo leo delante de ti. ¿Lo hago?", "Deinen Kalender lese ich nur vor deinen Augen. Soll ich?"),
    "Réponds devant : clique, ou écris-le.":
        ("Answer in the capsule: click, or type it.", "Responde en la cápsula: haz clic o escríbelo.", "Antworte in der Kapsel: Klick, oder schreib es."),
    "D'ici, je n'ai pas accès à tes fichiers. Je regarde à l'écran ?":
        ("I can't reach your files from here. Shall I look on the screen?", "Desde aquí no puedo ver tus archivos. ¿Miro en la pantalla?", "Von hier komme ich nicht an deine Dateien. Soll ich am Bildschirm nachsehen?"),
    "Vas-y":
        ("Go ahead", "Adelante", "Leg los"),
    "Plus tard":
        ("Later", "Luego", "Später"),
    "Je ne retrouve plus la fenêtre dont tu parlais.":
        ("I can't find the window you were talking about any more.", "Ya no encuentro la ventana de la que hablabas.", "Ich finde das Fenster nicht mehr, von dem du gesprochen hast."),
    "Je confie ça à ton agent ? Il peut se servir de tes comptes sans te redemander.":
        ("Shall I give this to your agent? It can use your accounts without asking you again.", "¿Se lo paso a tu agente? Puede usar tus cuentas sin volver a preguntarte.", "Soll ich das deinem Agenten geben? Er kann deine Konten nutzen, ohne noch mal zu fragen."),
    "Dis « oui » ou « non », ou clique.":
        ("Say “yes” or “no”, or click.", "Di «sí» o «no», o haz clic.", "Sag „ja“ oder „nein“, oder klick."),
    "Clique, ou tiens %@ et dis « oui ».":
        ("Click, or hold %@ and say “yes”.", "Haz clic, o mantén %@ y di «sí».", "Klick, oder halt %@ und sag „ja“."),
    "Je préviens ton agent…":
        ("I'm telling your agent…", "Aviso a tu agente…", "Ich sage deinem Agenten Bescheid…"),
    "Clique, ou tiens %@ et dis son numéro.":
        ("Click, or hold %@ and say its number.", "Haz clic, o mantén %@ y di su número.", "Klick, oder halt %@ und sag die Nummer."),
    "Je finis la demande d'avant, puis je m'occupe de celle-ci.":
        ("I'll finish the one before, then get to this one.", "Termino lo anterior y luego me pongo con esto.", "Ich mache erst das andere fertig, dann kommt das hier dran."),
    "J'en ai déjà deux. Redemande-moi dans un instant.":
        ("I already have two. Ask me again in a moment.", "Ya tengo dos. Pídemelo otra vez en un momento.", "Ich habe schon zwei. Frag mich gleich noch mal."),
    "Ton agent travaille encore. Redemande-moi quand il a fini.":
        ("Your agent is still working. Ask me again when it's done.", "Tu agente sigue trabajando. Pídemelo otra vez cuando termine.", "Dein Agent arbeitet noch. Frag mich noch mal, wenn er fertig ist."),
    "Ton agent n'a pas pu finir. Redemande-le-moi et je le relance.":
        ("Your agent could not finish. Ask me again and I will start it over.", "Tu agente no ha podido terminar. Pídemelo otra vez y lo vuelvo a lanzar.", "Dein Agent konnte nicht fertig werden. Frag mich noch einmal, dann starte ich ihn neu."),
    "Ton agent s'est arrêté pendant la veille. Regarde ce qu'il a déjà fait.":
        ("Your agent stopped while the Mac was asleep. Check what it already did.", "Tu agente se detuvo mientras el Mac dormía. Mira lo que ya ha hecho.", "Dein Agent hat im Ruhezustand aufgehört. Sieh nach, was er schon gemacht hat."),
    "J'ai arrêté ton agent.":
        ("I stopped your agent.", "He detenido a tu agente.", "Ich habe deinen Agenten gestoppt."),
    "La conversation est en train de s'ouvrir. Redemande-moi dans un instant.":
        ("The conversation is opening. Ask me again in a moment.", "La conversación se está abriendo. Pídemelo otra vez en un momento.", "Das Gespräch öffnet sich gerade. Frag mich gleich noch mal."),
    "mets le plugin Talaria à jour":
        ("update the Talaria plugin", "actualiza el plugin Talaria", "aktualisiere das Talaria-Plugin"),
    "Dans « %@ » :":
        ("In “%@”:", "En «%@»:", "In „%@“:"),
    "« %@ » : %@":
        ("“%@”: %@", "«%@»: %@", "„%@“: %@"),
    "Déjà écrit, « %@ » : %@":
        ("Already there, “%@”: %@", "Ya escrito, «%@»: %@", "Steht schon da, „%@“: %@"),
    "Déjà coché : « %@ ».":
        ("Already ticked: “%@”.", "Ya marcado: «%@».", "Schon angehakt: „%@“."),
    "La page dit : « %@ ».":
        ("The page says: “%@”.", "La página dice: «%@».", "Auf der Seite steht: „%@“."),
    "J'appuie sur « %@ ».":
        ("I press “%@”.", "Pulso «%@».", "Ich drücke auf „%@“."),
    "Texte":
        ("Text", "Texto", "Text"),
    "Envoyer":
        ("Send", "Enviar", "Senden"),
    "Publier":
        ("Publish", "Publicar", "Veröffentlichen"),
    "C'est écrit. Je n'ai rien envoyé.":
        ("It's written. I sent nothing.", "Está escrito. No he enviado nada.", "Es steht da. Ich habe nichts gesendet."),
    "J'ai appuyé sur « %@ » : la page a pris le texte.":
        ("I pressed “%@”: the page took the text.", "He pulsado «%@»: la página ha tomado el texto.", "Ich habe auf „%@“ gedrückt: Die Seite hat den Text übernommen."),
    "C'est fait : j'ai appuyé sur « %@ ».":
        ("It's done: I pressed “%@”.", "Hecho: he pulsado «%@».", "Erledigt: Ich habe auf „%@“ gedrückt."),
    "J'ai appuyé sur « %@ », mais je n'ai pas vu le résultat. Regarde la page avant de recommencer.":
        ("I pressed “%@”, but I didn't see the result. Check the page before trying again.", "He pulsado «%@», pero no he visto el resultado. Mira la página antes de repetir.", "Ich habe auf „%@“ gedrückt, aber das Ergebnis nicht gesehen. Sieh auf der Seite nach, bevor du es noch mal versuchst."),
    "Je n'ai rien écrit ni envoyé.":
        ("I wrote nothing and sent nothing.", "No he escrito ni enviado nada.", "Ich habe nichts geschrieben und nichts gesendet."),
    "Le texte est dans la page, ou il y arrive. Je n'ai rien envoyé.":
        ("The text is on the page, or on its way there. I sent nothing.", "El texto está en la página, o está llegando. No he enviado nada.", "Der Text ist auf der Seite oder kommt gleich. Ich habe nichts gesendet."),
    "Une partie est faite : regarde la page. Je n'ai rien envoyé.":
        ("Part of it is done: check the page. I sent nothing.", "Una parte está hecha: mira la página. No he enviado nada.", "Ein Teil ist erledigt: Sieh auf der Seite nach. Ich habe nichts gesendet."),
    "« %@ » contient déjà un texte : je n'y touche pas.":
        ("“%@” already holds some text: I leave it alone.", "«%@» ya tiene un texto: no lo toco.", "In „%@“ steht schon ein Text: Den lasse ich in Ruhe."),
    "La page a changé, ou elle n'est plus là.":
        ("The page changed, or it is gone.", "La página ha cambiado, o ya no está.", "Die Seite hat sich geändert oder ist weg."),
    "Tu te sers de cette fenêtre : je te laisse la main.":
        ("You are using this window: I leave it to you.", "Estás usando esta ventana: te la dejo.", "Du benutzt dieses Fenster gerade: Ich überlasse es dir."),
    "Je n'y arrive plus d'ici : affiche la page, puis redemande-moi.":
        ("I can't do it from here any more: show the page, then ask me again.", "Desde aquí ya no puedo: muestra la página y vuelve a pedírmelo.", "Von hier geht es nicht mehr: Zeig die Seite an und frag noch mal."),
    "Le bouton « %@ » est éteint.":
        ("The “%@” button is greyed out.", "El botón «%@» está desactivado.", "Der Knopf „%@“ ist ausgegraut."),
    "Je n'arrive pas à appuyer d'ici.":
        ("I can't press it from here.", "Desde aquí no consigo pulsar.", "Von hier aus kann ich nicht drücken."),
    "Je ne vois pas encore le texte dans sa case.":
        ("I can't see the text in its box yet.", "Todavía no veo el texto en su casilla.", "Ich sehe den Text noch nicht in seinem Feld."),
    "La page ne contient plus ce que tu as vu.":
        ("The page no longer holds what you saw.", "La página ya no tiene lo que has visto.", "Auf der Seite steht nicht mehr, was du gesehen hast."),
    "Ton écran est verrouillé.":
        ("Your screen is locked.", "Tu pantalla está bloqueada.", "Dein Bildschirm ist gesperrt."),
    "Cette page est protégée : je n'y touche pas.":
        ("This page is protected: I leave it alone.", "Esta página está protegida: no la toco.", "Diese Seite ist geschützt: Ich lasse sie in Ruhe."),
]
