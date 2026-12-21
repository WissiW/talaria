const test = require('node:test')
const assert = require('node:assert')
const { keepsTask, isFiller, isStop } = require('../lib/words')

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
  for (const words of ['Tu peux arrêter ?', "Est-ce que tu peux t'arrêter s'il te plaît ?", 'Can you stop?', 'Non, stop']) {
    assert.ok(isStop(words), words)
  }
  for (const words of ["N'arrête pas de défiler", 'Tu peux arrêter de défiler ?']) assert.ok(!isStop(words), words)
})

test('what the capsule shows reads cleanly (seen on 21/12)', () => {
  const { tidy, clean, spaced } = require('../lib/words')
  assert.strictEqual(tidy('Super . Fin de session'), 'Super. Fin de session')
  assert.strictEqual(tidy('Clique sur « Réglages »sur cette page ?'), 'Clique sur « Réglages » sur cette page ?')
  assert.strictEqual(clean('— Ah, pas de souci.'), 'Ah, pas de souci.')
  assert.strictEqual(clean('. J’y vais.'), 'J’y vais.')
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
