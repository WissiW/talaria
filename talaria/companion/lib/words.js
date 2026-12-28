'use strict'
// The few sentences the companion says or shows itself, in the four languages of the Talaria page.

const WORDS = {
  fr: {
    ready: 'Je t’écoute', hello: 'Bonjour !',
    stages: { todo: 'à venir', doing: 'en cours', done: 'fait', skipped: 'sauté', unsure: 'pas vérifié', failed: 'raté' }, connecting: 'Connexion…', working: 'Je m’en occupe…', done: 'C’est fait.',
    stopped: 'Arrêté.', kept: 'Ce message n’est pas parti : ton texte est toujours là.', okay: 'D’accord.', unheard: 'Je n’ai pas bien entendu, tu peux répéter ?',
    noRoute: 'Pas de connexion Internet pour la voix. Vérifie-la, puis réessaie.', voiceNoWay: 'La voix ne passe pas sur ce réseau.', writeMe: 'En attendant, écris-moi ta demande.', noMic: 'Je n’ai pas accès au micro : autorise-le dans les réglages de ton ordinateur.', choiceLost: 'Hermes n’a pas gardé ce choix. Réessaie.',
    failed: 'Je n’y arrive pas : %s.', agentDone: 'Ton agent a fini', agentTold: 'Je confie ça à ton agent', brainError: 'Le cerveau de Talaria : %s',
    voiceLost: 'Connexion à la voix perdue.', brainTimeout: 'Hermes met trop de temps à démarrer. Réessaie dans un instant.', reconnecting: 'Reconnexion…', voiceClosed: 'La session vocale s’est terminée.',
    noProfile: 'Le profil « %s » de Hermes n’existe plus : rattache Talaria à un autre depuis sa page dans Hermes.',
    noHermes: 'Hermes est introuvable. Réinstalle Talaria depuis sa page dans Hermes.',
    micGone: 'Ton micro n’est plus là. Clique sur le bouton du micro pour me reparler.',
    noSound: 'Je n’ai pas pu parler. Vérifie ta connexion et la voix dans Hermes, ou redémarre l’ordinateur. Mes réponses restent à l’écran.',
    muted: 'Micro coupé', placeholder: 'Écris à Talaria…', confirm: 'Échap pour annuler', yes: 'Oui', no: 'Non', look: 'Regarde l’écran : je le fais ?',
    click: 'Je clique sur « %s »', clickAny: 'Je clique', double: 'Je double-clique sur « %s »', right: 'Je fais un clic droit sur « %s »',
    open: 'J’ouvre %s', search: 'Je cherche « %s »', openPage: 'la page', type: 'J’écris', keys: 'J’appuie sur %s', up: 'Je remonte', down: 'Je descends',
    choiceHint: 'Dis son numéro ou son nom, ou clique.', choiceClick: 'Clique, ou rouvre le micro pour répondre.', scroll: 'Je fais défiler', drag: 'Je fais glisser', show: 'Je te montre à l’écran', caption: 'J’affiche un message', wait: 'J’attends',
    unseen: 'Une app ou une page protégée est à l’écran : je continue sans le regarder.',
    close: 'Fermer', behindListen: 'Je t’écoute. Appuie encore quand tu as fini.', behindSearch: 'Je cherche…', behindNothing: 'Je n’ai rien entendu.',
    behindSlow: 'Hermes prépare la transcription. La première fois, ça peut prendre quelques minutes.',
    behindFront: 'Il me faut l’écran. Je le fais devant toi ?', behindApp: 'Tu veux dire %s ?', behindScreen: 'Il me faut l’écran. Ouvre Talaria et redemande-le.', behindNowhere: 'Je ne vois pas ça dans cette fenêtre.', behindAgent: 'Ça, c’est pour ton agent. Ouvre Talaria et redemande-le.', behindRead: 'J’ai ta réponse. Clique pour la lire.',
    titled: 'Une fenêtre a un numéro ou un mot de passe dans son titre : je continue sans regarder l’écran.'
  },
  en: {
    ready: 'Listening', hello: 'Hello!',
    stages: { todo: 'to come', doing: 'under way', done: 'done', skipped: 'skipped', unsure: 'not checked', failed: 'failed' }, connecting: 'Connecting…', working: 'On it…', done: 'Done.',
    stopped: 'Stopped.', kept: 'This message was not sent: your text is still there.', okay: 'Okay.', unheard: 'I didn’t catch that, can you say it again?',
    noRoute: 'No Internet connection for the voice. Check it, then try again.', voiceNoWay: 'The voice cannot get through on this network.', writeMe: 'Meanwhile, type your request.', noMic: 'I cannot use the microphone: allow it in your computer’s settings.', choiceLost: 'Hermes did not keep that choice. Try again.',
    failed: 'I can’t do it: %s.', agentDone: 'Your agent is done', agentTold: 'Handing this to your agent', brainError: 'Talaria’s brain: %s',
    voiceLost: 'Voice connection lost.', brainTimeout: 'Hermes is taking too long to start. Try again in a moment.', reconnecting: 'Reconnecting…', voiceClosed: 'The voice session ended.',
    noProfile: 'Hermes’s “%s” profile no longer exists: attach Talaria to another one from its page in Hermes.',
    noHermes: 'Hermes was not found. Reinstall Talaria from its page in Hermes.',
    micGone: 'Your microphone is gone. Click the microphone button to talk to me again.',
    noSound: 'I could not speak. Check your connection and the voice in Hermes, or restart the computer. My answers stay on the screen.',
    muted: 'Mic off', placeholder: 'Write to Talaria…', confirm: 'Esc to cancel', yes: 'Yes', no: 'No', look: 'Look at the screen: shall I?',
    click: 'Clicking “%s”', clickAny: 'Clicking', double: 'Double-clicking “%s”', right: 'Right-clicking “%s”',
    open: 'Opening %s', search: 'Searching for “%s”', openPage: 'the page', type: 'Typing', keys: 'Pressing %s', up: 'Scrolling up', down: 'Scrolling down',
    choiceHint: 'Say its number or its name, or click.', choiceClick: 'Click one, or turn the mic on to answer.', scroll: 'Scrolling', drag: 'Dragging', show: 'Showing you on screen', caption: 'Showing a message', wait: 'Waiting',
    unseen: 'A protected app or page is on the screen: I carry on without looking at it.',
    close: 'Close', behindListen: 'I’m listening. Press again when you’re done.', behindSearch: 'Searching…', behindNothing: 'I didn’t hear anything.',
    behindSlow: 'Hermes is getting ready to write down your words. The first time, it can take a few minutes.',
    behindFront: 'I need the screen. Shall I do it in front of you?', behindApp: 'Do you mean %s?', behindScreen: 'I need the screen. Open Talaria and ask again.', behindNowhere: 'I don’t see that in this window.', behindAgent: 'That one is for your agent. Open Talaria and ask again.', behindRead: 'I have your answer. Click to read it.',
    titled: 'A window has a number or a password in its title: I carry on without looking at the screen.'
  },
  es: {
    ready: 'Te escucho', hello: '¡Hola!',
    stages: { todo: 'pendiente', doing: 'en curso', done: 'hecho', skipped: 'omitido', unsure: 'sin comprobar', failed: 'fallido' }, connecting: 'Conectando…', working: 'Me encargo…', done: 'Hecho.',
    stopped: 'Detenido.', kept: 'Este mensaje no ha salido: tu texto sigue ahí.', okay: 'De acuerdo.', unheard: 'No te he oído bien, ¿puedes repetir?',
    noRoute: 'Sin conexión a Internet para la voz. Compruébala y vuelve a intentarlo.', voiceNoWay: 'La voz no pasa por esta red.', writeMe: 'Mientras tanto, escríbeme lo que necesitas.', noMic: 'No tengo acceso al micrófono: permítelo en los ajustes de tu ordenador.', choiceLost: 'Hermes no ha guardado esa elección. Vuelve a intentarlo.',
    failed: 'No lo consigo: %s.', agentDone: 'Tu agente ha terminado', agentTold: 'Se lo encargo a tu agente', brainError: 'El cerebro de Talaria: %s',
    voiceLost: 'Conexión de voz perdida.', brainTimeout: 'Hermes tarda demasiado en arrancar. Vuelve a intentarlo en un momento.', reconnecting: 'Reconectando…', voiceClosed: 'La sesión de voz ha terminado.',
    noProfile: 'El perfil «%s» de Hermes ya no existe: vincula Talaria a otro desde su página en Hermes.',
    noHermes: 'No se encuentra Hermes. Reinstala Talaria desde su página en Hermes.',
    micGone: 'Tu micrófono ya no está. Haz clic en el botón del micrófono para volver a hablarme.',
    noSound: 'No he podido hablar. Revisa tu conexión y la voz en Hermes, o reinicia el ordenador. Mis respuestas siguen en la pantalla.',
    muted: 'Micro apagado', placeholder: 'Escribe a Talaria…', confirm: 'Esc para cancelar', yes: 'Sí', no: 'No', look: 'Mira la pantalla: ¿lo hago?',
    click: 'Hago clic en «%s»', clickAny: 'Hago clic', double: 'Hago doble clic en «%s»', right: 'Hago clic derecho en «%s»',
    open: 'Abro %s', search: 'Busco «%s»', openPage: 'la página', type: 'Escribo', keys: 'Pulso %s', up: 'Subo', down: 'Bajo',
    choiceHint: 'Di su número o su nombre, o haz clic.', choiceClick: 'Haz clic, o enciende el micrófono para responder.', scroll: 'Desplazo', drag: 'Arrastro', show: 'Te lo muestro en pantalla', caption: 'Muestro un mensaje', wait: 'Espero',
    unseen: 'Hay una app o una página protegida en la pantalla: sigo sin mirarla.',
    close: 'Cerrar', behindListen: 'Te escucho. Pulsa otra vez cuando termines.', behindSearch: 'Buscando…', behindNothing: 'No he oído nada.',
    behindSlow: 'Hermes prepara la transcripción. La primera vez puede tardar unos minutos.',
    behindFront: 'Necesito la pantalla. ¿Lo hago delante de ti?', behindApp: '¿Quieres decir %s?', behindScreen: 'Necesito la pantalla. Abre Talaria y vuelve a pedirlo.', behindNowhere: 'No veo eso en esta ventana.', behindAgent: 'Eso es para tu agente. Abre Talaria y vuelve a pedirlo.', behindRead: 'Tengo tu respuesta. Haz clic para leerla.',
    titled: 'Una ventana tiene un número o una contraseña en el título: sigo sin mirar la pantalla.'
  },
  de: {
    ready: 'Ich höre zu', hello: 'Hallo!',
    stages: { todo: 'steht an', doing: 'läuft', done: 'erledigt', skipped: 'übersprungen', unsure: 'nicht geprüft', failed: 'fehlgeschlagen' }, connecting: 'Verbinde…', working: 'Ich kümmere mich darum…', done: 'Erledigt.',
    stopped: 'Gestoppt.', kept: 'Diese Nachricht ist nicht rausgegangen: dein Text ist noch da.', okay: 'Okay.', unheard: 'Ich habe dich nicht verstanden, kannst du es wiederholen?',
    noRoute: 'Keine Internetverbindung für die Stimme. Prüfe sie und versuch es noch einmal.', voiceNoWay: 'Die Stimme kommt in diesem Netz nicht durch.', writeMe: 'Schreib mir so lange deine Anfrage.', noMic: 'Ich habe keinen Zugriff auf das Mikrofon: Erlaube es in den Einstellungen deines Computers.', choiceLost: 'Hermes hat diese Auswahl nicht gespeichert. Versuch es noch einmal.',
    failed: 'Das klappt nicht: %s.', agentDone: 'Dein Agent ist fertig', agentTold: 'Ich gebe das deinem Agenten', brainError: 'Talarias Gehirn: %s',
    voiceLost: 'Sprachverbindung verloren.', brainTimeout: 'Hermes braucht zu lange zum Starten. Versuche es gleich noch einmal.', reconnecting: 'Verbindung wird erneuert…', voiceClosed: 'Die Sprachsitzung ist beendet.',
    noProfile: 'Das Hermes-Profil „%s“ gibt es nicht mehr: Verbinde Talaria über seine Seite in Hermes mit einem anderen.',
    noHermes: 'Hermes wurde nicht gefunden. Installiere Talaria über seine Seite in Hermes neu.',
    micGone: 'Dein Mikrofon ist weg. Klick auf die Mikrofontaste, um wieder mit mir zu sprechen.',
    noSound: 'Ich konnte nicht sprechen. Prüfe deine Verbindung und die Stimme in Hermes, oder starte den Computer neu. Meine Antworten stehen weiter auf dem Bildschirm.',
    muted: 'Mikro aus', placeholder: 'Schreib Talaria…', confirm: 'Esc zum Abbrechen', yes: 'Ja', no: 'Nein', look: 'Schau auf den Bildschirm: Soll ich das machen?',
    click: 'Ich klicke auf „%s“', clickAny: 'Ich klicke', double: 'Ich doppelklicke auf „%s“', right: 'Ich rechtsklicke auf „%s“',
    open: 'Ich öffne %s', search: 'Ich suche nach „%s“', openPage: 'die Seite', type: 'Ich schreibe', keys: 'Ich drücke %s', up: 'Ich scrolle hoch', down: 'Ich scrolle runter',
    choiceHint: 'Sag die Nummer oder den Namen, oder klick.', choiceClick: 'Klick darauf, oder schalte zum Antworten das Mikrofon ein.', scroll: 'Ich scrolle', drag: 'Ich ziehe', show: 'Ich zeige es dir', caption: 'Ich zeige eine Nachricht', wait: 'Ich warte',
    unseen: 'Eine geschützte App oder Seite ist auf dem Bildschirm: Ich mache weiter, ohne hinzusehen.',
    close: 'Schließen', behindListen: 'Ich höre zu. Drück noch einmal, wenn du fertig bist.', behindSearch: 'Ich suche…', behindNothing: 'Ich habe nichts gehört.',
    behindSlow: 'Hermes bereitet sich darauf vor, deine Worte aufzuschreiben. Beim ersten Mal kann das ein paar Minuten dauern.',
    behindFront: 'Ich brauche den Bildschirm. Soll ich es vor deinen Augen machen?', behindApp: 'Meinst du %s?', behindScreen: 'Ich brauche den Bildschirm. Öffne Talaria und bitte noch einmal darum.', behindNowhere: 'Das sehe ich in diesem Fenster nicht.', behindAgent: 'Das ist etwas für deinen Agenten. Öffne Talaria und bitte noch einmal darum.', behindRead: 'Ich habe deine Antwort. Klick, um sie zu lesen.',
    titled: 'Ein Fenster hat eine Nummer oder ein Passwort im Titel: Ich mache weiter, ohne auf den Bildschirm zu schauen.'
  }
}

