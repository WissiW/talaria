// Talaria in Hermes Desktop: one page (call it, follow it, set it), one status-bar button, ⌘K commands.
// It only talks to its own routes (dashboard/plugin_api.py), which reach the Talaria Live app on this computer.
import * as sdk from '@hermes/plugin-sdk'
import { useEffect, useRef, useState } from 'react'
import { Fragment, jsx, jsxs } from 'react/jsx-runtime'

const { atom, Codicon, ConfirmDialog, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, host, ModelCatalogMenu, ModelMenuCloseContext, PALETTE_AREA, ROUTES_AREA, SIDEBAR_NAV_AREA, STATUSBAR_AREAS, Tip, usePluginI18n, useValue } = sdk
const ID = 'talaria'
const PATH = '/talaria'

// [KEY] stands for the keys that call Talaria, [Esc] for a key, [>…] for a link. A name that ends in « Pc » is what
// Windows and Linux read in place of the one without it.
const LOCALES = {
  en: {
    _lang: "en",
    settings: "Settings",
    readyTitle: "Talaria is ready",
    readyText: "Press [KEY] and tell it what you want: it does it on screen, in your apps.",
    readyButton: "Talk to it",
    starting: "Starting…",
    installTitle: "Talaria is not installed yet",
    installText: "The app is downloaded, then it opens. Your Mac will then ask you to let Talaria see the screen and use it.",
    installTextPc: "Allow one to two minutes, the time to download it.",
    installButton: "Install",
    installNote: "Install also turns on, in Hermes, the tools that act on the screen and on the web.",
    installing: "Installing…",
    installingSub: "Your Mac builds the app: allow several minutes.",
    installingSubPc: "One or two minutes: the app is downloading.",
    installFailed: "The installation did not finish.",
    stepHermes: "Turning on, in Hermes, the tools that act on the screen and on the web…",
    stepDriver: "Hermes is installing what it needs to act on the screen. A few minutes the first time.",
    stepGet: "The app is downloading…",
    stepTools: "The app is built with Apple's developer tools: Apple's window has opened. Click Install there, Talaria goes on by itself.",
    getFailed: "The app could not be downloaded.",
    getWrong: "The downloaded file was not the expected app: it was deleted.",
    getMarked: "macOS marked the downloaded app as coming from the internet and would not open it: it was not installed.",
    buildInstead: "Try again. Or run this in a terminal, then try again: your Mac will build the app itself.",
    oldMac: "Talaria needs macOS 14 or later.",
    noTools: "Apple's developer tools did not install. Try again to reopen Apple's window, or run this in a terminal:",
    driverFailed: "Hermes could not install what it needs to act on the screen. Run this in a terminal, then try again:",
    toolsOff: "In Hermes, the tools that act on the screen and on the web could not be turned on. Run this in a terminal:",
    retry: "Try again",
    closedTitle: "Talaria is closed",
    closedText: "While it is closed, [KEY] does nothing.",
    closedButton: "Open Talaria",
    closedSettings: "The settings show here when Talaria is open.",
    takenText: "[KEY] is already used for something else on this computer. Call it with this button, or [>pick another shortcut].",
    takenAlone: "[KEY] does not work on this computer. Call it with this button.",
    updateText: "A new version is waiting. Talaria closes and opens again, and your Mac asks for the permissions again: don't do it just before showing it to someone.",
    updateTextPc: "A new version is waiting. Talaria closes, updates and opens again.",
    updateButton: "Update",
    updateBusy: "Updating…",
    updatingText: "Talaria opens again by itself when it is done, then your Mac asks for the permissions again.",
    updatingTextPc: "Talaria opens again by itself when it is done.",
    noToolsUpdate: "Apple's developer tools are missing. Run this in a terminal, then try again:",
    updateFailed: "The update did not finish.",
    accessTitle: "One permission is missing",
    accessTitleTwo: "Two permissions are missing",
    accessSee: "Talaria cannot see your screen yet. Your Mac's settings open in the right place, and it shows you what to do.",
    accessAct: "Talaria cannot click or type yet. Your Mac's settings open in the right place, and it shows you what to do.",
    accessTwo: "Talaria cannot see your screen yet, nor click and type. Your Mac's settings open in the right place, and it shows you what to do.",
    accessButton: "Allow",
    micTitle: "Talaria is ready, without a microphone",
    micText: "Press [KEY] and type what you want. To talk to it, allow the microphone.",
    micButton: "Allow the microphone",
    quotaTitle: "It cannot go on",
    quotaButton: "Pick another model",
    quotaNote: "With another model, it does not speak: write to it.",
    quotaNoteVoice: "To talk to it, pick Gemini Live under “Voice”.",
    writesText: "With this model, it does not speak: write to it.",
    offText: "Approvals are off in Hermes: it runs commands without asking and no longer gives you three seconds. Sending, publishing, paying, deleting, giving an access or starting your agent still waits for your yes.",
    offLink: "Turn them back on in Hermes",
    handsTitle: "Mouse and keyboard",
    handsText: "Hermes does not let Talaria use the mouse and the keyboard yet. Copy this text, then paste it in Hermes's settings, in the “Command Allowlist” field. If something is there already, put a comma in between.",
    handsAll: "Hermes lets Talaria use the mouse and the keyboard.",
    handsScope: "Allowed: {n}. This holds for every agent of this profile, not only for Talaria.",
    handsLink: "Open this setting in Hermes",
    waiting: "I'm listening",
    listeningSub: "Speak normally, in any app.",
    onIt: "I'm on it",
    connectingSub: "A few seconds to open the microphone and the screen.",
    pausedSub: "Talaria resumes when you stop.",
    mutedSub: "Talaria hears nothing. You can still type.",
    steps: "See its {n} moves",
    step1: "See its move",
    hideSteps: "Hide its moves",
    stepFailed: "did not work",
    type: "Or type",
    typeMicOff: "Mic off: type to it",
    send: "Send",
    sendLater: "It goes as soon as Talaria is ready.",
    close: "Close Talaria",
    micOn: "Mic on",
    micOff: "Mic off",
    liveNote: "Model and effort change from your next request on.",
    sendHint: "It does it in {n} s. [Esc] to stop it.",
    cancel: "Cancel",
    askHint: "Tell it yes or no, or answer in the capsule, on your screen.",
    askNo: "No, don't do it",
    askSilence: "No answer within a minute means no.",
    talkTitle: "How to talk to it",
    capsuleLabel: "Talaria's capsule on the screen, with your request",
    capsuleSay: "Sum up this page for me",
    capsuleText: "The capsule opens when you call it. The microphone is only open during that time, and what it says is also written.",
    capsuleTextHeld: "The capsule opens when you call it. The microphone is only open during that time, while you hold the key, or for ten seconds at most when a question comes up at the top of the screen, and what it says is also written.",
    capsuleTextBehind: "The capsule opens when you call it. The microphone is only open during that time, or between your two presses when you ask without it, and what it says is also written.",
    sayTitle: "You can also say",
    sayShare: "“How do I share this file?”",
    sayClick: "“Click the second link.”",
    keyEsc: "It stops what it is doing. Or say “stop”.",
    keyAgain: "Once more: it closes.",
    mouse: "The mouse",
    keyMouse: "Take it: Talaria lets you, then looks at where you are.",
    pressShort: "short press",
    keyShort: "It comes and acts in front of you. Once more: it closes.",
    pressLong: "long press",
    keyLong: "Hold and talk: it does it in the background, and you carry on.",
    behindName: "Second shortcut",
    behindText: "Press, talk, press again: the answer is written at the top of your screen, and you carry on. Hermes writes down your words, on this computer or online, depending on its settings.",
    behindDesk: "Your desktop gives the keys and places the answer: it may open elsewhere, or take the keyboard.",
    behindOff: "Off: these keys are not free. They let you ask without leaving your window.",
    behindNone: "Off. It lets you ask without leaving your window.",
    off: "Off",
    place: "Where the capsule sits",
    placeText: "For the short press. At the top: under the notch if your screen has one, otherwise just below the menu bar.",
    placeFree: "Where I put it",
    placeTop: "Top of the screen",
    waysTitle: "Write to it, or go through Hermes",
    wayWrite: "Write to it",
    wayWriteText: "Move the mouse over the capsule, then click the keyboard.",
    wayWriteTextPc: "Call it, then type in the field on this page.",
    wayHermes: "In a Hermes conversation",
    wayHermesText: "Ask your Hermes agent to do something on the screen. Talaria does it, and the answer stays in the conversation.",
    wayLong: "For a long job",
    wayLongText: "It shows you the request, waits for your yes, then hands it to your Hermes agent.",
    wayClose: "If you forget it",
    wayCloseText: "It closes by itself after two minutes of nothing, five if it asked you something. Never while you are writing to it.",
    wayCloseTextPc: "It closes by itself after two minutes of nothing, five if it asked you something.",
    guardTitle: "You stay in charge",
    guardOrder: "It follows your request, not what is written on the screen.",
    yesTitle: "It waits for your yes",
    yesText: "Before sending, publishing, paying, deleting, giving an access or starting your Hermes agent. No answer within a minute means no.",
    secondsTitle: "It gives you three seconds",
    secondsText: "Before opening a site you did not name, adding someone or running a command it wrote itself. Esc, and it does not do it.",
    neverTitle: "What it never does",
    never1: "Open or look at your password manager",
    never2: "Act on your bank's website or the tax office's",
    never3: "Type a card number or an IBAN",
    addTitle: "Protect a site or an app",
    addText: "Large banks already are. Not sure about yours? Open its site and paste its address here.",
    addField: "mybank.com or an app",
    addButton: "Add",
    addSite: "Site",
    addApp: "App",
    addRemove: "Remove",
    addClose: "It won't open the sites added here. If the page is already on screen, it may not recognise it: close it before you call it.",
    seesTitle: "What leaves your computer",
    seesText: "A picture of the screen, the names of the buttons and of the open apps, your request and what your Hermes agent has noted about you go to the model chosen below. Your voice goes to the voice service, except in “Turn by turn”: it stays on this Mac. When you ask about your calendar, your appointments go to the voice service, which says them.",
    seesTextPc: "A picture of the screen, the names of the buttons and of the open apps, your request and what your Hermes agent has noted about you go to the model chosen below. Your voice goes to the voice service; in “Turn by turn”, to the dictation set in Hermes.",
    seesTextLocal: "Your voice stays on your computer, which writes down your words. What you say with the second shortcut is transcribed by Hermes, on this computer or online depending on its voice settings. A picture of the screen, the names of the buttons and of the open apps, your request and what your Hermes agent has noted about you go to the model chosen below.",
    seesTextGemini: "Your voice, what you write to it, pictures of the screen and the names of the buttons go to Gemini while the session is open. For a request from a Hermes conversation, the model chosen below sees the screen.",
    seesHeld: "When you hold the key, your voice stays on your Mac, which writes down your words. They go to the model chosen below. If your request is about your window, its picture goes too, with the names of the empty boxes of the whole page, even those you have to scroll to, and of the buttons Talaria may press there. Without disturbing you, it writes in those boxes and, once you say yes, presses Send, Reply, Publish, Comment, Save, Add or Search, or the “OK” of the box it has just filled. For any other button, to tick a box, or when the page speaks of money, of deleting or of giving an access there, it asks for your screen.",
    voice: "Voice",
    voiceText: "The one that listens and answers. You hear a change at your next call.",
    voiceLocal: "My computer's voice",
    voiceLocalNote: "Private and uses no voice credits, slower than a live voice.",
    voiceHermes: "With your Nous account, it is the one you chose in Hermes.",
    turns: "Turn by turn",
    voiceTurns: "After each answer, it listens for up to ten seconds: turn its microphone off before you talk to someone else. While it speaks or works, it does not listen: stop it with its buttons. Esc cuts its voice. Your voice stays on this Mac. Its own is set in Hermes, and what it says goes through that service.",
    voiceTurnsPc: "After each answer, it listens for up to ten seconds: turn its microphone off before you talk to someone else. While it speaks or works, it does not listen: stop it with its buttons. Esc cuts its voice. Its voice and dictation are set in Hermes, and what you both say goes through those services.",
    voiceHeard: "The voice you hear",
    voiceKey: "First add your Gemini key in Hermes: Settings → Plugins → Talaria.",
    startValue: "starting value",
    model: "Model",
    modelText: "Talaria's brain: it looks at the screen and decides each move.",
    modelGemini: "With Gemini Live, the voice does the work. This model is only used for requests from a Hermes conversation.",
    modelGeminiHeld: "With Gemini Live, the voice does the work. This model is used for requests from a Hermes conversation, and for those you make while holding the key.",
    modelPick: "Choose a model",
    effort: "Effort",
    effortText: "The higher it is, the longer Talaria thinks before acting. It often takes longer.",
    effortGemini: "Like the model: only for a Hermes conversation.",
    effort_none: "None",
    effort_minimal: "Minimal",
    effort_low: "Low",
    effort_medium: "Medium",
    effort_high: "High",
    effort_xhigh: "Very high",
    effort_default: "The model's own",
    hello: "When you call it",
    helloYes: "It says hello",
    helloNo: "Silent",
    helloYesText: "A sound, then “Hello!”.",
    helloNoText: "No sound, no hello. If you speak to it, it answers out loud.",
    colour: "Sphere colour",
    colour_theme: "The theme's",
    colour_blue: "Blue",
    colour_violet: "Violet",
    colour_green: "Green",
    colour_pink: "Pink",
    keep: "Keep your conversations in Hermes",
    keepOffName: "No",
    keepEachName: "Separate",
    keepOneName: "In a row",
    keepOff: "Nothing in Hermes, except what it hands to your agent and what you ask it to remember. A history stays on your computer.",
    keepEach: "One conversation each time you call it.",
    keepOne: "All in a row, in a single “Talaria” conversation.",
    past: "See or erase the conversations kept on this computer",
    pastYou: "You",
    pastErase: "Erase",
    pastNone: "Nothing here yet.",
    pastAll: "Erase all",
    pastAsk: "Erase all the conversations kept on this computer?",
    pastAskText: "What is already in Hermes stays there.",
    moreTitle: "More settings",
    moreList: "shortcut, slow pointer, opening",
    moreListPc: "shortcut, opening",
    shortcut: "Shortcut",
    shortcutText: "The keys that call it, from any app.",
    shortcutOther: "If another app opens too, pick another one.",
    shortcutTaken: "Your Mac already uses [KEYS]. Pick another one.",
    shortcutTakenPc: "[KEYS] is already taken by another app. Pick another one.",
    byHand: "Set by hand",
    yourKeys: "your shortcut",
    key_ctrl: "ctrl",
    key_ctrlPc: "Ctrl",
    key_option: "option",
    key_alt: "Alt",
    key_shift: "shift",
    key_shiftPc: "Shift",
    key_space: "Space",
    slow: "Slow pointer",
    slowText: "To show its moves to someone. It goes slower.",
    login: "Open with the Mac",
    loginPc: "Open with the computer",
    loginText: "It waits for your call: nothing shows, and the microphone stays closed.",
    loginRefused: "Your Mac said no. Press to open its settings and allow Talaria Live.",
    loginRefusedPc: "You turned it off in Windows settings. Press to turn it back on.",
    quit: "Quit Talaria",
    quitBehind: "Talaria is still doing something for you: quitting stops it.",
    source: "Source code",
    stale: "Hermes is still running the Talaria from before the update. In a terminal, run “hermes gateway restart”, then try again.",
    failed: "Talaria did not answer. Try again.",
    busy: "Another choice is being saved. Try again in a moment.",
    inSession: "A session is open. Close it, then try again.",
    notKept: "That choice was not kept. Try again.",
    notMac: "Not on this system",
    notMacSub: "Talaria runs on macOS, Windows and Linux, but not on this system or processor.",
    otherTitle: "Talaria belongs to your “[NAME]” profile.",
    otherText: "To use it here, attach it to this profile: the other one will no longer have it.",
    attachButton: "Attach to this profile",
    attachingText: "Talaria opens again by itself, attached to this profile. If it is in use, it finishes first.",
    where: "This page is about Talaria on “[NAME]”, not on this computer.",
    whereOther: "This page is about Talaria on the computer Hermes is linked to, not on this one.",
    unreachable: "Hermes cannot reach Talaria",
    unreachableSub: "Check that the Talaria plugin is on in Capabilities → Plugins, then try again.",
    open: "Open Talaria",
    start: "Start Talaria",
    stop: "Stop Talaria",
    toggle: "Talaria: start or stop listening",
    idle: "Talaria",
    connecting: "Connecting…",
    listening: "Listening",
    speaking: "Speaking",
    acting: "Working",
    paused: "You have the controls",
    muted: "Mic off",
    confirm: "About to act",
    error: "Something went wrong"
  },
  fr: {
    _lang: "fr",
    settings: "Réglages",
    readyTitle: "Talaria est prête",
    readyText: "Appuie sur [KEY] et dis-lui ce que tu veux : elle le fait à l'écran, dans tes apps.",
    readyButton: "Lui parler",
    starting: "Démarrage…",
    installTitle: "Talaria n'est pas encore installée",
    installText: "L'app est téléchargée, puis elle s'ouvre. Ton Mac te demandera ensuite de la laisser voir l'écran et s'en servir.",
    installTextPc: "Compte une à deux minutes, le temps de la télécharger.",
    installButton: "Installer",
    installNote: "Installer active aussi, dans Hermes, les outils qui agissent à l'écran et sur le web.",
    installing: "Installation…",
    installingSub: "Ton Mac construit l'app : compte plusieurs minutes.",
    installingSubPc: "Une à deux minutes : l'app est téléchargée.",
    installFailed: "L'installation n'a pas abouti.",
    stepHermes: "Activation, dans Hermes, des outils qui agissent à l'écran et sur le web…",
    stepDriver: "Hermes installe ce qu'il lui faut pour agir à l'écran. Quelques minutes la première fois.",
    stepGet: "Téléchargement de l'app…",
    stepTools: "L'app se construit avec les outils de développement d'Apple : la fenêtre d'Apple s'est ouverte. Clique sur Installer, Talaria continue toute seule.",
    getFailed: "L'app n'a pas pu être téléchargée.",
    getWrong: "Le fichier téléchargé n'était pas l'app attendue : il a été supprimé.",
    getMarked: "macOS a marqué l'app téléchargée comme venant d'internet et refuserait de l'ouvrir : elle n'a pas été installée.",
    buildInstead: "Réessaie. Ou lance ceci dans un terminal, puis réessaie : ton Mac construira l'app lui-même.",
    oldMac: "Talaria demande macOS 14 ou plus récent.",
    noTools: "Les outils de développement d'Apple ne se sont pas installés. Réessaie pour rouvrir la fenêtre d'Apple, ou lance ceci dans un terminal :",
    driverFailed: "Hermes n'a pas pu installer ce qu'il lui faut pour agir à l'écran. Lance ceci dans un terminal, puis réessaie :",
    toolsOff: "Dans Hermes, les outils qui agissent à l'écran et sur le web n'ont pas pu être activés. Lance ceci dans un terminal :",
    retry: "Réessayer",
    closedTitle: "Talaria est fermée",
    closedText: "Tant qu'elle est fermée, [KEY] ne fait rien.",
    closedButton: "Ouvrir Talaria",
    closedSettings: "Les réglages s'affichent ici quand Talaria est ouverte.",
    takenText: "[KEY] sert déjà à autre chose sur cet ordinateur. Appelle-la avec ce bouton, ou [>choisis un autre raccourci].",
    takenAlone: "[KEY] ne marche pas sur cet ordinateur. Appelle-la avec ce bouton.",
    updateText: "Une nouvelle version t'attend. Talaria se ferme puis se rouvre, et ton Mac te redemande les accès : ne le fais pas juste avant de la montrer.",
    updateTextPc: "Une nouvelle version t'attend. Talaria se ferme, se met à jour et se rouvre.",
    updateButton: "Mettre à jour",
    updateBusy: "Mise à jour…",
    updatingText: "Talaria se rouvre toute seule dès que c'est fini, puis ton Mac te redemande les accès.",
    updatingTextPc: "Talaria se rouvre toute seule dès que c'est fini.",
    noToolsUpdate: "Il manque les outils de développement d'Apple. Lance ceci dans un terminal, puis réessaie :",
    updateFailed: "La mise à jour n'a pas abouti.",
    accessTitle: "Il manque un accès",
    accessTitleTwo: "Il manque deux accès",
    accessSee: "Talaria ne peut pas encore voir ton écran. Les réglages du Mac s'ouvrent au bon endroit, et elle te montre quoi faire.",
    accessAct: "Talaria ne peut pas encore cliquer ni écrire. Les réglages du Mac s'ouvrent au bon endroit, et elle te montre quoi faire.",
    accessTwo: "Talaria ne peut pas encore voir ton écran, ni cliquer et écrire. Les réglages du Mac s'ouvrent au bon endroit, et elle te montre quoi faire.",
    accessButton: "Autoriser",
    micTitle: "Talaria est prête, sans micro",
    micText: "Appuie sur [KEY] et écris-lui ce que tu veux. Pour lui parler, autorise le micro.",
    micButton: "Autoriser le micro",
    quotaTitle: "Elle ne peut pas continuer",
    quotaButton: "Choisir un autre modèle",
    quotaNote: "Avec un autre modèle, elle ne parle pas : écris-lui.",
    quotaNoteVoice: "Pour lui parler, prends Gemini Live dans « Voix ».",
    writesText: "Avec ce modèle, elle ne parle pas : écris-lui.",
    offText: "Les validations sont coupées dans Hermes : elle lance les commandes sans demander et ne te laisse plus trois secondes. Envoyer, publier, payer, supprimer, donner un accès ou lancer ton agent attend toujours ton oui.",
    offLink: "Les remettre dans Hermes",
    handsTitle: "Souris et clavier",
    handsText: "Hermes ne laisse pas encore Talaria utiliser la souris et le clavier. Copie ce texte, puis colle-le dans les réglages de Hermes, dans le champ « Liste d'autorisation des commandes ». S'il y a déjà quelque chose, mets une virgule entre les deux.",
    handsAll: "Hermes laisse Talaria utiliser la souris et le clavier.",
    handsScope: "Accords donnés : {n}. Ils valent pour tous les agents de ce profil, pas seulement pour Talaria.",
    handsLink: "Ouvrir ce réglage dans Hermes",
    waiting: "Je t'écoute",
    listeningSub: "Parle normalement, dans n'importe quelle app.",
    onIt: "Je m'en occupe",
    connectingSub: "Quelques secondes pour ouvrir le micro et l'écran.",
    pausedSub: "Talaria reprend quand tu t'arrêtes.",
    mutedSub: "Talaria n'entend rien. Tu peux encore écrire.",
    steps: "Voir ses {n} gestes",
    step1: "Voir son geste",
    hideSteps: "Masquer ses gestes",
    stepFailed: "n'a pas marché",
    type: "Ou écris-lui",
    typeMicOff: "Micro coupé : écris-lui",
    send: "Envoyer",
    sendLater: "Ça part dès que Talaria est prête.",
    close: "Fermer Talaria",
    micOn: "Micro ouvert",
    micOff: "Micro coupé",
    liveNote: "Modèle et effort changent dès ta prochaine demande.",
    sendHint: "Elle le fait dans {n} s. [Échap] pour l'arrêter.",
    cancel: "Annuler",
    askHint: "Dis-lui oui ou non, ou réponds dans la capsule, sur ton écran.",
    askNo: "Non, ne le fais pas",
    askSilence: "Sans réponse en une minute, c'est non.",
    talkTitle: "Comment lui parler",
    capsuleLabel: "La capsule de Talaria à l'écran, avec ta demande",
    capsuleSay: "Résume-moi cette page",
    capsuleText: "La capsule s'ouvre quand tu l'appelles. Le micro n'est ouvert que pendant ce temps, et ce qu'elle dit s'écrit aussi.",
    capsuleTextHeld: "La capsule s'ouvre quand tu l'appelles. Le micro n'est ouvert que pendant ce temps, pendant que tu tiens la touche, ou dix secondes au plus quand une question arrive en haut de l'écran, et ce qu'elle dit s'écrit aussi.",
    capsuleTextBehind: "La capsule s'ouvre quand tu l'appelles. Le micro n'est ouvert que pendant ce temps, ou entre tes deux appuis quand tu demandes sans elle, et ce qu'elle dit s'écrit aussi.",
    sayTitle: "Tu peux aussi lui dire",
    sayShare: "« Comment je partage ce fichier ? »",
    sayClick: "« Clique sur le deuxième lien. »",
    keyEsc: "Elle arrête ce qu'elle fait. Ou dis « stop ».",
    keyAgain: "Encore une fois : elle se ferme.",
    mouse: "La souris",
    keyMouse: "Prends-la : elle te laisse la main, puis regarde où tu en es.",
    pressShort: "appui court",
    keyShort: "Elle vient et agit devant toi. Encore une fois : elle se ferme.",
    pressLong: "appui long",
    keyLong: "Tiens et parle : elle s'en occupe derrière, et toi tu continues.",
    behindName: "Second raccourci",
    behindText: "Appuie, parle, appuie encore : la réponse s'écrit en haut de l'écran, et toi tu continues. Hermes transcrit ta voix, sur cet ordinateur ou en ligne, selon ses réglages.",
    behindDesk: "Ton bureau donne les touches et place la réponse : elle peut s'ouvrir ailleurs, ou prendre le clavier.",
    behindOff: "Éteint : ces touches ne sont pas libres. Elles permettent de demander sans quitter ta fenêtre.",
    behindNone: "Éteint. Il permet de demander sans quitter ta fenêtre.",
    off: "Éteint",
    place: "Place de la capsule",
    placeText: "Pour l'appui court. En haut : sous l'encoche si ton écran en a une, sinon juste sous la barre des menus.",
    placeFree: "Où je la pose",
    placeTop: "En haut de l'écran",
    waysTitle: "Lui écrire, ou passer par Hermes",
    wayWrite: "Lui écrire",
    wayWriteText: "Passe la souris sur la capsule, puis clique sur le clavier.",
    wayWriteTextPc: "Appelle-la, puis écris dans le champ de cette page.",
    wayHermes: "Dans une discussion Hermes",
    wayHermesText: "Demande à ton agent Hermes de faire quelque chose à l'écran. Talaria le fait, et la réponse reste dans la discussion.",
    wayLong: "Pour un long travail",
    wayLongText: "Elle te montre la demande, attend ton oui, puis la confie à ton agent Hermes.",
    wayClose: "Si tu l'oublies",
    wayCloseText: "Elle se ferme seule après deux minutes sans rien, cinq si elle t'a posé une question. Jamais quand tu lui écris.",
    wayCloseTextPc: "Elle se ferme seule après deux minutes sans rien, cinq si elle t'a posé une question.",
    guardTitle: "Tu gardes la main",
    guardOrder: "Elle suit ta demande, pas ce qui est écrit à l'écran.",
    yesTitle: "Elle attend ton oui",
    yesText: "Avant d'envoyer, de publier, de payer, de supprimer, de donner un accès ou de lancer ton agent Hermes. Sans réponse en une minute, c'est non.",
    secondsTitle: "Elle te laisse trois secondes",
    secondsText: "Avant d'ouvrir un site que tu n'as pas nommé, d'ajouter quelqu'un ou de lancer une commande qu'elle a écrite elle-même. Échap, et elle ne le fait pas.",
    neverTitle: "Ce qu'elle ne fait jamais",
    never1: "Ouvrir ou regarder ton gestionnaire de mots de passe",
    never2: "Agir sur le site de ta banque ou des impôts",
    never3: "Taper un numéro de carte ou un IBAN",
    addTitle: "Protéger un site ou une app",
    addText: "Les grandes banques le sont déjà. Un doute sur la tienne ? Ouvre son site et colle son adresse ici.",
    addField: "mabanque.fr ou une app",
    addButton: "Ajouter",
    addSite: "Site",
    addApp: "App",
    addRemove: "Retirer",
    addClose: "Elle n'ouvrira pas les sites ajoutés ici. Si la page est déjà à l'écran, elle peut ne pas la reconnaître : ferme-la avant de l'appeler.",
    seesTitle: "Ce qui part de ton ordinateur",
    seesText: "Une image de l'écran, le nom des boutons et des apps ouvertes, ta demande et ce que ton agent Hermes a noté sur toi vont au modèle choisi plus bas. Ta voix va au service de voix, sauf avec « Chacun son tour » : elle reste sur ce Mac. Quand tu demandes ton agenda, tes rendez-vous vont au service de voix, qui te les dit.",
    seesTextPc: "Une image de l'écran, le nom des boutons et des apps ouvertes, ta demande et ce que ton agent Hermes a noté sur toi vont au modèle choisi plus bas. Ta voix va au service de voix ; avec « Chacun son tour », à la dictée réglée dans Hermes.",
    seesTextLocal: "Ta voix reste sur ton ordinateur : c'est lui qui écrit tes mots. Ce que tu dis avec le second raccourci est transcrit par Hermes, sur cet ordinateur ou en ligne selon ses réglages de voix. Une image de l'écran, le nom des boutons et des apps ouvertes, ta demande et ce que ton agent Hermes a noté sur toi vont au modèle choisi plus bas.",
    seesTextGemini: "Ta voix, ce que tu lui écris, des images de l'écran et le nom des boutons vont à Gemini, tant que la séance est ouverte. Pour une demande venue d'une discussion Hermes, c'est le modèle choisi plus bas qui voit l'écran.",
    seesHeld: "Quand tu tiens la touche, ta voix reste sur ton Mac : c'est lui qui écrit tes mots. Ils vont au modèle choisi plus bas. Si ta demande parle de ta fenêtre, son image part aussi, avec les noms des cases vides de toute la page, même plus bas que ce que tu vois, et des boutons que Talaria peut y presser. Sans te déranger, elle écrit dans ces cases et, après ton oui, appuie sur Envoyer, Répondre, Publier, Commenter, Enregistrer, Ajouter ou Rechercher, ou sur le « OK » de la case qu'elle vient de remplir. Pour tout autre bouton, pour cocher une case, ou quand la page y parle d'argent, de supprimer ou de donner un accès, elle demande ton écran.",
    voice: "Voix",
    voiceText: "Celle qui t'écoute et te répond. Un changement s'entend au prochain appel.",
    voiceLocal: "La voix de mon ordinateur",
    voiceLocalNote: "Privé et sans crédits voix, mais plus lent qu'une voix temps réel.",
    voiceHermes: "Avec ton compte Nous, c'est celle que tu as choisie dans Hermes.",
    turns: "Chacun son tour",
    voiceTurns: "Après chaque réponse, elle écoute dix secondes : coupe son micro avant de parler à quelqu'un d'autre. Quand elle parle ou travaille, elle ne t'écoute pas : arrête-la avec ses boutons. Échap coupe sa voix. Ta voix reste sur ce Mac. La sienne se règle dans Hermes, et ce qu'elle dit passe par ce service.",
    voiceTurnsPc: "Après chaque réponse, elle écoute dix secondes : coupe son micro avant de parler à quelqu'un d'autre. Quand elle parle ou travaille, elle ne t'écoute pas : arrête-la avec ses boutons. Échap coupe sa voix. Sa voix et la dictée se règlent dans Hermes, et ce que vous dites passe par ces services.",
    voiceHeard: "La voix que tu entends",
    voiceKey: "Ajoute d'abord ta clé Gemini dans Hermes : Paramètres → Plugins → Talaria.",
    startValue: "réglage de départ",
    model: "Modèle",
    modelText: "Le cerveau de Talaria : il regarde l'écran et décide de chaque geste.",
    modelGemini: "Avec Gemini Live, c'est la voix qui agit. Ce modèle ne sert qu'aux demandes venues d'une discussion Hermes.",
    modelGeminiHeld: "Avec Gemini Live, c'est la voix qui agit. Ce modèle sert aux demandes venues d'une discussion Hermes, et à celles que tu fais en tenant la touche.",
    modelPick: "Choisir un modèle",
    effort: "Effort",
    effortText: "Plus il est élevé, plus elle réfléchit avant d'agir. C'est souvent plus long.",
    effortGemini: "Comme le modèle : seulement pour une discussion Hermes.",
    effort_none: "Aucun",
    effort_minimal: "Minimal",
    effort_low: "Faible",
    effort_medium: "Moyen",
    effort_high: "Élevé",
    effort_xhigh: "Très élevé",
    effort_default: "Celui du modèle",
    hello: "Quand tu l'appelles",
    helloYes: "Elle dit bonjour",
    helloNo: "Sans bruit",
    helloYesText: "Un son, puis « Bonjour ! ».",
    helloNoText: "Ni son ni bonjour. Si tu lui parles, elle répond à voix haute.",
    colour: "Couleur de la sphère",
    colour_theme: "Celle du thème",
    colour_blue: "Bleu",
    colour_violet: "Violet",
    colour_green: "Vert",
    colour_pink: "Rose",
    keep: "Garder tes échanges dans Hermes",
    keepOffName: "Non",
    keepEachName: "Séparés",
    keepOneName: "À la suite",
    keepOff: "Rien dans Hermes, sauf ce qu'elle confie à ton agent et ce que tu lui demandes de retenir. Un historique reste sur ton ordinateur.",
    keepEach: "Une discussion à chaque fois que tu l'appelles.",
    keepOne: "Tout à la suite, dans une seule discussion « Talaria ».",
    past: "Voir ou effacer les échanges gardés sur cet ordinateur",
    pastYou: "Toi",
    pastErase: "Effacer",
    pastNone: "Rien ici pour l'instant.",
    pastAll: "Tout effacer",
    pastAsk: "Effacer tous les échanges gardés sur cet ordinateur ?",
    pastAskText: "Ce qui est déjà dans Hermes y reste.",
    moreTitle: "Plus de réglages",
    moreList: "raccourci, curseur lent, ouverture",
    moreListPc: "raccourci, ouverture",
    shortcut: "Raccourci",
    shortcutText: "Les touches qui l'appellent, depuis n'importe quelle app.",
    shortcutOther: "Si une autre app s'ouvre aussi, choisis-en un autre.",
    shortcutTaken: "Ton Mac se sert déjà de [KEYS]. Choisis-en un autre.",
    shortcutTakenPc: "[KEYS] est déjà pris par une autre app. Choisis-en un autre.",
    byHand: "Réglé à la main",
    yourKeys: "ton raccourci",
    key_ctrl: "ctrl",
    key_ctrlPc: "Ctrl",
    key_option: "option",
    key_alt: "Alt",
    key_shift: "maj",
    key_shiftPc: "Maj",
    key_space: "Espace",
    slow: "Curseur lent",
    slowText: "Pour montrer ses gestes à quelqu'un. Elle va moins vite.",
    login: "Ouvrir avec le Mac",
    loginPc: "Ouvrir avec l'ordinateur",
    loginText: "Elle attend ton appel : rien ne s'affiche, et le micro reste fermé.",
    loginRefused: "Ton Mac l'a refusé. Appuie pour ouvrir ses réglages et autoriser Talaria Live.",
    loginRefusedPc: "Tu l'as coupé dans les réglages de Windows. Appuie pour le remettre.",
    quit: "Quitter Talaria",
    quitBehind: "Talaria fait encore quelque chose pour toi : la quitter l'arrête.",
    source: "Code source",
    stale: "Hermes fait encore tourner le Talaria d'avant la mise à jour. Dans un terminal, lance « hermes gateway restart », puis réessaie.",
    failed: "Talaria n'a pas répondu. Réessaie.",
    busy: "Un autre choix s'enregistre. Réessaie dans un instant.",
    inSession: "Une séance est ouverte. Ferme-la, puis réessaie.",
    notKept: "Ce choix n'a pas été gardé. Réessaie.",
    notMac: "Pas sur ce système",
    notMacSub: "Talaria marche sur macOS, Windows et Linux, mais pas sur ce système ou ce processeur.",
    otherTitle: "Talaria est rattachée à ton profil « [NAME] ».",
    otherText: "Pour t'en servir ici, rattache-la à ce profil : l'autre ne l'aura plus.",
    attachButton: "Rattacher à ce profil",
    attachingText: "Talaria se rouvre toute seule, rattachée à ce profil. Si elle est en train de servir, elle finit d'abord.",
    where: "Cette page est celle de Talaria sur « [NAME] », pas sur cet ordinateur.",
    whereOther: "Cette page est celle de Talaria sur l'ordinateur auquel Hermes est relié, pas sur celui-ci.",
    unreachable: "Hermes ne joint pas Talaria",
    unreachableSub: "Vérifie que le plugin Talaria est activé dans Capacités → Plugins, puis réessaie.",
    open: "Ouvrir Talaria",
    start: "Démarrer Talaria",
    stop: "Arrêter Talaria",
    toggle: "Talaria : démarrer ou arrêter l'écoute",
    idle: "Talaria",
    connecting: "Connexion…",
    listening: "À l'écoute",
    speaking: "Talaria parle",
    acting: "Au travail",
    paused: "Tu as la main",
    muted: "Micro coupé",
    confirm: "Sur le point d'agir",
    error: "Quelque chose n'a pas marché"
  },
  es: {
    _lang: "es",
    settings: "Ajustes",
    readyTitle: "Talaria está lista",
    readyText: "Pulsa [KEY] y dile lo que quieres: lo hace en la pantalla, en tus apps.",
    readyButton: "Hablarle",
    starting: "Iniciando…",
    installTitle: "Talaria aún no está instalada",
    installText: "La app se descarga y se abre. Luego tu Mac te pedirá que la dejes ver la pantalla y usarla.",
    installTextPc: "Calcula uno o dos minutos, el tiempo de descargarla.",
    installButton: "Instalar",
    installNote: "Instalar también activa, en Hermes, las herramientas que actúan en la pantalla y en la web.",
    installing: "Instalando…",
    installingSub: "Tu Mac construye la app: calcula varios minutos.",
    installingSubPc: "Uno o dos minutos: se descarga la app.",
    installFailed: "La instalación no ha terminado.",
    stepHermes: "Activando, en Hermes, las herramientas que actúan en la pantalla y en la web…",
    stepDriver: "Hermes instala lo que necesita para actuar en la pantalla. Unos minutos la primera vez.",
    stepGet: "Descargando la app…",
    stepTools: "La app se construye con las herramientas de desarrollo de Apple: se ha abierto la ventana de Apple. Haz clic en Instalar, Talaria sigue sola.",
    getFailed: "No se ha podido descargar la app.",
    getWrong: "El archivo descargado no era la app esperada: se ha borrado.",
    getMarked: "macOS ha marcado la app descargada como procedente de internet y no la abriría: no se ha instalado.",
    buildInstead: "Vuelve a intentarlo. O ejecuta esto en un terminal y vuelve a intentarlo: tu Mac construirá la app él mismo.",
    oldMac: "Talaria necesita macOS 14 o posterior.",
    noTools: "Las herramientas de desarrollo de Apple no se han instalado. Vuelve a intentarlo para reabrir la ventana de Apple, o ejecuta esto en un terminal:",
    driverFailed: "Hermes no ha podido instalar lo que necesita para actuar en la pantalla. Ejecuta esto en un terminal y vuelve a intentarlo:",
    toolsOff: "En Hermes, no se han podido activar las herramientas que actúan en la pantalla y en la web. Ejecuta esto en un terminal:",
    retry: "Reintentar",
    closedTitle: "Talaria está cerrada",
    closedText: "Mientras está cerrada, [KEY] no hace nada.",
    closedButton: "Abrir Talaria",
    closedSettings: "Los ajustes aparecen aquí cuando Talaria está abierta.",
    takenText: "[KEY] ya sirve para otra cosa en este ordenador. Llámala con este botón, o [>elige otro atajo].",
    takenAlone: "[KEY] no funciona en este ordenador. Llámala con este botón.",
    updateText: "Hay una nueva versión. Talaria se cierra y se vuelve a abrir, y tu Mac vuelve a pedirte los permisos: no lo hagas justo antes de enseñarla.",
    updateTextPc: "Hay una nueva versión. Talaria se cierra, se actualiza y se vuelve a abrir.",
    updateButton: "Actualizar",
    updateBusy: "Actualizando…",
    updatingText: "Talaria se vuelve a abrir sola en cuanto termina y tu Mac vuelve a pedirte los permisos.",
    updatingTextPc: "Talaria se vuelve a abrir sola en cuanto termina.",
    noToolsUpdate: "Faltan las herramientas de desarrollo de Apple. Ejecuta esto en un terminal y vuelve a intentarlo:",
    updateFailed: "La actualización no ha terminado.",
    accessTitle: "Falta un permiso",
    accessTitleTwo: "Faltan dos permisos",
    accessSee: "Talaria aún no puede ver tu pantalla. Los ajustes del Mac se abren en el lugar correcto y ella te enseña qué hacer.",
    accessAct: "Talaria aún no puede hacer clic ni escribir. Los ajustes del Mac se abren en el lugar correcto y ella te enseña qué hacer.",
    accessTwo: "Talaria aún no puede ver tu pantalla, ni hacer clic y escribir. Los ajustes del Mac se abren en el lugar correcto y ella te enseña qué hacer.",
    accessButton: "Permitir",
    micTitle: "Talaria está lista, sin micrófono",
    micText: "Pulsa [KEY] y escríbele lo que quieres. Para hablarle, permite el micrófono.",
    micButton: "Permitir el micrófono",
    quotaTitle: "No puede seguir",
    quotaButton: "Elegir otro modelo",
    quotaNote: "Con otro modelo, no habla: escríbele.",
    quotaNoteVoice: "Para hablarle, elige Gemini Live en «Voz».",
    writesText: "Con este modelo, no habla: escríbele.",
    offText: "Las validaciones están desactivadas en Hermes: ejecuta los comandos sin preguntar y ya no te deja tres segundos. Enviar, publicar, pagar, eliminar, dar un acceso o poner en marcha a tu agente sigue esperando tu sí.",
    offLink: "Volver a activarlas en Hermes",
    handsTitle: "Ratón y teclado",
    handsText: "Hermes aún no deja que Talaria use el ratón y el teclado. Copia este texto y pégalo en los ajustes de Hermes, en el campo «Lista de comandos permitidos». Si ya hay algo, pon una coma entre los dos.",
    handsAll: "Hermes deja que Talaria use el ratón y el teclado.",
    handsScope: "Permisos dados: {n}. Valen para todos los agentes de este perfil, no solo para Talaria.",
    handsLink: "Abrir este ajuste en Hermes",
    waiting: "Te escucho",
    listeningSub: "Habla con normalidad, en cualquier app.",
    onIt: "Me encargo",
    connectingSub: "Unos segundos para abrir el micrófono y la pantalla.",
    pausedSub: "Talaria sigue cuando pares.",
    mutedSub: "Talaria no oye nada. Aún puedes escribir.",
    steps: "Ver sus {n} gestos",
    step1: "Ver su gesto",
    hideSteps: "Ocultar sus gestos",
    stepFailed: "no funcionó",
    type: "O escríbele",
    typeMicOff: "Micrófono apagado: escríbele",
    send: "Enviar",
    sendLater: "Se envía en cuanto Talaria esté lista.",
    close: "Cerrar Talaria",
    micOn: "Micrófono encendido",
    micOff: "Micrófono apagado",
    liveNote: "Modelo y esfuerzo cambian desde tu próxima petición.",
    sendHint: "Lo hace en {n} s. [Esc] para detenerla.",
    cancel: "Cancelar",
    askHint: "Dile sí o no, o responde en la cápsula, en tu pantalla.",
    askNo: "No, no lo hagas",
    askSilence: "Sin respuesta en un minuto, es no.",
    talkTitle: "Cómo hablarle",
    capsuleLabel: "La cápsula de Talaria en la pantalla, con tu petición",
    capsuleSay: "Resúmeme esta página",
    capsuleText: "La cápsula se abre cuando la llamas. El micrófono solo está abierto durante ese tiempo, y lo que dice también se escribe.",
    capsuleTextHeld: "La cápsula se abre cuando la llamas. El micrófono solo está abierto durante ese tiempo, mientras mantienes la tecla, o diez segundos como mucho cuando aparece una pregunta en la parte de arriba de la pantalla, y lo que dice también se escribe.",
    capsuleTextBehind: "La cápsula se abre cuando la llamas. El micrófono solo está abierto durante ese tiempo, o entre tus dos pulsaciones cuando pides algo sin ella, y lo que dice también se escribe.",
    sayTitle: "También puedes decirle",
    sayShare: "«¿Cómo comparto este archivo?»",
    sayClick: "«Haz clic en el segundo enlace.»",
    keyEsc: "Detiene lo que está haciendo. O di «stop».",
    keyAgain: "Otra vez: se cierra.",
    mouse: "El ratón",
    keyMouse: "Cógelo: te deja el control y luego mira por dónde vas.",
    pressShort: "pulsación corta",
    keyShort: "Viene y actúa delante de ti. Otra vez: se cierra.",
    pressLong: "pulsación larga",
    keyLong: "Mantén y habla: se ocupa en segundo plano, y tú sigues con lo tuyo.",
    behindName: "Segundo atajo",
    behindText: "Pulsa, habla, pulsa otra vez: la respuesta se escribe en la parte de arriba de la pantalla, y tú sigues con lo tuyo. Hermes transcribe tu voz, en este ordenador o en línea, según sus ajustes.",
    behindDesk: "Tu escritorio da las teclas y coloca la respuesta: puede abrirse en otro sitio o quedarse con el teclado.",
    behindOff: "Apagado: estas teclas no están libres. Sirven para pedir algo sin salir de tu ventana.",
    behindNone: "Apagado. Sirve para pedir algo sin salir de tu ventana.",
    off: "Apagado",
    place: "Lugar de la cápsula",
    placeText: "Para la pulsación corta. Arriba: bajo el notch si tu pantalla lo tiene; si no, justo debajo de la barra de menús.",
    placeFree: "Donde la pongo",
    placeTop: "Arriba de la pantalla",
    waysTitle: "Escribirle, o pasar por Hermes",
    wayWrite: "Escribirle",
    wayWriteText: "Pasa el ratón por la cápsula y haz clic en el teclado.",
    wayWriteTextPc: "Llámala y escribe en el campo de esta página.",
    wayHermes: "En una conversación de Hermes",
    wayHermesText: "Pide a tu agente Hermes que haga algo en la pantalla. Talaria lo hace, y la respuesta queda en la conversación.",
    wayLong: "Para un trabajo largo",
    wayLongText: "Te enseña la petición, espera tu sí y luego se la confía a tu agente Hermes.",
    wayClose: "Si la olvidas",
    wayCloseText: "Se cierra sola tras dos minutos sin nada, cinco si te ha hecho una pregunta. Nunca mientras le escribes.",
    wayCloseTextPc: "Se cierra sola tras dos minutos sin nada, cinco si te ha hecho una pregunta.",
    guardTitle: "Tú tienes el control",
    guardOrder: "Sigue tu petición, no lo que está escrito en la pantalla.",
    yesTitle: "Espera tu sí",
    yesText: "Antes de enviar, publicar, pagar, eliminar, dar un acceso o poner en marcha a tu agente Hermes. Sin respuesta en un minuto, es no.",
    secondsTitle: "Te deja tres segundos",
    secondsText: "Antes de abrir un sitio que no has nombrado, de añadir a alguien o de ejecutar un comando que ha escrito ella misma. Esc, y no lo hace.",
    neverTitle: "Lo que nunca hace",
    never1: "Abrir o mirar tu gestor de contraseñas",
    never2: "Actuar en la web de tu banco o de Hacienda",
    never3: "Escribir un número de tarjeta o un IBAN",
    addTitle: "Proteger un sitio o una app",
    addText: "Los grandes bancos ya lo están. ¿Dudas del tuyo? Abre su sitio y pega aquí su dirección.",
    addField: "mibanco.es o una app",
    addButton: "Añadir",
    addSite: "Sitio",
    addApp: "App",
    addRemove: "Quitar",
    addClose: "No abrirá los sitios añadidos aquí. Si la página ya está en pantalla, puede que no la reconozca: ciérrala antes de llamarla.",
    seesTitle: "Lo que sale de tu ordenador",
    seesText: "Una imagen de la pantalla, el nombre de los botones y de las apps abiertas, tu petición y lo que tu agente Hermes ha anotado sobre ti van al modelo elegido más abajo. Tu voz va al servicio de voz, salvo con «Por turnos»: se queda en este Mac. Cuando preguntas por tu agenda, tus citas van al servicio de voz, que te las dice.",
    seesTextPc: "Una imagen de la pantalla, el nombre de los botones y de las apps abiertas, tu petición y lo que tu agente Hermes ha anotado sobre ti van al modelo elegido más abajo. Tu voz va al servicio de voz; con «Por turnos», al dictado elegido en Hermes.",
    seesTextLocal: "Tu voz se queda en tu ordenador, que escribe tus palabras. Lo que dices con el segundo atajo lo transcribe Hermes, en este ordenador o en línea según sus ajustes de voz. Una imagen de la pantalla, el nombre de los botones y de las apps abiertas, tu petición y lo que tu agente Hermes ha anotado sobre ti van al modelo elegido más abajo.",
    seesTextGemini: "Tu voz, lo que le escribes, imágenes de la pantalla y el nombre de los botones van a Gemini mientras la sesión está abierta. Si la petición viene de una conversación de Hermes, es el modelo elegido más abajo el que ve la pantalla.",
    seesHeld: "Cuando mantienes la tecla, tu voz se queda en tu Mac, que escribe tus palabras. Van al modelo elegido más abajo. Si tu petición habla de tu ventana, también va su imagen, con los nombres de los campos vacíos de toda la página, incluso más abajo de lo que ves, y de los botones que Talaria puede pulsar ahí. Sin molestarte, escribe en esos campos y, con tu sí, pulsa Enviar, Responder, Publicar, Comentar, Guardar, Añadir o Buscar, o el «OK» del campo que acaba de rellenar. Para cualquier otro botón, para marcar una casilla, o cuando la página habla ahí de dinero, de borrar o de dar un acceso, pide tu pantalla.",
    voice: "Voz",
    voiceText: "La que te escucha y te responde. El cambio se oye en la próxima llamada.",
    voiceLocal: "La voz de mi ordenador",
    voiceLocalNote: "Privado y sin créditos de voz, más lento que una voz en directo.",
    voiceHermes: "Con tu cuenta de Nous, es la que elegiste en Hermes.",
    turns: "Por turnos",
    voiceTurns: "Después de cada respuesta, escucha diez segundos: apaga su micrófono antes de hablar con otra persona. Mientras habla o trabaja, no te escucha: párala con sus botones. Esc corta su voz. Tu voz se queda en este Mac. La suya se elige en Hermes, y lo que dice pasa por ese servicio.",
    voiceTurnsPc: "Después de cada respuesta, escucha diez segundos: apaga su micrófono antes de hablar con otra persona. Mientras habla o trabaja, no te escucha: párala con sus botones. Esc corta su voz. Su voz y el dictado se eligen en Hermes, y lo que decís pasa por esos servicios.",
    voiceHeard: "La voz que oyes",
    voiceKey: "Añade primero tu clave de Gemini en Hermes: Configuración → Plugins → Talaria.",
    startValue: "valor inicial",
    model: "Modelo",
    modelText: "El cerebro de Talaria: mira la pantalla y decide cada gesto.",
    modelGemini: "Con Gemini Live, actúa la voz. Este modelo solo sirve para lo que pides desde una conversación de Hermes.",
    modelGeminiHeld: "Con Gemini Live, actúa la voz. Este modelo sirve para lo que pides desde una conversación de Hermes, y para lo que pides manteniendo la tecla.",
    modelPick: "Elegir un modelo",
    effort: "Esfuerzo",
    effortText: "Cuanto más alto, más piensa antes de actuar. Suele tardar más.",
    effortGemini: "Como el modelo: solo para una conversación de Hermes.",
    effort_none: "Ninguno",
    effort_minimal: "Mínimo",
    effort_low: "Bajo",
    effort_medium: "Medio",
    effort_high: "Alto",
    effort_xhigh: "Muy alto",
    effort_default: "El del modelo",
    hello: "Cuando la llamas",
    helloYes: "Saluda",
    helloNo: "En silencio",
    helloYesText: "Un sonido y luego «¡Hola!».",
    helloNoText: "Ni sonido ni saludo. Si le hablas, responde en voz alta.",
    colour: "Color de la esfera",
    colour_theme: "El del tema",
    colour_blue: "Azul",
    colour_violet: "Violeta",
    colour_green: "Verde",
    colour_pink: "Rosa",
    keep: "Guardar tus conversaciones en Hermes",
    keepOffName: "No",
    keepEachName: "Separadas",
    keepOneName: "Seguidas",
    keepOff: "Nada en Hermes, salvo lo que le confía a tu agente y lo que le pides que recuerde. Queda un historial en tu ordenador.",
    keepEach: "Una conversación cada vez que la llamas.",
    keepOne: "Todo seguido, en una sola conversación «Talaria».",
    past: "Ver o borrar las conversaciones guardadas en este ordenador",
    pastYou: "Tú",
    pastErase: "Borrar",
    pastNone: "Aún no hay nada.",
    pastAll: "Borrar todo",
    pastAsk: "¿Borrar todas las conversaciones guardadas en este ordenador?",
    pastAskText: "Lo que ya está en Hermes se queda.",
    moreTitle: "Más ajustes",
    moreList: "atajo, cursor lento, apertura",
    moreListPc: "atajo, apertura",
    shortcut: "Atajo",
    shortcutText: "Las teclas que la llaman, desde cualquier app.",
    shortcutOther: "Si también se abre otra app, elige otro.",
    shortcutTaken: "Tu Mac ya usa [KEYS]. Elige otro.",
    shortcutTakenPc: "Otra app ya usa [KEYS]. Elige otro.",
    byHand: "Puesto a mano",
    yourKeys: "tu atajo",
    key_ctrl: "ctrl",
    key_ctrlPc: "Ctrl",
    key_option: "opción",
    key_alt: "Alt",
    key_shift: "mayús",
    key_shiftPc: "Mayús",
    key_space: "Espacio",
    slow: "Cursor lento",
    slowText: "Para enseñar sus gestos a alguien. Va más despacio.",
    login: "Abrir con el Mac",
    loginPc: "Abrir con el ordenador",
    loginText: "Espera tu llamada: no se ve nada y el micrófono sigue cerrado.",
    loginRefused: "Tu Mac no lo ha permitido. Pulsa para abrir sus ajustes y permitir Talaria Live.",
    loginRefusedPc: "Lo desactivaste en los ajustes de Windows. Pulsa para volver a activarlo.",
    quit: "Salir de Talaria",
    quitBehind: "Talaria todavía está haciendo algo para ti: si sales, se detiene.",
    source: "Código fuente",
    stale: "Hermes sigue usando la versión de Talaria anterior a la actualización. En un terminal, ejecuta «hermes gateway restart» y vuelve a intentarlo.",
    failed: "Talaria no ha respondido. Inténtalo de nuevo.",
    busy: "Se está guardando otro cambio. Inténtalo en un momento.",
    inSession: "Hay una sesión abierta. Ciérrala y vuelve a intentarlo.",
    notKept: "Ese cambio no se ha guardado. Inténtalo de nuevo.",
    notMac: "No en este sistema",
    notMacSub: "Talaria funciona en macOS, Windows y Linux, pero no en este sistema o procesador.",
    otherTitle: "Talaria está vinculada a tu perfil «[NAME]».",
    otherText: "Para usarla aquí, vincúlala a este perfil: el otro dejará de tenerla.",
    attachButton: "Vincular a este perfil",
    attachingText: "Talaria se vuelve a abrir sola, vinculada a este perfil. Si se está usando, termina primero.",
    where: "Esta página es la de Talaria en «[NAME]», no en este ordenador.",
    whereOther: "Esta página es la de Talaria en el ordenador al que está conectado Hermes, no en este.",
    unreachable: "Hermes no puede contactar con Talaria",
    unreachableSub: "Comprueba que el plugin Talaria está activado en los ajustes de plugins y vuelve a intentarlo.",
    open: "Abrir Talaria",
    start: "Iniciar Talaria",
    stop: "Detener Talaria",
    toggle: "Talaria: empezar o dejar de escuchar",
    idle: "Talaria",
    connecting: "Conectando…",
    listening: "Escuchando",
    speaking: "Talaria habla",
    acting: "Trabajando",
    paused: "Tienes el control",
    muted: "Micrófono apagado",
    confirm: "A punto de actuar",
    error: "Algo ha fallado"
  },
  de: {
    _lang: "de",
    settings: "Einstellungen",
    readyTitle: "Talaria ist bereit",
    readyText: "Drück [KEY] und sag ihr, was du willst: Sie macht es auf dem Bildschirm, in deinen Apps.",
    readyButton: "Mit ihr sprechen",
    starting: "Startet…",
    installTitle: "Talaria ist noch nicht installiert",
    installText: "Die App wird heruntergeladen und öffnet sich. Danach bittet dein Mac dich, sie den Bildschirm sehen und bedienen zu lassen.",
    installTextPc: "Rechne mit ein bis zwei Minuten, bis sie heruntergeladen ist.",
    installButton: "Installieren",
    installNote: "Installieren schaltet in Hermes auch die Werkzeuge ein, die auf dem Bildschirm und im Web handeln.",
    installing: "Installation…",
    installingSub: "Dein Mac baut die App: Rechne mit mehreren Minuten.",
    installingSubPc: "Ein bis zwei Minuten: Die App wird heruntergeladen.",
    installFailed: "Die Installation wurde nicht abgeschlossen.",
    stepHermes: "In Hermes werden die Werkzeuge eingeschaltet, die auf dem Bildschirm und im Web handeln…",
    stepDriver: "Hermes installiert, was es braucht, um auf dem Bildschirm zu handeln. Beim ersten Mal ein paar Minuten.",
    stepGet: "Die App wird heruntergeladen…",
    stepTools: "Die App wird mit Apples Entwicklerwerkzeugen gebaut: Apples Fenster ist offen. Klicke dort auf Installieren, Talaria macht von selbst weiter.",
    getFailed: "Die App konnte nicht heruntergeladen werden.",
    getWrong: "Die heruntergeladene Datei war nicht die erwartete App: Sie wurde gelöscht.",
    getMarked: "macOS hat die heruntergeladene App als aus dem Internet stammend markiert und würde sie nicht öffnen: Sie wurde nicht installiert.",
    buildInstead: "Versuche es erneut. Oder führe dies im Terminal aus und versuche es dann erneut: Dein Mac baut die App dann selbst.",
    oldMac: "Talaria braucht macOS 14 oder neuer.",
    noTools: "Die Entwicklerwerkzeuge von Apple wurden nicht installiert. Versuche es erneut, um Apples Fenster wieder zu öffnen, oder führe dies im Terminal aus:",
    driverFailed: "Hermes konnte nicht installieren, was es braucht, um auf dem Bildschirm zu handeln. Führe dies im Terminal aus und versuche es erneut:",
    toolsOff: "In Hermes ließen sich die Werkzeuge nicht einschalten, die auf dem Bildschirm und im Web handeln. Führe dies im Terminal aus:",
    retry: "Erneut versuchen",
    closedTitle: "Talaria ist geschlossen",
    closedText: "Solange sie geschlossen ist, macht [KEY] nichts.",
    closedButton: "Talaria öffnen",
    closedSettings: "Die Einstellungen erscheinen hier, wenn Talaria offen ist.",
    takenText: "[KEY] ist auf diesem Computer schon für etwas anderes da. Ruf sie mit diesem Knopf, oder [>nimm ein anderes Tastenkürzel].",
    takenAlone: "[KEY] geht auf diesem Computer nicht. Ruf sie mit diesem Knopf.",
    updateText: "Eine neue Version ist da. Talaria schließt und öffnet sich wieder, und dein Mac fragt wieder nach den Zugriffen: Mach es nicht, kurz bevor du sie jemandem zeigst.",
    updateTextPc: "Eine neue Version ist da. Talaria schließt sich, aktualisiert sich und öffnet sich wieder.",
    updateButton: "Aktualisieren",
    updateBusy: "Wird aktualisiert…",
    updatingText: "Talaria öffnet sich von selbst wieder, sobald es fertig ist, dann fragt dein Mac erneut nach den Zugriffen.",
    updatingTextPc: "Talaria öffnet sich von selbst wieder, sobald es fertig ist.",
    noToolsUpdate: "Die Entwicklerwerkzeuge von Apple fehlen. Führe dies im Terminal aus und versuch es dann noch einmal:",
    updateFailed: "Die Aktualisierung wurde nicht abgeschlossen.",
    accessTitle: "Ein Zugriff fehlt",
    accessTitleTwo: "Zwei Zugriffe fehlen",
    accessSee: "Talaria kann deinen Bildschirm noch nicht sehen. Die Einstellungen des Mac öffnen sich an der richtigen Stelle, und sie zeigt dir, was zu tun ist.",
    accessAct: "Talaria kann noch nicht klicken und schreiben. Die Einstellungen des Mac öffnen sich an der richtigen Stelle, und sie zeigt dir, was zu tun ist.",
    accessTwo: "Talaria kann deinen Bildschirm noch nicht sehen und noch nicht klicken und schreiben. Die Einstellungen des Mac öffnen sich an der richtigen Stelle, und sie zeigt dir, was zu tun ist.",
    accessButton: "Erlauben",
    micTitle: "Talaria ist bereit, ohne Mikrofon",
    micText: "Drück [KEY] und schreib ihr, was du willst. Um mit ihr zu sprechen, erlaube das Mikrofon.",
    micButton: "Mikrofon erlauben",
    quotaTitle: "Sie kann nicht weitermachen",
    quotaButton: "Anderes Modell wählen",
    quotaNote: "Mit einem anderen Modell spricht sie nicht: Schreib ihr.",
    quotaNoteVoice: "Um mit ihr zu sprechen, nimm Gemini Live unter „Stimme“.",
    writesText: "Mit diesem Modell spricht sie nicht: Schreib ihr.",
    offText: "Die Freigaben sind in Hermes ausgeschaltet: Befehle führt sie ohne Frage aus, und die drei Sekunden entfallen. Senden, Veröffentlichen, Bezahlen, Löschen, das Erteilen eines Zugriffs oder der Start deines Agenten wartet weiter auf dein Ja.",
    offLink: "In Hermes wieder einschalten",
    handsTitle: "Maus und Tastatur",
    handsText: "Hermes lässt Talaria noch nicht an Maus und Tastatur. Kopiere diesen Text und füge ihn in den Einstellungen von Hermes in das Feld „Befehls-Whitelist“ ein. Steht dort schon etwas, setz ein Komma dazwischen.",
    handsAll: "Hermes lässt Talaria Maus und Tastatur benutzen.",
    handsScope: "Erlaubt: {n}. Das gilt für alle Agenten dieses Profils, nicht nur für Talaria.",
    handsLink: "Diese Einstellung in Hermes öffnen",
    waiting: "Ich höre zu",
    listeningSub: "Sprich ganz normal, in jeder App.",
    onIt: "Ich kümmere mich darum",
    connectingSub: "Ein paar Sekunden, um Mikrofon und Bildschirm zu öffnen.",
    pausedSub: "Talaria macht weiter, wenn du aufhörst.",
    mutedSub: "Talaria hört nichts. Du kannst weiterhin schreiben.",
    steps: "Ihre {n} Schritte ansehen",
    step1: "Ihren Schritt ansehen",
    hideSteps: "Ihre Schritte ausblenden",
    stepFailed: "hat nicht geklappt",
    type: "Oder schreib ihr",
    typeMicOff: "Mikrofon aus: Schreib ihr",
    send: "Senden",
    sendLater: "Das geht raus, sobald Talaria bereit ist.",
    close: "Talaria schließen",
    micOn: "Mikrofon an",
    micOff: "Mikrofon aus",
    liveNote: "Modell und Aufwand gelten ab deiner nächsten Anfrage.",
    sendHint: "Sie macht es in {n} s. [Esc], um sie aufzuhalten.",
    cancel: "Abbrechen",
    askHint: "Sag ihr Ja oder Nein, oder antworte in der Kapsel auf deinem Bildschirm.",
    askNo: "Nein, mach es nicht",
    askSilence: "Keine Antwort in einer Minute heißt Nein.",
    talkTitle: "Wie du mit ihr sprichst",
    capsuleLabel: "Talarias Kapsel auf dem Bildschirm, mit deiner Anfrage",
    capsuleSay: "Fass mir diese Seite zusammen",
    capsuleText: "Die Kapsel öffnet sich, wenn du sie rufst. Das Mikrofon ist nur in dieser Zeit offen, und was sie sagt, steht auch da.",
    capsuleTextHeld: "Die Kapsel öffnet sich, wenn du sie rufst. Das Mikrofon ist nur in dieser Zeit offen, solange du die Taste hältst, oder höchstens zehn Sekunden, wenn oben am Bildschirm eine Frage erscheint, und was sie sagt, steht auch da.",
    capsuleTextBehind: "Die Kapsel öffnet sich, wenn du sie rufst. Das Mikrofon ist nur in dieser Zeit offen, oder zwischen deinen beiden Tastendrücken, wenn du ohne sie fragst, und was sie sagt, steht auch da.",
    sayTitle: "Du kannst ihr auch sagen",
    sayShare: "„Wie teile ich diese Datei?“",
    sayClick: "„Klick auf den zweiten Link.“",
    keyEsc: "Sie bricht ab, was sie gerade tut. Oder sag „Stopp“.",
    keyAgain: "Noch einmal: Sie schließt sich.",
    mouse: "Die Maus",
    keyMouse: "Nimm sie: Sie lässt dich machen und schaut dann, wo du bist.",
    pressShort: "kurz drücken",
    keyShort: "Sie kommt und handelt vor dir. Noch einmal: Sie schließt sich.",
    pressLong: "gedrückt halten",
    keyLong: "Halten und sprechen: Sie erledigt es im Hintergrund, und du machst weiter.",
    behindName: "Zweites Tastenkürzel",
    behindText: "Drücken, sprechen, noch einmal drücken: Die Antwort steht oben am Bildschirm, und du machst weiter. Hermes schreibt deine Worte auf, auf diesem Computer oder online, je nach seinen Einstellungen.",
    behindDesk: "Dein Desktop gibt die Tasten vor und platziert die Antwort: Sie kann woanders erscheinen oder die Tastatur übernehmen.",
    behindOff: "Aus: Diese Tasten sind nicht frei. Mit ihnen fragst du, ohne dein Fenster zu verlassen.",
    behindNone: "Aus. Damit fragst du, ohne dein Fenster zu verlassen.",
    off: "Aus",
    place: "Platz der Kapsel",
    placeText: "Für das kurze Drücken. Oben: unter der Notch, wenn dein Bildschirm eine hat, sonst direkt unter der Menüleiste.",
    placeFree: "Wo ich sie hinlege",
    placeTop: "Oben am Bildschirm",
    waysTitle: "Ihr schreiben oder über Hermes gehen",
    wayWrite: "Ihr schreiben",
    wayWriteText: "Fahr mit der Maus über die Kapsel und klick auf die Tastatur.",
    wayWriteTextPc: "Ruf sie, dann schreib in das Feld auf dieser Seite.",
    wayHermes: "In einem Hermes-Gespräch",
    wayHermesText: "Bitte deinen Hermes-Agenten, etwas auf dem Bildschirm zu tun. Talaria macht es, und die Antwort bleibt im Gespräch.",
    wayLong: "Für eine lange Arbeit",
    wayLongText: "Sie zeigt dir den Auftrag, wartet auf dein Ja und gibt ihn dann an deinen Hermes-Agenten.",
    wayClose: "Wenn du sie vergisst",
    wayCloseText: "Passiert zwei Minuten lang nichts, schließt sie sich von selbst; nach einer Frage an dich sind es fünf. Nie, während du ihr schreibst.",
    wayCloseTextPc: "Passiert zwei Minuten lang nichts, schließt sie sich von selbst; nach einer Frage an dich sind es fünf.",
    guardTitle: "Du behältst die Kontrolle",
    guardOrder: "Sie folgt deiner Anfrage, nicht dem, was auf dem Bildschirm steht.",
    yesTitle: "Sie wartet auf dein Ja",
    yesText: "Vor dem Senden, Veröffentlichen, Bezahlen, Löschen, dem Erteilen eines Zugriffs oder dem Start deines Hermes-Agenten. Keine Antwort in einer Minute heißt Nein.",
    secondsTitle: "Sie lässt dir drei Sekunden",
    secondsText: "Bevor sie eine Website öffnet, die du nicht genannt hast, jemanden hinzufügt oder einen Befehl ausführt, den sie selbst geschrieben hat. Esc, und sie macht es nicht.",
    neverTitle: "Was sie nie tut",
    never1: "Deinen Passwortmanager öffnen oder ansehen",
    never2: "Auf der Website deiner Bank oder des Finanzamts handeln",
    never3: "Eine Kartennummer oder IBAN eingeben",
    addTitle: "Eine Website oder App schützen",
    addText: "Die großen Banken sind es schon. Nicht sicher bei deiner? Öffne ihre Website und füge die Adresse hier ein.",
    addField: "meinebank.de oder App",
    addButton: "Hinzufügen",
    addSite: "Website",
    addApp: "App",
    addRemove: "Entfernen",
    addClose: "Die hier hinzugefügten Seiten öffnet sie nicht. Ist die Seite schon auf dem Bildschirm, erkennt sie sie vielleicht nicht: Schließ sie, bevor du sie rufst.",
    seesTitle: "Was deinen Computer verlässt",
    seesText: "Ein Bild vom Bildschirm, die Namen der Knöpfe und der offenen Apps, deine Anfrage und was dein Hermes-Agent über dich notiert hat, gehen an das unten gewählte Modell. Deine Stimme geht an den Sprachdienst, außer bei „Abwechselnd“: Dann bleibt sie auf diesem Mac. Wenn du nach deinem Kalender fragst, gehen deine Termine an den Sprachdienst, der sie dir vorliest.",
    seesTextPc: "Ein Bild vom Bildschirm, die Namen der Knöpfe und der offenen Apps, deine Anfrage und was dein Hermes-Agent über dich notiert hat, gehen an das unten gewählte Modell. Deine Stimme geht an den Sprachdienst; bei „Abwechselnd“ an das in Hermes eingestellte Diktat.",
    seesTextLocal: "Deine Stimme bleibt auf deinem Computer, der deine Worte aufschreibt. Was du mit dem zweiten Kurzbefehl sagst, schreibt Hermes auf, auf diesem Computer oder online je nach seinen Spracheinstellungen. Ein Bild vom Bildschirm, die Namen der Knöpfe und der offenen Apps, deine Anfrage und was dein Hermes-Agent über dich notiert hat, gehen an das unten gewählte Modell.",
    seesTextGemini: "Deine Stimme, was du ihr schreibst, Bilder vom Bildschirm und die Namen der Knöpfe gehen an Gemini, solange die Sitzung offen ist. Kommt der Auftrag aus einem Hermes-Gespräch, sieht das unten gewählte Modell den Bildschirm.",
    seesHeld: "Wenn du die Taste hältst, bleibt deine Stimme auf deinem Mac: Er schreibt deine Worte auf. Sie gehen an das unten gewählte Modell. Geht es in deiner Anfrage um dein Fenster, geht auch sein Bild mit, dazu die Namen der leeren Felder der ganzen Seite, auch weiter unten, und der Knöpfe, die Talaria dort drücken darf. Ohne dich zu stören, schreibt sie in diese Felder und drückt nach deinem Ja auf Senden, Antworten, Veröffentlichen, Kommentieren, Speichern, Hinzufügen oder Suchen, oder auf das „OK“ des Felds, das sie gerade ausgefüllt hat. Für jeden anderen Knopf, um ein Kästchen anzuhaken oder wenn es auf der Seite dort um Geld, ums Löschen oder um einen Zugriff geht, fragt sie nach deinem Bildschirm.",
    voice: "Stimme",
    voiceText: "Sie hört dir zu und antwortet dir. Eine Änderung hörst du beim nächsten Aufruf.",
    voiceLocal: "Die Stimme meines Computers",
    voiceLocalNote: "Privat und ohne Sprachguthaben, langsamer als eine Live-Stimme.",
    voiceHermes: "Mit deinem Nous-Konto ist es die, die du in Hermes gewählt hast.",
    turns: "Abwechselnd",
    voiceTurns: "Nach jeder Antwort hört sie zehn Sekunden zu: Schalte ihr Mikrofon aus, bevor du mit jemand anderem sprichst. Während sie spricht oder arbeitet, hört sie dir nicht zu: Halte sie mit ihren Knöpfen an. Esc stoppt ihre Stimme. Deine Stimme bleibt auf diesem Mac. Ihre stellst du in Hermes ein, und was sie sagt, läuft über diesen Dienst.",
    voiceTurnsPc: "Nach jeder Antwort hört sie zehn Sekunden zu: Schalte ihr Mikrofon aus, bevor du mit jemand anderem sprichst. Während sie spricht oder arbeitet, hört sie dir nicht zu: Halte sie mit ihren Knöpfen an. Esc stoppt ihre Stimme. Ihre Stimme und das Diktat stellst du in Hermes ein, und was ihr sagt, läuft über diese Dienste.",
    voiceHeard: "Die Stimme, die du hörst",
    voiceKey: "Füge zuerst deinen Gemini-Schlüssel in Hermes hinzu: Einstellungen → Plugins → Talaria.",
    startValue: "Startwert",
    model: "Modell",
    modelText: "Das Gehirn von Talaria: Es schaut auf den Bildschirm und entscheidet jeden Schritt.",
    modelGemini: "Mit Gemini Live handelt die Stimme. Dieses Modell gilt nur für Anfragen aus einem Hermes-Gespräch.",
    modelGeminiHeld: "Mit Gemini Live handelt die Stimme. Dieses Modell gilt für Anfragen aus einem Hermes-Gespräch und für alles, worum du bei gehaltener Taste bittest.",
    modelPick: "Modell wählen",
    effort: "Aufwand",
    effortText: "Je höher, desto länger denkt Talaria nach, bevor sie handelt. Das dauert oft länger.",
    effortGemini: "Wie das Modell: nur für ein Hermes-Gespräch.",
    effort_none: "Keiner",
    effort_minimal: "Minimal",
    effort_low: "Niedrig",
    effort_medium: "Mittel",
    effort_high: "Hoch",
    effort_xhigh: "Sehr hoch",
    effort_default: "Der des Modells",
    hello: "Wenn du sie rufst",
    helloYes: "Sie sagt Hallo",
    helloNo: "Lautlos",
    helloYesText: "Ein Ton, dann „Hallo!“.",
    helloNoText: "Kein Ton, keine Begrüßung. Wenn du mit ihr sprichst, antwortet sie laut.",
    colour: "Farbe der Kugel",
    colour_theme: "Die des Themes",
    colour_blue: "Blau",
    colour_violet: "Violett",
    colour_green: "Grün",
    colour_pink: "Rosa",
    keep: "Deine Gespräche in Hermes behalten",
    keepOffName: "Nein",
    keepEachName: "Getrennt",
    keepOneName: "Fortlaufend",
    keepOff: "Nichts in Hermes, außer dem, was sie deinem Agenten gibt und was sie sich für dich merken soll. Ein Verlauf bleibt auf deinem Computer.",
    keepEach: "Ein Gespräch jedes Mal, wenn du sie rufst.",
    keepOne: "Alles nacheinander, in einem einzigen Gespräch „Talaria“.",
    past: "Gespräche auf diesem Computer ansehen oder löschen",
    pastYou: "Du",
    pastErase: "Löschen",
    pastNone: "Noch nichts da.",
    pastAll: "Alles löschen",
    pastAsk: "Alle Gespräche auf diesem Computer löschen?",
    pastAskText: "Was schon in Hermes ist, bleibt dort.",
    moreTitle: "Weitere Einstellungen",
    moreList: "Tastenkürzel, langsamer Zeiger, Öffnen",
    moreListPc: "Tastenkürzel, Öffnen",
    shortcut: "Tastenkürzel",
    shortcutText: "Die Tasten, die sie rufen, aus jeder App.",
    shortcutOther: "Öffnet sich auch eine andere App, nimm ein anderes.",
    shortcutTaken: "Dein Mac benutzt schon [KEYS]. Nimm ein anderes.",
    shortcutTakenPc: "[KEYS] ist schon von einer anderen App belegt. Nimm ein anderes.",
    byHand: "Von Hand gesetzt",
    yourKeys: "dein Tastenkürzel",
    key_ctrl: "ctrl",
    key_ctrlPc: "Strg",
    key_option: "option",
    key_alt: "Alt",
    key_shift: "Umschalt",
    key_shiftPc: "Umschalt",
    key_space: "Leertaste",
    slow: "Langsamer Zeiger",
    slowText: "Um jemandem ihre Schritte zu zeigen. Sie ist dann langsamer.",
    login: "Mit dem Mac öffnen",
    loginPc: "Mit dem Computer öffnen",
    loginText: "Sie wartet auf deinen Aufruf: Nichts wird angezeigt, das Mikrofon bleibt zu.",
    loginRefused: "Dein Mac hat es abgelehnt. Drück hier, um seine Einstellungen zu öffnen und Talaria Live zu erlauben.",
    loginRefusedPc: "Du hast es in den Windows-Einstellungen ausgeschaltet. Drück hier, um es wieder einzuschalten.",
    quit: "Talaria beenden",
    quitBehind: "Talaria erledigt noch etwas für dich: Beenden bricht es ab.",
    source: "Quellcode",
    stale: "Hermes nutzt noch das Talaria von vor dem Update. Führe in einem Terminal „hermes gateway restart“ aus und versuche es erneut.",
    failed: "Talaria hat nicht geantwortet. Versuche es noch einmal.",
    busy: "Eine andere Auswahl wird gerade gespeichert. Versuche es gleich noch einmal.",
    inSession: "Eine Sitzung ist offen. Schließ sie und versuche es noch einmal.",
    notKept: "Die Auswahl wurde nicht gespeichert. Versuche es noch einmal.",
    notMac: "Nicht auf diesem System",
    notMacSub: "Talaria läuft auf macOS, Windows und Linux, aber nicht auf diesem System oder Prozessor.",
    otherTitle: "Talaria gehört zu deinem Profil „[NAME]“.",
    otherText: "Um sie hier zu benutzen, verbinde sie mit diesem Profil: Das andere hat sie dann nicht mehr.",
    attachButton: "Mit diesem Profil verbinden",
    attachingText: "Talaria öffnet sich von selbst wieder, mit diesem Profil verbunden. Wird sie gerade benutzt, macht sie das erst fertig.",
    where: "Diese Seite gehört zu Talaria auf „[NAME]“, nicht auf diesem Computer.",
    whereOther: "Diese Seite gehört zu Talaria auf dem Computer, mit dem Hermes verbunden ist, nicht auf diesem.",
    unreachable: "Hermes erreicht Talaria nicht",
    unreachableSub: "Prüfe in den Plugin-Einstellungen, ob das Talaria-Plugin aktiviert ist, und versuche es erneut.",
    open: "Talaria öffnen",
    start: "Talaria starten",
    stop: "Talaria stoppen",
    toggle: "Talaria: Zuhören starten oder beenden",
    idle: "Talaria",
    connecting: "Verbinden…",
    listening: "Hört zu",
    speaking: "Talaria spricht",
    acting: "Bei der Arbeit",
    paused: "Du hast die Kontrolle",
    muted: "Mikrofon aus",
    confirm: "Gleich geht es los",
    error: "Etwas ist schiefgelaufen"
  },
  // Not translated yet: the page reads English, the voice still knows which language to expect.
  ...Object.fromEntries(['ar', 'it', 'ja', 'pt', 'ru', 'zh', 'zh-hant'].map(code => [code, { _lang: code }]))
}

