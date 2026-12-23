// Talaria in Hermes Desktop: one page (start, see and steer the voice co-pilot), one status-bar button, ⌘K commands.
// It only talks to its own routes (dashboard/plugin_api.py), which reach the Talaria Live app on this Mac.
import * as sdk from '@hermes/plugin-sdk'
import { useEffect, useRef, useState } from 'react'
import { Fragment, jsx, jsxs } from 'react/jsx-runtime'

const { atom, Codicon, ConfirmDialog, DropdownMenu, DropdownMenuContent, DropdownMenuTrigger, host, ModelCatalogMenu, ModelMenuCloseContext, PALETTE_AREA, pluginSettingsHref, ROUTES_AREA, SIDEBAR_NAV_AREA, STATUSBAR_AREAS, Tip, usePluginI18n, useValue } = sdk
const ID = 'talaria'
const PATH = '/talaria'

const LOCALES = {
  en: {
    waiting: "I'm listening",
    onIt: "I'm on it",
    steps: "See my {n} steps",
    step1: "See what I did",
    hideSteps: "Hide",
    stepFailed: "did not work",
    inSeconds: "in {n} s, or Esc",
    inCapsule: "Answer in the capsule: yes or no.",
    orType: "Or type",
    guidedSub: "To follow its moves by eye. It works more slowly.",
    accessTitle: "macOS access",
    accessibilityWhy: "To click and type",
    approvalsNow: "Now: {m}",
    brainSub: "It looks at the screen and decides each step",
    effortLabel: "Thinking effort",
    effortSub: "Higher is more careful, and slower",
    changeInHermes: "Change in Hermes",
    colorRow: "Colour",
    colorSub: "The sphere, here and in the capsule",
    color_blue: "Blue",
    color_green: "Green",
    color_pink: "Pink",
    color_theme: "The theme's",
    color_violet: "Violet",
    editLists: "Edit the lists",
    effort_default: "the model's own",
    effort_high: "high",
    effort_low: "low",
    effort_medium: "medium",
    effort_minimal: "minimal",
    effort_none: "none",
    effort_xhigh: "very high",
    granted: "Granted",
    journalRow: "Write sessions into Hermes",
    journalSub: "One conversation per session, to read again or continue",
    microphoneWhy: "To hear you",
    mode_manual: "ask every time",
    mode_off: "off",
    mode_smart: "smart",
    n1: "Open a password manager",
    n2: "Go to your bank or tax website",
    n3: "Type a card number or an IBAN",
    neverTitle: "Never, even in yolo",
    safetyFollows: "Follows Hermes's approvals",
    safetyTitle: "Safety",
    screenWhy: "To see what's on screen",
    settingsTitle: "Settings",
    source: "Source code on GitHub",
    spaceKey: "Space",
    toCall: "to call it",
    keyTaken: "is already taken on this computer: start Talaria with the button.",
    tryNow: "Try it now",
    voiceSub: "The one that listens and answers",
    wayChatText: "Ask your agent to act on the screen: Talaria does the moves, the answer stays in the conversation.",
    wayChatTitle: "In a Hermes conversation",
    wayKeyText: "⌃ Space: a short press and it comes. Hold it and talk, and it does it in the background.",
    wayKeyTextPc: "⌃ Space, then talk. The capsule stays on screen until you say “stop” or press again.",
    wayKeyTitle: "From any app",
    updateApp: "The plugin is now {v}: run \"hermes talaria app\" in a terminal to bring the app up to date.",
    waysNote: "Talaria uses your Hermes agent's memory and tools, and hands it what takes longer.",
    waysTitle: "Two ways to call it",
    journalOff: "No",
    journalEach: "One per session",
    journalOne: "Just one",
    placeRow: "Where the capsule sits",
    placeSub: "At the top: under the notch if your screen has one, otherwise just below the menu bar.",
    placeFree: "Where I put it",
    placeTop: "Top of the screen",
    journalSubOne: "All in a row in the “Talaria” conversation, where you can also talk to your agent",
    journalSubOff: "Nothing is kept in Hermes",
    appMissing: "The Mac app still needs installing",
    appMissingSub: "It gives Talaria macOS access and the ⌃ Space shortcut. It shows up nowhere. Install also turns on Hermes's computer_use and browser tools.",
    install: "Install",
    installing: "Installing…",
    installingSub: "One or two minutes: the app is built on your Mac.",
    noTools: "Apple's developer tools did not install. Try again to reopen Apple's window, or run this in a terminal:",
    stepHermes: "Turning on Hermes's computer_use and browser tools…",
    stepDriver: "Hermes is installing the driver computer_use acts through. A few minutes the first time.",
    stepTools: "The app is built with Apple's developer tools: Apple's window has opened. Click Install there, Talaria goes on by itself.",
    driverFailed: "Hermes could not install computer_use's driver. Run this in a terminal, then try again:",
    installFailed: "The installation did not finish.",
    tagline: "Your Hermes agent acts while you talk to it, from any app.",
    appMissingPc: "The Talaria Live app still needs installing",
    appMissingSubPc: "It gives Talaria the Ctrl + Space shortcut, the voice and the capsule. It shows up nowhere. Install also turns on Hermes's computer_use and browser tools, and their driver.",
    installingSubPc: "One or two minutes: the app is downloading.",
    voiceLabel: "Voice",
    brainLabel: "Model that sees and acts",
    noKey: "Gemini needs a Gemini key in Hermes.",
    pick: "Choose a model",
    choosing: "Saving…",
    _lang: "en",
    c1a: "“Open Notes and write a shopping list.”",
    c1b: "“Scroll down and click the second link.”",
    c2b: "“How do I share this file?”",
    c3b: "“Sum up this page for me.”",
    c4b: "“Make this paragraph shorter.”",
    k1t: "cancels what it is doing",
    k2t: "stops Talaria",
    k3t: "move it and Talaria pauses",
    k4t: "of warning before it sends, pays or deletes",
    toolsOff: "Hermes's computer_use and browser tools could not be turned on. Run this in a terminal:",
    ready: "Ready",
    closed: "Talaria Live is closed: the button opens it.",
    voice: "Voice: {m}",
    open: 'Open Talaria', start: 'Start Talaria', stop: 'Stop Talaria', toggle: 'Talaria: start or stop listening', stopShort: 'Stop', starting: 'Starting…', cancel: 'Cancel', settings: 'Settings',
    idle: "Talaria",
    connecting: 'Connecting…', connectingSub: 'A few seconds to open the mic and the screen.',
    listening: 'Listening', listeningSub: 'Speak normally, in any app.',
    speaking: 'Speaking', acting: 'Working', paused: 'You have the controls', pausedSub: 'Talaria resumes when you stop.',
    muted: 'Mic off', mutedSub: 'Talaria hears nothing. You can still type.', confirm: 'About to act', error: 'Something went wrong', micOn: 'Mic on', micOff: 'Mic off', guided: 'Slow cursor',
    ask: 'Type a request', send: 'Send',
    permissions: 'macOS permissions', permissionsSub: 'Talaria cannot work without all three.', screen: 'Screen Recording', accessibility: 'Accessibility', microphone: 'Microphone', allow: 'Allow',
    notMac: 'Not on this system', notMacSub: 'Talaria runs on macOS, Windows and Linux, but not on this system or processor.',
    unreachable: 'Hermes cannot reach Talaria', unreachableSub: 'Check that the Talaria plugin is on in Capabilities → Plugins, then try again.', retry: 'Try again', failed: 'Talaria did not answer. Try again.'
  },
  fr: {
    waiting: "Je t'écoute",
    onIt: "Je m'en occupe",
    steps: "Voir mes {n} gestes",
    step1: "Voir ce que j'ai fait",
    hideSteps: "Masquer",
    stepFailed: "n'a pas marché",
    inSeconds: "dans {n} s, ou Échap",
    inCapsule: "Réponds dans la capsule : oui ou non.",
    orType: "Ou écris-lui",
    guidedSub: "Pour suivre ses gestes des yeux. Elle va moins vite.",
    accessTitle: "Accès macOS",
    accessibilityWhy: "Pour cliquer et écrire",
    approvalsNow: "Actuellement : {m}",
    brainSub: "Il regarde l’écran et décide de chaque étape",
    effortLabel: "Effort de réflexion",
    effortSub: "Plus élevé : plus attentive, mais plus lente",
    changeInHermes: "Changer dans Hermes",
    colorRow: "Couleur",
    colorSub: "La sphère, ici et dans la capsule",
    color_blue: "Bleu",
    color_green: "Vert",
    color_pink: "Rose",
    color_theme: "Celle du thème",
    color_violet: "Violet",
    editLists: "Modifier les listes",
    effort_default: "celui du modèle",
    effort_high: "élevé",
    effort_low: "faible",
    effort_medium: "moyen",
    effort_minimal: "minimal",
    effort_none: "aucun",
    effort_xhigh: "très élevé",
    granted: "Accordé",
    journalRow: "Écrire les sessions dans Hermes",
    journalSub: "Une discussion par session, à relire ou à continuer",
    microphoneWhy: "Pour t'entendre",
    mode_manual: "demander à chaque fois",
    mode_off: "désactivées",
    mode_smart: "intelligentes",
    n1: "Ouvrir un gestionnaire de mots de passe",
    n2: "Aller sur ta banque ou sur le site des impôts",
    n3: "Taper un numéro de carte ou un IBAN",
    neverTitle: "Jamais, même en yolo",
    safetyFollows: "Suit les validations de Hermes",
    safetyTitle: "Sécurité",
    screenWhy: "Pour voir ce qui est affiché",
    settingsTitle: "Réglages",
    source: "Code source sur GitHub",
    spaceKey: "Espace",
    toCall: "pour l'appeler",
    keyTaken: "est déjà pris sur cet ordinateur : lance Talaria avec le bouton.",
    tryNow: "Essayer maintenant",
    voiceSub: "Celle qui t’écoute et te répond",
    wayChatText: "Demande à ton agent d'agir sur l'écran : Talaria fait les gestes, la réponse reste dans la discussion.",
    wayChatTitle: "Dans une discussion Hermes",
    wayKeyText: "⌃ Espace : un appui court, elle vient. Tiens et parle, elle s'en occupe derrière.",
    wayKeyTextPc: "⌃ Espace, puis parle. La capsule reste à l'écran jusqu'à ce que tu dises « stop » ou que tu rappuies.",
    wayKeyTitle: "Depuis n'importe quelle app",
    updateApp: "Le plugin est passé en {v} : lance « hermes talaria app » dans un terminal pour mettre l'app à jour.",
    waysNote: "Talaria utilise la mémoire et les outils de ton agent Hermes, et lui confie ce qui demande plus de temps.",
    waysTitle: "Deux façons de l'appeler",
    journalOff: "Non",
    journalEach: "Une par session",
    journalOne: "Une seule",
    placeRow: "Place de la capsule",
    placeSub: "En haut : sous l'encoche si ton écran en a une, sinon juste sous la barre des menus.",
    placeFree: "Où je la pose",
    placeTop: "En haut de l'écran",
    journalSubOne: "Toutes à la suite dans la discussion « Talaria », où tu peux aussi parler à ton agent",
    journalSubOff: "Rien n'est gardé dans Hermes",
    appMissing: "Il reste à installer l'app Mac",
    appMissingSub: "Elle donne à Talaria les accès de macOS et le raccourci ⌃ Espace. Elle ne s'affiche nulle part. Installer active aussi les outils computer_use et browser de Hermes.",
    install: "Installer",
    installing: "Installation…",
    installingSub: "Une à deux minutes : l'app est construite sur ton Mac.",
    noTools: "Les outils de développement d'Apple ne se sont pas installés. Réessaie pour rouvrir la fenêtre d'Apple, ou lance ceci dans un terminal :",
    stepHermes: "Activation des outils computer_use et browser de Hermes…",
    stepDriver: "Hermes installe le pilote par lequel computer_use agit. Quelques minutes la première fois.",
    stepTools: "L'app se construit avec les outils de développement d'Apple : la fenêtre d'Apple s'est ouverte. Clique sur Installer, Talaria continue toute seule.",
    driverFailed: "Hermes n'a pas pu installer le pilote de computer_use. Lance ceci dans un terminal, puis réessaie :",
    installFailed: "L'installation n'a pas abouti.",
    tagline: "Ton agent Hermes agit pendant que tu lui parles, depuis n'importe quelle app.",
    appMissingPc: "Il reste à installer l'app Talaria Live",
    appMissingSubPc: "Elle donne à Talaria le raccourci Ctrl + Espace, la voix et la capsule. Elle ne s'affiche nulle part. Installer active aussi les outils computer_use et browser de Hermes, et leur pilote.",
    installingSubPc: "Une à deux minutes : l'app est téléchargée.",
    voiceLabel: "Voix",
    brainLabel: "Modèle qui voit et agit",
    noKey: "Gemini demande une clé Gemini dans Hermes.",
    pick: "Choisir un modèle",
    choosing: "Enregistrement…",
    _lang: "fr",
    c1a: "« Ouvre Notes et écris une liste de courses. »",
    c1b: "« Descends et clique sur le deuxième lien. »",
    c2b: "« Comment je partage ce fichier ? »",
    c3b: "« Résume-moi cette page. »",
    c4b: "« Raccourcis ce paragraphe. »",
    k1t: "annule ce qu'elle fait",
    k2t: "arrête Talaria",
    k3t: "bouge-la et Talaria se met en pause",
    k4t: "pour annuler avant un envoi, un paiement ou une suppression",
    toolsOff: "Les outils computer_use et browser de Hermes n'ont pas pu être activés. Lance ceci dans un terminal :",
    ready: "Prête",
    closed: "Talaria Live est fermée : le bouton l'ouvre.",
    voice: "Voix : {m}",
    open: 'Ouvrir Talaria', start: 'Démarrer Talaria', stop: 'Arrêter Talaria', toggle: "Talaria : démarrer ou arrêter l'écoute", stopShort: 'Arrêter', starting: 'Démarrage…', cancel: 'Annuler', settings: 'Réglages',
    idle: "Talaria",
    connecting: 'Connexion…', connectingSub: "Quelques secondes pour ouvrir le micro et l'écran.",
    listening: "À l'écoute", listeningSub: "Parle normalement, dans n'importe quelle app.",
    speaking: 'Talaria parle', acting: 'Au travail', paused: 'Tu as la main', pausedSub: "Talaria reprend quand tu t'arrêtes.",
    muted: 'Micro coupé', mutedSub: "Talaria n'entend rien. Tu peux encore écrire.", confirm: "Sur le point d'agir", error: "Quelque chose n'a pas marché", micOn: 'Micro ouvert', micOff: 'Micro coupé', guided: 'Curseur lent',
    ask: 'Écris une demande', send: 'Envoyer',
    permissions: 'Autorisations macOS', permissionsSub: 'Talaria a besoin des trois pour fonctionner.', screen: "Enregistrement de l'écran", accessibility: 'Accessibilité', microphone: 'Micro', allow: 'Autoriser',
    notMac: 'Pas sur ce système', notMacSub: "Talaria marche sur macOS, Windows et Linux, mais pas sur ce système ou ce processeur.",
    unreachable: 'Hermes ne joint pas Talaria', unreachableSub: 'Vérifie que le plugin Talaria est activé dans Capacités → Plugins, puis réessaie.', retry: 'Réessayer', failed: "Talaria n'a pas répondu. Réessaie."
  },
  es: {
    waiting: "Te escucho",
    onIt: "Me encargo",
    steps: "Ver mis {n} pasos",
    step1: "Ver lo que hice",
    hideSteps: "Ocultar",
    stepFailed: "no funcionó",
    inSeconds: "en {n} s, o Esc",
    inCapsule: "Responde en la cápsula: sí o no.",
    orType: "O escribe",
    guidedSub: "Para seguir sus gestos con la vista. Va más despacio.",
    accessTitle: "Acceso de macOS",
    accessibilityWhy: "Para hacer clic y escribir",
    approvalsNow: "Ahora: {m}",
    brainSub: "Mira la pantalla y decide cada paso",
    effortLabel: "Esfuerzo de razonamiento",
    effortSub: "Cuanto más alto, más cuidadosa y más lenta",
    changeInHermes: "Cambiar en Hermes",
    colorRow: "Color",
    colorSub: "La esfera, aquí y en la cápsula",
    color_blue: "Azul",
    color_green: "Verde",
    color_pink: "Rosa",
    color_theme: "El del tema",
    color_violet: "Violeta",
    editLists: "Editar las listas",
    effort_default: "el del modelo",
    effort_high: "alto",
    effort_low: "bajo",
    effort_medium: "medio",
    effort_minimal: "mínimo",
    effort_none: "ninguno",
    effort_xhigh: "muy alto",
    granted: "Concedido",
    journalRow: "Escribir las sesiones en Hermes",
    journalSub: "Una conversación por sesión, para releer o continuar",
    microphoneWhy: "Para oírte",
    mode_manual: "preguntar siempre",
    mode_off: "desactivadas",
    mode_smart: "inteligentes",
    n1: "Abrir un gestor de contraseñas",
    n2: "Ir a tu banco o a la web de impuestos",
    n3: "Escribir un número de tarjeta o un IBAN",
    neverTitle: "Nunca, ni en yolo",
    safetyFollows: "Sigue las validaciones de Hermes",
    safetyTitle: "Seguridad",
    screenWhy: "Para ver lo que hay en pantalla",
    settingsTitle: "Ajustes",
    source: "Código fuente en GitHub",
    spaceKey: "Espacio",
    toCall: "para llamarla",
    keyTaken: "ya está ocupado en este ordenador: inicia Talaria con el botón.",
    tryNow: "Probar ahora",
    voiceSub: "La que te escucha y te responde",
    wayChatText: "Pide a tu agente que actúe en la pantalla: Talaria hace los gestos y la respuesta queda en la conversación.",
    wayChatTitle: "En una conversación de Hermes",
    wayKeyText: "⌃ Espacio: una pulsación corta y viene. Mantén y habla, y se ocupa en segundo plano.",
    wayKeyTextPc: "⌃ Espacio y habla. La cápsula se queda en pantalla hasta que digas «stop» o vuelvas a pulsar.",
    wayKeyTitle: "Desde cualquier app",
    updateApp: "El plugin ya está en la {v}: ejecuta «hermes talaria app» en un terminal para actualizar la app.",
    waysNote: "Talaria usa la memoria y las herramientas de tu agente Hermes, y le confía lo que lleva más tiempo.",
    waysTitle: "Dos formas de llamarla",
    journalOff: "No",
    journalEach: "Una por sesión",
    journalOne: "Solo una",
    placeRow: "Lugar de la cápsula",
    placeSub: "Arriba: bajo el notch si tu pantalla lo tiene; si no, justo debajo de la barra de menús.",
    placeFree: "Donde la pongo",
    placeTop: "Arriba de la pantalla",
    journalSubOne: "Todas seguidas en la conversación «Talaria», donde también puedes hablar con tu agente",
    journalSubOff: "No se guarda nada en Hermes",
    appMissing: "Falta instalar la app para Mac",
    appMissingSub: "Da a Talaria los accesos de macOS y el atajo ⌃ Espacio. No aparece en ningún sitio. Instalar también activa las herramientas computer_use y browser de Hermes.",
    install: "Instalar",
    installing: "Instalando…",
    installingSub: "Uno o dos minutos: la app se construye en tu Mac.",
    noTools: "Las herramientas de desarrollo de Apple no se han instalado. Vuelve a intentarlo para reabrir la ventana de Apple, o ejecuta esto en un terminal:",
    stepHermes: "Activando las herramientas computer_use y browser de Hermes…",
    stepDriver: "Hermes instala el controlador con el que actúa computer_use. Unos minutos la primera vez.",
    stepTools: "La app se construye con las herramientas de desarrollo de Apple: se ha abierto la ventana de Apple. Haz clic en Instalar, Talaria sigue sola.",
    driverFailed: "Hermes no ha podido instalar el controlador de computer_use. Ejecuta esto en un terminal y vuelve a intentarlo:",
    installFailed: "La instalación no ha terminado.",
    tagline: "Tu agente Hermes actúa mientras le hablas, desde cualquier app.",
    appMissingPc: "Falta instalar la app Talaria Live",
    appMissingSubPc: "Da a Talaria el atajo Ctrl + Espacio, la voz y la cápsula. No aparece en ningún sitio. Instalar también activa las herramientas computer_use y browser de Hermes, y su controlador.",
    installingSubPc: "Uno o dos minutos: se descarga la app.",
    voiceLabel: "Voz",
    brainLabel: "Modelo que ve y actúa",
    noKey: "Gemini necesita una clave de Gemini en Hermes.",
    pick: "Elegir un modelo",
    choosing: "Guardando…",
    _lang: "es",
    open: "Abrir Talaria",
    start: "Iniciar Talaria",
    stop: "Detener Talaria",
    toggle: "Talaria: empezar o dejar de escuchar",
    stopShort: "Detener",
    starting: "Iniciando…",
    cancel: "Cancelar",
    settings: "Ajustes",
    idle: "Talaria",
    connecting: "Conectando…",
    connectingSub: "Unos segundos para abrir el micrófono y la pantalla.",
    listening: "Escuchando",
    listeningSub: "Habla con normalidad, en cualquier app.",
    speaking: "Talaria habla",
    acting: "Trabajando",
    paused: "Tienes el control",
    pausedSub: "Talaria sigue cuando pares.",
    muted: "Micrófono apagado",
    mutedSub: "Talaria no oye nada. Aún puedes escribir.",
    confirm: "A punto de actuar",
    error: "Algo ha fallado",
    micOn: "Micrófono encendido",
    micOff: "Micrófono apagado",
    guided: "Cursor lento",
    ask: "Escribe una petición",
    send: "Enviar",
    permissions: "Permisos de macOS",
    permissionsSub: "Talaria necesita los tres para funcionar.",
    screen: "Grabación de pantalla",
    accessibility: "Accesibilidad",
    microphone: "Micrófono",
    allow: "Permitir",
    notMac: "No en este sistema",
    notMacSub: "Talaria funciona en macOS, Windows y Linux, pero no en este sistema o procesador.",
    unreachable: "Hermes no puede contactar con Talaria",
    unreachableSub: "Comprueba que el plugin Talaria está activado en los ajustes de plugins y vuelve a intentarlo.",
    retry: "Reintentar",
    failed: "Talaria no ha respondido. Inténtalo de nuevo.",
    c1a: "«Abre Notas y escribe una lista de la compra.»",
    c1b: "«Baja y haz clic en el segundo enlace.»",
    c2b: "«¿Cómo comparto este archivo?»",
    c3b: "«Resúmeme esta página.»",
    c4b: "«Acorta este párrafo.»",
    k1t: "cancela lo que está haciendo",
    k2t: "detiene Talaria",
    k3t: "muévelo y Talaria se pone en pausa",
    k4t: "para cancelar antes de enviar, pagar o eliminar",
    toolsOff: "No se han podido activar las herramientas computer_use y browser de Hermes. Ejecuta esto en un terminal:",
    ready: "Lista",
    closed: "Talaria Live está cerrada: el botón la abre.",
    voice: "Voz: {m}",
  },
  de: {
    waiting: "Ich höre zu",
    onIt: "Ich kümmere mich darum",
    steps: "Meine {n} Schritte ansehen",
    step1: "Ansehen, was ich getan habe",
    hideSteps: "Ausblenden",
    stepFailed: "hat nicht geklappt",
    inSeconds: "in {n} s, oder Esc",
    inCapsule: "Antworte in der Kapsel: ja oder nein.",
    orType: "Oder schreib",
    guidedSub: "Damit du ihren Bewegungen folgen kannst. Sie arbeitet langsamer.",
    accessTitle: "macOS-Zugriff",
    accessibilityWhy: "Zum Klicken und Tippen",
    approvalsNow: "Derzeit: {m}",
    brainSub: "Es sieht den Bildschirm und entscheidet jeden Schritt",
    effortLabel: "Denkaufwand",
    effortSub: "Je höher, desto sorgfältiger und langsamer",
    changeInHermes: "In Hermes ändern",
    colorRow: "Farbe",
    colorSub: "Die Kugel, hier und in der Kapsel",
    color_blue: "Blau",
    color_green: "Grün",
    color_pink: "Rosa",
    color_theme: "Die des Themes",
    color_violet: "Violett",
    editLists: "Listen bearbeiten",
    effort_default: "der des Modells",
    effort_high: "hoch",
    effort_low: "niedrig",
    effort_medium: "mittel",
    effort_minimal: "minimal",
    effort_none: "keiner",
    effort_xhigh: "sehr hoch",
    granted: "Erteilt",
    journalRow: "Sitzungen in Hermes schreiben",
    journalSub: "Ein Gespräch pro Sitzung, zum Nachlesen oder Weiterführen",
    microphoneWhy: "Um dich zu hören",
    mode_manual: "jedes Mal fragen",
    mode_off: "aus",
    mode_smart: "intelligent",
    n1: "Einen Passwortmanager öffnen",
    n2: "Deine Bank oder die Steuerseite aufrufen",
    n3: "Eine Kartennummer oder IBAN eingeben",
    neverTitle: "Niemals, auch nicht im Yolo-Modus",
    safetyFollows: "Folgt den Freigaben von Hermes",
    safetyTitle: "Sicherheit",
    screenWhy: "Um zu sehen, was angezeigt wird",
    settingsTitle: "Einstellungen",
    source: "Quellcode auf GitHub",
    spaceKey: "Leertaste",
    toCall: "zum Aufrufen",
    keyTaken: "ist auf diesem Computer schon belegt: Starte Talaria mit dem Knopf.",
    tryNow: "Jetzt ausprobieren",
    voiceSub: "Die Stimme, die zuhört und antwortet",
    wayChatText: "Bitte deinen Agenten, auf dem Bildschirm zu handeln: Talaria macht die Bewegungen, die Antwort bleibt im Gespräch.",
    wayChatTitle: "In einem Hermes-Gespräch",
    wayKeyText: "⌃ Leertaste: kurz drücken, und sie kommt. Halten und sprechen, und sie erledigt es im Hintergrund.",
    wayKeyTextPc: "⌃ Leertaste, dann sprechen. Die Kapsel bleibt sichtbar, bis du „Stopp“ sagst oder erneut drückst.",
    wayKeyTitle: "Aus jeder App",
    updateApp: "Das Plugin ist jetzt {v}: Starte „hermes talaria app“ im Terminal, um die App zu aktualisieren.",
    waysNote: "Talaria nutzt das Gedächtnis und die Werkzeuge deines Hermes-Agenten und gibt ihm ab, was länger dauert.",
    waysTitle: "Zwei Wege, sie zu rufen",
    journalOff: "Nein",
    journalEach: "Eine pro Sitzung",
    journalOne: "Nur eine",
    placeRow: "Platz der Kapsel",
    placeSub: "Oben: unter der Notch, wenn dein Bildschirm eine hat, sonst direkt unter der Menüleiste.",
    placeFree: "Wo ich sie hinlege",
    placeTop: "Oben am Bildschirm",
    journalSubOne: "Alle nacheinander im Gespräch „Talaria“, wo du auch mit deinem Agenten sprechen kannst",
    journalSubOff: "In Hermes wird nichts gespeichert",
    appMissing: "Die Mac-App muss noch installiert werden",
    appMissingSub: "Sie gibt Talaria die macOS-Zugriffe und das Kürzel ⌃ Leertaste. Sie erscheint nirgends. Installieren schaltet auch die Werkzeuge computer_use und browser von Hermes ein.",
    install: "Installieren",
    installing: "Installation…",
    installingSub: "Ein bis zwei Minuten: Die App wird auf deinem Mac gebaut.",
    noTools: "Die Entwicklerwerkzeuge von Apple wurden nicht installiert. Versuche es erneut, um Apples Fenster wieder zu öffnen, oder führe dies im Terminal aus:",
    stepHermes: "Die Werkzeuge computer_use und browser von Hermes werden eingeschaltet…",
    stepDriver: "Hermes installiert den Treiber, über den computer_use handelt. Beim ersten Mal ein paar Minuten.",
    stepTools: "Die App wird mit Apples Entwicklerwerkzeugen gebaut: Apples Fenster ist offen. Klicke dort auf Installieren, Talaria macht von selbst weiter.",
    driverFailed: "Hermes konnte den Treiber von computer_use nicht installieren. Führe dies im Terminal aus und versuche es erneut:",
    installFailed: "Die Installation wurde nicht abgeschlossen.",
    tagline: "Dein Hermes-Agent handelt, während du mit ihm sprichst, aus jeder App.",
    appMissingPc: "Die App Talaria Live muss noch installiert werden",
    appMissingSubPc: "Sie gibt Talaria das Kürzel Strg + Leertaste, die Stimme und die Kapsel. Sie erscheint nirgends. Installieren schaltet auch die Werkzeuge computer_use und browser von Hermes ein, samt ihrem Treiber.",
    installingSubPc: "Ein bis zwei Minuten: Die App wird heruntergeladen.",
    voiceLabel: "Stimme",
    brainLabel: "Modell, das sieht und handelt",
    noKey: "Gemini braucht einen Gemini-Schlüssel in Hermes.",
    pick: "Modell wählen",
    choosing: "Wird gespeichert…",
    _lang: "de",
    open: "Talaria öffnen",
    start: "Talaria starten",
    stop: "Talaria beenden",
    toggle: "Talaria: Zuhören starten oder beenden",
    stopShort: "Beenden",
    starting: "Startet…",
    cancel: "Abbrechen",
    settings: "Einstellungen",
    idle: "Talaria",
    connecting: "Verbinden…",
    connectingSub: "Ein paar Sekunden, um Mikrofon und Bildschirm zu öffnen.",
    listening: "Hört zu",
    listeningSub: "Sprich ganz normal, in jeder App.",
    speaking: "Talaria spricht",
    acting: "Bei der Arbeit",
    paused: "Du hast die Kontrolle",
    pausedSub: "Talaria macht weiter, wenn du aufhörst.",
    muted: "Mikrofon aus",
    mutedSub: "Talaria hört nichts. Du kannst weiterhin schreiben.",
    confirm: "Gleich geht es los",
    error: "Etwas ist schiefgelaufen",
    micOn: "Mikrofon an",
    micOff: "Mikrofon aus",
    guided: "Langsamer Zeiger",
    ask: "Anfrage eingeben",
    send: "Senden",
    permissions: "macOS-Berechtigungen",
    permissionsSub: "Talaria braucht alle drei.",
    screen: "Bildschirmaufnahme",
    accessibility: "Bedienungshilfen",
    microphone: "Mikrofon",
    allow: "Erlauben",
    notMac: "Nicht auf diesem System",
    notMacSub: "Talaria läuft auf macOS, Windows und Linux, aber nicht auf diesem System oder Prozessor.",
    unreachable: "Hermes erreicht Talaria nicht",
    unreachableSub: "Prüfe in den Plugin-Einstellungen, ob das Talaria-Plugin aktiviert ist, und versuche es erneut.",
    retry: "Erneut versuchen",
    failed: "Talaria hat nicht geantwortet. Versuche es noch einmal.",
    c1a: "„Öffne Notizen und schreib eine Einkaufsliste.“",
    c1b: "„Scroll runter und klick auf den zweiten Link.“",
    c2b: "„Wie teile ich diese Datei?“",
    c3b: "„Fass mir diese Seite zusammen.“",
    c4b: "„Kürz diesen Absatz.“",
    k1t: "bricht ab, was sie gerade tut",
    k2t: "beendet Talaria",
    k3t: "beweg sie, und Talaria pausiert",
    k4t: "zum Abbrechen vor Senden, Zahlen oder Löschen",
    toolsOff: "Die Werkzeuge computer_use und browser von Hermes ließen sich nicht einschalten. Führe dies im Terminal aus:",
    ready: "Bereit",
    closed: "Talaria Live ist geschlossen: Der Knopf öffnet sie.",
    voice: "Stimme: {m}",
  },
  // Not translated yet: the page reads English, the voice still knows which language to expect.
  ...Object.fromEntries(['ar', 'it', 'ja', 'pt', 'ru', 'zh', 'zh-hant'].map(code => [code, { _lang: code }]))
}