let language = 'fr'

function useLanguage (code) {
  const short = String(code || '').slice(0, 2).toLowerCase()
  language = WORDS[short] ? short : 'en'
  return language
}

function L (key, value) {
  const text = (WORDS[language] && WORDS[language][key]) || WORDS.en[key] || key
  return value === undefined ? text : text.replace('%s', value)
}

const SIGNS = { cmd: 'Ctrl', command: 'Ctrl', meta: 'Ctrl', ctrl: 'Ctrl', control: 'Ctrl', shift: 'Maj', alt: 'Alt', option: 'Alt',
  return: 'Entrée', enter: 'Entrée', tab: 'Tab', escape: 'Échap', esc: 'Échap', delete: 'Suppr', backspace: '⌫',
  up: '↑', down: '↓', left: '←', right: '→' }

function keys (combo) {
  return String(combo || '').toLowerCase().split('+').map(k => k.trim()).filter(Boolean)
    .map(k => SIGNS[k] || (k.length === 1 ? k.toUpperCase() : k)).join('+')
}

/** An action as Talaria says it. What is typed is never repeated. */
function describe (name, args = {}, result = {}) {
  const text = key => {
    const value = typeof args[key] === 'string' ? args[key].trim() : ''
    return value ? value.slice(0, 60) : null
  }
  const target = (typeof result.clicked === 'string' && result.clicked) || text('label')
  switch (name) {
    case 'click':
      if (Number(args.clicks) === 2) return target ? L('double', target) : L('clickAny')
      if (args.button === 'right') return target ? L('right', target) : L('clickAny')
      return target ? L('click', target) : L('clickAny')
    case 'open_app': return L('open', text('name') || 'l’app')
    case 'open_url': {
      let address = null
      try { address = new URL(/^https?:/.test(text('url') || '') ? text('url') : 'https://' + text('url')) } catch (e) {}
      // a search says what it looks for, not « J'ouvre www.google.com »
      const words = address && ['q', 'query', 'search_query', 'p'].map(k => address.searchParams.get(k)).find(Boolean)
      if (words && words.trim()) return L('search', words.trim().slice(0, 60))
      return L('open', (address && address.host) || L('openPage'))
    }
    case 'type_text': return L('type')
    case 'press_keys': return L('keys', keys(text('keys')))
    case 'scroll': return args.direction === 'up' ? L('up') : args.direction === 'down' ? L('down') : L('scroll')
    case 'drag': return L('drag')
    case 'point': case 'draw': return L('show')
    case 'show_text': return L('caption')
    case 'wait': return L('wait')
    case 'ask_agent': return L('agentTold')
    default: return String(name || '').replace(/_/g, ' ')
  }
}