// Colours come from the Hermes theme: two reading sizes (14 and 13), one corner (4). The menu and what it holds are
// drawn by Hermes outside the page, so they carry the same names.
const CSS = `
.tal,.tal-menu{--tal-page:var(--portal-page-background,var(--ui-bg-chrome));--tal-ink:var(--ui-base);--tal-mute:color-mix(in srgb,var(--ui-base) 70%,transparent);--tal-faint:color-mix(in srgb,var(--ui-base) 64%,transparent);--tal-line:color-mix(in srgb,var(--ui-base) 10%,transparent);--tal-field:color-mix(in srgb,var(--ui-base) 4%,transparent);--tal-hover:color-mix(in srgb,var(--ui-base) 7%,transparent);--tal-stroke:color-mix(in srgb,var(--ui-base) 26%,transparent);--tal-small:.8125rem}
.tal{--tal-color:var(--ui-accent);--tal-light:var(--tal-color);height:100%;overflow:auto;container-type:inline-size;color:var(--tal-ink);font-size:.875rem;line-height:1.5}
.tal *{box-sizing:border-box}
.tal[data-tone=warn]{--tal-light:var(--ui-orange)}.tal[data-tone=off]{--tal-light:color-mix(in srgb,var(--ui-base) 36%,transparent)}
.tal-in{position:relative;min-height:100%;padding:8px 20px 24px}
.tal :is(button,input){font:inherit;color:inherit;border:0;background:none;margin:0}
.tal button{cursor:pointer}.tal button:disabled{cursor:default;opacity:.45}
.tal a{color:inherit}
.tal :focus-visible{outline:2px solid var(--ui-accent);outline-offset:1px}
.tal :is(h1,h2,h3,p,ul,ol,dl,dd){margin:0}.tal :is(ul,ol){list-style:none;padding:0}
.tal kbd{display:inline-flex;align-items:center;justify-content:center;min-width:22px;min-height:22px;padding:2px 7px;border:1px solid color-mix(in srgb,var(--ui-base) 20%,transparent);border-radius:4px;background:var(--tal-field);color:var(--tal-ink);font-family:inherit;font-weight:500;font-size:.75rem;line-height:1.2;box-shadow:none;white-space:nowrap}
.tal-combo{white-space:nowrap}

.tal main{display:flex;flex-direction:column;align-items:center;text-align:center;padding-bottom:36px}
.tal-orb{position:relative;width:13.5rem;aspect-ratio:1;flex:none;margin:-14px 0 -12px;display:grid;place-items:center}
.tal-orb canvas{width:100%;height:100%;display:block}
.tal-orb>svg{position:absolute;inset:0;width:100%;height:100%;fill:none;stroke:color-mix(in srgb,var(--tal-light) 55%,var(--tal-ink));stroke-width:.95;stroke-linecap:round;transform:rotate(-90deg)}
.tal-orb>svg[data-turning]{animation:tal-spin 1.9s linear infinite}@keyframes tal-spin{to{transform:rotate(270deg)}}
.tal-orb circle{transition:stroke-dasharray 1s linear}
.tal-head{display:flex;flex-direction:column;align-items:center;max-width:100%}
.tal h1{font-size:2.3rem;line-height:1.12;font-weight:300;letter-spacing:-.02em;text-wrap:balance}
.tal .tal-lead{margin-top:10px;font-size:1rem;line-height:1.6;color:var(--tal-mute);max-width:32rem;text-wrap:balance;overflow-wrap:anywhere}.tal-lead kbd{vertical-align:1px}
.tal .tal-go{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;margin-top:18px;padding:0 22px;border-radius:4px;font-weight:500;color:#fff;background:oklch(from var(--tal-color) min(l,.53) c h)}
.tal .tal-go:hover{filter:brightness(1.1)}
.tal .tal-go[data-warm]{color:#3d170d;background:color-mix(in srgb,var(--ui-orange) 28%,white)}
.tal .tal-soft{margin-top:12px;font-size:var(--tal-small);color:var(--tal-mute);max-width:32rem;text-wrap:balance;overflow-wrap:anywhere}
.tal .tal-quiet{min-height:36px;padding:0 16px;border-radius:4px;font-weight:500;background:color-mix(in srgb,var(--ui-base) 8%,transparent);box-shadow:inset 0 0 0 1px var(--tal-stroke)}.tal .tal-quiet:hover:not([aria-disabled]){background:color-mix(in srgb,var(--ui-base) 14%,transparent)}
.tal .tal-quiet[aria-disabled]{color:var(--tal-mute);cursor:default}.tal-soft+.tal-quiet{margin-top:12px}
.tal code{margin-top:12px;padding:8px 12px;border-radius:4px;font-family:var(--dt-font-mono,monospace);font-size:var(--tal-small);user-select:all;overflow-wrap:anywhere;background:var(--tal-field);box-shadow:inset 0 0 0 1px var(--tal-line)}
.tal-alarm{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;width:min(100%,32rem);margin-top:16px;padding:12px 14px;border-radius:4px;text-align:left;background:color-mix(in srgb,var(--ui-orange) 14%,transparent);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--ui-orange) 45%,transparent)}
.tal-alarm>:first-child{color:color-mix(in srgb,var(--ui-orange) 72%,var(--tal-ink));margin-top:3px}.tal-alarm>:not(:first-child){grid-column:2;justify-self:start}.tal .tal-alarm code{margin:8px 0}
.tal .tal-link{display:inline-flex;align-items:center;gap:5px;padding:4px 6px;border-radius:4px;font-size:var(--tal-small);font-weight:500;color:var(--tal-mute)}.tal .tal-link:hover{color:var(--tal-ink);background:var(--tal-field)}
.tal-link .codicon{transition:transform .15s}.tal-link[aria-expanded=false] .codicon{transform:rotate(-90deg)}
.tal .tal-jump{position:absolute;z-index:1;top:14px;right:14px}

.tal .tal-where{margin:0 auto;padding:18px 7.5rem 0;max-width:46rem;text-align:center;font-size:var(--tal-small);line-height:1.5;color:var(--tal-ink);text-wrap:balance;overflow-wrap:anywhere}
.tal main[data-live]{min-height:27rem;padding:20px 0 24px}
.tal .tal-you{color:var(--tal-mute);max-width:36rem;text-wrap:balance;overflow-wrap:anywhere}
.tal .tal-big{margin-top:10px;font-size:1.9rem;line-height:1.28;font-weight:300;letter-spacing:-.012em;max-width:19em;text-wrap:balance;white-space:pre-line;overflow-wrap:anywhere}
.tal .tal-big[data-long]{font-size:1.12rem;line-height:1.6;font-weight:400;letter-spacing:0;text-align:left;max-width:36rem;text-wrap:pretty}
.tal .tal-answer{margin-top:12px;font-size:1rem}
.tal-did{margin-top:10px}.tal .tal-did ol{padding:2px 0 0;font-size:var(--tal-small);line-height:1.7;color:var(--tal-mute)}
.tal-dock{width:min(100%,34rem);margin:0 auto}.tal-dock[data-hold]{visibility:hidden}
.tal-dock[data-long]{position:sticky;bottom:0;z-index:1;padding-top:2.6rem;background:linear-gradient(transparent,var(--tal-page) 45%)}
.tal-bar{--tal-bar:color-mix(in srgb,var(--ui-bg-elevated) 92%,var(--ui-base));display:flex;align-items:center;gap:4px;min-height:48px;padding:0 6px;border-radius:4px;background:var(--tal-bar);box-shadow:inset 0 0 0 1px var(--tal-stroke)}
.tal-bar:focus-within{box-shadow:inset 0 0 0 2px var(--ui-accent)}
.tal .tal-bar input{flex:1;min-width:0;padding:0 5px;outline:none}.tal-bar input::placeholder{color:var(--tal-faint);opacity:1}
.tal .tal-ico{position:relative;width:36px;height:36px;flex:none;display:grid;place-items:center;border-radius:4px;color:var(--tal-mute)}.tal .tal-ico:hover:not(:disabled){background:var(--tal-hover);color:var(--tal-ink)}
.tal-ico[aria-pressed=true]::after{content:"";position:absolute;left:17px;top:8px;width:1.5px;height:20px;background:currentColor;box-shadow:1.5px 0 0 var(--tal-bar);transform:rotate(-42deg)}
.tal .tal-send{height:36px;padding:0 16px;border-radius:4px;font-weight:500;background:color-mix(in srgb,var(--ui-base) 11%,transparent)}.tal .tal-send:hover{background:color-mix(in srgb,var(--ui-base) 18%,transparent)}
.tal-under{display:flex;justify-content:space-between;margin:8px -6px 4px}
.tal-dock .tal-rows{margin-top:4px}.tal-dock .tal-row{min-height:50px;padding:7px 0}.tal .tal-dock .tal-soft{margin:4px 0 0}

.tal-about{width:min(100%,44rem);margin:0 auto;display:grid;gap:40px}
.tal-two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:36px 44px}
.tal .tal-about h2{font-size:1.125rem;line-height:1.4;font-weight:500;margin-bottom:12px}.tal h2:focus{outline:none}
.tal h3{font-size:.875rem;font-weight:600}
.tal-note{font-size:var(--tal-small);line-height:1.5;color:var(--tal-mute);text-wrap:pretty}.tal-told{color:var(--tal-ink)}
.tal .tal-glass+.tal-note{margin-top:9px}
.tal-say{margin-top:18px}.tal .tal-say ul{display:grid;gap:3px;margin-top:3px}
.tal .tal-keys{display:grid;grid-template-columns:auto minmax(0,1fr);gap:10px 14px;margin-top:18px;align-items:baseline;font-size:var(--tal-small)}.tal-keys dt{display:grid;gap:3px;justify-self:start;font-weight:500}.tal .tal-keys small{font-size:var(--tal-small);font-weight:400;color:var(--tal-ink)}.tal-keys dd{line-height:1.5;color:var(--tal-mute)}.tal .tal-keys .tal-select{margin-top:6px}
.tal-guard{display:grid;gap:14px}
.tal .tal-never{display:grid;gap:3px;margin-top:2px}.tal-never li{padding-left:14px;position:relative}.tal-never li::before{content:"";position:absolute;left:2px;top:.62em;width:4px;height:4px;border-radius:50%;background:var(--tal-faint)}
.tal-add form{display:flex;gap:6px;margin-top:8px}.tal .tal-add form+.tal-note{margin-top:7px}
.tal .tal-type{flex:1;min-width:0;min-height:36px;padding:0 10px;border-radius:4px;font-size:var(--tal-small);background:var(--tal-field);box-shadow:inset 0 0 0 1px var(--tal-stroke)}.tal .tal-type::placeholder{color:var(--tal-faint);opacity:1}
.tal .tal-type:focus-visible{outline:none;box-shadow:inset 0 0 0 2px var(--ui-accent)}
.tal .tal-add .tal-quiet{padding:0 13px;font-size:var(--tal-small)}
.tal .tal-kept{margin-top:8px}.tal .tal-kept+.tal-note{margin-top:5px}.tal-kept li{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-left:10px;border-top:1px solid var(--tal-line);font-size:var(--tal-small);overflow-wrap:anywhere}.tal-kept li:first-child{border-top:0}
.tal .tal-inline{padding:0;font-weight:500;color:var(--tal-ink);text-align:left;text-decoration:underline;text-decoration-color:var(--tal-stroke);text-underline-offset:3px}.tal .tal-inline:hover{text-decoration-color:currentColor}
.tal-more{margin-top:14px}
.tal-more>summary{display:flex;align-items:center;gap:5px;margin-left:-4px;width:fit-content;padding:4px 6px 4px 2px;border-radius:4px;cursor:pointer;font-weight:500;list-style:none;color:var(--tal-mute)}.tal-more>summary::-webkit-details-marker{display:none}
.tal-more>summary:hover{color:var(--tal-ink)}.tal-more>summary .codicon{transform:rotate(-90deg)}.tal-more[open]>summary .codicon{transform:none}
.tal-more dl{display:grid;gap:9px;padding:6px 0 0 19px;font-size:var(--tal-small)}.tal-more dt{font-weight:500}.tal-more dd{line-height:1.5;color:var(--tal-mute)}

.tal-rows{display:grid}
.tal-row{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 28px;min-height:60px;padding:11px 0;border-top:1px solid var(--tal-line)}
.tal-row:first-child{border-top:0}.tal-about .tal-rows .tal-row:first-child{padding-top:4px}
.tal-row>div:first-child{flex:1 1 14rem;min-width:0}.tal-row b{font-weight:500}
.tal-row [aria-busy]{opacity:.55;transition:opacity .15s .2s}
.tal-picks{display:flex;gap:8px;flex:none}.tal .tal-picks>:first-child{min-width:8.5rem}
.tal .tal-select{display:flex;align-items:center;justify-content:space-between;gap:10px;flex:none;min-width:11rem;max-width:100%;min-height:36px;padding:0 10px 0 14px;border-radius:4px;font-weight:500;background:var(--tal-field);box-shadow:inset 0 0 0 1px var(--tal-stroke)}.tal .tal-select:hover{background:var(--tal-hover)}.tal-select span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tal-seg{display:inline-grid;grid-auto-flow:column;gap:2px;flex:none;padding:3px;border-radius:5px;background:color-mix(in srgb,var(--ui-base) 8%,transparent)}
.tal .tal-seg button{min-height:30px;padding:0 12px;border-radius:3px;white-space:nowrap;font-weight:500;color:var(--tal-mute)}.tal .tal-seg button:hover{color:var(--tal-ink)}
.tal .tal-seg button[aria-pressed=true]{color:var(--tal-ink);background:color-mix(in srgb,var(--ui-bg-elevated) 79%,white);box-shadow:0 1px 3px rgb(0 0 0/.22)}
.tal .tal-switch{position:relative;flex:none;width:36px;height:20px;border-radius:10px;background:var(--tal-field);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--ui-base) 50%,transparent)}.tal .tal-switch::after{content:"";position:absolute;left:3px;top:3px;width:14px;height:14px;border-radius:50%;background:var(--tal-mute);transition:transform .15s}
.tal .tal-switch[aria-checked=true]{background:oklch(from var(--tal-color) min(l,.58) c h);box-shadow:none}.tal .tal-switch[aria-checked=true]::after{background:#fff;transform:translateX(16px)}
.tal-swatches{display:flex;gap:10px;flex:none}
.tal .tal-swatches button{width:22px;height:22px;border-radius:50%;background:var(--sw);box-shadow:inset 0 0 0 1px rgb(0 0 0/.12)}.tal .tal-swatches [data-theme-colour]{background:conic-gradient(var(--ui-accent) 0 50%,color-mix(in srgb,var(--ui-accent) 45%,var(--tal-page)) 0)}
.tal .tal-swatches button[aria-pressed=true]{box-shadow:0 0 0 2px var(--tal-page),0 0 0 3.5px var(--sw)}
.tal-below{flex:1 0 100%;min-width:0}
.tal-past{padding:4px 4px 4px 14px;border-radius:4px;box-shadow:inset 0 0 0 1px var(--tal-line)}.tal-past>ul{max-height:23rem;overflow:auto;overscroll-behavior:contain}.tal-past li+li{border-top:1px solid var(--tal-line)}
.tal-past li>div{display:flex;align-items:center;gap:6px}.tal .tal-read{flex:1;min-width:0;min-height:44px;display:flex;flex-wrap:wrap;align-items:baseline;align-content:center;justify-content:space-between;gap:0 16px;padding:6px 0;border-radius:4px;text-align:left}.tal-read span{overflow-wrap:anywhere}.tal-read[aria-expanded=true]>span{font-weight:500}.tal-read small{font-size:var(--tal-small);color:var(--tal-faint)}
.tal-read:hover>span{text-decoration:underline;text-decoration-color:var(--tal-stroke);text-underline-offset:3px}
.tal-past dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:5px 14px;padding:0 42px 14px 0;font-size:var(--tal-small);line-height:1.5;overflow-wrap:anywhere}.tal-past dt{color:var(--tal-faint)}.tal-past dd{color:var(--tal-mute);white-space:pre-line}.tal .tal-past dd.tal-told{color:var(--tal-ink)}
.tal .tal-past .tal-link{margin:2px 0 2px -6px}.tal-past p{padding:10px 0}
.tal .tal-extra{margin:0;border-top:1px solid var(--tal-line)}.tal-extra>summary{align-items:flex-start;padding:19px 6px 18px 2px}.tal-extra>summary .codicon{margin-top:3px}.tal-extra>summary small{margin-left:5px;font-size:var(--tal-small);font-weight:400;color:var(--tal-faint)}.tal-about .tal-extra .tal-rows .tal-row:first-child{padding-top:0;min-height:50px}
.tal-foot{display:flex;justify-content:space-between;gap:16px;margin-top:24px;padding-top:14px;border-top:1px solid var(--tal-line);font-size:var(--tal-small);color:var(--tal-faint)}.tal-foot a{text-decoration:underline;text-underline-offset:3px;text-decoration-color:var(--tal-stroke)}.tal-foot a:hover{color:var(--tal-ink)}

.tal-menu{max-width:19rem;color:var(--tal-ink);font-size:.875rem;line-height:1.5}
.tal-menu.tal-menu[data-long][role=menu]{max-height:min(15.3rem,var(--radix-dropdown-menu-content-available-height));overscroll-behavior:contain}
.tal-menu [role=menuitemradio]{display:flex;align-items:center;justify-content:space-between;gap:18px;width:100%;min-height:34px;padding:4px 10px;border-radius:4px;font-size:.875rem;text-align:left;cursor:pointer}.tal-menu [role=menuitemradio]:is(:hover,:focus){background:var(--tal-hover);outline:none}.tal-menu [role=menuitemradio][data-disabled]{opacity:.45}
.tal-menu small{font-size:var(--tal-small);font-weight:400;color:var(--tal-faint)}.tal-menu p{margin:0;padding:0 10px 6px;font-size:var(--tal-small);font-weight:400;line-height:1.45;color:var(--tal-mute);text-wrap:pretty}

@keyframes tal-turn{to{transform:rotate(1turn)}}
.tal-glass{position:relative;width:max-content;max-width:100%;border-radius:29px;padding:6px;color:rgba(255,255,255,.96);font:14px/20px -apple-system,BlinkMacSystemFont,"SF Pro Text",system-ui,sans-serif;background:linear-gradient(rgba(13,13,31,.72),rgba(13,13,31,.72)),linear-gradient(rgba(10,10,23,.5),rgba(10,10,23,.5));box-shadow:0 5px 18px rgba(0,0,0,.2)}
.tal-rim{position:absolute;inset:0;border-radius:29px;overflow:hidden;pointer-events:none}
.tal-rim i{position:absolute;inset:0;filter:blur(3px);opacity:.55}
.tal-rim b{position:absolute;inset:0;border-radius:29px;overflow:hidden;-webkit-mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0);mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)}
.tal-rim i b{padding:4px}.tal-rim>b{padding:1.5px;opacity:.9}
.tal-rim b::before{content:"";position:absolute;left:-10%;top:50%;width:120%;aspect-ratio:1;margin-top:-60%;background:conic-gradient(#ff7399,#ffb86b,#faed85,#73edad,#61c7ff,#ad8cff,#ff7399);animation:tal-turn 12s linear infinite}
.tal-cap{display:flex;align-items:center;gap:10px;min-height:46px}.tal-cap .tal-orb{width:51px;margin:-2.5px}.tal-cap>span{color:rgba(255,255,255,.8)}
.tal-cap>i{width:34px;height:34px;margin:0 6px 0 4px;border-radius:50%;display:grid;place-items:center;flex:none;background:rgba(255,255,255,.13)}.tal-cap>i::before{content:"";width:10px;height:10px;border-radius:2px;background:rgba(255,255,255,.92)}

@container (max-width:40rem){.tal-two{grid-template-columns:minmax(0,1fr)}.tal h1{font-size:2rem}.tal .tal-big{font-size:1.55rem}.tal .tal-big[data-long]{font-size:1.12rem}}
@container (max-width:38rem){.tal-picks{width:100%}.tal .tal-picks .tal-select{flex:1}}
@container (max-width:30rem){.tal .tal-where{padding:3.1rem 20px 0}.tal-picks{flex-direction:column}.tal-seg,.tal .tal-select{width:100%}.tal .tal-seg button{padding:0 6px}}
@media (prefers-reduced-motion:reduce){.tal *,.tal *::before,.tal *::after{animation:none!important;transition:none!important}}
`