// Colours come from the Hermes theme; the glass is light, blur and a bright rim over the theme's accent.
const CSS = `
.tal{--tal-color:var(--ui-accent);--tal-ink:var(--ui-text-primary);--tal-mute:var(--ui-text-secondary);--tal-faint:var(--ui-text-tertiary);--tal-light:var(--tal-color);--tal-line:color-mix(in srgb,var(--ui-base) 10%,transparent);--tal-wash:color-mix(in srgb,var(--ui-base) 7%,transparent);
 position:relative;height:100%;overflow:auto;color:var(--tal-ink);container-type:size;font-size:.94rem;line-height:1.5}
.tal *{box-sizing:border-box}
.tal[data-tone=warn]{--tal-light:var(--ui-orange)}.tal[data-tone=off]{--tal-light:var(--ui-text-quaternary)}
.tal-in{position:relative;min-height:100%;display:flex;flex-direction:column;padding:1rem 1.15rem}
.tal .tal-in{background:radial-gradient(min(44rem,80%) 34rem at 50% 32%,color-mix(in srgb,var(--tal-light) 15%,transparent),transparent)}
.tal :is(button,input){font:inherit;color:inherit;border:0;background:none;margin:0}
.tal button{cursor:pointer}.tal button:disabled{cursor:default;opacity:.5}
.tal :focus-visible{outline:2px solid var(--ui-accent);outline-offset:2px}
.tal :is(h1,h2,p,ol,dl,dd){margin:0}
.tal main{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 .5rem 1.5rem}
.tal-orb{position:relative;width:min(19rem,44cqh);aspect-ratio:1;flex:none;margin-bottom:-.4rem;display:grid;place-items:center;transition:width .7s cubic-bezier(.3,.9,.3,1)}
.tal main[data-live] .tal-orb{width:min(13.5rem,34cqh)}
.tal-orb canvas{width:100%;height:100%;display:block}
.tal-orb>svg{position:absolute;inset:0;width:100%;height:100%;fill:none;stroke:color-mix(in srgb,var(--tal-light) 55%,var(--tal-ink));stroke-width:.95;stroke-linecap:round;transform:rotate(-90deg)}
.tal-orb>svg[data-turning]{animation:tal-turn 1.9s linear infinite}@keyframes tal-turn{to{transform:rotate(270deg)}}
.tal-orb circle{transition:stroke-dasharray 1s linear}
.tal-home,.tal-talk{display:flex;flex-direction:column;align-items:center;max-width:100%}
.tal h1{font-size:2.75rem;line-height:1.12;font-weight:300;letter-spacing:-.02em;text-wrap:balance}
.tal-soft{margin-top:.7rem!important;color:var(--tal-mute);max-width:34rem;text-wrap:balance}
.tal-hint{margin-top:.85rem!important;font-size:.82rem;color:var(--tal-faint);overflow-wrap:anywhere;max-width:34rem}
.tal-bad{color:var(--ui-red)!important}
.tal button.tal-go{--tal-fill:var(--tal-color);margin-top:1.6rem;height:2.9rem;padding:0 1.9rem;border-radius:1.45rem;font-weight:500;background:var(--tal-fill);color:oklch(from var(--tal-fill) clamp(0,(.74 - l)*1000,1) 0 0);transition:filter .15s}
.tal button.tal-go:hover:not(:disabled){filter:brightness(1.12)}.tal button.tal-go[data-warm]{--tal-fill:color-mix(in srgb,var(--ui-orange) 28%,white)}
.tal button.tal-link{font-size:.84rem;color:var(--tal-faint);padding:.2rem .3rem;border-radius:.3rem}.tal button.tal-link:hover{color:var(--tal-ink)}.tal button.tal-link[data-strong]{color:var(--ui-accent);padding:0;font-size:.88rem}
.tal-home>.tal-link{margin-top:.7rem!important}
.tal-perms{display:grid;gap:.1rem;width:min(22rem,100%);margin-top:1rem}
.tal-perms button{display:flex;justify-content:space-between;gap:1rem;padding:.55rem .75rem;border-radius:.6rem;text-align:left}.tal-perms button:hover{background:var(--tal-wash)}.tal-perms b{font-weight:500;color:var(--ui-accent)}
.tal-you{color:var(--tal-mute);max-width:36rem;text-wrap:balance;overflow-wrap:anywhere}
.tal-big{margin-top:.7rem!important;font-size:1.9rem;line-height:1.28;font-weight:300;letter-spacing:-.012em;max-width:19em;text-wrap:balance;white-space:pre-line;overflow-wrap:anywhere}
.tal-big[data-long]{font-size:1.12rem;line-height:1.6;font-weight:400;letter-spacing:0;text-align:left;max-width:36rem;text-wrap:pretty}
.tal-did{margin-top:.9rem}.tal-did ol{list-style:none;padding:.3rem 0 0;font-size:.86rem;line-height:1.75;color:var(--tal-mute)}.tal-did [data-ko]{color:var(--ui-orange)}
.tal-bar{width:min(100%,32rem);display:flex;align-items:center;gap:.25rem;height:3.2rem;padding:0 .4rem;border-radius:1.6rem;background:color-mix(in srgb,var(--ui-bg-elevated) 92%,var(--ui-base))}.tal-talk{padding-bottom:.5rem}.tal-dock{position:sticky;bottom:0;z-index:1;display:flex;justify-content:center;padding-bottom:.4rem}.tal-dock[data-long]{padding-top:2.6rem;margin:0 -1.15rem;padding-inline:1.15rem;background:linear-gradient(transparent,var(--ui-bg-chrome) 45%)}
.tal-bar:focus-within{box-shadow:inset 0 0 0 1.5px color-mix(in srgb,var(--ui-accent) 70%,transparent)}
.tal-bar input{flex:1;min-width:0;padding:0 .3rem;outline:none!important}.tal-bar input::placeholder{color:var(--tal-faint)}
.tal button.tal-ico{width:2.35rem;height:2.35rem;flex:none;display:grid;place-items:center;border-radius:50%;color:var(--tal-mute)}.tal button.tal-ico:hover:not(:disabled){color:var(--tal-ink);background:var(--tal-wash)}.tal-ico[aria-pressed=true]{color:var(--ui-orange)!important}
.tal button.tal-stop{display:inline-flex;align-items:center;gap:.5rem;height:2.4rem;padding:0 1.05rem;border-radius:1.2rem;font-size:.88rem;font-weight:500;background:color-mix(in srgb,var(--ui-base) 11%,transparent)}.tal button.tal-stop:hover{background:color-mix(in srgb,var(--ui-base) 18%,transparent)}.tal-stop i{width:.55rem;height:.55rem;border-radius:.13rem;background:currentColor}
.tal-foot{display:flex;flex-wrap:wrap;align-items:center;gap:.2rem;min-width:0}.tal-foot>i{flex:1}.tal-foot>p{flex-basis:100%;font-size:.84rem;padding:0 .6rem .3rem}
.tal .tal-q{display:inline-flex;align-items:center;gap:.35rem;height:2.15rem;min-width:0;max-width:45cqw;padding:0 .65rem;border-radius:.55rem;font-size:.84rem;color:var(--tal-mute)}.tal-q span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tal button.tal-q:hover:not(:disabled){color:var(--tal-ink);background:var(--tal-wash)}
.tal-page{flex:1;display:flex;flex-direction:column;width:100%;max-width:60rem;margin:0 auto}
.tal-title{display:flex;align-items:center;gap:.35rem;margin-bottom:1.1rem}.tal-title h1{flex:1;font-size:1.45rem;letter-spacing:-.01em}
.tal-empty{margin:auto!important;padding:3rem 1rem;text-align:center;color:var(--tal-faint)}
.tal-two{flex:1;display:grid;grid-template-columns:minmax(11rem,34%) minmax(0,1fr)}
.tal-two nav{padding-right:1.1rem;border-right:1px solid var(--tal-line)}
.tal-two h2{margin:0 0 .35rem .65rem;font-size:.82rem;font-weight:400;color:var(--tal-faint)}.tal-two nav div+div{margin-top:1.3rem}
.tal-two nav button{display:block;width:100%;padding:.55rem .65rem;border-radius:.6rem;text-align:left;font-size:.9rem;line-height:1.4;color:var(--tal-mute)}.tal-two nav button:hover{color:var(--tal-ink)}.tal-two nav button[aria-current=true]{color:var(--tal-ink);background:color-mix(in srgb,var(--ui-accent) 15%,transparent)}
.tal-two nav span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tal-read{display:flex;flex-direction:column;gap:1.75rem;padding:.2rem .5rem 1rem 2.1rem;min-width:0}
.tal-read .tal-you{font-size:.9rem;text-wrap:pretty}.tal-ans{margin-top:.25rem!important;font-size:1.12rem;line-height:1.5;max-width:36rem;white-space:pre-line;overflow-wrap:anywhere}
.tal-read .tal-did{margin:.25rem 0 0 -.3rem}.tal-read .tal-did ol{padding-left:.3rem}.tal-read footer{display:flex;align-items:center;gap:.8rem;font-size:.84rem;color:var(--tal-faint)}
.tal-set{display:grid;grid-template-columns:1fr 1fr;gap:0 3.5rem;padding:.3rem .6rem 1rem 2.7rem}
.tal-set h2{font-size:1.12rem;line-height:1.4;font-weight:400;margin-bottom:.25rem}.tal-set section+section{margin-top:1.9rem}.tal-set p{font-size:.88rem;line-height:1.58;color:var(--tal-mute)}.tal-set p+p{margin-top:.35rem}
.tal-switch{display:flex;gap:1.2rem;align-items:flex-start}.tal-switch div{flex:1}
.tal .tal-switch button{position:relative;flex:none;width:2.7rem;height:1.6rem;border-radius:.8rem;background:color-mix(in srgb,var(--ui-base) 18%,transparent);transition:background .2s}.tal-switch button::after{content:"";position:absolute;left:.19rem;top:.19rem;width:1.22rem;height:1.22rem;border-radius:50%;background:#fff;transition:transform .2s}.tal .tal-switch button[aria-checked=true]{background:var(--dt-primary-solid,var(--ui-accent))}.tal-switch button[aria-checked=true]::after{transform:translateX(1.1rem)}
.tal-set dl{display:grid;grid-template-columns:auto 1fr;gap:.5rem 1.1rem;margin-top:.5rem;font-size:.88rem}.tal-set dt{font-weight:500}.tal-set dd{color:var(--tal-mute)}
.tal code{margin-top:1.2rem;padding:.6rem .9rem;border-radius:.6rem;font-family:var(--dt-font-mono,monospace);font-size:.86rem;user-select:all;background:var(--tal-wash)}
@container (max-width:44rem){.tal h1{font-size:2.3rem}.tal-title h1{font-size:1.35rem}.tal-big{font-size:1.55rem}.tal-two,.tal-set{grid-template-columns:minmax(0,1fr);gap:1.9rem 0}.tal-set{padding-left:.6rem}.tal-two nav{border-right:0;border-bottom:1px solid var(--tal-line);padding:0 0 1.1rem}.tal-read{padding-left:.65rem}}
@media (prefers-reduced-motion:reduce){.tal *{animation:none!important;transition:none!important}}

.tal[data-idle] main{flex:none;min-height:min(42rem,92cqh)}
.tal-ready{display:flex;align-items:center;gap:.45rem;margin-top:1.1rem!important;font-size:.88rem;color:var(--tal-mute)}.tal-ready i{width:.45rem;height:.45rem;border-radius:50%;background:var(--ui-green,#2fb67c)}.tal-ready kbd{font:inherit;font-weight:500;color:var(--tal-ink);padding:.05rem .45rem;border-radius:.35rem;background:var(--tal-wash)}
.tal-about{width:min(100%,40rem);margin:0 auto;padding:0 .2rem 1.5rem;display:grid;gap:2.4rem}
.tal-about h2{font-size:1.12rem;line-height:1.4;font-weight:450;margin-bottom:.7rem}
.tal-ways{display:grid;grid-template-columns:1fr 1fr;gap:.7rem}.tal-ways>div{padding:.95rem 1.05rem;border-radius:.8rem;background:var(--tal-wash)}.tal-ways b{font-weight:500}.tal-ways p{margin-top:.3rem!important;font-size:.86rem;line-height:1.55;color:var(--tal-mute)}
.tal-note{margin-top:.75rem!important;font-size:.84rem;color:var(--tal-faint)}
.tal-rows{display:grid}.tal-rows>.tal-bad{padding:.3rem 0}
.tal-row{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;padding:.7rem 0;border-top:1px solid var(--tal-line)}.tal-rows>.tal-row:first-child,.tal-rows>.tal-bad+.tal-row{border-top:0}
.tal-row>div{min-width:0}.tal-row>:last-child:not(div){margin-top:.15rem}.tal-row b{font-weight:500}.tal-row p{font-size:.84rem;line-height:1.5;color:var(--tal-mute)}
.tal-ok{font-size:.84rem;color:var(--tal-mute)}.tal .tal-q[data-strong]{color:var(--ui-accent);font-weight:500}
.tal .tal-sw{position:relative;flex:none;width:2.7rem;height:1.6rem;border-radius:.8rem;background:color-mix(in srgb,var(--ui-base) 18%,transparent);transition:background .2s}.tal .tal-sw::after{content:"";position:absolute;top:.2rem;left:.2rem;width:1.2rem;height:1.2rem;border-radius:50%;background:white;box-shadow:0 1px 3px rgb(0 0 0/.25);transition:transform .2s}.tal .tal-sw[aria-checked=true]{background:var(--tal-color)}.tal .tal-sw[aria-checked=true]::after{transform:translateX(1.1rem)}
.tal-swatches{display:flex;gap:.45rem;flex:none}.tal .tal-swatches button{width:1.55rem;height:1.55rem;border-radius:50%;background:var(--sw);box-shadow:inset 0 0 0 1px rgb(0 0 0/.12)}.tal .tal-swatches button[data-theme]{background:conic-gradient(var(--ui-accent) 0 50%,color-mix(in srgb,var(--ui-accent) 45%,var(--ui-bg-chrome)) 0)}.tal .tal-swatches button[aria-checked=true]{box-shadow:0 0 0 2px var(--ui-bg-chrome),0 0 0 3.5px var(--sw)}
.tal-never{margin:.25rem 0 0;padding:0 0 0 1.1rem;font-size:.88rem;line-height:1.8;color:var(--tal-mute)}
.tal-end{display:flex;justify-content:space-between;align-items:center;gap:1rem;padding-top:.8rem;border-top:1px solid var(--tal-line);font-size:.84rem;color:var(--tal-faint)}.tal-end a{display:inline-flex;align-items:center;gap:.4rem;color:var(--tal-mute);text-decoration:none}.tal-end a:hover{color:var(--tal-ink)}
@container (max-width:34rem){.tal-ways{grid-template-columns:minmax(0,1fr)}.tal-row{flex-wrap:wrap}}
@media (prefers-reduced-motion:reduce){.tal .tal-sw,.tal .tal-sw::after{transition:none}}
.tal-seg{display:inline-flex;flex:none;padding:.15rem;border-radius:.6rem;background:var(--tal-wash)}.tal .tal-seg button{height:1.85rem;padding:0 .7rem;border-radius:.45rem;font-size:.82rem;color:var(--tal-mute);white-space:nowrap}.tal .tal-seg button[aria-checked=true]{background:var(--ui-bg-elevated,var(--ui-bg-chrome));color:var(--tal-ink);box-shadow:0 1px 2px rgb(0 0 0/.18)}.tal .tal-seg button:hover:not([aria-checked=true]){color:var(--tal-ink)}
`