/** What was heard, as one would write it: no "euh", a capital. */
function tidy (heard) {
  let text = String(heard || '').replace(/(^|[\s,])(euh+|heu+|hum+|uh+|um+)(?=[\s,.…!?]|$)[ ,…]*/giu, '$1')
  text = text.replace(/»(?=\p{L})/gu, '» ').replace(/[ \t]+(?=[.,…])/g, '')  // "« Réglages »sur", "Super . Fin"
  text = text.replace(/[ \t\n]{2,}/g, ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** What the voice said, as it reads: no sign left at the start ("— Ah", ". J'y vais"), no blank run. The minus of a
 * number stays ("-12 °C", "–12 °C", "-€45"), and the point of ".5". */
function clean (said) {
  return String(said || '').replace(/[ \t]*\n\s*/g, '\n').replace(/[ \t]{2,}/g, ' ').trim()
    .replace(/^(?:[,;:—\s]|[–-](?!\p{Sc}?\s?[.,]?\d)|[–-](?=\s)|\.(?!\d))+/u, '')
}

/** "merci !" + "Salut Otsoa" → "merci ! Salut Otsoa": two sentences given back to back keep their space. */
function spaced (previous, text) {
  return /[.!?…]$/u.test(previous || '') && /^\p{L}/u.test(text || '') ? ' ' + text : text
}

const ACKNOWLEDGEMENTS = new Set(['ok', 'okay', 'ouais', 'oui', 'merci', 'top', 'super', 'parfait', 'd accord', 'daccord', 'cool',
  'yes', 'yeah', 'thanks', 'thank you', 'great', 'nice', 'vale', 'gracias', 'si', 'danke', 'ja', 'gut', 'alles klar'])

function fold (text) {
  return String(text || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function isAcknowledgement (words) {
  const folded = fold(words)
  return folded.length > 0 && (ACKNOWLEDGEMENTS.has(folded) || folded.split(' ').every(w => ACKNOWLEDGEMENTS.has(w)))
}

/** How a polite request opens (« tu peux… ? », « can you… », « kannst du… »): never the request itself. */
const POLITE = ['est ce que tu peux', 'est ce que tu pourrais', 'tu peux', 'tu pourrais', 'peux tu', 'pourrais tu',
  'je veux que tu', 'je voudrais que tu', 's il te plait', 'stp', 'can you', 'could you', 'would you', 'please',
  'puedes', 'podrias', 'por favor', 'kannst du', 'konntest du', 'bitte']

/** The words without the polite ones, and whether there were any. */
function unwrap (words) {
  let text = ' ' + fold(words) + ' '
  let polite = false
  for (const opener of POLITE) {
    if (text.includes(' ' + opener + ' ')) { polite = true; text = text.split(' ' + opener + ' ').join(' ') }
  }
  return { list: text.split(' ').filter(Boolean), polite }
}

const STOPS = new Set(['stop', 'arrete', 'arretes', 'arreter', 'stoppe', 'stopper', 'annule', 'annuler', 'pause', 'halt',
  'cancel', 'para', 'parar', 'cancela', 'stopp', 'abbrechen'])
const STOP_FILLER = new Set(['non', 'mais', 'bon', 'toi', 't', 'te', 'ca', 'tout', 'ok', 'attends', 'attend', 'c', 'est', 'no',
  'wait', 'now', 'maintenant', 'merci', 'thanks', 'thank', 'you', 'gracias', 'danke', 'nein', 'talaria'])

/** Talaria asked something, with or without choices: the capsule stays open for the answer. */
function isQuestion (text) {
  return /[?？][\s»"”'’)\]]*$/.test(String(text || ''))
}

/** « Stop », « non, stop, arrête », « tu peux t'arrêter ? », « stop, merci »: the polite ones left out, every word is a
 * stop or a filler, one a stop. */
function isStop (words) {
  const { list } = unwrap(words)
  return list.some(w => STOPS.has(w)) && list.every(w => STOPS.has(w) || STOP_FILLER.has(w))
}

/** Said while something is about to be sent, paid, deleted or published: any of these stops it (four languages). */
const REFUSALS = new Set([...STOPS, 'non', 'pas', 'attends', 'attend', 'attendez', 'laisse', 'jamais', 'moment', 'instant', 'seconde',
  'no', 'not', 'don', 'dont', 'nope', 'wait', 'hold', 'never', 'second',
  'espera', 'esperate', 'cancelar', 'anula', 'nunca', 'momento', 'segundo', 'todavia',
  'nein', 'nicht', 'nichts', 'warte', 'warten', 'abbruch', 'nie', 'lass', 'sekunde'])
/** They hold one of those words and mean yes. */
const NOT_REFUSALS = ['pas de probleme', 'pas de souci', 'pourquoi pas', 'no problem', 'no worries', 'why not', 'no hay problema',
  'sin problema', 'por que no', 'kein problem', 'warum nicht']
/** What may stand around a refusal without asking for anything else (« ne l'envoie pas », « don't send it »). */
const AROUND_REFUSAL = new Set([...STOP_FILLER, 'ne', 'n', 'l', 'le', 'la', 'les', 'un', 'une', 'surtout', 'encore', 'tomber', 'du',
  'envoie', 'envoies', 'envoyer', 'paie', 'paye', 'payer', 'supprime', 'supprimer', 'efface', 'effacer', 'publie', 'publier', 'fais', 'faire',
  'autorise', 'autorises', 'autoriser', 'allow', 'authorize', 'permitas', 'permitir', 'autorices', 'autorizar', 'erlaube', 'erlauben', 'zulassen',
  'it', 'that', 'this', 'a', 'on', 'yet', 'mind', 'do', 'please', 'send', 'pay', 'delete', 'publish', 'post',
  'lo', 'los', 'las', 'eso', 'esto', 'envies', 'enviar', 'pagues', 'pagar', 'borres', 'borrar', 'publiques', 'publicar', 'hagas', 'por', 'favor',
  'es', 'das', 'noch', 'mal', 'bitte', 'einen', 'senden', 'sende', 'bezahlen', 'loschen', 'veroffentlichen', 'machen', 'mach'])

/** « Non », « ne l'envoie pas », « don't send it », « warte »: during a countdown or a question, it stops it at once. */
function isRefusal (words) {
  let text = ' ' + fold(words) + ' '
  for (const yes of NOT_REFUSALS) text = text.replace(' ' + yes + ' ', ' ')
  return text.split(' ').some(w => REFUSALS.has(w))
}

/** A refusal and nothing else: no request in it. « Non, envoie-le à Paul » is one. */
function isBareRefusal (words) {
  return isRefusal(words) && fold(words).split(' ').every(w => REFUSALS.has(w) || AROUND_REFUSAL.has(w))
}

/** What is only withdrawn, never everything that runs: during a countdown these are a no. */
const UNDO = new Set(['annule', 'annuler', 'cancel', 'cancela', 'abbrechen'])
const AGENT = new Set(['l', 'mon', 'ton', 'agent', 'the', 'my', 'your', 'el', 'mi', 'agente', 'den', 'dem', 'meinen', 'agenten'])

/** « Stop », « arrête »: everything that runs, the agent in the background too. « Annule » is not one. */
function stopsAll (words) { return isStop(words) && fold(words).split(' ').some(w => STOPS.has(w) && !UNDO.has(w)) }

/** « Arrête l'agent », « stop my agent »: said while one runs. */
function stopsAgent (words) { return stopsAll(fold(words).split(' ').filter(w => !AGENT.has(w)).join(' ')) }

/** What says yes to a payment, a deletion, an access or a send, and lets a command go on. The Mac app holds the same lists. */
const YES = ['oui', 'ouais', 'mais oui', 'ok', 'okay', 'd accord', 'daccord', 'vas y', 'allez y', 'go', 'confirme', 'je confirme', 'valide', 'je valide',
  'bien sur', 'mais bien sur', 'absolument', 'exactement', 'exact', 'tout a fait', 'fais le', 'tu peux', 'tu peux y aller', 'c est ca', 'je veux bien',
  'yes', 'yeah', 'yep', 'yup', 'exactly', 'sure', 'of course', 'absolutely', 'all right', 'alright', 'go ahead', 'go for it', 'do it', 'confirm', 'i confirm', 'confirmed',
  'you can', 'please do', 'i m sure',
  'si', 'vale', 'claro', 'claro que si', 'por supuesto', 'desde luego', 'exacto', 'dale', 'adelante', 'de acuerdo', 'confirmo', 'confirma', 'hazlo', 'puedes',
  'ja', 'aber ja', 'jawohl', 'klar', 'aber klar', 'genau', 'naturlich', 'einverstanden', 'bestatige', 'ich bestatige', 'bestatigen', 'mach', 'mach das', 'mach es',
  'mach ruhig', 'du kannst', 'gerne']
/** A hum before a yes. « Oui mais… » is not one: more is coming. */
const HESITATIONS = ['euh', 'heu', 'hum', 'hmm', 'mmh', 'ben', 'bah', 'ah', 'oh', 'allez', 'du coup', 'um', 'uh', 'pues', 'bueno', 'na', 'ach']
/** What may stand beside a yes, and is none by itself. */
const BESIDE_YES = ['merci', 's il te plait', 'stp', 'please', 'thanks', 'thank you', 'por favor', 'gracias', 'bitte', 'danke', 'talaria', 'bon', 'alors',
  'c est bon', 'c est parfait', 'parfait', 'ca me va', 'maintenant', 'tout de suite', 'perfect', 'looks good', 'sounds good', 'that s fine', 'that s right', 'now',
  'perfecto', 'esta bien', 'ahora', 'ya', 'perfekt', 'passt', 'in ordnung', 'jetzt', 'le', 'la', 'les', 'l', 'y', 'it', 'that', 'the', 'lo', 'el', 'es', 'das', 'den', 'die', 'fichier', 'file', 'datei', 'archivo', 'mail', 'message']
/** « Supprime-le » is a yes to a deletion only, « paie-le » to a payment, « autorise-le » to an access, « envoie-le » to a send. The bare verb is in the
 * question itself: heard alone, it may be the voice's. */
const DELETE_YES = ['supprime le', 'supprime la', 'supprime les', 'efface le', 'efface la', 'efface les', 'delete it', 'delete them', 'borralo', 'borrala',
  'eliminalo', 'eliminala', 'losch es', 'losche es']
const BESIDE_DELETE = ['supprime', 'supprimer', 'efface', 'effacer', 'delete', 'erase', 'remove', 'borra', 'borrar', 'borrarlo', 'elimina', 'eliminar', 'eliminarlo',
  'losch', 'losche', 'loschen']
const PAY_YES = ['paie le', 'paie la', 'paye le', 'paye la', 'pay it', 'pagalo', 'bezahl es', 'bezahle es']
const BESIDE_PAY = ['paie', 'paye', 'payer', 'achete', 'acheter', 'pay', 'buy', 'paga', 'pagar', 'pagarlo', 'compra', 'comprar', 'bezahl', 'bezahle', 'bezahlen',
  'kauf', 'kaufe', 'kaufen']
const ALLOW_YES = ['autorise le', 'autorise la', 'autorise les', 'allow it', 'allow them', 'permitelo', 'permitela', 'autorizalo', 'autorizala', 'erlaub es', 'erlaube es']
const BESIDE_ALLOW = ['autorise', 'autoriser', 'allow', 'authorize', 'permite', 'permitir', 'permitirlo', 'autoriza', 'autorizar', 'autorizarlo', 'erlaub', 'erlaube',
  'erlauben', 'zulassen']
const SEND_YES = ['envoie le', 'envoie la', 'envoie les', 'envoie lui', 'envoie leur', 'envoie ca', 'publie le', 'publie la', 'publie les', 'publie ca', 'poste le', 'poste la',
  'send it', 'send them', 'send that', 'post it', 'post that', 'publish it',
  'envialo', 'enviala', 'enviaselo', 'mandalo', 'mandaselo', 'publicalo', 'publicala', 'schick es', 'schick es ab', 'schicke es', 'schicke es ab', 'schick ab', 'schicke ab', 'ab damit', 'sende es']
const BESIDE_SEND = ['envoie', 'envoyer', 'lui', 'leur', 'publie', 'publier', 'send', 'to him', 'to her', 'to them', 'post', 'publish', 'envia', 'enviar', 'enviarlo',
  'manda', 'mandar', 'publica', 'publicar', 'publicarlo', 'schick', 'schicke', 'schicken', 'abschicken', 'ihm', 'ihr', 'ihnen', 'sende', 'senden', 'veroffentlichen']
const KINDS = { delete: [DELETE_YES, BESIDE_DELETE], pay: [PAY_YES, BESIDE_PAY], allow: [ALLOW_YES, BESIDE_ALLOW], send: [SEND_YES, BESIDE_SEND] }

/** The words without these phrases, the longest first; null when none was there. « Si » is a yes in Spanish only. */
function without (text, phrases) {
  let left = ` ${text} `
  let found = false
  for (const phrase of [...phrases].sort((a, b) => b.length - a.length)) {
    if (phrase === 'si' && language !== 'es') continue
    while (left.includes(` ${phrase} `)) { left = left.replace(` ${phrase} `, ' | '); found = true }
  }
  return found ? left : null
}

/** Nothing in these words but those phrases and the question's own words. */
function onlyThese (text, phrases, question) {
  const about = new Set(fold(question).split(' '))
  return (without(text, phrases) || text).split(' ').every(w => !w || w === '|' || about.has(w))
}

/** « À Paul », « to Paul Martin »: a yes may say again who gets it, by that name. */
function naming (to) {
  const name = fold(to)
  return name ? [name, ...name.split(' ')].flatMap(n => [n, `a ${n}`, `to ${n}`, `an ${n}`]) : []
}

/** They speak of paying when the question is about deleting, or of any other kind than its own. Not of sending: a transfer is sent too. */
function speaksOfTheOther (words, kind) {
  if (!KINDS[kind]) return false
  return without(fold(words), Object.keys(KINDS).filter(other => other !== kind && other !== 'send').flatMap(other => KINDS[other].flat())) !== null
}

/** A real yes to `question`, about a payment (`kind` "pay"), a deletion ("delete"), an access ("allow") or a send ("send"): short and whole, nothing else in it
 * but a politeness, a hum, the question's own words or, to a send, who the question said gets it (`to`). */
function isYes (words, question = '', kind = '', to = '') {
  // « Oui, mais… », « envoie-le, mais… » is not said to the end, even when the question has a « mais » of its own.
  const said = fold(words).split(' '), but = said.findIndex(word => ['mais', 'but', 'pero', 'aber'].includes(word))
  if ((but > 0 && isYes(said.slice(0, but).join(' '), question, kind, to)) || isRefusal(words) || isQuestion(words) || speaksOfTheOther(words, kind)) return false
  const [yes, beside] = KINDS[kind] || [[], []]
  const rest = without(fold(words), [...YES, ...yes])
  return rest !== null && onlyThese(rest.trim(), [...BESIDE_YES, ...HESITATIONS, ...beside, ...naming(to)], question)
}

/** One of those is somewhere in the sentence: said by the voice, the microphone could take it for the user's. */
function holdsYes (text) { return without(fold(text), [...YES, ...Object.values(KINDS).flatMap(([yes]) => yes)]) !== null }

/** « Oui, et envoie-le à Paul »: a yes with something else behind it. Not one, and not a no either. */
function opensWithYes (words) {
  const text = ` ${fold(words)} `
  return !isRefusal(words) && YES.some(yes => (yes !== 'si' || language === 'es') && text.startsWith(` ${yes} `))
}

/** Neither a yes nor anything else to do: the question stays up. Its own verb alone (« supprime ») is one of those. Over a send,
 * « Oui, mardi » is not: it corrects what leaves. */
function leavesQuestion (words, question = '', kind = '', to = '') {
  if (isRefusal(words) || speaksOfTheOther(words, kind)) return false
  const [yes, beside] = KINDS[kind] || [[], []]
  return isFiller(words) || kind !== 'send' && opensWithYes(words) || onlyThese(fold(words), [...YES, ...yes, ...BESIDE_YES, ...HESITATIONS, ...beside, ...naming(to), ...FILLERS], question)
}

/** « Euh », « du coup »: not even a word about it. */
function isHum (words) { return fold(words).split(' ').every(w => !w || FILLERS.has(w) || HESITATIONS.includes(w)) }

/** Verbs that start an order: « ouvre… », « open… », « abre… », « öffne… ». After a polite opener the infinitive
 * counts too, wherever it stands (« tu peux ouvrir Notes ? », « kannst du Notes öffnen? »). */
const ORDERS = new Set(['ouvre', 'ferme', 'quitte', 'clique', 'appuie', 'tape', 'ecris', 'saisis', 'va', 'vas', 'cherche',
  'recherche', 'trouve', 'mets', 'selectionne', 'coche', 'decoche', 'lance', 'demarre', 'affiche', 'montre', 'cree', 'ajoute',
  'supprime', 'efface', 'envoie', 'reponds', 'transfere', 'copie', 'colle', 'defile', 'descends', 'remonte', 'calcule',
  'remplis', 'change', 'active', 'desactive', 'joue', 'agrandis', 'reduis', 'deplace', 'renomme', 'telecharge',
  'enregistre', 'imprime', 'lis', 'traduis', 'resume', 'programme', 'planifie', 'valide', 'zoome', 'regarde', 'reviens',
  'open', 'close', 'quit', 'click', 'type', 'write', 'go', 'search', 'find', 'show', 'create', 'add', 'delete', 'send',
  'scroll', 'select', 'press', 'play', 'save', 'print', 'look', 'check', 'read',
  'abre', 'cierra', 'haz', 'busca', 'escribe', 'pulsa', 'envia', 'pon', 'muestra', 've', 'borra', 'guarda',
  'offne', 'klick', 'klicke', 'schreib', 'schreibe', 'such', 'suche', 'zeig', 'zeige', 'geh', 'mach', 'sende', 'speichere'])
const INFINITIVES = new Set(['ouvrir', 'fermer', 'quitter', 'cliquer', 'appuyer', 'taper', 'ecrire', 'saisir', 'aller',
  'chercher', 'rechercher', 'trouver', 'mettre', 'selectionner', 'cocher', 'lancer', 'afficher', 'montrer', 'creer',
  'ajouter', 'supprimer', 'effacer', 'envoyer', 'repondre', 'copier', 'coller', 'defiler', 'descendre', 'remonter',
  'calculer', 'remplir', 'changer', 'activer', 'desactiver', 'jouer', 'enregistrer', 'imprimer', 'valider', 'renommer',
  'telecharger', 'deplacer', 'regarder', 'lire', 'traduire', 'resumer', 'programmer', 'planifier', 'arreter', 'revenir',
  'abrir', 'cerrar', 'hacer', 'buscar', 'escribir', 'pulsar', 'enviar', 'poner', 'mostrar', 'borrar', 'guardar',
  'offnen', 'schliessen', 'klicken', 'schreiben', 'suchen', 'zeigen', 'gehen', 'machen', 'senden', 'speichern'])
const LEADS = new Set(['et', 'puis', 'ensuite', 'alors', 'maintenant', 'bon', 'ok', 'du', 'coup', 'euh', 'talaria', 'and',
  'then', 'so', 'now', 'y', 'luego', 'und', 'dann'])

/** An order to act, even said as a question: it replaces a running task. */
function isImperative (words) {
  const { list, polite } = unwrap(words)
  while (list.length && LEADS.has(list[0])) list.shift()
  return list.length > 0 && (ORDERS.has(list[0]) || (polite && list.some(w => INFINITIVES.has(w))))
}

const FILLERS = new Set(['du', 'coup', 'euh', 'heu', 'hum', 'bon', 'ben', 'bah', 'alors', 'voila', 'bref', 'enfin', 'hmm', 'so',
  'well', 'um', 'uh', 'like', 'pues', 'bueno', 'also', 'naja', 'tu', 'je'])
const ABOUT_TASK = [' t en es ', ' tu en es ', ' ca avance ', ' c est long ', ' t attends ', ' tu attends ', ' how long ',
  ' are you done ', ' what are you doing ']
const QUESTIONS = [...ABOUT_TASK, ' quoi ', ' pourquoi ', ' what are you ']
const CORRECTIONS = ['non', 'no', 'pas ca', 'plutot', 'laisse tomber', 'annule', 'attends', 'cancel', 'instead', 'wait']

/** Words said while a task runs that leave it running: a filler (« du coup »), a reaction, a question about it
 * (« t'en es où ? ») or any other question (answered once the task is done). An order, even said as a question
 * (« tu peux ouvrir Notes ? »), a correction (« non, plutôt… ») or anything else is a new request. */
function keepsTask (words) {
  const folded = fold(words)
  if (!folded) return true
  if (ABOUT_TASK.some(q => (' ' + folded + ' ').includes(q))) return true
  if (isImperative(words)) return false
  if (CORRECTIONS.some(c => folded === c || folded.startsWith(c + ' '))) return false
  if (isAcknowledgement(words) || folded.split(' ').every(w => FILLERS.has(w))) return true
  return String(words).trim().endsWith('?') || QUESTIONS.some(q => (' ' + folded + ' ').includes(q))
}

/** Nothing but fillers or a reaction: not worth telling the brain. */
function isFiller (words) {
  const folded = fold(words)
  return !folded || isAcknowledgement(words) || folded.split(' ').every(w => FILLERS.has(w))
}

// ── Choices: the brain asked which one; the user answers « le deuxième », by name, or « aucun » ──

function table (rows) {
  const out = new Map()
  for (const [n, names] of rows) for (const name of names) out.set(name, n)
  return out
}

const ORDINALS = table([
  [1, ['premier', 'premiere', '1er', '1ere', 'first', 'primero', 'primera', 'primer', 'erste', 'ersten', 'erster', 'erstes']],
  [2, ['deuxieme', 'second', 'seconde', '2e', '2eme', 'segundo', 'segunda', 'zweite', 'zweiten', 'zweiter', 'zweites']],
  [3, ['troisieme', '3e', '3eme', 'third', 'tercero', 'tercera', 'tercer', 'dritte', 'dritten', 'dritter', 'drittes']],
  [4, ['quatrieme', '4e', '4eme', 'fourth', 'cuarto', 'cuarta', 'vierte', 'vierten', 'vierter']],
  [5, ['cinquieme', '5e', '5eme', 'fifth', 'quinto', 'quinta', 'funfte', 'funften', 'funfter']],
  [6, ['sixieme', '6e', '6eme', 'sixth', 'sexto', 'sexta', 'sechste', 'sechsten', 'sechster']],
  [0, ['dernier', 'derniere', 'last', 'ultimo', 'ultima', 'letzte', 'letzten', 'letzter']]
])
// « deux », « 2 », « number two »; never « un » or « one », articles far more often (« prends-en un », « the second one »)
const NUMBERS = table([
  [1, ['1', 'eins']], [2, ['2', 'deux', 'two', 'dos', 'zwei']], [3, ['3', 'trois', 'three', 'tres', 'drei']],
  [4, ['4', 'quatre', 'four', 'cuatro', 'vier']], [5, ['5', 'cinq', 'five', 'cinco', 'funf']], [6, ['6', 'six', 'seis', 'sechs']]
])
const CHOICE_FILLER = new Set(['le', 'la', 'l', 'du', 'de', 'd', 'celui', 'celle', 'ci', 'numero', 'choix', 'option', 'plutot',
  'alors', 'euh', 'ok', 'oui', 'prends', 'choisis', 'ouvre', 'mets', 'va', 'pour', 'stp', 'svp', 's', 'il', 'te', 'vous', 'plait',
  'merci', 'en', 'the', 'one', 'number', 'take', 'pick', 'open', 'please', 'yes', 'that', 'el', 'lo', 'opcion', 'toma', 'elige',
  'abre', 'por', 'favor', 'si', 'der', 'die', 'das', 'den', 'dem', 'nummer', 'nimm', 'offne', 'bitte', 'ja'])
// « second » is also a moment (« une seconde », « wait a second »): a place only after « le », « la », « the »
const ARTICLES = new Set(['le', 'la', 'l', 'the', 'el', 'der', 'die', 'das', 'den', 'dem'])
// Never a pick: a « not », more than one (« les deux », « both »), a hesitation between two (« … ou Brasparts ? »)
const NEVER = new Set(['pas', 'non', 'ni', 'not', 'no', 'nicht', 'kein', 'keine', 'ninguno', 'nunca', 'jamais', 'never', 'sauf',
  'except', 'les', 'los', 'las', 'both', 'beide', 'beiden', 'ambos', 'ambas', 'tous', 'toutes', 'all', 'alle', 'todos', 'todas',
  'ou', 'or', 'oder', 'o'])
const NONE = ['aucun', 'aucune', 'ni l un ni l autre', 'laisse tomber', 'none', 'neither', 'never mind', 'nevermind', 'forget it',
  'ninguno', 'ninguna', 'dejalo', 'da igual', 'keins', 'keiner', 'keine', 'vergiss es']
const AROUND_NONE = new Set(['des', 'deux', 'de', 'ceux', 'celles', 'ci', 'la', 'non', 'merci', 'alors', 'bon', 'euh', 'ok', 'of',
  'them', 'no', 'thanks', 'los', 'las', 'dos', 'davon', 'nein', 'danke', 'gracias'])

const tokens = text => fold(text).split(' ').filter(Boolean)

/** The choice the words pick, from 1; 0 unless they clearly name one and say nothing else (an action may start on it at
 *  once, so « ferme la dernière fenêtre » or « une seconde » must never count). Same rules as the Mac app. */
function pickChoice (said, choices) {
  if (!choices || !choices.length) return 0
  const heard = tokens(said)
  if (!heard.length || heard.length > 7 || heard.some(w => NEVER.has(w))) return 0
  const place = n => { const index = n === 0 ? choices.length : n; return index >= 1 && index <= choices.length ? index : 0 }
  const own = choice => new Set(tokens(`${choice.title} ${choice.detail || ''}`))
  const fits = (index, used) => { const mine = own(choices[index - 1]); return heard.filter(w => !CHOICE_FILLER.has(w) && !used.includes(w)).every(w => mine.has(w)) }
  const places = []
  heard.forEach((word, i) => {
    if (!ORDINALS.has(word)) return
    if (word.startsWith('second') && (i === 0 || !ARTICLES.has(heard[i - 1]))) return
    places.push([ORDINALS.get(word), word])
  })
  if (places.length) {
    const index = new Set(places.map(p => p[0])).size === 1 ? place(places[0][0]) : 0
    return index && fits(index, places.map(p => p[1])) ? index : 0
  }
  const rest = heard.filter(w => !CHOICE_FILLER.has(w))
  if (rest.length === 1 && NUMBERS.has(rest[0])) return place(NUMBERS.get(rest[0]))
  if (!rest.length) return 0
  const exact = choices.map((c, i) => [i + 1, tokens(c.title).filter(w => !CHOICE_FILLER.has(w)).join(' ')]).filter(([, t]) => t === rest.join(' '))
  if (exact.length === 1) return exact[0][0]
  const matching = choices.map((c, i) => [i + 1, own(c)]).filter(([, mine]) => rest.every(w => mine.has(w)))
  return matching.length === 1 ? matching[0][0] : 0
}

/** « Aucun », « aucun des deux », « laisse tomber », « none of them »: the whole sentence, not « aucune idée ». */
function isNoChoice (said) {
  return NONE.includes(tokens(said).filter(w => !AROUND_NONE.has(w)).join(' '))
}

/** The brain's choices, as the capsule shows them: 2 to 6, each with a title. */
function cleanChoices (raw) {
  const out = []
  for (const item of Array.isArray(raw) ? raw.slice(0, 6) : []) {
    const title = String((item && item.title) || '').trim()
    if (title) out.push({ title: title.slice(0, 60), detail: String((item && item.detail) || '').trim().slice(0, 90), ...(item.reads ? { reads: String(item.reads) } : {}) })
  }
  return out.length >= 2 ? out : []
}

/** A few short choices read best as cards above the capsule; more, or longer, as a list inside it. */
function asCards (choices) {
  return choices.length <= 3 && choices.every(c => c.title.length <= 30 && c.detail.length <= (choices.length === 3 ? 56 : 80))
}

module.exports = { L, useLanguage, describe, tidy, clean, spaced, keys, fold, isAcknowledgement, isStop, isRefusal, isBareRefusal, isImperative, keepsTask, isFiller, isYes, holdsYes, opensWithYes, leavesQuestion, isHum, stopsAll, stopsAgent, WORDS,
  pickChoice, isNoChoice, cleanChoices, asCards, isQuestion }