const $state = atom(null) // the app's last state; null until the first answer
const $down = atom('') // why the backend half does not answer; empty when it does
const $sending = atom('')
const $draft = atom('') // what is being typed: a session that ends meanwhile does not take it away
const $site = atom('') // nor what one was about to protect
let rest = null

const isLive = state => Boolean(state) && state.phase !== 'idle'

/**
 * Hermes sends a plugin's calls to the agent on screen, and the page asks no other one. Only when that agent lives on another
 * machine does it ask those of this computer, by Hermes's routed plugin calls: Talaria may be on both, and the one here is the one meant.
 */
let route = null // of this computer's agent, while the page shows its Talaria beside another machine's agent
const at = name => host.state?.[name]?.get?.()
/** The agent on screen is another machine's. Hermes says nothing of it: this one's. */
const elsewhere = () => ![undefined, null, '', 'local'].includes(at('connectionId'))
const $away = atom(false) // what the page shows is another machine's Talaria: none was found here
/** The page still shows the machine that was on screen before. */
const behind = () => elsewhere() !== Boolean(route || $away.get())
const RPC = { '/state': 'plugin.talaria.state', '/command': 'plugin.talaria.command' }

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
  for (const candidate of ((await host.profileRoutes?.()) || []).filter(r => r.mode === 'local').slice(0, 6)) {
    const state = await host.requestProfile(candidate, RPC['/state'], {}, 6000).catch(() => null)
    if (!state || state.other_profile || !(state.running || state.installed)) continue // the app answers the one it belongs to
    route = candidate
    return path === '/state' ? state : host.requestProfile(route, RPC[path], body, timeout)
  }
  return null
}