const $state = atom(null) // the app's last state; null until the first answer
const $down = atom('') // why the backend half does not answer; empty when it does
const $sending = atom('')
const $draft = atom('') // what is being typed: a session that ends meanwhile does not take it away
let rest = null

const isLive = state => Boolean(state) && state.phase !== 'idle'

/**
 * Hermes sends a plugin's calls to the agent on screen. When that agent lives on another machine (a cloud agent),
 * Talaria is not there: the page then asks the agent of this computer, by Hermes's routed plugin calls.
 */
let route = null
const here = state => Boolean(state && (state.running || state.installed))
const RPC = { '/state': 'plugin.talaria.state', '/command': 'plugin.talaria.command' }

async function routes() {
  const all = (await host.profileRoutes?.()) || []
  const rank = r => (r.mode === 'local' ? 0 : r.primary ? 1 : 2) + (r.targetProfile === 'default' ? 0 : 0.5)
  return [...all].sort((a, b) => rank(a) - rank(b)).slice(0, 6)
}

async function viaThisComputer(path, body = {}, timeout = 6000) {
  if (!host.requestProfile) return null
  if (route) {
    try {
      return await host.requestProfile(route, RPC[path], body, timeout)
    } catch (error) {
      if (path !== '/state') throw error // a button is never pressed twice
      route = null
    }
  }
  for (const candidate of await routes()) {
    try {
      const state = await host.requestProfile(candidate, RPC['/state'], {}, 6000)
      if (!here(state)) continue
      route = candidate
      return path === '/state' ? state : await host.requestProfile(route, RPC[path], body, timeout)
    } catch (error) {
      if (route) throw error
    }
  }
  return null
}

