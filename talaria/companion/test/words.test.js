const test = require('node:test')
const assert = require('node:assert')
const { keepsTask, isFiller, isStop, isRefusal, isBareRefusal, clean, describe, useLanguage, WORDS } = require('../lib/words')

test('a filler, a reaction or a question about the task leaves it running', () => {
  for (const words of ['Du coup', 'euh bon', 'ok merci', "T'en es où ?", "t'attends quoi là", 'c\'est long']) {
    assert.ok(keepsTask(words), words)
  }
  assert.ok(isFiller('du coup') && !isFiller("t'en es où ?"))
})

test('a correction or a new request replaces it', () => {
  for (const words of ['Non, plutôt Safari', 'ouvre Notes', 'annule', 'la météo à Paris']) {
    assert.ok(!keepsTask(words), words)
  }
})

test('an order said as a question replaces the task; a plain question leaves it running', () => {
  for (const words of ['Tu peux ouvrir Notes ?', 'Ouvre Safari, tu peux ?', 'Tu peux regarder la météo ?',
    'Can you open Notes?', 'Kannst du Notes öffnen?', 'Écris quoi de neuf à Paul']) {
    assert.ok(!keepsTask(words), words)
  }
  for (const words of ['Quelle heure est-il ?', "Tu peux me dire où t'en es ?"]) assert.ok(keepsTask(words), words)
})

test('a polite stop is a stop', () => {
  for (const words of ['Tu peux arrêter ?', "Est-ce que tu peux t'arrêter s'il te plaît ?", 'Can you stop?', 'Non, stop', 'Talaria, stop.', 'Nein, stopp!']) {
    assert.ok(isStop(words), words)
  }
  for (const words of ["N'arrête pas de défiler", 'Tu peux arrêter de défiler ?']) assert.ok(!isStop(words), words)
})

test('what the capsule shows reads cleanly (seen on 21/12)', () => {
  const { tidy, spaced } = require('../lib/words')
  assert.strictEqual(tidy('Super . Fin de session'), 'Super. Fin de session')
  assert.strictEqual(tidy('Clique sur « Réglages »sur cette page ?'), 'Clique sur « Réglages » sur cette page ?')
  assert.strictEqual(clean('— Ah, pas de souci.'), 'Ah, pas de souci.')
  assert.strictEqual(clean('. J’y vais.'), 'J’y vais.')
  for (const [said, read] of [['-12 °C à Oslo.', '-12 °C à Oslo.'], ['— -3 €', '-3 €'], ['-.5 point', '-.5 point'], ['– 12 œufs', '12 œufs'], ['- 12 œufs', '12 œufs']]) {
    assert.strictEqual(clean(said), read)   // a minus sign is part of the number
  }
  assert.strictEqual(clean('-12 °C'), '-12 °C')
  assert.strictEqual(clean('-.5'), '-.5')
  assert.strictEqual(clean('–12 °C'), '–12 °C')
  assert.strictEqual(clean('. -0.5'), '-0.5')
  assert.strictEqual(clean('- Bonjour'), 'Bonjour')
  assert.strictEqual(clean('- 1. item'), '1. item')
  assert.strictEqual(clean('en bas à gauche.\n\n Je remonte'), 'en bas à gauche.\nJe remonte')
  assert.strictEqual(spaced('Ça va bien, merci !', 'Salut'), ' Salut')
  assert.strictEqual(spaced('Je rem', 'onte'), 'onte')
})

test('a Git Bash path becomes the Windows one, both sides agree (seen on 21/12)', () => {
  const { supportDir, windowsPath } = require('../lib/link')
  assert.strictEqual(windowsPath('/c/Users/khanc/AppData/Roaming'), 'C:\\Users\\khanc\\AppData\\Roaming')
  assert.strictEqual(windowsPath('/cygdrive/d/Data'), 'D:\\Data')
  assert.strictEqual(windowsPath('C:\\Users\\a\\AppData\\Roaming'), 'C:\\Users\\a\\AppData\\Roaming')
  assert.strictEqual(supportDir('win32', { APPDATA: '/c/Users/khanc/AppData/Roaming' }), 'C:\\Users\\khanc\\AppData\\Roaming\\Talaria')
})