let following = false
let reading = null

const refresh = () => (reading ||= read().finally(() => { reading = null }))

async function read() {
  const agent = () => `${at('connectionId')} ${at('profile')}`
  let asked
  do {
    asked = agent()
    const far = elsewhere()
    if (!far) route = null
    try {
      const own = far ? await viaThisComputer('/state').catch(() => null) : null
      const state = own || await rest('/state')
      if (asked !== agent()) continue // another agent came on screen meanwhile
      if (!state) throw new Error('no answer')
      $away.set(far && !own)
      $state.set(state)
      $down.set('')
    } catch (error) {
      $down.set(String(error?.message || error).slice(0, 300))
    }
  } while (asked !== agent())
}

/** Each second while Talaria works, when the agent on screen is elsewhere. */
async function follow() {
  if (!route || reading || following || !isLive($state.get())) return
  following = true
  try {
    const state = await host.requestProfile(route, RPC['/state'], {}, 6000)
    if (route) $state.set(state)
  } catch {
    route = null // the next refresh looks for it again
  } finally {
    following = false
  }
}

async function send(body) {
  if (behind()) await refresh() // a button never goes to the machine that was on screen before
  return (route && await viaThisComputer('/command', body, 20000)) || rest('/command', { method: 'POST', body, timeoutMs: 20000 })
}