let direct = true // the agent on screen is on this computer
let reading = false

async function refresh() {
  if (reading) return
  reading = true
  try {
    let state = null
    let failure = null
    try {
      state = await rest('/state')
    } catch (error) {
      failure = error
    }
    direct = here(state)
    if (!direct) state = (await viaThisComputer('/state').catch(() => null)) || state
    if (!state) throw failure || new Error('no answer')
    $state.set(state)
    $down.set('')
  } catch (error) {
    $down.set(String(error?.message || error).slice(0, 300))
  } finally {
    reading = false
  }
}

/** Each second while Talaria works, when the agent on screen is elsewhere. */
async function follow() {
  if (direct || !route || reading || !isLive($state.get())) return
  reading = true
  try {
    const state = await host.requestProfile(route, RPC['/state'], {}, 6000)
    if (!direct && here(state)) $state.set(state)
  } catch {
    route = null // the next refresh looks for it again
  } finally {
    reading = false
  }
}

async function send(body) {
  if (!direct) {
    const answer = await viaThisComputer('/command', body, 20000)
    if (answer) return answer
  }
  return rest('/command', { method: 'POST', body, timeoutMs: 20000 })
}

async function command(cmd, extra = {}) {
  if ($sending.get()) return null
  $sending.set(cmd)
  try {
    const answer = await send({ cmd, ...extra })
    if (answer?.state) $state.set(answer.state)
    $down.set('')
    if (answer?.error === 'not_installed') host.navigate(PATH)
    return answer
  } catch (error) {
    $down.set(String(error?.message || error).slice(0, 300))
    return null
  } finally {
    $sending.set('')
  }
}