test('a choice is said as people talk, in four languages', () => {
  const { pickChoice, isNoChoice, cleanChoices, asCards } = require('../lib/words')
  const places = [{ title: 'Le Mont-Saint-Michel', detail: 'L’île et son abbaye, dans la Manche' },
    { title: 'Mont Saint-Michel de Brasparts', detail: 'La chapelle des monts d’Arrée, dans le Finistère' }]
  const apps = [['Freeform', 'Tableau blanc, dessin à main levée'], ['Aperçu', 'Formes et annotations sur une image'], ['Blender', 'Dessin et modèles en 3D']].map(([title, detail]) => ({ title, detail }))
  const cases = [['le deuxième', places, 2], ['La première.', places, 1], ['celui du Finistère', places, 2], ['Brasparts', places, 2],
    ['the second one', places, 2], ['la segunda', places, 2], ['die zweite bitte', places, 2], ['numéro 2', places, 2],
    ['Aperçu', apps, 2], ['ouvre Blender', apps, 3], ['le dernier', apps, 3], ['deux', apps, 2], ['number three', apps, 3],
    ['le Mont-Saint-Michel', places, 1], ['la seconde', places, 2], ['le deuxième Mont-Saint-Michel', places, 2],
    ['je ne sais pas', apps, 0], ['ouvre deux fenêtres de Safari', apps, 0],
    // seen by the review of 21/12: an action would start on the wrong one
    ['les deux', places, 0], ['los dos', places, 0], ['attends une seconde', places, 0], ['wait a second', places, 0],
    ['non, pas le premier', places, 0], ['pas Freeform', apps, 0], ['surtout pas Blender', apps, 0], ['ferme la dernière fenêtre', apps, 0],
    ['réponds au premier mail', apps, 0], ['le Mont-Saint-Michel ou Brasparts ?', places, 0], ['ferme cette image', apps, 0],
    ['les trois', apps, 0], ['prends-en un', apps, 0], ['c’est quoi la différence ?', apps, 0]]
  for (const [said, choices, expected] of cases) assert.equal(pickChoice(said, choices), expected, said)
  for (const none of ['Aucun', 'aucune des deux', 'laisse tomber', 'none of them', 'ninguno', 'keins davon']) assert.ok(isNoChoice(none), none)
  assert.ok(!isNoChoice('le deuxième') && !isNoChoice('Freeform') && !isNoChoice('aucune idée') && !isNoChoice('aucun autre que le deuxième'))
  assert.deepEqual(cleanChoices([{ title: '  Seul ' }]), [])
  assert.equal(cleanChoices(Array.from({ length: 9 }, (_, i) => ({ title: `App ${i}` }))).length, 6)
  assert.ok(asCards(places) && asCards(apps) && !asCards([...apps, ...places]))
})

test('a search says what it looks for, any other page its site', () => {
  useLanguage('fr')
  assert.equal(describe('open_url', { url: 'https://www.google.com/search?q=Mont-Saint-Michel&udm=2' }), 'Je cherche « Mont-Saint-Michel »')
  assert.equal(describe('open_url', { url: 'www.google.com/search?q=recette+des+cr%C3%AApes' }), 'Je cherche « recette des crêpes »')
  assert.equal(describe('open_url', { url: 'https://www.wikipedia.org/' }), 'J’ouvre www.wikipedia.org')
  assert.equal(describe('ask_agent', { task: 'Range tout' }), 'Je confie ça à ton agent')
})

test('a refusal is heard in the four languages, a yes never is', () => {
  for (const no of ['Non', 'non, attends !', 'Ne l’envoie pas', "n'envoie pas ça", 'Attends', 'pas encore', 'surtout pas', 'un instant',
    'annule', 'stop', 'laisse tomber', 'No, wait', "Don't send it", 'don’t', 'Cancel', 'hold on', 'not yet', 'never mind', 'Wait a second',
    'No lo envíes', 'espera', 'cancela', 'todavía no', 'Nein', 'warte', 'nicht senden', 'Abbrechen', 'Moment mal', 'noch nicht', 'halt']) {
    assert.ok(isRefusal(no), no)
  }
  for (const yes of ['Oui', 'vas-y', 'ok', 'envoie-le', 'oui envoie', 'parfait', 'pas de problème', 'pas de souci, vas-y', 'pourquoi pas',
    'Yes', 'go ahead', 'send it', 'no problem', 'why not', 'sí', 'adelante', 'sin problema', 'no hay problema', 'ja', 'mach das', 'kein Problem', '', 'note']) {
    assert.ok(!isRefusal(yes), yes)
  }
})