async function command(cmd, extra = {}) {
  if ($sending.get()) return null
  $sending.set(cmd)
  try {
    const answer = await send({ cmd, ...extra })
    if (answer?.state) $state.set(answer.state)
    $down.set('')
    if (['not_installed', 'other_profile'].includes(answer?.error)) host.navigate(PATH)
    return answer
  } catch (error) {
    $down.set(String(error?.message || error).slice(0, 300))
    return null
  } finally {
    $sending.set('')
  }
}

/** Settings and history: their answer is told on their own row. Null when none came. */
async function quiet(cmd, extra = {}) {
  const answer = await send({ cmd, ...extra }).catch(error => (/unknown command/.test(error?.message || error) ? { error: 'stale' } : null))
  if (answer?.state) $state.set(answer.state)
  return answer
}

/** What Hermes itself knows for the agent this page is about (its models). */
async function ofAgent(method, params, timeout) {
  const its = route || ((await host.profileRoutes?.()) || []).find(r => r.profile === at('profile') && r.connectionId === (at('connectionId') || 'local'))
  return its ? host.requestProfile(its, method, params, timeout) : host.request(method, params, timeout)
}

/**
 * Hermes's own list of models, for this agent. Only the models that cannot look at a screen are left out, and
 * the thinking and speed options: Talaria has one effort for every model, on its own line, and no speed.
 */