/** An answer that is not the state: history and choices. Quiet, beside the buttons. */
async function quiet(cmd, extra = {}) {
  const answer = await send({ cmd, ...extra })
  if (answer?.state) $state.set(answer.state)
  return answer
}

/** The agent of this computer, for what Hermes itself knows there (its models). */
async function thisComputer() {
  if (route) return route
  for (const candidate of await routes()) {
    try {
      if (here(await host.requestProfile(candidate, RPC['/state'], {}, 6000))) return (route = candidate)
    } catch {
      /* not there: the next one */
    }
  }
  throw new Error(language() === 'fr' ? 'Hermes ne répond pas sur cet ordinateur.' : 'Hermes does not answer on this computer.')
}

/**
 * Hermes's own list of models, for this computer. Only the models that cannot look at a screen are left out, and
 * the thinking and speed options: Talaria has one effort for every model, on its own line, and no speed.
 */
async function models(method, params = {}) {
  const { profile: _profile, session_id: _session, ...rest } = params
  const target = await thisComputer()
  const answer = await host.requestProfile(target, method, rest, 30000)
  if (method !== 'model.options' || !answer?.providers) return answer
  const listed = Object.fromEntries(answer.providers.map(p => [p.slug, p.models || []]))
  const blind = (await host.requestProfile(target, 'plugin.talaria.blind', { models: listed }, 15000).catch(() => null))?.models || {}
  return {
    ...answer,
    providers: answer.providers.map(p => {
      const hidden = new Set(blind[p.slug] || [])
      const kept = (p.models || []).filter(m => !hidden.has(m))
      const plain = Object.fromEntries(Object.entries(p.capabilities || {}).map(([m, c]) => [m, { ...c, fast: false, ultrafast: false, reasoning: false, reasoning_efforts: undefined }]))
      return { ...p, models: kept, featured_models: p.featured_models?.filter(m => !hidden.has(m)), capabilities: p.capabilities && plain }
    })
  }
}

let language = () => '' // of Hermes, set at registration

/** The app and the voice take the page's language when a session starts. */
const start = () => command('start', { which: language() })
const toggle = () => (isLive($state.get()) ? command('stop') : start())

function Wing({ size = 16 }) {
  return jsxs('svg', {
    width: size, height: size, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true,
    children: [
      jsx('path', { d: 'M3.500 18.500C3.500 9.500 10.500 3.500 21.500 2.500 20.800 9.500 14 14.200 3.500 18.500Z' }, 'a'),
      jsx('path', { d: 'M6.800 19C11.500 17.200 16.500 14.800 20.300 10.800 20 15.800 14.500 19.400 6.800 19Z' }, 'b'),
      jsx('path', { d: 'M9.800 21C13.500 20.900 16.800 19.800 19 17.200 17.900 21.400 13.600 22.800 9.800 21Z' }, 'c')
    ]
  })
}