test('a bare refusal asks for nothing else; one that goes on is a new request', () => {
  for (const bare of ['Non', 'non attends', 'Ne l’envoie pas', "Don't send it", 'No lo envíes', 'Nicht senden', 'Non non ne le supprime pas !',
    'N’autorise pas', 'Non, ne l’autorise pas', "Don't allow it", 'No lo permitas', 'No lo autorices', 'Nicht erlauben', 'Erlaube das nicht']) assert.ok(isBareRefusal(bare), bare)
  for (const more of ['Non, envoie-le à Paul', 'attends, mets lundi', "don't send it to Paul but to Marie", 'nein, an Klaus', 'Oui']) assert.ok(!isBareRefusal(more), more)
})

test('a sign left at the start goes, a minus stays', () => {
  for (const [said, reads] of [['-12 °C', '-12 °C'], ['−3 degrés', '−3 degrés'], ['-.5', '-.5'], ['-45,20 €', '-45,20 €'], ['-€45', '-€45'], ['-$ 12', '-$ 12'],
    ['— Ah, pas de souci.', 'Ah, pas de souci.'], ['- Ah', 'Ah'], ['- 12 pommes', '12 pommes'], ['. J’y vais.', 'J’y vais.'], ['… 5', '… 5'], ['.5', '.5'], ['— -12 °C', '-12 °C']]) {
    assert.strictEqual(clean(said), reads)
  }
})