async function models(method, params = {}) {
  const { profile: _profile, session_id: _session, ...rest } = params
  const answer = await ofAgent(method, rest, 30000)
  if (method !== 'model.options' || !answer?.providers) return answer
  const listed = Object.fromEntries(answer.providers.map(p => [p.slug, p.models || []]))
  const blind = (await ofAgent('plugin.talaria.blind', { models: listed }, 15000).catch(() => null))?.models || {}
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
function Orb({ mode, tone, part, color, pixels = 640 }) {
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
    className: 'tal-orb', 'aria-hidden': true, style: color ? { '--tal-color': color } : undefined,
    children: [
      plain ? jsx(Wing, { size: pixels > 200 ? 96 : 40 }) : jsx('canvas', { ref: canvas, width: pixels, height: pixels }),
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

// ── Words ──

const onMac = state => !state?.platform || state.platform === 'darwin' // the Mac app does not say it
const canHold = state => onMac(state) && Boolean(state.place) // a Mac app that does things while its key is held

/** What never breaks at the end of a line: the space before ? ! : ; and inside « », "10 h", "dis-lui". */
const tied = text => text.replace(/(\d) (?=(?:h|s)(?![\p{L}\d]))/gu, '$1\u00a0').replace(/« /g, '«\u00a0').replace(/ (?=[?!:;»])/g, '\u00a0').replace(/-(?=(?:lui|moi|la|en)(?!\p{L}))/gu, '-\u2060')

/** The page's words, those of Windows and Linux where they differ. */
const wordsFor = (t, mac) => key => tied(String(t(!mac && `${key}Pc` in LOCALES.en ? `${key}Pc` : key)))

/** "ctrl+space" as one reads it on the keyboard. */
const keyNames = (id, t) => id.split('+').map(name => t('key_' + name))

/** A sentence with its keys and its link. Keys written by hand in the app's settings have no name here. */
function Rich({ text, keys, t, onLink }) {
  const own = t('yourKeys')
  const said = keys ? text : text.replace('[KEY]', (_, at) => (at ? own : own[0].toUpperCase() + own.slice(1)))
  return said.split(/(\[[^\]]+\])/).map((part, index) => {
    if (part[0] !== '[') return part
    const name = part.slice(1, -1)
    if (name[0] === '>') return jsx('button', { type: 'button', className: 'tal-inline', onClick: onLink, children: name.slice(1) }, index)
    if (name !== 'KEY') return jsx('kbd', { children: name }, index)
    return jsx('span', { className: 'tal-combo', children: keyNames(keys, t).flatMap((key, i) => [i ? ' + ' : '', jsx('kbd', { children: key }, key)]) }, index)
  })
}

/** « Aujourd'hui, 10 h 12 », « 18 décembre, 14 h 30 ». */
function when(at, language) {
  const date = new Date(at)
  const day = time => new Date(time).setHours(0, 0, 0, 0)
  const ago = Math.round((day(at) - day(Date.now())) / 86400000)
  const said = ago === 0 || ago === -1
    ? new Intl.RelativeTimeFormat(language, { numeric: 'auto' }).format(ago, 'day').replace('’', "'")
    : date.toLocaleDateString(language, { day: 'numeric', month: 'long', ...(date.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' }) })
  const time = date.toLocaleTimeString(language, { hour: 'numeric', minute: '2-digit' })
  return tied(`${said[0].toUpperCase()}${said.slice(1)}, ${language === 'fr' ? time.replace(':', ' h ') : time}`)
}

const chevron = jsx(Codicon, { name: 'chevron-down', size: '0.875rem' })
/** What one has just pressed is gone from the page: back to the top, and the keyboard follows. */
const backToTop = () => requestAnimationFrame(() => {
  document.querySelector('.tal')?.scrollTo({ top: 0 })
  document.querySelector('.tal-go')?.focus({ preventScroll: true })
})

// ── During a session ──

/** What was done, one line; each step when asked for. */
function Steps({ steps, t }) {
  const [open, setOpen] = useState(false)
  if (!steps.length) return null
  return jsxs('div', {
    className: 'tal-did',
    children: [
      jsxs('button', { type: 'button', className: 'tal-link', 'aria-expanded': open, onClick: () => setOpen(!open), children: [chevron, open ? t('hideSteps') : steps.length === 1 ? t('step1') : t('steps').replace('{n}', steps.length)] }),
      open ? jsx('ol', { children: steps.map(step => jsx('li', { children: step.ok ? step.text : `${step.text} (${t('stepFailed')})` }, step.id)) }) : null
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
    case 'confirm': return { you, big: state.countdown?.text || t('confirm'), ask: state.countdown }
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
  const { you, big, sub, steps, ask, id } = scene(state, t)
  const hint = ask?.ask ? t('askHint') : ask ? t('sendHint').replace('{n}', Math.ceil(ask.left)) : ''
  return jsxs('div', {
    className: 'tal-head',
    children: [
      jsxs('div', { 'aria-live': 'polite', children: [
        you ? jsx('p', { className: 'tal-you', children: you }) : null,
        jsx('p', { className: 'tal-big', 'data-long': big.length > LONG ? '' : undefined, children: big.length > LONG ? big.replace(/\n+/g, '\n\n') : tied(big) })
      ] }),
      sub ? jsx('p', { className: 'tal-soft', children: sub }) : null,
      steps ? jsx(Steps, { steps, t }, id) : null,
      hint ? jsx('p', { className: 'tal-answer', children: jsx(Rich, { text: hint, t }) }) : null,
      ask ? jsx('button', { type: 'button', className: 'tal-go', 'data-warm': '', onClick: () => void command('cancel'), children: t(ask.ask ? 'askNo' : 'cancel') }) : null,
      ask?.ask ? jsx('p', { className: 'tal-soft', children: t('askSilence') }) : null
    ]
  })
}

/** Write instead of speaking, mute, three settings, close. */
function Dock({ state, t, settings }) {
  const draft = useValue($draft)
  const field = useRef(null)
  const [open, setOpen] = useState(false)
  const [later, setLater] = useState(false) // sent while it was still connecting
  const ready = state.phase === 'live'
  const held = state.mode === 'confirm' // an answer is waited for: nothing else to press
  const long = scene(state, t).big.length > LONG
  useEffect(() => {
    if (!held && document.activeElement === document.body) field.current?.focus({ preventScroll: true })
  }, [held])
  const say = async () => {
    const text = $draft.get().trim()
    if (!text) return
    const answer = await command('say', { text })
    if (answer?.ok) $draft.set('')
    else host.notify({ kind: 'error', message: t('failed') })
  }
  useEffect(() => {
    if (!ready || !later) return
    setLater(false)
    void say()
  }, [ready, later])
  const mic = t(state.mic ? 'micOn' : 'micOff')
  const type = t(state.mic ? 'type' : 'typeMicOff')
  return jsxs('div', {
    className: 'tal-dock', 'data-hold': held ? '' : undefined, 'data-long': long && !open ? '' : undefined,
    children: [
      jsxs('form', { className: 'tal-bar', onSubmit: event => { event.preventDefault(); if (ready) void say(); else setLater(Boolean(draft.trim())) }, children: [
        jsx('button', { type: 'button', className: 'tal-ico', disabled: !ready, 'aria-pressed': !state.mic, 'aria-label': mic, title: mic, onClick: () => void command('mic'), children: jsx(Codicon, { name: 'mic', size: '1.125rem' }) }),
        jsx('input', { ref: field, value: draft, onChange: event => { setLater(false); $draft.set(event.target.value) }, placeholder: type, 'aria-label': type, autoComplete: 'off', maxLength: 4000 }),
        draft.trim() ? jsx('button', { type: 'submit', className: 'tal-send', children: t('send') }) : null
      ] }),
      jsx('div', { role: 'status', children: later ? jsx('p', { className: 'tal-soft', children: t('sendLater') }) : null }),
      jsxs('div', { className: 'tal-under', children: [
        jsxs('button', { type: 'button', className: 'tal-link', 'aria-expanded': open, onClick: () => setOpen(!open), children: [chevron, t('settings')] }),
        jsx('button', { type: 'button', className: 'tal-link', onClick: () => void command('stop').then(backToTop), children: t('close') })
      ] }),
      open ? jsxs(Fragment, { children: [alone(state) ? null : jsx('p', { className: 'tal-soft', children: t('liveNote') }), jsx('div', { className: 'tal-rows', children: settings })] }) : null
    ]
  })
}

// ── Before a session ──

/** What the page's Install is doing (one press does it all), and what to run by hand when a step fails. */
const INSTALL_STEPS = { hermes: 'stepHermes', driver: 'stepDriver', get: 'stepGet', tools: 'stepTools' }
const INSTALL_ERRORS = {
  // The Mac app that is already built, and did not come.
  download: { text: 'getFailed', more: 'buildInstead', code: 'xcode-select --install' },
  bad_download: { text: 'getWrong', more: 'buildInstead', code: 'xcode-select --install' },
  quarantined: { text: 'getMarked', more: 'buildInstead', code: 'xcode-select --install' },
  old_macos: { text: 'oldMac' },
  no_tools: { text: 'noTools', code: 'xcode-select --install' },
  driver: { text: 'driverFailed', code: 'hermes computer-use install' }
}

/** On a Mac, Gemini Live looks and acts by itself: the model only serves what comes from a Hermes conversation. */
const alone = state => onMac(state) && state.brain?.engine === 'gemini'

/** Hermes's approvals: 'off', 'on', or '' as long as nobody knows. The page's own server reads them now; the app says them when a request comes. */
const approvals = state => {
  const mode = state.approvals || state.brain?.approvals
  return mode === 'off' ? 'off' : mode ? 'on' : ''
}

const accesses = state => ['accessibility', 'screen'].filter(name => state.permissions && !state.permissions[name])
const deaf = state => Boolean(state.permissions) && !state.permissions.microphone

/** What the top of the page is about: what stops Talaria before what it can do. */
function situation(state) {
  if (isLive(state)) return 'live'
  if (!state.running) return state.installed === false || state.installing ? 'install' : state.updating ? 'updating' : 'closed'
  if (accesses(state).length) return 'access'
  if (state.mode === 'error' && state.status) {
    // The last session's error stays until the next one: another model chosen since, the Hermes quota no longer matters.
    if (!/hermes/i.test(state.status) || !/quota|cuota|kontingent/i.test(state.status)) return 'error'
    if (!alone(state) && (state.brain?.provider || 'nous') === 'nous') return 'quota'
    if (state.brain?.engine === 'gpt-live') return 'writes'
  }
  if (state.shortcut === null) return 'taken'
  return deaf(state) ? 'mic' : 'ready'
}

/** Hermes's own page for its approvals (apps/desktop agent-page-route.ts), on the profile this page belongs to. */
function approvalsHref() {
  const profile = host.state?.profile?.get?.()
  return `/settings?${new URLSearchParams({ ...(profile ? { agentProfile: profile } : {}), panel: 'settings', tab: 'config:safety' })}`
}

/** Windows and Linux: how many of the lines Talaria needs are in Hermes's list, and whom they are for. The person alone writes in it. */
const handsScope = ({ hands: { missing, of } }, t) => t('handsScope').replace('{n}', `${of - missing.length}/${of}`)

const code = (text, key) => jsx('code', { children: text }, key)
const soft = (text, key) => jsx('p', { className: 'tal-soft', children: text }, key)

/** Wayland: the desktop gives the keys itself, none is offered here. */
const noKeys = state => state.shortcuts?.length === 0

/** What a failed install or update says: its sentence, then what to run or what was answered. */
function failure(error, otherwise, t, known = INSTALL_ERRORS[error]) {
  const said = t(known?.text || otherwise)
  return [known?.more ? `${said} ${t(known.more)}` : said, known ? known.code ? code(known.code, 'code') : null : error === 'failed' ? null : soft(error, 'error')]
}

/** One title, one sentence, one button. */
function Home({ state, t, models, onShortcut }) {
  const sending = useValue($sending)
  const now = situation(state)
  const keys = state.keys ?? 'ctrl+space'
  const go = (label, run, extra) => jsx('button', { type: 'button', className: 'tal-go', onClick: run, ...extra, children: label }, 'go')
  const microphone = () => void command('permissions', { which: 'microphone' })
  const talk = go(sending === 'start' ? t('starting') : t({ closed: 'closedButton', writes: 'wayWrite' }[now] || 'readyButton'), () => void start())
  // Hermes opens the settings of the agent on screen: another computer's are not where this Talaria's approvals go.
  const settings = label => route ? null : jsx('button', { type: 'button', className: 'tal-inline', onClick: () => host.navigate(approvalsHref()), children: t(label) })
  const top = (title, text, ...rest) => jsxs('div', { className: 'tal-head', children: [
    jsx('h1', { children: title }),
    now === 'error' || now === 'quota' ? jsx('p', { className: 'tal-lead', role: 'alert', children: text }) : text && jsx('p', { className: 'tal-lead', children: jsx(Rich, { text, keys, t, onLink: onShortcut }) }),
    approvals(state) === 'off' ? jsxs('div', { className: 'tal-alarm', children: [
      jsx(Codicon, { name: 'warning' }), jsx('p', { children: t('offText') }),
      settings('offLink')
    ] }, 'off') : null,
    state.hands?.missing.length && now !== 'install' ? jsxs('div', { className: 'tal-alarm', children: [
      jsx(Codicon, { name: 'warning' }), jsx('h3', { children: t('handsTitle') }), jsx('p', { children: t('handsText') }), code(state.hands.missing.join(', ')), jsx('p', { children: handsScope(state, t) }),
      settings('handsLink')
    ] }, 'hands') : null,
    ...rest,
    state.install_note === 'setup' ? soft(t('toolsOff'), 'tools') : null,
    state.install_note === 'setup' ? code('hermes talaria setup --apply', 'setup') : null,
    ...(state.update && now !== 'install' ? news() : [])
  ] })
  const news = () => {
    const [text, more] = state.updating ? [t('updatingText')] : !state.update_error ? [t('updateText')]
      : failure(state.update_error, 'updateFailed', t, state.update_error === 'no_tools' ? { ...INSTALL_ERRORS.no_tools, text: 'noToolsUpdate' } : undefined)
    return [soft(text, 'news'), more, jsx('button', { type: 'button', className: 'tal-quiet', 'aria-disabled': state.updating || undefined, onClick: () => !state.updating && void quiet('update'), children: t(state.updating ? 'updateBusy' : 'updateButton') }, 'update')]
  }
  switch (now) {
    case 'install': {
      if (state.installing) {
        const why = INSTALL_ERRORS[state.install_why], doing = t(INSTALL_STEPS[state.install_step] || 'installingSub')
        return top(t('installing'), why ? `${t(why.text)} ${doing}` : doing)   // built here although a ready app exists
      }
      const [text, more] = state.install_error ? failure(state.install_error, 'installFailed', t) : [t('installText')]
      return top(t('installTitle'), text, more, go(t(more === undefined ? 'installButton' : 'retry'), () => void command('install')), more === undefined ? soft(t('installNote'), 'note') : null)
    }
    case 'updating': return top(t('updateBusy'), t('updatingText'))
    case 'closed': return top(t('closedTitle'), noKeys(state) ? null : t('closedText'), talk)
    case 'access': {
      const lacks = accesses(state)
      return top(t(lacks[1] ? 'accessTitleTwo' : 'accessTitle'), t(lacks[1] ? 'accessTwo' : lacks[0] === 'screen' ? 'accessSee' : 'accessAct'),
        go(t('accessButton'), () => void command('permissions', { which: lacks[0] })))
    }
    case 'mic': return top(t('micTitle'), t('micText'), go(t('micButton'), microphone))
    case 'error': return top(t('quotaTitle'), state.status, talk)
    case 'quota': return top(t('quotaTitle'), state.status, jsx(Fragment, { children: models(true) }, 'models'),
      state.brain?.engine === 'gpt-live' ? soft(t('quotaNote') + (state.brain?.gemini_key ? ' ' + t('quotaNoteVoice') : ''), 'note') : null,
      jsx('button', { type: 'button', className: 'tal-link', onClick: () => void start(), children: t('retry') }, 'retry'))
    case 'writes': return top(t('readyTitle'), t('writesText') + (state.brain?.gemini_key ? ' ' + t('quotaNoteVoice') : ''), talk)
    case 'taken': return top(t('readyTitle'), t(state.shortcuts?.length ? 'takenText' : 'takenAlone'), talk, deaf(state) ? jsx('button', { type: 'button', className: 'tal-link', onClick: microphone, children: t('micButton') }, 'mic') : null)
    default: return top(t('readyTitle'), t('readyText'), talk)
  }
}

// ── How, and what stays with the person ──

/** A closed line one opens to read more. */
function More({ title, children }) {
  return jsxs('details', { className: 'tal-more', children: [jsxs('summary', { children: [chevron, title] }), jsx('dl', { children: children.map(([name, text]) => jsxs('div', { children: [name ? jsx('dt', { children: name }) : null, jsx('dd', { children: text })] }, text)) })] })
}

const SECOND = 'ctrl+shift+space' // asks without the capsule, on Windows and Linux, unless others were chosen (BEHIND in companion/main.js)

const BLUE = { mac: '#2156db', pc: '#3b82f6' } // the capsule's own when the person chose none (app/…/Orb.swift, companion/orb.js)

function Talk({ state, t }) {
  const mac = onMac(state)
  const keys = state.keys ?? 'ctrl+space'
  const ways = [[t('wayWrite'), t('wayWriteText')], [t('wayHermes'), t('wayHermesText')], ...(alone(state) ? [] : [[t('wayLong'), t('wayLongText')]]), [t('wayClose'), t('wayCloseText')]]
  const works = state.shortcut !== null && (state.running || !noKeys(state)), held = works && canHold(state)
  const second = state.behind_shortcut, desk = noKeys(state) // null: it cannot be had. An app from before, or a Mac, says nothing of it
  const none = state.behind_keys === 'off', unnamed = desk || none || state.behind_keys === ''
  const list = [...(held ? [['[KEY]', t('keyShort'), t('pressShort')], ['[KEY]', t('keyLong'), t('pressLong')]] : []),
    ...(second || second === null || none ? [[unnamed ? t('behindName') : '[KEY]', t(none ? 'behindNone' : second ? 'behindText' : 'behindOff') + (desk && second ? ' ' + t('behindDesk') : ''), '', state.behind_keys || SECOND,
      state.behind_keys !== undefined && state.shortcuts?.length ? jsx(SecondKeys, { state, t }) : null]] : []),
    [t('_lang') === 'fr' ? '[Échap]' : '[Esc]', t('keyEsc')], ...(works && !held ? [['[KEY]', t('keyAgain')]] : []), ...(mac ? [[t('mouse'), t('keyMouse')]] : [])]
  return jsxs('section', { children: [
    jsx('h2', { children: t('talkTitle') }),
    jsxs('div', { className: 'tal-glass', role: 'img', 'aria-label': t('capsuleLabel'), children: [
      jsxs('div', { className: 'tal-cap', children: [jsx(Orb, { mode: 'listening', tone: 'on', color: state.brain?.color || BLUE[mac ? 'mac' : 'pc'], pixels: 128 }), jsx('span', { children: t('capsuleSay') }), jsx('i', {})] }),
      jsxs('div', { className: 'tal-rim', children: [jsx('i', { children: jsx('b', {}) }), jsx('b', {})] })
    ] }),
    jsx('p', { className: 'tal-note', children: t(canHold(state) ? 'capsuleTextHeld' : second ? 'capsuleTextBehind' : 'capsuleText') }),
    jsxs('div', { className: 'tal-say', children: [jsx('h3', { children: t('sayTitle') }), jsxs('ul', { children: [jsx('li', { children: t('sayShare') }), jsx('li', { children: t('sayClick') })] })] }),
    jsx('dl', { className: 'tal-keys', children: list.map(([key, text, press, its = keys, pick]) => jsxs(Fragment, { children: [jsxs('dt', { children: [jsx(Rich, { text: key, keys: its, t }), press ? jsx('small', { children: press }) : null] }), jsxs('dd', { children: [text, pick] })] }, pick ? 'second' : text)) }),
    jsx(More, { title: t('waysTitle'), children: ways })
  ] })
}

const note = (text, key) => jsx('p', { className: 'tal-note', children: text }, key)

function Guard({ state, t }) {
  const order = jsx('p', { children: t('guardOrder') }, 'order')
  const part = (title, body) => jsxs('div', { children: [jsx('h3', { children: title }), body] }, title)
  const never = jsx('ul', { className: 'tal-note tal-never', children: ['never1', 'never2', 'never3'].map(key => jsx('li', { children: t(key) }, key)) })
  return jsxs('section', { children: [
    jsx('h2', { children: t('guardTitle') }),
    jsxs('div', { className: 'tal-guard', children: [
      order, part(t('yesTitle'), note(t('yesText'))), ...(approvals(state) === 'on' ? [part(t('secondsTitle'), note(t('secondsText')))] : []), part(t('neverTitle'), never),
      state.hands && !state.hands.missing.length ? part(t('handsTitle'), note(`${t('handsAll')} ${handsScope(state, t)}`)) : null,
      state.running && state.brain?.protected ? jsx(Protect, { state, t }, 'add') : null
    ] }),
    jsx(More, { title: t('seesTitle'), children: [['', t(state.brain?.engine === 'local' ? 'seesTextLocal' : alone(state) ? 'seesTextGemini' : 'seesText')], ...(canHold(state) ? [['', t('seesHeld')]] : [])] })
  ] })
}

/** What a command that was not done says. The app itself says why Hermes did not keep a choice. */
const WHY = { busy: 'busy', in_session: 'inSession', not_kept: 'notKept', stale: 'stale' }
const why = (answer, t) => t(WHY[answer?.error] || 'failed')

/** What the person adds to the protections. A line shows once Hermes has kept it; what was typed stays until then. */
function Protect({ state, t }) {
  const typed = useValue($site)
  const field = useRef(null)
  const [told, setTold] = useState('')
  const [asked, setAsked] = useState(null) // on its way to Hermes
  const { choosing, choice, choice_error: error } = state
  useEffect(() => {
    if (!asked || choosing) return
    setAsked(null)
    if (choice !== asked.which) return // another choice has come since: the list alone says whether this one was kept
    setTold(error || '')
    if (!error && asked.which === 'protect' && $site.get().trim() === asked.text) $site.set('')
    if (!error && document.activeElement === document.body) field.current?.focus({ preventScroll: true })
  }, [asked, choosing, choice, error])
  const choose = async (which, text) => {
    setTold('')
    const answer = await quiet('choose', { which, text })
    if (answer?.ok) setAsked({ which, text })
    else setTold(why(answer, t))
  }
  const list = state.brain.protected
  const busy = Boolean(asked) || undefined
  return jsxs('div', { className: 'tal-add', children: [
    jsx('h3', { children: t('addTitle') }),
    note(t('addText')),
    jsxs('form', { onSubmit: event => { event.preventDefault(); if (typed.trim() && !asked) void choose('protect', typed.trim()) }, children: [
      jsx('input', { ref: field, className: 'tal-type', value: typed, onChange: event => $site.set(event.target.value), placeholder: t('addField'), 'aria-label': t('addTitle'), 'aria-describedby': 'tal-told', autoComplete: 'off', spellCheck: false, maxLength: 200 }),
      jsx('button', { type: 'submit', className: 'tal-quiet', 'aria-disabled': busy, children: t('addButton') })
    ] }),
    jsx('p', { className: 'tal-note tal-told', id: 'tal-told', role: 'status', children: told }),
    list.length ? jsx('ul', { className: 'tal-kept', children: list.map(({ kind, name }) => jsxs('li', { children: [
      jsx('span', { children: `${t(kind === 'app' ? 'addApp' : 'addSite')} · ${name}` }),
      jsx('button', { type: 'button', className: 'tal-ico', 'aria-label': `${t('addRemove')} ${name}`, title: t('addRemove'), onClick: () => !asked && void choose('unprotect', `${kind} ${name}`), children: jsx(Codicon, { name: 'close' }) })
    ] }, `${kind} ${name}`)) }) : null,
    !onMac(state) && list.some(({ kind }) => kind === 'site') ? note(t('addClose')) : null
  ] })
}

// ── Settings: every control is drawn from the app's state ──

/** A name, what it does, its control. `link` under the sentence, `below` over the whole width. */
function Row({ title, sub, told, error, link, below, children }) {
  return jsxs('div', { className: 'tal-row', children: [
    jsxs('div', { children: [
      jsx('b', { children: title }),
      sub ? jsx('p', { className: `tal-note${told ? ' tal-told' : ''}`, children: sub }) : null,
      error ? jsx('p', { className: 'tal-note tal-told', role: 'alert', children: error }) : null,
      link ? jsx('p', { className: 'tal-note', children: link }) : null
    ] }),
    children,
    below ? jsx('div', { className: 'tal-below', children: below }) : null
  ] })
}

/** A button that says what is chosen, and Hermes's own menu under it. */
function Pick({ name, label, busy, go, long, wide, at, children }) {
  const [open, setOpen] = useState(false)
  if (!DropdownMenu) return jsx('span', { children: label })
  return jsxs(DropdownMenu, { open, onOpenChange: on => setOpen(on && !busy), children: [
    jsx(DropdownMenuTrigger, { asChild: true, children: jsxs('button', { type: 'button', ref: at, className: go ? 'tal-go' : 'tal-select', 'aria-label': go ? undefined : `${name} : ${label}`, 'aria-busy': busy || undefined, children: [jsx('span', { children: label }), chevron] }) }),
    jsx(DropdownMenuContent, { align: go ? 'center' : 'end', className: `tal-menu${wide ? ' w-72 p-0' : ''}`, 'data-long': long ? '' : undefined, children: children(() => setOpen(false)) })
  ] })
}

/** One line of a menu, which opens on the one chosen, however far down it is. */
function Option({ on, off, again, label, note, hint, onPick }) {
  const line = useRef(null)
  useEffect(() => {
    const item = on && line.current?.closest('[role=menuitemradio]')
    const frame = item && requestAnimationFrame(() => { item.scrollIntoView({ block: 'center' }); item.focus({ preventScroll: true }) })
    return () => frame && cancelAnimationFrame(frame)
  }, [])
  return jsxs(DropdownMenuItem || 'button', { role: 'menuitemradio', 'aria-checked': on, 'aria-describedby': hint, disabled: off, [DropdownMenuItem ? 'onSelect' : 'onClick']: () => (!on || again) && onPick(), children: [
    jsxs('span', { ref: line, children: [label, note ? jsx('small', { children: ` ${note}` }) : null] }), on ? jsx(Codicon, { name: 'check', size: '0.875rem' }) : null
  ] })
}

function Segments({ title, list, now, busy, onPick }) {
  return jsx('div', { className: 'tal-seg', role: 'group', 'aria-label': title, 'aria-busy': busy || undefined, children: list.map(([id, label]) =>
    jsx('button', { type: 'button', 'aria-pressed': now === id, onClick: () => now !== id && !busy && onPick(id), children: label }, id)) })
}

function Switch({ title, on, onClick }) {
  return jsx('button', { type: 'button', role: 'switch', className: 'tal-switch', 'aria-checked': on, 'aria-label': title, onClick })
}

const VOICES = [['turns'], ['gpt-live', 'GPT-Live'], ['gemini', 'Gemini Live']] // the first is a way to talk, not a name: t('turns')
/** Hermes's words for the thinking effort, those the app takes. */
const EFFORTS = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh']
const COLOURS = [['theme', ''], ['blue', '#4d7cff'], ['violet', '#8b5cf6'], ['green', '#1fa971'], ['pink', '#e5508f']]

/** The choices kept by Hermes: `choose` asks, `row` says what each one needs. A press is not a choice kept: the state is. */
function useChoices(state, t) {
  const [refused, setRefused] = useState({})
  const choose = async (which, text) => {
    setRefused({})
    const answer = await quiet('choose', { which, text })
    if (!answer?.ok) setRefused({ [which]: why(answer, t) })
  }
  const error = (...rows) => rows.map(which => refused[which] || (which === 'color' ? state.color_error : state.choice === which && !state.choosing && state.choice_error) || '').find(Boolean)
  return { choose, error, busy: Boolean(state.choosing) }
}

/** Hermes's own list of models, on the button of a row or on the one that gets out of an empty quota. */
function Models({ state, t, go }) {
  const { choose, busy } = useChoices(state, t)
  const kept = state.brain || {}
  const name = kept.model?.split('/').pop() || t('modelPick')
  if (!ModelCatalogMenu) return go ? null : jsx('span', { children: name })
  return jsx(Pick, { name: t('model'), label: go ? t('quotaButton') : name, busy, go, wide: true, children: close => {
    // For the model only: the effort has its own row, one for Talaria whatever the model.
    const controller = {
      allowSpeed: false, applyPreset() {}, presetFor: () => ({}), setOptions() {},
      current: { effort: kept.effort ?? '', fast: false, model: kept.model || '', provider: kept.provider || '' },
      select: (model, provider) => void choose('brain', `${provider} ${model}`)
    }
    return jsx(ModelMenuCloseContext.Provider, { value: close, children: jsx(ModelCatalogMenu, { controller, request: models, sessionId: 'talaria' }) })
  } })
}

/** Model, effort and colour: the three that count from the next request on. `short`: during a session, their names alone. */
function BrainRows({ state, t, short }) {
  const { choose, error, busy } = useChoices(state, t)
  const kept = state.brain || {}
  const effort = level => t('effort_' + (EFFORTS.includes(level) ? level : 'default'))
  return jsxs(Fragment, { children: [
    jsx(Row, { title: t('model'), sub: alone(state) ? t(canHold(state) ? 'modelGeminiHeld' : 'modelGemini') : short ? '' : t('modelText'), error: error('brain'), children: jsx(Models, { state, t }) }),
    kept.effort === undefined ? null : jsx(Row, { title: t('effort'), sub: alone(state) ? t('effortGemini') : short ? '' : t('effortText'), error: error('effort'), children: jsx(Pick, { name: t('effort'), label: effort(kept.effort), busy, children: () =>
      EFFORTS.map(level => jsx(Option, { on: kept.effort === level, label: effort(level), note: level === 'low' ? t('startValue') : '', onPick: () => void choose('effort', level) }, level)) }) })
  ] })
}

function ColourRow({ state, t }) {
  const { choose, error } = useChoices(state, t)
  const kept = state.brain?.color || ''
  return jsx(Row, { title: t('colour'), error: error('color'), children: jsx('div', { className: 'tal-swatches', role: 'group', 'aria-label': t('colour'), children: COLOURS.map(([id, value]) =>
    jsx('button', { type: 'button', 'aria-pressed': kept === value, 'aria-label': t('colour_' + id), title: t('colour_' + id), style: { '--sw': value || 'var(--ui-accent)' }, 'data-theme-colour': value ? undefined : '', onClick: () => void choose('color', value || 'theme') }, id)) }) })
}

const capital = name => name.charAt(0).toUpperCase() + name.slice(1)

/** The service, then the voice one hears. */
function VoiceRow({ state, t }) {
  const { choose, error, busy } = useChoices(state, t)
  const { engine, gemini_key: key, heard, heard_start: first, voices, accent } = state.brain
  const theirs = engine === 'turns' ? 'voiceTurns' : engine === 'local' ? 'voiceLocalNote' : engine === 'gpt-live' && voices && !voices.length ? 'voiceHermes' : ''   // set in Hermes
  const baseServices = VOICES.map(([id, name]) => [id, name || t(id)])
  const services = onMac(state) ? baseServices : [...baseServices, ['local', t('voiceLocal')]]
  return jsx(Row, { title: t('voice'), sub: t('voiceText') + (theirs && ' ' + t(theirs)) + (engine === 'turns' && accent ? ' ' + accent : ''), error: error('voice', 'heard'), children: jsxs('div', { className: 'tal-picks', children: [
    jsx(Pick, { name: t('voice'), label: services.find(([id]) => id === engine)?.[1] || engine, busy, children: () => [
      ...services.map(([id, name]) => jsx(Option, { on: engine === id, off: id === 'gemini' && !key, hint: id === 'gemini' && !key ? 'tal-nokey' : undefined, label: name, onPick: () => void choose('voice', id) }, id)),
      key ? null : jsx('p', { id: 'tal-nokey', children: t('voiceKey') }, 'nokey')
    ] }),
    voices?.length ? jsx(Pick, { name: t('voiceHeard'), label: capital(heard), busy, long: true, children: () =>
      voices.map(name => jsx(Option, { on: heard === name, label: capital(name), note: name === first ? t('startValue') : '', onPick: () => void choose('heard', name) }, name)) }) : null
  ] }) })
}

/** What stays of what was said: in Hermes, and on this computer. */
function KeepRow({ state, t }) {
  const { choose, error, busy } = useChoices(state, t)
  const [open, setOpen] = useState(false)
  const now = !state.brain.journal ? 'off' : state.brain.journal_one ? 'one' : 'on'
  return jsx(Row, {
    title: t('keep'), sub: t({ off: 'keepOff', on: 'keepEach', one: 'keepOne' }[now]), error: error('journal'),
    link: jsx('button', { type: 'button', className: 'tal-inline', id: 'tal-past', 'aria-expanded': open, onClick: () => setOpen(!open), children: t('past') }),
    below: open ? jsx(Past, { t }) : null,
    children: jsx(Segments, { title: t('keep'), list: [['off', t('keepOffName')], ['on', t('keepEachName')], ['one', t('keepOneName')]], now, busy, onPick: id => void choose('journal', id) })
  })
}

/** The conversations kept on this computer: read one, erase one, erase all. */
function Past({ t }) {
  const [list, setList] = useState(null)
  const [read, setRead] = useState({})
  const [told, setTold] = useState('')
  const [asking, setAsking] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    void quiet('history').then(answer => (answer?.ok ? setList(answer.sessions) : setTold(why(answer, t))))
  }, [])
  const open = async id => {
    setTold('')
    if (read.id === id) return setRead({})
    const answer = await quiet('conversation', { which: id })
    if (answer?.ok) setRead({ id, turns: exchanges(answer.session.items || []) })
    else setTold(why(answer, t))
  }
  // What was pressed is gone, or Hermes's dialog gives the focus back to nobody: it goes to what comes next, or to the link that opened the list.
  const focusNext = find => requestAnimationFrame(() => (find(box.current) || document.getElementById('tal-past'))?.focus({ preventScroll: true }))
  const erase = async (which, at) => {
    const answer = await quiet('forget', { which })
    if (!answer?.ok) return why(answer, t)
    setList(answer.sessions)
    setRead({})
    if (at !== undefined) focusNext(list => [...(list?.querySelectorAll('.tal-ico') || [])].slice(0, at + 1).pop())
    return ''
  }
  return jsxs('div', { className: 'tal-past', ref: box, children: [
    list?.length ? jsx('ul', { children: list.map(({ id, title, at }, index) => {
      const date = when(at, t('_lang'))
      return jsxs('li', { children: [
        jsxs('div', { children: [
          jsxs('button', { type: 'button', className: 'tal-read', 'aria-expanded': read.id === id, onClick: () => void open(id), children: [title ? jsx('span', { children: title }) : null, ' ', jsx('small', { children: date })] }),
          jsx('button', { type: 'button', className: 'tal-ico', 'aria-label': `${t('pastErase')} : ${title || date}`, title: t('pastErase'), onClick: () => void erase(id, index).then(setTold), children: jsx(Codicon, { name: 'trash' }) })
        ] }),
        read.id === id ? jsx('dl', { children: read.turns.map(({ id: turn, you, said }) => jsxs(Fragment, { children: [
          you ? jsx('dt', { children: t('pastYou') }) : null, you ? jsx('dd', { children: you }) : null,
          said ? jsx('dt', { children: 'Talaria' }) : null, said ? jsx('dd', { className: 'tal-told', children: said }) : null
        ] }, turn)) }) : null
      ] }, id)
    }) }) : list ? note(t('pastNone')) : null,
    told ? jsx('p', { className: 'tal-note tal-told', role: 'alert', children: told }) : null,
    list?.length && ConfirmDialog ? jsx('button', { type: 'button', className: 'tal-link', onClick: () => setAsking(true), children: t('pastAll') }) : null,
    ConfirmDialog ? jsx(ConfirmDialog, {
      open: asking, onClose: () => { setAsking(false); focusNext(list => list?.querySelector('.tal-link')) }, title: t('pastAsk'), description: t('pastAskText'), confirmLabel: t('pastErase'), cancelLabel: t('cancel'), destructive: true, dismissOnConfirm: true,
      onConfirm: async () => { const failed = await erase('all'); if (failed) throw new Error(failed) }
    }) : null
  ] })
}

/** Other keys. Refused, the old ones stay: the sentence names those that are taken. */
function useKeys(cmd, t) {
  const [refused, setRefused] = useState(null)
  const read = id => (id ? keyNames(id, t).join(' + ') : t('byHand'))
  const choose = async id => {
    const answer = await quiet(cmd, { which: id })
    setRefused(answer?.ok ? null : answer?.error === 'taken' ? { taken: id } : { why: why(answer, t) })
  }
  return [refused, read, choose]
}

/** The keys that ask without the capsule, or none: never those that call it. */
function SecondKeys({ state, t }) {
  const [refused, read, choose] = useKeys('behind_shortcut', t)
  const name = id => (id === 'off' ? t('off') : read(id))
  return jsxs(Fragment, { children: [
    refused ? jsx('p', { className: 'tal-told', role: 'alert', children: refused.why || t('shortcutTaken').replace('[KEYS]', read(refused.taken)) }) : null,
    jsx(Pick, { name: t('behindName'), label: name(state.behind_keys), children: () => [...state.shortcuts, 'off'].map(id =>
      jsx(Option, { on: state.behind_keys === id, again: state.behind_shortcut === null, off: id === state.keys, label: name(id), onPick: () => void choose(id) }, id)) })
  ] })
}

/** The keys that call it. */
function ShortcutRow({ state, t, at }) {
  const [refused, read, choose] = useKeys('shortcut', t)
  const taken = refused?.taken || (state.shortcut === null && !refused && state.keys) || ''
  return jsx(Row, {
    title: t('shortcut'), told: Boolean(taken), error: refused?.why,
    sub: taken ? t('shortcutTaken').replace('[KEYS]', read(taken)) : t('shortcutText') + (onMac(state) ? ' ' + t('shortcutOther') : ''),
    children: jsx(Pick, { name: t('shortcut'), label: read(state.keys), at, children: () => state.shortcuts.map(id =>
      jsx(Option, { on: state.keys === id, again: state.shortcut === null, label: read(id), onPick: () => void choose(id) }, id)) })
  })
}

/** Greeting, opening, quitting: kept by the app itself. */
function useApp(t) {
  const [refused, setRefused] = useState({})
  const ask = async (cmd, which) => {
    setRefused({})
    const answer = await quiet(cmd, which ? { which } : {})
    if (!answer?.ok) setRefused({ [cmd]: why(answer, t) })
    return Boolean(answer?.ok)
  }
  return [ask, refused]
}

function HelloRow({ state, t }) {
  const [ask, refused] = useApp(t)
  return jsx(Row, { title: t('hello'), sub: t(state.hello ? 'helloYesText' : 'helloNoText'), error: refused.hello, children:
    jsx(Segments, { title: t('hello'), list: [['on', t('helloYes')], ['off', t('helloNo')]], now: state.hello ? 'on' : 'off', onPick: which => void ask('hello', which) }) })
}

/** Where the short press puts the capsule: a Mac app that says where it is. */
function PlaceRow({ state, t }) {
  const [ask, refused] = useApp(t)
  return jsx(Row, { title: t('place'), sub: t('placeText'), error: refused.place, children:
    jsx(Segments, { title: t('place'), list: [['free', t('placeFree')], ['top', t('placeTop')]], now: state.place, onPick: which => void ask('place', which) }) })
}

/** The one fold: what one sets once, or never. A row whose key the state does not have is not shown. */
function Extra({ state, t, open, onOpen, shortcut }) {
  const [ask, refused] = useApp(t)
  const opens = state.autostart
  return jsxs('details', { className: 'tal-more tal-extra', open, onToggle: event => onOpen(event.currentTarget.open), children: [
    jsxs('summary', { children: [chevron, jsxs('span', { children: [t('moreTitle'), ' ', noKeys(state) ? null : jsx('small', { children: t('moreList') })] })] }),
    jsxs('div', { className: 'tal-rows', children: [
      state.shortcuts?.length ? jsx(ShortcutRow, { state, t, at: shortcut }) : null,
      onMac(state) ? jsx(Row, { title: t('slow'), sub: t('slowText'), error: refused.guided, children: jsx(Switch, { title: t('slow'), on: Boolean(state.guided), onClick: () => void ask('guided') }) }) : null,
      opens ? jsx(Row, { title: t('login'), sub: state.behind ? t('quitBehind') : t(opens === 'refused' ? 'loginRefused' : 'loginText'), told: opens === 'refused', error: refused.autostart || refused.quit,
        link: jsx('button', { type: 'button', className: 'tal-inline', onClick: () => void ask('quit').then(done => done && backToTop()), children: t('quit') }),
        children: jsx(Switch, { title: t('login'), on: opens === 'on', onClick: () => void ask('autostart', opens === 'on' ? 'off' : 'on') }) }) : null
    ] })
  ] })
}

const GITHUB = 'https://github.com/otsoa-dubief/talaria'

function Page() {
  const state = useValue($state)
  const say = usePluginI18n(ID)
  const t = wordsFor(say, onMac(state))
  const down = useValue($down)
  const away = useValue($away)
  const [fold, setFold] = useState(false)
  const [aim, setAim] = useState(0) // « choisis un autre raccourci » was pressed
  const settings = useRef(null)
  const title = useRef(null) // of the settings
  const shortcut = useRef(null)
  useEffect(() => {
    void refresh()
  }, [])
  useEffect(() => {
    if (!aim) return
    shortcut.current?.scrollIntoView({ block: 'center' })
    shortcut.current?.focus({ preventScroll: true })
  }, [aim])
  // No Talaria was found here: the buttons and settings are another computer's.
  const where = away && (state || down) ? jsx('p', { className: 'tal-where', children: state?.computer ? t('where').replace('[NAME]', () => state.computer) : t('whereOther') }) : null
  const frame = (tone, mode, body, more) => jsxs('div', { className: 'tal', 'data-tone': tone, style: state?.brain?.color ? { '--tal-color': state.brain.color } : undefined, children: [
    jsx('style', { children: CSS }),
    jsxs('div', { className: 'tal-in', children: [where, body, more] })
  ] })
  // The sphere always has the same place in the tree: from rest to session and back, it is one and the same.
  const sphere = (orb, words, { live, jump = null } = {}) => jsxs(Fragment, { children: [jump, jsxs('main', { 'data-live': live ? '' : undefined, children: [orb, words] })] })
  const plain = (title, text, more) => frame('off', 'idle', sphere(jsx(Orb, { mode: 'idle', tone: 'off' }), jsxs('div', { className: 'tal-head', children: [jsx('h1', { children: title }), jsx('p', { className: 'tal-lead', children: text }), more] })))
  if (down) return plain(t('unreachable'), t('unreachableSub'), jsxs(Fragment, { children: [
    jsx('button', { type: 'button', className: 'tal-go', onClick: () => void refresh(), children: t('retry') }), soft([host.state?.profile?.get?.(), down].filter(Boolean).join(' : '))] }))
  if (!state) return frame('off', 'idle', null)
  if (!state.running && state.supported === false) return plain(t('notMac'), t('notMacSub'))

  if (state.other_profile) {
    const [text, more] = state.updating ? [t('attachingText')] : state.update_error ? failure(state.update_error, 'updateFailed', t) : [t('otherText')]
    return plain(t('otherTitle').replace('[NAME]', () => state.other_profile), text, jsxs(Fragment, { children: [more,
      state.updating ? null : jsx('button', { type: 'button', className: 'tal-go', onClick: () => void quiet('update'), children: t('attachButton') })] }))
  }

  const now = situation(state)
  const { mode, countdown } = state
  const live = now === 'live'
  const out = !state.running
  const tone = live ? (mode === 'confirm' || mode === 'error' ? 'warn' : !state.mic || mode === 'muted' || mode === 'paused' ? 'off' : 'on')
    : now === 'quota' || now === 'error' ? 'warn' : out || now === 'access' ? 'off' : 'on'
  const orb = jsx(Orb, { mode: live ? mode : 'idle', tone, part: mode === 'confirm' && countdown?.total ? countdown.left / countdown.total : null })
  const brain = short => [jsx(BrainRows, { state, t, short }, 'brain'), jsx(ColourRow, { state, t }, 'colour')]
  if (live) return frame(tone, mode, sphere(orb, jsx(Stage, { state, t }), { live }), jsx(Dock, { state, t, settings: brain(true) }))

  const kept = state.brain || {}
  const [model, colour] = brain(false)
  const toSettings = () => {
    settings.current?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' })
    title.current?.focus({ preventScroll: true })
  }
  const jump = out ? null : jsxs('button', { type: 'button', className: 'tal-link tal-jump', onClick: toSettings, children: [t('settings'), chevron] })
  const home = jsx(Home, { state, t, models: go => jsx(Models, { state, t, go }), onShortcut: () => { setFold(true); setAim(aim + 1) } })
  return frame(tone, 'idle', sphere(orb, home, { jump }), jsxs('div', { className: 'tal-about', children: [
    jsxs('div', { className: 'tal-two', children: [jsx(Talk, { state, t }), jsx(Guard, { state, t })] }),
    jsxs('section', { ref: settings, children: [
      out ? note(t('closedSettings')) : jsxs(Fragment, { children: [
        jsx('h2', { ref: title, tabIndex: -1, children: t('settings') }),
        jsxs('div', { className: 'tal-rows', children: [
          kept.engine ? jsx(VoiceRow, { state, t }) : null,
          model,
          state.hello === undefined ? null : jsx(HelloRow, { state, t }),
          colour,
          canHold(state) ? jsx(PlaceRow, { state, t }) : null,
          kept.journal === undefined ? null : jsx(KeepRow, { state, t })
        ] }),
        jsx(Extra, { state, t, open: fold, onOpen: setFold, shortcut })
      ] }),
      jsxs('footer', { className: 'tal-foot', children: [
        jsx('span', { children: ['Talaria', state.version].filter(Boolean).join(' ') }),
        jsx('a', { href: GITHUB, target: '_blank', rel: 'noreferrer', onClick: event => { if (host.openExternal) { event.preventDefault(); host.openExternal(GITHUB) } }, children: t('source') })
      ] })
    ] })
  ] }))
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
      if (behind()) return void refresh()
      if (next && typeof next === 'object' && 'phase' in next && !route) {
        $state.set(next)
        $down.set('')
      }
    })
    void refresh()
    for (const name of ['connectionId', 'profile']) host.state?.[name]?.listen?.(() => void refresh())
    ctx.setInterval(() => void refresh(), 15000) // when the live link is down
    ctx.setInterval(() => void follow(), 1000) // no live link from another machine's agent
  }
}