/** The sphere: glass lit from inside, with Talaria's wing held in it. Drawn by the graphics card; the colour follows the theme's accent. */
const GLASS = `precision highp float;uniform float t,e,s;uniform vec3 deep,mid,sky,lil,ice;uniform sampler2D tex;
float h(vec2 p){p=fract(p*vec2(127.1,311.7));p+=dot(p,p+34.5);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){return .72*n(p)+.28*n(p*1.9+7.);}
vec3 wing(vec2 q){vec3 r;for(int i=0;i<3;i++){float k=float(i)*1.2;float a=.16*sin(t*1.7+k*.67)*(.8+e*1.2);float C=cos(a),S=sin(a);vec2 o=vec2(-.5,-.42);vec2 v=mat2(C,S,-S,C)*(q-o)+o;vec3 x=texture2D(tex,clamp(v*.5+.5,0.,1.)).rgb;if(i==0)r.r=x.r;else if(i==1)r.g=x.g;else r.b=x.b;}return r;}
void main(){vec2 p=(gl_FragCoord.xy/s*2.-1.)*1.5;float ang=atan(p.y,p.x);
float R=.98+.04*sin(t*1.7)+e*(.11+.012*sin(ang*3.+t*2.4)+.008*sin(ang*5.-t*2.));vec2 u=p/R;float r=length(u);
float px=3./s;float inside=1.-smoothstep(1.-px*1.2,1.+px*.4,r);float z=sqrt(max(0.,1.-r*r));vec2 q=u*(.72+.28*(1.-z));
vec2 f=vec2(fb(q*.95+vec2(t*.16,2.)),fb(q*.95+vec2(5.,-t*.14)));float m=fb(q*.8+f*1.1+t*.05);
vec3 c=mix(deep,mid,smoothstep(.02,.98,m*.75+.16+.34*u.y-.12*u.x));
c=mix(c,lil,.5*smoothstep(.40,.85,f.y));c=mix(c,sky,.5*smoothstep(.42,.85,f.x)*(.5+.5*u.y));c*=.70+.38*z;
vec2 k=q*1.12+(f-.5)*.07;vec3 sh=wing(k+vec2(-.055,.085));c=mix(c,deep*.55,.5*clamp(sh.r+sh.g+sh.b,0.,1.));
vec3 w=wing(k);float lit=.93+.12*sin(t*.8-q.x*2.4+q.y*1.2);float a=clamp((w.r*1.1+w.g+w.b*.94)*lit,0.,1.);
vec3 body=mix(mix(sky,mid,.12),ice,smoothstep(-.75,.45,q.x*.75+q.y*.75+.15+e*.25));c=mix(c,body,a*(.90+.08*e));
float fr=pow(1.-z,2.6);c+=mix(sky,vec3(1.),.25)*fr*(.30+.75*smoothstep(-.35,1.,u.y*.9-u.x*.35));c+=lil*fr*.35*smoothstep(0.,1.,-u.y);
vec2 l=(u-vec2(-.40,.62))*mat2(.83,.56,-.56,.83);c+=.42*exp(-dot(l*vec2(2.6,7.),l*vec2(2.6,7.)));
float g=exp(-max(r-1.,0.)*5.2)*(.36+.12*sin(t*1.7)+e*.45)*(1.-smoothstep(1.05,1.30,r));
gl_FragColor=vec4(mix(mid*1.2*g,c,inside),mix(g,1.,inside));}`
const WING = ['M3.5 18.5C3.5 9.5 10.5 3.5 21.5 2.5 20.8 9.5 14 14.2 3.5 18.5Z', 'M6.8 19C11.5 17.2 16.5 14.8 20.3 10.8 20 15.8 14.5 19.4 6.8 19Z', 'M9.8 21C13.5 20.9 16.8 19.8 19 17.2 17.9 21.4 13.6 22.8 9.8 21Z']
const SPEED = { acting: 2, connecting: 2, speaking: 1.7, listening: 1.05, confirm: 0.8 }
const PIXELS = 640
/** "1 étape" or "{n} étapes". */
const some = (n, one, many) => (n === 1 ? one : many.replace('{n}', n))

/** A theme colour as hue and saturation, whatever way the theme writes it. */
function hue(box, name) {
  const probe = hue.probe || (hue.probe = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true }))
  const tag = document.createElement('i')
  tag.style.color = `var(${name})`
  box.appendChild(tag)
  probe.clearRect(0, 0, 1, 1)
  probe.fillStyle = getComputedStyle(tag).color
  tag.remove()
  probe.fillRect(0, 0, 1, 1)
  const [r, g, b] = [...probe.getImageData(0, 0, 1, 1).data].map(v => v / 255)
  const top = Math.max(r, g, b)
  const span = top - Math.min(r, g, b)
  const angle = !span ? 0 : top === r ? ((g - b) / span) % 6 : top === g ? (b - r) / span + 2 : (r - g) / span + 4
  const light = top - span / 2
  return [angle * 60, span ? Math.min(1, (span / (1 - Math.abs(2 * light - 1) || 1)) * 1.4) : 0]
}

function rgb(angle, saturation, light) {
  const a = saturation * Math.min(light, 1 - light)
  return [0, 8, 4].map(n => {
    const k = (((n + angle / 30) % 12) + 12) % 12
    return light - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))
  })
}

function palette(box, tone) {
  const [angle, s] = tone === 'warn' ? [16, 1] : hue(box, '--tal-color')
  const k = tone === 'off' ? s * 0.12 : s
  const turn = tone === 'warn' ? -1 : 1
  return { deep: rgb(angle + 4 * turn, 0.77 * k, 0.15), mid: rgb(angle, 0.72 * k, 0.47), sky: rgb(angle - 14 * turn, k, 0.7), lil: rgb(angle + 22 * turn, k, 0.73), ice: rgb(angle - 14 * turn, k, 0.93) }
}