test('the Mac refuses on the very same words', () => {
  const fs = require('node:fs')
  const path = require('node:path')
  const swift = fs.readFileSync(path.join(__dirname, '../../app/Sources/TalariaLive/FastPath.swift'), 'utf8')
  const js = fs.readFileSync(path.join(__dirname, '../lib/words.js'), 'utf8')
  const list = (text, start) => [...text.slice(text.indexOf(start), text.indexOf(']', text.indexOf(start))).matchAll(/["']([a-z ]+)["']/g)].map(m => m[1]).sort()
  for (const [here, there] of [['const REFUSALS', 'let refusals'], ['const NOT_REFUSALS', 'let notRefusals'], ['const AROUND_REFUSAL', 'let aroundRefusal'],
    ['const STOPS ', 'let stopWords'], ['const STOP_FILLER ', 'let stopFiller'], ['const UNDO ', 'let undo'], ['const AGENT ', 'let agentWords'],
    ['const YES ', 'let yeses'], ['const BESIDE_YES ', 'let besideYes'], ['const DELETE_YES ', 'let deleteYes'], ['const BESIDE_DELETE ', 'let besideDelete'],
    ['const PAY_YES ', 'let payYes'], ['const BESIDE_PAY ', 'let besidePay'], ['const ALLOW_YES ', 'let allowYes'], ['const BESIDE_ALLOW ', 'let besideAllow'], ['const SEND_YES ', 'let sendYes'], ['const BESIDE_SEND ', 'let besideSend'], ['const HESITATIONS ', 'let hesitations']]) {
    assert.ok(list(js, here).length >= 5, here)
    assert.deepEqual(list(swift, there), list(js, here), there)
  }
})

const { isYes, holdsYes, opensWithYes, leavesQuestion, stopsAll, stopsAgent } = require('../lib/words')
const QUESTION = 'Je supprime « Rapport.pdf » ?'

test('« envoie-le » is a yes to a send only, in the four languages', () => {
  const yes = ['Envoie-le', 'Oui, envoie-la', 'Vas-y, envoie', "Oui, tu peux l'envoyer", 'Publie-le', 'Send it', 'Yes, send it to him', 'Go ahead, send it', 'Post it',
    'Envíalo', 'Sí, envíaselo', 'Publícalo', 'Schick es ab', 'Ja, schick es ihm', 'Sende es']
  useLanguage('es')   // « sí »
  for (const words of yes) {
    assert.ok(isYes(words, "J'envoie", 'send'), words)
    for (const kind of ['pay', 'delete', 'allow']) assert.ok(!isYes(words.replace(/^(Oui|Yes|Sí|Ja|Vas-y|Go ahead),? /, ''), QUESTION, kind), `${words} / ${kind}`)
  }
  useLanguage('fr')
  for (const words of ['Envoie', 'Send', 'Supprime-le', 'Paie-le', 'Oui, mardi', 'Oui, envoie-le à Marie', 'Yes, send it to Marie', "Ne l'envoie pas", 'Tu l’envoies ?']) assert.ok(!isYes(words, "J'envoie", 'send'), words)
  // « Oui, mais… » sends nothing, even when the message has a « mais » of its own.
  for (const words of ['Oui, mais', 'Oui mais…', 'Vas-y, mais', 'Oui, envoie-le, mais…', 'Yes, but', 'Ja, aber']) assert.ok(!isYes(words, "J'envoie « Merci, mais je ne suis pas là. Yes, but no. Ja, aber nein »", 'send'), words)
  for (const [words, stays] of [['Envoie', true], ['Merci', true], ['Euh', true], ['Oui, mardi', false], ['Ok, Paul', false], ['Supprime-le', false]]) assert.equal(leavesQuestion(words, "J'envoie", 'send'), stays, words)
  assert.ok(leavesQuestion('Oui, envoie-le', 'Je clique sur « Envoyer 50 € » ?', 'pay'), 'over a transfer, sending is paying: the question stays')
})

test('the ways people say yes to a send, and what only leaves the question up', () => {
  const yes = {
    fr: ['Oui, envoie maintenant', 'Oui, exactement', 'Exactement', "Oui, c'est parfait", 'Oui, parfait', 'Oui, ça me va', 'Envoie-lui', 'Envoie ça', 'Poste-le', "Oui, tu peux l'envoyer maintenant"],
    en: ['Yes, send it now', 'Yes, looks good', 'Yes, perfect', 'Exactly', "Yes, that's fine", 'Send that'],
    es: ['Sí, perfecto', 'Sí, envíalo ya', 'Dale', 'Sí, está bien'],
    de: ['Ja, schick ab', 'Schick ab', 'Ja, passt', 'Ja, perfekt', 'Ab damit', 'Ja, in Ordnung']
  }
  const stays = { fr: ['Parfait', "C'est bon", 'Ça me va'], en: ['Perfect', 'Looks good'], es: ['Perfecto'], de: ['Passt'] }
  for (const code of Object.keys(yes)) {
    useLanguage(code)
    for (const words of yes[code]) assert.ok(isYes(words, "J'envoie", 'send'), `${code}: ${words}`)
    for (const words of stays[code]) assert.ok(!isYes(words, "J'envoie", 'send') && leavesQuestion(words, "J'envoie", 'send'), `${code}: ${words}`)
  }
  useLanguage('fr')
})

test('a yes may name who gets it, as the question did, and nobody else', () => {
  for (const words of ['Oui, envoie-le à Paul', 'Oui, à Paul Martin', 'Envoie-le à Paul', 'Yes, send it to Paul', 'Ja, schick es an Paul']) {
    assert.ok(isYes(words, "J'envoie", 'send', 'Paul Martin'), words)
    assert.ok(!isYes(words, "J'envoie", 'send'), `${words}: the question named nobody`)
  }
  for (const words of ['Oui, envoie-le à Marie', 'Oui, à Paul Durand', 'Oui, envoie-le à Paul et à Marie', 'Oui, mardi', 'Oui, à']) assert.ok(!isYes(words, "J'envoie", 'send', 'Paul Martin'), words)
  assert.ok(!isYes('À Paul', "J'envoie", 'send', 'Paul Martin') && leavesQuestion('À Paul', "J'envoie", 'send', 'Paul Martin'))
  assert.ok(!leavesQuestion('Oui, à Marie', "J'envoie", 'send', 'Paul Martin'), 'it corrects who gets it')
})

test('a yes to a payment or a deletion: short, whole, in the four languages', () => {
  const yes = {
    fr: ['Oui', 'Oui !', 'Ouais', 'OK', "D'accord", 'Vas-y', 'Oui, vas-y', 'Go', 'Je confirme', 'Bien sûr', 'Fais-le', 'Supprime-le', 'Oui, supprime Rapport.pdf',
      'Oui, supprime le fichier', "Oui, s'il te plaît", 'Oui merci', 'Allez-y', 'Tu peux y aller', 'Tu peux', 'Je veux bien', "Oui, c'est bon", "Oui, c'est ça", 'Euh oui',
      'Ben oui', 'Mais oui', 'Hum, oui', 'Allez, vas-y', 'Ah oui', 'Absolument', 'Oui, tu peux le supprimer', 'Tu peux supprimer', 'Du coup oui'],
    en: ['Yes', 'Yep', 'Sure', 'Of course', 'Go ahead', 'Yes, do it', 'Yes please', 'Please do', "Yes, I'm sure", 'Delete it', 'Yes, delete the file', 'You can', 'Confirm',
      'Absolutely', 'All right', 'Um, yes', 'Yes, you can delete it'],
    es: ['Sí', 'Vale', 'Claro que sí', 'Adelante', 'Sí, bórralo', 'Hazlo', 'De acuerdo', 'Sí, por favor', 'Puedes', 'Pues sí', 'Desde luego', 'Sí, puedes borrarlo'],
    de: ['Ja', 'Ja, bitte', 'Klar', 'Mach das', 'Gerne', 'Mach ruhig', 'Lösch es', 'Ja, die Datei', 'Natürlich', 'Einverstanden',
      'Na klar', 'Genau', 'Aber ja', 'Ja, du kannst es löschen']
  }
  for (const [code, list] of Object.entries(yes)) {
    useLanguage(code)
    for (const words of list) assert.equal(isYes(words, QUESTION, 'delete'), true, `${code}: ${words}`)
  }
  useLanguage('fr')
})

test('anything else is not a yes', () => {
  useLanguage('fr')
  for (const words of ['', 'Merci', 'Super', 'Top', 'Parfait', 'Gracias', "C'est bon", 'Continue', 'Pourquoi pas', 'Euh', 'Oui ?', 'OK ?', 'Oui mais pas celui-là',
    'Non', 'Non oui', 'Oui non', 'Supprime', 'Supprime Rapport.pdf', 'Rapport.pdf', 'Oui, supprime aussi le dossier de Paul', 'Oui et envoie-le à Paul', 'Attends, oui',
    'Ouvre Notes', 'Si', 'Si tu veux', 'Yes but wait', "Don't", 'Ja, aber nicht jetzt', 'Oui mais', 'Mais']) {
    assert.equal(isYes(words, QUESTION, 'delete'), false, words)
  }
})

const PAYMENT = 'Je paie « 45 € » ?'
const ACCESS = '« Zoom » souhaite utiliser votre micro. J’autorise ?'

test('« supprime-le » is a yes to a deletion only, « paie-le » to a payment, « autorise-le » to an access, and each ends the other questions', () => {
  const verbs = {
    fr: [['Supprime-le', 'Efface-le', 'OK supprime', 'Oui, supprime-le', 'Supprime'], ['Paie-le', 'Paye-la', 'OK paie', 'Oui, tu peux payer', 'Achète-le'],
      ['Autorise-le', 'Autorise-les', 'OK autorise', 'Oui, tu peux autoriser', 'Autorise']],
    en: [['Delete it', 'Yes, delete it', 'Delete them'], ['Pay it', 'Yes, pay', 'Buy it'], ['Allow it', 'Yes, allow it', 'Allow']],
    es: [['Bórralo', 'Sí, elimínalo'], ['Págalo', 'Sí, paga'], ['Permítelo', 'Autorízalo', 'Sí, puedes permitirlo']],
    de: [['Lösch es', 'Ja, lösche es'], ['Bezahl es', 'Ja, bezahlen'], ['Erlaub es', 'Ja, erlaube es', 'Zulassen']]
  }
  const asked = [[QUESTION, 'delete'], [PAYMENT, 'pay'], [ACCESS, 'allow']]
  for (const [code, said] of Object.entries(verbs)) {
    useLanguage(code)
    said.forEach((list, own) => asked.forEach(([question, kind], other) => {
      if (own === other) return assert.equal(isYes(list[0], question, kind), true, `${code}: ${list[0]}`)
      for (const words of list) {
        assert.equal(isYes(words, question, kind), false, `${code}: ${words} (${kind})`)
        assert.equal(leavesQuestion(words, question, kind), false, `${code}: ${words} (${kind})`)
      }
    }))
    for (const [words] of said) assert.equal(isYes(words, 'Hermes ?', ''), false, 'none is a yes to anything else: ' + words)
  }
  useLanguage('fr')
})

test('an access: the general yes counts, the verb of the question alone does not', () => {
  useLanguage('fr')
  for (const words of ['Oui', 'Vas-y', 'Oui, autorise', 'Oui, autorise Zoom', "D'accord, tu peux l'autoriser", 'Yes', 'Ja']) assert.equal(isYes(words, ACCESS, 'allow'), true, words)
  for (const words of ['Autorise', "J'autorise", 'Autoriser', 'Zoom', 'Allow', 'Erlauben']) {
    assert.equal(isYes(words, ACCESS, 'allow'), false, words)
    assert.equal(leavesQuestion(words, ACCESS, 'allow'), true, words)
  }
  for (const words of ["N'autorise pas", 'Oui, autorise aussi la caméra', 'Refuse', "Don't allow it"]) assert.equal(isYes(words, ACCESS, 'allow'), false, words)
})

test('the verb of the question, or its own words, are no yes and cancel nothing', () => {
  for (const [words, question, kind] of [['Supprime', QUESTION, 'delete'], ["C'est bon", QUESTION, 'delete'], ['Supprime Rapport.pdf', QUESTION, 'delete'], ['Oui mais', QUESTION, 'delete'],
    ['Delete', QUESTION, 'delete'], ['Lösche', QUESTION, 'delete'], ['Paie', PAYMENT, 'pay'], ['Pay', PAYMENT, 'pay'], ['Lance le paiement', 'Je lance le paiement ?', 'pay'], ['Enfin oui', PAYMENT, 'pay'], ['Euh', PAYMENT, 'pay']]) {
    assert.equal(isYes(words, question, kind), false, words)
    assert.equal(leavesQuestion(words, question, kind), true, words)
  }
  for (const words of ['Ouvre Notes', 'Supprime le dossier de Paul', 'Non', 'Annule', 'Plutôt demain']) assert.equal(leavesQuestion(words, QUESTION, 'delete'), false, words)
})

test('a sentence that holds a yes, or begins with one, is told from one that does not', () => {
  for (const text of ['Autorise-le', 'You can allow it in the settings. Shall I allow this?', 'Je clique sur « OK » ?', 'Je supprime « OK.txt » ?', 'Are you sure?', 'Oui, je le fais ?', 'Je supprime « la photo du mariage » ?', 'Je paie « la facture » ?']) assert.equal(holdsYes(text), true, text)
  for (const text of [QUESTION, ACCESS, 'Je clique sur « Oklahoma » ?', 'Je paie « 45 € » ?', '']) assert.equal(holdsYes(text), false, text)
  assert.equal(opensWithYes('Oui et envoie-le à Paul'), true)
  assert.equal(opensWithYes('Ouvre Notes'), false)
})

test('a stop stops everything, « annule » only what is being asked, and the agent can be named', () => {
  for (const words of ['Stop', 'Arrête', 'Non, stop', 'Para', 'Stopp']) assert.equal(stopsAll(words), true, words)
  for (const words of ['Annule', 'Annuler', 'Cancel', 'Cancela', 'Abbrechen', 'Non, annule', 'Non']) assert.equal(stopsAll(words), false, words)
  for (const words of ["Arrête l'agent", 'Stoppe mon agent', 'Stop my agent', 'Para el agente', 'Stopp den Agenten', 'Stop']) assert.equal(stopsAgent(words), true, words)
  for (const words of ['Agent', "Arrête l'agent et ouvre Notes", "Demande à l'agent d'arrêter la musique"]) assert.equal(stopsAgent(words), false, words)
})

test('no sentence Talaria says itself around a question holds a yes', () => {
  const spoken = require('fs').readFileSync(require('path').join(__dirname, '..', '..', 'brain.py'), 'utf8').replace(/\r\n/g, '\n')
  const wanted = ['hands_first', 'hermes_no', 'ask_delete', 'ask_pay', 'ask_pay_any', 'ask_allow', 'ask_allow_in', 'ask_click', 'ask_keys', 'no_yes', 'unsent', 'moved', 'agent_stopped',
    'ask_run', 'ask_type', 'ask_paste', 'ask_agent', 'ask_send_keys', 'ask_delete_keys', 'ask_site', 'ask_return']
  const texts = Object.values(WORDS).flatMap(w => [w.look, w.kept])
  for (const key of wanted) {
    const row = new RegExp(`"${key}": \\{([^]*?)\\},?\\n`).exec(spoken)
    assert.ok(row, key)
    const found = [...row[1].matchAll(/"(?:fr|en|es|de)": "((?:[^"\\\\]|\\\\.)*)"/g)].map(m => m[1])
    assert.equal(found.length, 4, key)
    texts.push(...found)
  }
  for (const code of ['fr', 'es']) {
    useLanguage(code)
    for (const text of texts) assert.equal(holdsYes(text.replace(/\{name\}/g, 'X')), false, text)
  }
  useLanguage('fr')
})