function glass(canvas) {
  const gl = canvas.getContext('webgl', { premultipliedAlpha: true, antialias: false })
  if (!gl) return null
  const program = gl.createProgram()
  for (const [kind, source] of [[gl.VERTEX_SHADER, 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'], [gl.FRAGMENT_SHADER, GLASS]]) {
    const shader = gl.createShader(kind)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null
  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const corner = gl.getAttribLocation(program, 'a')
  gl.enableVertexAttribArray(corner)
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
  // One colour channel per feather, so that each one can move by itself.
  const art = Object.assign(document.createElement('canvas'), { width: 1024, height: 1024 })
  const ink = art.getContext('2d')
  ink.fillRect(0, 0, 1024, 1024)
  ink.globalCompositeOperation = 'lighter'
  ink.setTransform(30.4, 0, 0, 30.4, 512 - 12.4 * 30.4, 512 - 12.6 * 30.4)
  WING.forEach((feather, index) => {
    ink.fillStyle = ['#f00', '#0f0', '#00f'][index]
    for (const [alpha, blur] of [[0.85, 0.9], [0.18, 40]]) {
      ink.globalAlpha = alpha
      ink.filter = `blur(${blur}px)`
      ink.fill(new Path2D(feather))
    }
  })
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, art)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
  const at = Object.fromEntries(['t', 'e', 's', 'deep', 'mid', 'sky', 'lil', 'ice'].map(name => [name, gl.getUniformLocation(program, name)]))
  return (time, energy, colours) => {
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform1f(at.t, time)
    gl.uniform1f(at.e, energy)
    gl.uniform1f(at.s, canvas.width)
    for (const name in colours) gl.uniform3fv(at[name], colours[name])
    gl.clearColor(0, 0, 0, 0)
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}

/** Talaria's presence: calm between sessions, the wing beats when it speaks, all turns to copper before it acts. */
function Orb({ mode, tone, part }) {
  const canvas = useRef(null)
  const now = useRef({})
  const [plain, setPlain] = useState(false) // no graphics card: the wing alone
  now.current = { mode, tone }
  useEffect(() => {
    const element = canvas.current
    const draw = glass(element)
    if (!draw) {
      setPlain(true)
      return undefined
    }
    const still = matchMedia('(prefers-reduced-motion:reduce)')
    let frame = 0
    let last = 0
    let phase = 3
    let energy = 0
    let colours = null
    let wanted = null
    let read = ''
    const step = time => {
      frame = requestAnimationFrame(step)
      const elapsed = last ? Math.min(0.1, (time - last) / 1000) : 0
      const { mode, tone } = now.current
      const key = `${tone}${Math.floor(time / 1000)}` // the theme may change while the page is open
      if (still.matches && colours && key === read) return
      last = time
      if (key !== read) {
        wanted = palette(element.parentNode, tone)
        read = key
      }
      const share = colours && !still.matches ? Math.min(1, elapsed * 5) : 1
      colours = Object.fromEntries(Object.entries(wanted).map(([name, to]) => [name, to.map((v, i) => (colours ? colours[name][i] + (v - colours[name][i]) * share : v))]))
      if (!still.matches) phase += elapsed * (SPEED[mode] || 0.7)
      // The page does not receive the sound itself: a voice-like pulse while someone speaks.
      const pulse = still.matches ? 0 : mode === 'speaking' ? 0.35 + 0.5 * Math.abs(Math.sin(time / 170) * Math.sin(time / 410)) : mode === 'listening' ? 0.14 + 0.12 * Math.sin(time / 520) : 0
      energy += (pulse - energy) * Math.min(1, elapsed * 8)
      draw(phase, energy, colours)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [])
  const turning = mode === 'acting' || mode === 'connecting'
  return jsxs('div', {
    className: 'tal-orb', 'aria-hidden': true,
    children: [
      plain ? jsx(Wing, { size: 96 }) : jsx('canvas', { ref: canvas, width: PIXELS, height: PIXELS }),
      turning || part != null
        ? jsx('svg', { viewBox: '0 0 100 100', 'data-turning': turning ? '' : undefined, children: jsx('circle', { cx: 50, cy: 50, r: 40.5, pathLength: 100, strokeDasharray: turning ? '21 79' : `${part * 100} 100` }) })
        : null
    ]
  })
}

/** The items in the order they are read: one block per request, with its steps and what was answered after them.
 *  "I'm on it" gives way to the steps, and a step that had to be done again to the one that worked. */
function exchanges(items) {
  const turns = []
  for (const item of items) {
    const last = turns[turns.length - 1]
    let turn = item.turn ? turns.find(one => one.id === item.turn) : item.kind !== 'you' ? last : null
    if (!turn) turns.push((turn = { id: item.turn || item.id, you: [], rest: [] }))
    if (item.kind === 'you') turn.you.push(item.text)
    else turn.rest.push(item)
  }
  return turns.map(({ id, you, rest }) => {
    const done = rest.findLastIndex(item => item.kind === 'action' && item.ok)
    const begun = rest.findIndex(item => item.kind === 'action')
    const ended = rest.findLastIndex(item => item.kind === 'action')
    const said = rest.filter((item, index) => item.kind !== 'action' && (index > ended || index > begun || item.text.length >= 60))
    return {
      id,
      you: you.join(' '),
      steps: rest.filter((item, index) => item.kind === 'action' && (item.ok || index > done)),
      said: said.map(item => item.text).join('\n'),
      answered: rest.length > ended + 1
    }
  })
}

/** What was done, one line; each step when asked for. */
function Steps({ steps, t }) {
  const [open, setOpen] = useState(false)
  if (!steps.length) return null
  return jsxs('div', {
    className: 'tal-did',
    children: [
      jsx('button', { type: 'button', className: 'tal-link', 'aria-expanded': open, onClick: () => setOpen(!open), children: open ? t('hideSteps') : some(steps.length, t('step1'), t('steps')) }),
      open ? jsx('ol', { children: steps.map(step => jsx('li', { 'data-ko': step.ok ? undefined : '', children: step.ok ? step.text : `${step.text} (${t('stepFailed')})` }, step.id)) }) : null
    ]
  })
}

/** From this many characters on, an answer is a text to read, not a sentence in large. */
const LONG = 150

/** What the stage says now: the request, quiet, and one sentence in large. */
function scene(state, t) {
  const turns = exchanges(state.items || [])
  const turn = turns.find(one => one.id === state.turn) || turns[turns.length - 1]
  const you = turn?.you || ''
  const steps = turn?.steps || []
  const last = steps[steps.length - 1]?.text
  switch (state.mode) {
    case 'connecting': return { big: t('connecting'), sub: t('connectingSub') }
    case 'confirm': return { you, big: state.countdown?.text || t('confirm'), cancel: true }
    case 'paused': return { you, big: t('paused'), sub: t('pausedSub') }
    case 'acting': return { you, big: state.action || last || t('onIt') }
    default:
  }
  if (turn?.answered && turn.said) return { you, big: turn.said, steps, id: turn.id }
  if (last) return { you, big: last, steps: steps.length > 1 ? steps : [], id: turn.id }
  if (you) return { big: you }
  return state.mode === 'muted' ? { big: t('muted'), sub: t('mutedSub') } : { big: t('waiting'), sub: t('listeningSub') }
}

function Stage({ state, t }) {
  const { you, big, sub, steps, cancel, id } = scene(state, t)
  return jsxs('div', {
    className: 'tal-talk', 'aria-live': 'polite',
    children: [
      you ? jsx('p', { className: 'tal-you', children: you }) : null,
      jsx('p', { className: 'tal-big', 'data-long': big.length > LONG ? '' : undefined, children: big.length > LONG ? big.replace(/\n+/g, '\n\n') : big }),
      sub ? jsx('p', { className: 'tal-soft', children: sub }) : null,
      steps ? jsx(Steps, { steps, t }, id) : null,
      cancel ? jsx('button', { className: 'tal-go', 'data-warm': '', type: 'button', onClick: () => command('cancel'), children: t('cancel') }) : null,
      cancel ? jsx('p', { className: 'tal-hint', children: state.countdown?.ask ? t('inCapsule') : state.countdown ? t('inSeconds').replace('{n}', state.countdown.left) : '' }) : null
    ]
  })
}

/** Type instead of speaking, mute, stop. */
function Bar({ state, t }) {
  const draft = useValue($draft)
  const ready = state.phase === 'live'
  const submit = async event => {
    event.preventDefault()
    const text = draft.trim()
    if (!text || !ready) return
    const answer = await command('say', { text })
    if (answer?.ok) $draft.set('')
    else host.notify({ kind: 'error', message: t('failed') })
  }
  return jsxs('form', {
    className: 'tal-bar', onSubmit: submit,
    children: [
      jsx('button', { type: 'button', className: 'tal-ico', disabled: !ready, 'aria-pressed': !state.mic, 'aria-label': state.mic ? t('micOn') : t('micOff'), title: state.mic ? t('micOn') : t('micOff'), onClick: () => command('mic'), children: jsx(Codicon, { name: state.mic ? 'mic' : 'mute', size: '1.1rem' }) }),
      jsx('input', { value: draft, disabled: !ready, onChange: event => $draft.set(event.target.value), placeholder: t('orType'), 'aria-label': t('ask'), maxLength: 4000 }),
      draft.trim()
        ? jsx('button', { type: 'submit', className: 'tal-stop', children: t('send') })
        : jsxs('button', { type: 'button', className: 'tal-stop', onClick: () => command('stop'), children: [jsx('i', { 'aria-hidden': true }), t('stopShort')] })
    ]
  })
}

/** Before a session: one example, one button. What is missing for it to work comes first. */
function Home({ state, t, open }) {
  const sending = useValue($sending)
  const permissions = state.permissions
  const missing = permissions ? ['screen', 'accessibility', 'microphone'].filter(name => !permissions[name]) : []
  const starting = sending === 'start'
  const taken = state.shortcut === null // another program, or macOS itself, holds the shortcut
  return jsxs('div', {
    className: 'tal-home',
    children: [
      jsx('h1', { children: 'Talaria' }),
      state.mode === 'error' && state.status
        ? jsx('p', { className: 'tal-soft tal-bad', role: 'alert', children: state.status })
        : jsx('p', { className: 'tal-soft', children: missing.length ? t('permissionsSub') : t('tagline') }),
      missing.length
        ? jsx('div', {
            className: 'tal-perms',
            children: missing.map(name => jsxs('button', { type: 'button', onClick: () => command('permissions', { which: name }), children: [t(name), jsx('b', { children: t('allow') })] }, name))
          })
        : null,
      missing.length ? null : !state.running ? jsx('p', { className: 'tal-ready', children: t('closed') })  // the shortcut does nothing yet
        : jsxs('p', { className: 'tal-ready', children: [taken ? null : jsx('i', {}), taken ? null : t('ready'), jsx('kbd', { children: (state.platform && state.platform !== 'darwin' ? 'Ctrl + Space' : '⌃ Space').replace('Space', t('spaceKey')) }), t(taken ? 'keyTaken' : 'toCall')] }),
      jsx('button', { className: 'tal-go', type: 'button', disabled: starting, onClick: () => void start(), children: starting ? t('starting') : t('tryNow') }),
      state.install_note === 'setup' ? jsx('p', { className: 'tal-hint', children: t('toolsOff') }) : null,
      state.install_note === 'setup' ? jsx('code', { className: 'tal-hint', children: 'hermes talaria setup --apply' }) : null
    ]
  })
}

const VOICES = [['gpt-live', 'GPT-Live'], ['gemini', 'Gemini Live']]
/** Hermes's words for the thinking effort, those the app takes. */
const EFFORTS = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh']

/** What it runs on, in one quiet line: the voice, then the model that sees and acts (Hermes's own list). */
function Foot({ state, t, open }) {
  const [menu, setMenu] = useState('')
  const [wanted, setWanted] = useState(null) // shown at once, until the app confirms
  const kept = state.brain || {}
  const busy = Boolean(state.choosing)
  useEffect(() => {
    if (!busy) setWanted(null)
  }, [busy, kept.model, kept.provider, kept.engine, kept.effort, state.choice_error])
  const now = { ...kept, ...wanted }
  const choose = async (which, text, look) => {
    setMenu('')
    setWanted(look)
    if (which === 'color') $color.set(look.color || '')  // shown at once; Hermes keeps it meanwhile
    const answer = await quiet('choose', { which, text }).catch(() => null)
    if (!answer?.ok) {
      setWanted(null)
      if (which === 'color') $color.set(null)
      host.notify({ kind: 'error', message: t('failed') })
    }
  }
  // Hermes's own model menu, for the model only: the effort has its own line below, one for Talaria whatever the model.
  const controller = {
    allowSpeed: false,
    applyPreset() {},
    current: { effort: now.effort ?? '', fast: false, model: now.model || '', provider: now.provider || '' },
    presetFor: () => ({}),
    select: (model, provider) => void choose('brain', `${provider} ${model}`, { model, provider }),
    setOptions() {}
  }
  const picker = (id, name, label, width, content) =>
    DropdownMenu
      ? jsxs(DropdownMenu, {
          open: menu === id, onOpenChange: on => setMenu(on ? id : ''),
          children: [
            jsx(DropdownMenuTrigger, { asChild: true, children: jsxs('button', { type: 'button', className: 'tal-q', disabled: busy, title: name, 'aria-label': `${name} : ${label}`, children: [jsx('span', { children: label }), jsx(Codicon, { name: 'chevron-down', size: '0.8rem' })] }) }),
            jsx(DropdownMenuContent, { align: 'start', side: 'top', className: width, children: content })
          ]
        })
      : jsx('span', { className: 'tal-q', title: name, children: label })
  const effortName = level => { const word = t('effort_' + (level || 'default')); return word.charAt(0).toUpperCase() + word.slice(1) }
  return jsxs('div', {
    className: 'tal-rows',
    children: [
      state.choice_error ? jsx('p', { className: 'tal-bad', role: 'alert', children: state.choice_error }) : null,
      jsx(Row, { title: t('voiceLabel'), sub: t('voiceSub'), children: now.engine
        ? picker('voice', t('voiceLabel'), (VOICES.find(([id]) => id === now.engine) || ['', now.engine])[1], 'w-60 p-1', VOICES.map(([id, name]) => {
            const off = id === 'gemini' && !kept.gemini_key
            return jsxs('button', {
              type: 'button', disabled: off, 'aria-pressed': now.engine === id,
              className: 'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-(--chrome-action-hover) disabled:opacity-50',
              onClick: () => (now.engine === id ? setMenu('') : void choose('voice', id, { engine: id })),
              children: [jsx('span', { style: { flex: 1 }, children: off ? t('noKey') : name }), now.engine === id ? jsx(Codicon, { name: 'check', size: '0.9rem' }) : null]
            }, id)
          }))
        : null }),
      now.engine !== 'gemini'
        ? jsx(Row, { title: t('brainLabel'), sub: t('brainSub'), children: ModelCatalogMenu
            ? picker('brain', t('brainLabel'), busy ? t('choosing') : now.model?.split('/').pop() || t('pick'), 'w-72 p-0', jsx(ModelMenuCloseContext.Provider, { value: () => setMenu(''), children: jsx(ModelCatalogMenu, { controller, request: models, sessionId: 'talaria' }) }))
            : jsx('span', { className: 'tal-q', children: now.model?.split('/').pop() || '' }) })
        : null,
      now.engine !== 'gemini' && now.effort !== undefined
        ? jsx(Row, { title: t('effortLabel'), sub: t('effortSub'), children: picker('effort', t('effortLabel'), effortName(now.effort), 'w-60 p-1', EFFORTS.map(level => {
            const on = now.effort === level
            return jsxs('button', {
              type: 'button', 'aria-pressed': on,
              className: 'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-(--chrome-action-hover)',
              onClick: () => (on ? setMenu('') : void choose('effort', level, { effort: level })),
              children: [jsx('span', { style: { flex: 1 }, children: effortName(level) }), on ? jsx(Codicon, { name: 'check', size: '0.9rem' }) : null]
            }, level)
          })) })
        : null,
      jsx(Row, { title: t('colorRow'), sub: t('colorSub'), children: jsx('div', { className: 'tal-swatches', role: 'radiogroup', 'aria-label': t('colorRow'), children: COLORS.map(([id, value]) => jsx('button', {
        type: 'button', role: 'radio', 'aria-checked': (now.color || '') === value, 'aria-label': t('color_' + id), title: t('color_' + id),
        style: { '--sw': value || 'var(--ui-accent)' }, 'data-theme': value ? undefined : '',
        onClick: () => void choose('color', value || 'theme', { color: value })
      }, id)) }) }),
      jsx(Row, { title: t('journalRow'), sub: t(now.journal === false ? 'journalSubOff' : now.journal_one ? 'journalSubOne' : 'journalSub'), children: jsx('div', { className: 'tal-seg', role: 'radiogroup', 'aria-label': t('journalRow'), children: [['off', t('journalOff')], ['on', t('journalEach')], ['one', t('journalOne')]].map(([id, label]) => {
        const current = now.journal === false ? 'off' : now.journal_one ? 'one' : 'on'
        return jsx('button', { type: 'button', role: 'radio', 'aria-checked': current === id, disabled: busy, onClick: () => current !== id && void choose('journal', id, { journal: id !== 'off', ...(id !== 'off' ? { journal_one: id === 'one' } : {}) }), children: label }, id)
      }) }) }),
      state.place && state.platform === 'darwin' ? jsx(Row, { title: t('placeRow'), sub: t('placeSub'), children: jsx('div', { className: 'tal-seg', role: 'radiogroup', 'aria-label': t('placeRow'), children: [['free', t('placeFree')], ['top', t('placeTop')]].map(([id, label]) =>
        jsx('button', { type: 'button', role: 'radio', 'aria-checked': state.place === id, onClick: () => state.place !== id && void command('place', { which: id }), children: label }, id)) }) }) : null,
      state.platform && state.platform !== 'darwin' ? null : jsx(Switch, { title: t('guided'), sub: t('guidedSub'), on: Boolean(state.guided), onClick: () => command('guided') })
    ]
  })
}

const COLORS = [['theme', ''], ['blue', '#4d7cff'], ['violet', '#8b5cf6'], ['green', '#1fa971'], ['pink', '#e5508f']]

function Row({ title, sub, children }) {
  return jsxs('div', { className: 'tal-row', children: [jsxs('div', { children: [jsx('b', { children: title }), typeof sub === 'string' ? jsx('p', { children: sub }) : sub || null] }), children] })
}

function Switch({ title, sub, on, onClick, disabled }) {
  return jsx(Row, { title, sub, children: jsx('button', { type: 'button', role: 'switch', className: 'tal-sw', 'aria-checked': on, 'aria-label': title, disabled, onClick }) })
}

const GITHUB = 'https://github.com/otsoa-dubief/talaria'

/** Below the call to action: how to call it, what it needs, its settings, what it never does. Read once, kept short. */
function About({ state, t }) {
  const permissions = state.permissions || {}
  const hermesSettings = path => host.navigate(path)
  // Hermes's own routes (apps/desktop agent-page-route.ts): the agent's Approvals sheet, on the profile this page
  // belongs to; without one, the classic Settings ▸ Safety tab. The lists are Talaria's plugin form
  // (blocked apps and sites), reached as an agent plugin entry (contrib/settings-pages.ts, `agent` route).
  const approvalsHref = () => {
    const profile = host.state?.profile?.get?.()
    const query = new URLSearchParams(profile ? { agentProfile: profile } : {})
    query.set('panel', 'settings')
    query.set('tab', 'config:safety')
    return `/settings?${query}`
  }
  const mode = state.brain?.approvals || ''
  return jsxs('div', {
    className: 'tal-about',
    children: [
      jsxs('section', { children: [
        jsx('h2', { children: t('waysTitle') }),
        jsxs('div', { className: 'tal-ways', children: [
          jsxs('div', { children: [jsx('b', { children: t('wayKeyTitle') }), jsx('p', { children: t('wayKeyText') })] }),
          jsxs('div', { children: [jsx('b', { children: t('wayChatTitle') }), jsx('p', { children: t('wayChatText') })] })
        ] }),
        jsx('p', { className: 'tal-note', children: t('waysNote') })
      ] }),
      state.permissions ? jsxs('section', { children: [
        jsx('h2', { children: t('accessTitle') }),
        jsx('div', { className: 'tal-rows', children: ['screen', 'accessibility', 'microphone'].map(name => jsx(Row, { title: t(name), sub: t(name + 'Why'), children: permissions[name]
          ? jsx('span', { className: 'tal-ok', children: t('granted') })
          : jsx('button', { type: 'button', className: 'tal-q', 'data-strong': '', onClick: () => command('permissions', { which: name }), children: t('allow') }) }, name)) })
      ] }) : null,
      jsxs('section', { children: [jsx('h2', { children: t('settingsTitle') }), jsx(Foot, { state, t })] }),
      jsxs('section', { children: [
        jsx('h2', { children: t('safetyTitle') }),
        jsxs('div', { className: 'tal-rows', children: [
          jsx(Row, { title: t('safetyFollows'), sub: mode ? t('approvalsNow').replace('{m}', t('mode_' + mode) || mode) : null, children: jsx('button', { type: 'button', className: 'tal-q', onClick: () => hermesSettings(approvalsHref()), children: t('changeInHermes') }) }),
          jsx(Row, { title: t('neverTitle'), sub: jsx('ul', { className: 'tal-never', children: ['n1', 'n2', 'n3'].map(key => jsx('li', { children: t(key) }, key)) }), children: jsx('button', { type: 'button', className: 'tal-q', onClick: () => hermesSettings(`/settings?tab=plugins&agent=${ID}`), children: t('editLists') }) })
        ] })
      ] }),
      state.update ? jsx('p', { className: 'tal-note', children: t('updateApp').replace('{v}', state.update) }) : null,
      jsxs('footer', { className: 'tal-end', children: [
        state.version ? jsx('span', { children: `Talaria ${state.version}` }) : null,
        jsxs('a', { href: GITHUB, target: '_blank', rel: 'noreferrer', onClick: event => { if (host.openExternal) { event.preventDefault(); host.openExternal(GITHUB) } }, children: [jsx(Codicon, { name: 'star-empty', size: '0.95rem' }), t('source')] })
      ] })
    ]
  })
}

function Notice({ title, text, children }) {
  return jsxs('div', { className: 'tal-home', children: [jsx('h1', { children: title }), jsx('p', { className: 'tal-soft', children: text }), children] })
}

/** What the page's Install is doing (one press does it all), and what to run by hand when a step fails. */
const INSTALL_STEPS = { hermes: 'stepHermes', driver: 'stepDriver', tools: 'stepTools', app: 'installingSub' }
const INSTALL_ERRORS = {
  no_tools: { text: 'noTools', code: 'xcode-select --install' },
  driver: { text: 'driverFailed', code: 'hermes computer-use install' }
}

/** Windows and Linux: the companion app, Ctrl + Space with one meaning, no macOS access to grant. */
const PC_KEYS = new Set(['appMissing', 'appMissingSub', 'installingSub', 'wayKeyText'])
function forPlatform(t, platform) {
  if (!platform || platform === 'darwin') return t
  return (key, ...rest) => String(t(PC_KEYS.has(key) ? key + 'Pc' : key, ...rest)).replace(/⌃ ?/g, 'Ctrl + ')
}

/** The colour just picked, until the app's state says the same (null: follow the state). */
const $color = atom(null)

function Page() {
  const state = useValue($state)
  const t = forPlatform(usePluginI18n(ID), state?.platform)
  const down = useValue($down)
  const [view, setView] = useState('')
  useEffect(() => {
    void refresh()
  }, [])
  const live = isLive(state)
  useEffect(() => {
    if (live) setView('') // a session that starts is what one wants to see
  }, [live])
  const mode = state?.mode || 'idle'
  const tone = mode === 'confirm' || mode === 'error' ? 'warn' : down || mode === 'muted' || mode === 'paused' ? 'off' : 'on'
  let notice = null
  if (down) notice = jsx(Notice, { title: t('unreachable'), text: t('unreachableSub'), children: jsxs(Fragment, { children: [jsx('button', { type: 'button', className: 'tal-go', onClick: refresh, children: t('retry') }), jsx('p', { className: 'tal-hint', children: [host.state?.profile?.get?.(), down].filter(Boolean).join(' : ') })] }) })
  else if (state && !state.running && state.supported === false) notice = jsx(Notice, { title: t('notMac'), text: t('notMacSub') })
  else if (state && !state.running && (state.installed === false || state.installing)) notice = jsx(Notice, {
    title: state.installing ? t('installing') : t('appMissing'),
    text: state.installing ? t(INSTALL_STEPS[state.install_step] || 'installingSub')
      : state.install_error ? t(INSTALL_ERRORS[state.install_error]?.text || 'installFailed') : t('appMissingSub'),
    children: state.installing ? null : jsxs(Fragment, { children: [
      jsx('button', { className: 'tal-go', type: 'button', onClick: () => void command('install'), children: state.install_error ? t('retry') : t('install') }),
      INSTALL_ERRORS[state.install_error] ? jsx('code', { className: 'tal-hint', children: INSTALL_ERRORS[state.install_error].code }) : state.install_error ? jsx('p', { className: 'tal-hint', children: state.install_error }) : null
    ] })
  })
  let body = null
  if (state || notice)
    body = jsxs(Fragment, {
      children: [
        jsxs('main', {
          'data-live': live && !notice ? '' : undefined,
          children: [jsx(Orb, { mode, tone, part: mode === 'confirm' && state.countdown?.total ? state.countdown.left / state.countdown.total : null }), notice || (live ? jsx(Stage, { state, t }) : jsx(Home, { state, t, open: setView }))]
        }),
        notice ? null : live ? jsx('div', { className: 'tal-dock', 'data-long': scene(state, t).big.length > LONG ? '' : undefined, children: jsx(Bar, { state, t }) }) : jsx(About, { state, t })
      ]
    })
  const picked = useValue($color)
  const kept = state?.brain?.color || ''
  useEffect(() => { if (picked !== null && picked === kept) $color.set(null) }, [picked, kept])
  const color = picked !== null ? picked : kept
  return jsxs('div', { className: 'tal', 'data-mode': mode, 'data-tone': tone, 'data-idle': !live && !notice ? '' : undefined, style: color ? { '--tal-color': color } : undefined, children: [jsx('style', { children: CSS }), jsx('div', { className: 'tal-in', children: body })] })
}

/** Status bar: lights up while Talaria listens, and stops it from any page. */
function StatusButton() {
  const t = usePluginI18n(ID)
  const state = useValue($state)
  if (!state || (!state.running && (state.installed === false || state.supported === false))) return null
  const live = isLive(state)
  const label = live ? t('stop') : t('start')
  return jsx(Tip, {
    label,
    children: jsxs('button', {
      type: 'button', 'aria-label': label, 'aria-pressed': live, onClick: () => void toggle(),
      className: 'inline-flex h-full items-center gap-1 px-1.5 text-[0.6875rem] transition-colors hover:bg-(--chrome-action-hover) hover:text-foreground',
      style: { color: live ? 'var(--ui-accent)' : 'var(--ui-text-tertiary)' },
      children: [jsx(Wing, { size: 13 }), jsx('span', { children: live ? t(state.mode) : 'Talaria' })]
    })
  })
}

export default {
  id: ID,
  name: 'Talaria',
  description: 'Talk to your Hermes: start, follow and steer the Talaria voice co-pilot from Hermes.',
  defaultEnabled: false,
  register(ctx) {
    rest = ctx.rest
    ctx.i18n.register(LOCALES)
    const t = ctx.i18n.t
    language = () => t('_lang')
    ctx.register({ id: 'page', area: ROUTES_AREA, data: { path: PATH }, render: () => jsx(Page, {}) })
    ctx.register({ id: 'nav', area: SIDEBAR_NAV_AREA, order: 40, data: { path: PATH, label: 'Talaria', codicon: 'mic' } })
    ctx.registerMany([
      { id: 'open', area: PALETTE_AREA, data: { id: 'talaria.open', label: t('open'), keywords: ['talaria', 'voice', 'voix', 'mac'], run: () => host.navigate(PATH) } },
      { id: 'toggle', area: PALETTE_AREA, data: { id: 'talaria.toggle', label: t('toggle'), keywords: ['talaria', 'voice', 'voix', 'micro', 'stop'], run: () => void toggle() } }
    ])

    ctx.register({ id: 'button', area: STATUSBAR_AREAS.right, order: 70, render: () => jsx(StatusButton, {}) })

    ctx.socket('/events', frame => {
      const next = typeof frame === 'string' ? JSON.parse(frame) : frame
      if (next && typeof next === 'object' && 'phase' in next && (direct || here(next))) {
        $state.set(next)
        $down.set('')
      }
    })
    void refresh()
    ctx.setInterval(() => void refresh(), 15000) // when the live link is down
    ctx.setInterval(() => void follow(), 1000) // no live link from another machine's agent
  }
}
