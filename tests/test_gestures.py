"""Everyday gestures, understood without a model. A wrong one fails here; a missed one (the model takes it) is only counted."""
import pytest

from talaria import gestures
from talaria.gestures import later, parse


def by(n): return {"do": "sound", "by": n}
def just(n): return {"do": "sound", "by": n, "exact": True}   # a number of the user's own
def to(n): return {"do": "sound", "to": n}
def music(act, named=True): return {"do": "music", "act": act, "named": named}
def page(name=""): return {"do": "open", "settings": name}
def app(name, article=False): return ("app", name, article)
def site(name): return ("site", name)


DOWN, UP, A_BIT_DOWN, A_BIT_UP = by(-12), by(12), by(-6), by(6)
MUTE, BACK = {"do": "sound", "act": "mute"}, {"do": "sound", "act": "unmute"}
PAUSE, PLAY, NEXT, PREVIOUS = music("pause"), music("play"), music("next"), music("previous")
JUST_PAUSE = music("pause", named=False)

# What the computer has: an opening is one of these names exactly, or it is nobody's.
APPS = ["Notes", "Notas", "Notizen", "Safari", "Google Chrome", "Passwords", "Microsoft Word", "Photos", "Mail", "Calculette", "Moniteur d activite",
        "Visual Studio Code", "Musique", "Spotify", "Good Notes", "Super Notes", "App Store", "Calendrier", "Terminal"]


def exact(g):
    """The app that opens for these names, as the Mac's strict search will: the same name, or the same letters."""
    for name in g.get("names", ()):
        for one in APPS:
            if name.replace(" ", "") == gestures.fold(one).replace(" ", ""):
                return one


def same(got, want):
    if isinstance(want, tuple) and got and got["do"] == "open" and "names" in got:
        if want[0] == "site":
            return got["url"] == gestures.SITES[want[1]] and got["names"][0] == want[1]
        return got["names"][0] == want[1] and got["article"] == want[2] and not got["url"]
    return got == want


# The sentences promised to the user: each one is understood, exactly.
PROMISED = {
    "fr": [
        (DOWN, "baisse le son|OK, merci. Mais baisse le son|baisse encore le son|mets le son plus bas|moins fort|le son est trop fort|baisse la musique|Moins fort s'il te plaît"
               "|Eh, baisse le son|Oh, baisse le son|Tu baisses le son ?|C'est trop fort, baisse"),
        (UP, "plus fort|le son est trop bas|monte le son|Bien, monte le son|Merci bien, monte le son"),
        (A_BIT_DOWN, "Salut, tu peux baisser un peu le son s'il te plaît ?|encore un peu moins fort"), (by(-25), "baisse beaucoup le son"),
        (just(-30), "baisse le son de 30"), (just(-10), "Baisse le son de 10 %"), (just(20), "monte le volume de vingt"),
        (to(30), "mets le son à 30 %|volume 30|Mets le volume à trente pour cent|mets le son à... euh, trente"), (to(35), "mets le son à trente-cinq"),
        (to(100), "mets le son à fond|Monte le son à fond"), (to(50), "mets le son à moitié"), (to(0), "mets le son à zéro|mets le son à 0"), (to(5), "mets le son à 5 %"),
        (MUTE, "coupe le son|tu peux couper le son ?"), (BACK, "remets le son"),
        (app("notes"), "ouvre Notes|ouvre l'appli Notes|ouvre-moi Notes|ouvre l'application Notes|Tu peux m'ouvrir Notes ?"),
        (app("safari"), "salut, tu peux ouvrir Safari s'il te plaît ?|Bonjour Talaria, ouvre Safari"), (app("moniteur d activite"), "ouvre Moniteur d'activité"),
        (app("photos", True), "ouvre les photos"), (app("app store"), "ouvre App Store"), (app("super notes"), "ouvre Super Notes"), (app("word"), "ouvre Word"),
        (page(), "salut, tu peux ouvrir les réglages s'il te plaît ?|ouvre-moi les réglages|va dans les réglages|ouvre les réglages de l'ordinateur"), (page("sound"), "ouvre les réglages du son"),
        (site("youtube"), "ouvre YouTube"), (site("gmail"), "va sur Gmail"),
        (PAUSE, "mets la musique en pause|arrête la musique|coupe la musique|Coupe cette musique"), (JUST_PAUSE, "pause|mets pause|mets en pause"), (PLAY, "remets la musique|lance la musique"),
        (NEXT, "chanson suivante|musique suivante|passe à la chanson suivante|change de chanson"), (PREVIOUS, "titre précédent"),
    ],
    "en": [
        (DOWN, "turn the volume down|turn it down|the volume is too loud|Oh, turn it down"), (UP, "louder|turn it up|Thanks a lot, turn it up"), (A_BIT_UP, "Can you turn the sound up a bit?"), (A_BIT_DOWN, "Could you turn it down a bit?"),
        (to(40), "set the volume to 40"), (to(50), "volume at half"), (to(35), "set the volume to thirty-five percent"), (just(-20), "Turn the volume down by 20 percent"),
        (MUTE, "mute the sound"), (BACK, "turn the sound back on|unmute the sound"),
        (app("notes"), "open the Notes app|open Notes"), (app("good notes"), "open Good Notes"), (page("wifi"), "open the Wi-Fi settings"), (page(), "Hi, could you open the settings please"),
        (site("netflix"), "go to Netflix"), (PAUSE, "pause the music|Turn off the music|Turn that music off"), (PLAY, "resume the music"), (NEXT, "next song|skip this song|play the next song"), (PREVIOUS, "previous song"),
    ],
    "es": [
        (DOWN, "baja el volumen|el volumen está muy alto|Bájale el volumen"), (A_BIT_DOWN, "Hola, ¿puedes bajar un poco el volumen, por favor?"), (UP, "sube el volumen|Súbele el volumen"),
        (to(20), "pon el volumen al 20 por ciento"), (to(45), "pon el volumen al cuarenta y cinco"), (to(30), "Pon el volumen en 30"), (MUTE, "quita el sonido|Quítale el volumen"), (BACK, "vuelve a poner el sonido"),
        (app("safari"), "abre Safari"), (app("notas"), "¿puedes abrir la aplicación de Notas?"), (page("bluetooth"), "abre los ajustes de Bluetooth"), (site("youtube"), "abre YouTube"),
        (PAUSE, "pausa la música"), (NEXT, "siguiente canción"), (PREVIOUS, "canción anterior"),
    ],
    "de": [
        (DOWN, "mach leiser|Mach den Ton leiser|der Ton ist zu laut|Mach's leiser|Ach, mach leiser|Mach doch mal leiser"), (UP, "Ton lauter|lauter"), (A_BIT_UP, "Mach die Musik ein bisschen lauter"),
        (to(30), "Lautstärke auf dreißig|Kannst du bitte die Lautstärke auf 30 Prozent stellen?"), (to(35), "stell den Ton auf fünfunddreißig"),
        (MUTE, "Ton aus|mach den Ton aus"), (BACK, "Ton wieder an"), (app("notizen"), "öffne Notizen|Kannst du bitte Notizen öffnen?"), (app("safari"), "mach Safari auf"),
        (page(), "öffne die Systemeinstellungen"), (page("wifi"), "öffne die WLAN-Einstellungen"), (page("sound"), "Kannst du die Toneinstellungen öffnen?"),
        (site("google maps"), "öffne Google Maps"), (PAUSE, "mach die Musik aus|halt die Musik an|mach die Musik auf Pause|Kannst du die Musik auf Pause machen?"), (PLAY, "spiel die Musik weiter"), (NEXT, "nächstes Lied"), (PREVIOUS, "vorheriges Lied"),
    ],
}

# Other ways to say them. The model takes the ones that are missed: they are counted, and printed with `pytest -s`.
ALSO = {
    "fr": [
        (DOWN, "Tu peux baisser le son s'il te plaît ?|Du coup, tu peux baisser le son, là ?|Bon ben baisse le son|Vas-y, baisse le son|Baisse le son, vite|c'est trop fort, baisse le son|"
               "Le son est trop fort, tu peux baisser ?|baisse le son de l'ordinateur|baisse le son du Mac|la musique est trop forte|descends le son|baisse le volume de la musique|mets la musique moins fort|"
               "baissez le son|merci de baisser le son|je voudrais que tu baisses le son|moins fort la musique|tu me baisses le son ?|Talaria ? Baisse le son|baisse le le volume"),
        (A_BIT_DOWN, "Tu pourrais baisser un peu le volume ?|Salut, tu peux baisser un peu le son ?|Euh, baisse le... le volume un petit peu|baisse le son d'un cran|le son est un peu trop fort|baisse légèrement le son"),
        (UP, "Tu peux monter le son s'il te plaît ?|Tu pourrais augmenter le volume ?|Super, monte le son|Augmente le volume|Mets plus fort|Encore plus fort|Remonte le son|plus fort, plus fort"),
        (A_BIT_UP, "Bonjour, tu peux monter un peu le son ?|Euh, monte un peu le... le son|Du coup, mets un peu plus fort|remonte un peu le son"), (by(25), "beaucoup plus fort"),
        (to(20), "Volume à 20|baisse le son à 20 %"), (to(40), "Son à 40 %|Volume à 40"), (to(100), "Volume à fond|Mets le son au maximum"), (to(50), "Le son à la moitié|Salut, mets le volume à cinquante pour cent"),
        (to(75), "mets le son à soixante-quinze|mets le son à septante-cinq"), (to(71), "volume à soixante et onze"), (to(92), "mets le son à quatre-vingt-douze"), (to(80), "monte le son jusqu'à 80"), (to(21), "son à vingt et un"),
        (MUTE, "Salut, coupe le son|Euh, coupe le... le son|Coupe le son, là|coupe-moi le son|éteins le son|mets le son en sourdine|désactive le son"),
        (BACK, "Tu peux remettre le son s'il te plaît ?|Réactive le son|Euh, remets le... le son|rallume le son|allume le son"),
        (PAUSE, "Tu peux mettre la musique en pause s'il te plaît ?|Tu peux arrêter la musique ?|Pause la musique|Euh, mets la... la musique en pause|stoppe la musique|mets la chanson en pause"),
        (JUST_PAUSE, "Merci, mets pause|mets sur pause"), (PLAY, "Tu peux relancer la musique s'il te plaît ?|Reprends la musique|Du coup, relance la musique|démarre la musique|continue la musique"),
        (NEXT, "Tu peux passer à la chanson suivante s'il te plaît ?|Salut, mets la chanson suivante|Morceau suivant|Euh, passe à la... la chanson suivante|prochaine chanson|la chanson d'après|change de musique"),
        (PREVIOUS, "Tu peux remettre la chanson précédente s'il te plaît ?|Morceau précédent|Euh, remets la... la chanson précédente|reviens à la chanson précédente|la chanson d'avant"),
        (app("notes"), "Est-ce que tu pourrais m'ouvrir Notes ?|J'aimerais bien que tu ouvres Notes|Ok, merci. Ouvre Notes|Lance Notes|Euh, ouvre... ouvre Notes|Du coup, tu peux ouvrir Notes, là ?|ouvre euh Notes|ouvre Notes pour moi|open Notes"),
        (app("calculette", True), "ouvre la Calculette"), (app("google chrome"), "Tu pourrais lancer Google Chrome"),
        (page(), "Ouvre les Réglages Système|ouvre les paramètres du Mac|ouvre réglages|ouvre les réglages de l'ordinateur s'il te plaît"), (page("wifi"), "ouvre les réglages Wi-Fi|ouvre les réglages du Wi-Fi"),
        (page("display"), "Euh, ouvre les... les réglages de l'écran|ouvre les paramètres d'affichage"), (page("sound"), "Tu peux ouvrir les réglages du son ?|va dans les réglages du son"),
        (site("youtube"), "Tu peux ouvrir YouTube s'il te plaît ?|Va sur YouTube|Euh, ouvre... le site de YouTube|ouvre youtube point com"),
    ],
    "en": [
        (DOWN, "Can you turn the volume down please?|Hi, can you turn the sound down?|OK thanks, but turn it down|Volume down|Quieter|Lower the volume|make it quieter|turn down the music|bring the volume down|the music is too loud|"
               "make the volume lower|turn the volume back down|crank the volume down|turn down the volume of the music|turn my computer's volume down|Baisse le son"),
        (A_BIT_DOWN, "Um, turn the... the volume down a little|So, can you lower the sound a bit?|a bit quieter please|turn the volume down slightly"), (by(-25), "much quieter"),
        (UP, "Can you turn the volume up please?|Okay great, turn it up|Volume up|Raise the volume|crank up the volume|make the music louder|even louder|turn the volume back up|crank it up"),
        (A_BIT_UP, "Could you turn it up a bit?|Hey, turn the sound up a little|So, can you make it a bit louder?|a little louder please"),
        (to(30), "Can you set the volume to 30 percent please?|Set the volume to... um, thirty percent"), (to(50), "Hi, put the volume at fifty percent|turn the volume to half"), (to(20), "Volume 20|turn the volume down to 20"),
        (to(100), "Full volume|turn the volume all the way up"), (to(0), "set the volume to zero|turn the volume all the way down"),
        (MUTE, "Can you mute the sound please?|Sound off|Um, mute the... the sound|turn off the sound|kill the sound"), (BACK, "Hi, turn the sound back on|Sound on|turn on the sound"),
        (PAUSE, "Could you stop the music?|Okay thanks, pause the music|Pause the song|So, can you pause the song?|switch off the music|music off"), (JUST_PAUSE, "pause|pause please"),
        (PLAY, "Can you resume the music please?|Could you play the music again?|Play the music|So, resume the song|start the music"),
        (NEXT, "Can you skip this song please?|Could you play the next song?|Next track|Um, go to the... the next song|So, skip this track|skip to the next song"),
        (PREVIOUS, "Can you go back to the previous song please?|Previous track|Um, play the... the previous song"),
        (app("notes"), "Can you open Notes please?|Could you open Notes for me?|I'd like you to open Notes|Hey Talaria, open Notes|Launch Notes|Start Notes|Um, open... open Notes|open up Notes"),
        (page(), "Open settings|open the settings app|Open system settings|open my computer's settings|go to settings"), (page("sound"), "Can you open the sound settings?"), (page("display"), "Um, open the... the display settings"),
        (site("youtube"), "Can you open YouTube please?|Go to YouTube|Um, open the... the YouTube site"),
    ],
    "es": [
        (DOWN, "¿Puedes bajar el volumen, por favor?|Vale, gracias, pero baja el volumen|Pues, ¿puedes bajar el sonido?|pon el volumen más bajo|bájale al volumen|la música está muy alta"),
        (A_BIT_DOWN, "¿Me bajas un poco el sonido?|Hola, ¿puedes bajar un poco el volumen?|Eh, baja el... el volumen un poco|el volumen está un poco alto"),
        (UP, "¿Puedes subir el volumen, por favor?|Vale, sube el volumen|súbele al volumen|más volumen"), (A_BIT_UP, "¿Me subes un poco el sonido?|Hola, sube un poco el volumen"),
        (to(30), "¿Puedes poner el volumen al 30 por ciento, por favor?|Pon el volumen al... eh, treinta por ciento"), (to(50), "Hola, pon el volumen al cincuenta por ciento|Volumen a la mitad"),
        (to(20), "Volumen al 20"), (to(40), "Volumen a 40"), (to(100), "Volumen al máximo|pon el volumen a tope"), (to(22), "volumen al veintidós"),
        (MUTE, "¿Puedes silenciar el sonido, por favor?|¿Puedes quitar el sonido?|Hola, silencia el sonido|Eh, quita el... el sonido|Pues, silencia el volumen|apaga el sonido"),
        (BACK, "¿Puedes volver a poner el sonido, por favor?|Activa el sonido|Eh, activa el... el sonido"),
        (PAUSE, "¿Puedes pausar la música, por favor?|¿Puedes parar la música?|Hola, para la música|Quita la música|Eh, para la... la música|Pues, pausa la canción|pon la música en pausa"), (JUST_PAUSE, "pausa"),
        (PLAY, "¿Puedes reanudar la música, por favor?|¿Puedes volver a poner la música?|Vale, sigue con la música|Pues, reanuda la canción"),
        (NEXT, "¿Puedes pasar a la siguiente canción, por favor?|¿Puedes saltar esta canción?|Canción siguiente|Eh, pasa a la... la siguiente canción|cambia de canción"),
        (PREVIOUS, "¿Puedes volver a la canción anterior, por favor?|Eh, pon la... la canción anterior"),
        (app("notas"), "¿Puedes abrir Notas, por favor?|¿Me abres Notas?|Vale, gracias. Abre Notas|Oye Talaria, abre Notas|Lanza Notas|Ábreme Notas|Eh, abre... abre Notas|abre la app Notas"),
        (page(), "¿Puedes abrir los ajustes, por favor?|Abre los ajustes|abre la configuración"), (page("sound"), "¿Puedes abrir los ajustes de sonido?"), (page("display"), "Eh, abre los... los ajustes de pantalla"),
        (site("youtube"), "¿Puedes abrir YouTube, por favor?|Entra en YouTube|ve a YouTube"),
    ],
    "de": [
        (DOWN, "Kannst du bitte die Lautstärke runterdrehen?|Hallo, kannst du die Musik leiser machen?|Okay, danke, aber mach mal leiser|Leiser|Lautstärke runter|Also, kannst du mal leiser machen?|dreh die Musik leiser|"
               "mach die Lautstärke niedriger|die Musik ist zu laut|mach die Musik noch leiser|mach es leiser|stell den Ton leiser"),
        (A_BIT_DOWN, "Könntest du etwas leiser machen?|Äh, mach die... die Lautstärke ein bisschen runter|noch ein bisschen leiser|stell den Ton ein bisschen leiser"),
        (UP, "Kannst du bitte lauter machen?|Okay, super, mach lauter|Lautstärke hoch|dreh die Lautstärke hoch|erhöhe die Lautstärke|noch lauter"),
        (A_BIT_UP, "Könntest du die Lautstärke etwas erhöhen?|Hallo, mach mal ein bisschen lauter|Äh, mach die... die Musik etwas lauter"),
        (to(50), "Hallo, stell die Lautstärke auf fünfzig Prozent|Halbe Lautstärke"), (to(20), "Lautstärke 20"), (to(40), "Lautstärke auf 40"), (to(100), "Volle Lautstärke"), (to(30), "Stell die Lautstärke auf... äh, dreißig Prozent"),
        (MUTE, "Kannst du bitte den Ton ausschalten?|Hallo, mach den Ton aus|Okay, danke, Ton aus|Äh, mach den... den Ton aus|Also, schalte den Ton aus|schalte den Ton stumm"),
        (BACK, "Kannst du den Ton bitte wieder anmachen?|Hallo, mach den Ton wieder an|Ton an|schalt den Ton wieder ein"),
        (PAUSE, "Kannst du die Musik bitte pausieren?|Könntest du die Musik anhalten?|Okay, danke, Musik aus|Musik pausieren|Stopp die Musik|Äh, halt die... die Musik an|Also, pausiere die Musik|Musik stopp"),
        (JUST_PAUSE, "Pause|pausiere bitte"), (PLAY, "Kannst du die Musik bitte weiterspielen?|Könntest du die Musik wieder anmachen?|Okay, Musik weiter|Musik fortsetzen|Also, mach die Musik wieder an|setz die Musik fort"),
        (NEXT, "Kannst du bitte das nächste Lied spielen?|Könntest du dieses Lied überspringen?|Nächster Titel|Lied überspringen|Äh, spiel das... das nächste Lied"),
        (PREVIOUS, "Kannst du bitte das vorherige Lied spielen?|Voriger Titel|Äh, spiel das... das vorherige Lied"),
        (app("notizen"), "Könntest du mir Notizen öffnen?|Machst du bitte Notizen auf?|Hey Talaria, öffne Notizen|Starte Notizen|Äh, öffne... öffne Notizen|Also, kannst du mal Notizen öffnen?|öffne die Notizen-App|kannst du Notizen aufmachen"),
        (page(), "Kannst du bitte die Einstellungen öffnen?|Öffne die Einstellungen"), (page("bluetooth"), "öffne die Bluetooth-Einstellungen"), (page("display"), "Äh, öffne die... die Bildschirmeinstellungen"),
        (site("youtube"), "Kannst du bitte YouTube öffnen?|Öffne YouTube|Geh auf YouTube"),
    ],
}

# None of these is a gesture, whatever the user's language. Most look like one.
NEVER = """
baisse pas le son|le son baisse|coupe la vidéo|baisse le son de Spotify|mets pause dans cinq minutes|baisse le son 30|baisse le son 30 %|coupe|play the song|play song|can you play the song|go to the song
spiel das Lied|spiel den Titel|3. Son|3 (3. Volume)|volume 2|set the volume to 5|make it darker|make it brighter|darker|heller|make it softer|bajar música|baja música|bájame la música|sube la música
Plus fort ?|Pause ?|le son à 50 ?|louder?|mute|unmute|stumm schalten|c'est trop fort|sourdine|mets en sourdine|muet|stumm|silencia|unmute it|mute it|mute me|baisse|monte|baisse un peu|plus bas|plus haut
Baisse le son de la vidéo|Le son baisse tout seul|Quand la réunion commence, coupe le son|Coupe le son de mon micro|Coupe le micro|Coupe la vidéo à deux minutes|Coupe ce paragraphe|Baisse le prix à 30 euros|Mets 30
Mets le son à 130|mets le son à -20 %|Il y a trop de bruit|Je n'entends rien|Plus fort que ça|Monte le volume de la voix de Talaria|Mets de la musique|Mets la musique de Daft Punk|Coupe le son dans dix minutes
Reprends la vidéo au début|Baisse le son et envoie le message à Paul|Baisse le son et mets la musique en pause|Suivant|La suivante|Quel est le volume ?|Pourquoi le son baisse ?|Écris : baisse le son|Cherche la chanson Monte le son
Monte dans la page|Baisse la fenêtre|Baisse la luminosité|Monte la luminosité|Baisse le son et la luminosité|Le son est coupé|Baisse le son à|Baisse le son de|Mets le son à 0,5|Son|Le son|Musique|Mets le son|baisse le son et
Coupe le son ce soir|Coupe la musique dans dix minutes|Coupe la musique de Spotify|Coupe la musique du montage|coupe le son de l'appel|baisse le son de mon casque|Parle moins fort|Lis-le plus fort|Tu as baissé le son ?|J'ai baissé le son
Baisse le son de moitié|baisse le son à moitié|baisse le son à fond|Baisse le son, non, monte-le|Monte le son, enfin baisse|n'arrête pas la musique|On fait une pause|Fais une pause|La pause|Arrête|Stop|Pause dans cinq minutes
Mets la vidéo en pause|Mets l'appel en pause|change de titre|coupe le titre|passe cette étape|passe la chanson|titre suivant dans le document|page suivante|Mets la chanson suivante en favori|Passe au titre 2|Mets le titre à 30
désactive le Wi-Fi|mode sombre|Réglages|Réglages Wi-Fi|ouvre les réglages de Spotify|ouvre les réglages de cette page|ouvre les notifications|ouvre les préférences|va sur Safari|va sur Orca|baisse le son привет
ouvre la note|ouvre le lien|ouvre le mail de Paul|ouvre une nouvelle note|ouvre les notes de la réunion|ouvre Notes demain matin|ouvre Notes et écris bonjour|n'ouvre pas Notes|Ouvre pas Safari|Ouvre Notes ?|ouvre la porte
ouvre Pass|ouvre Note|ouvre ma chaîne YouTube|ouvre YouTube et cherche un film|ouvre la vidéo YouTube de Paul|ouvre la musique|ouvre la page Facebook|ouvre l'appli|ouvre|lance l'enregistrement|ouvre le Notes de Paul|ouvre Notes, non, plutôt Safari
la musique c'est trop fort|mets de la musique plus fort|un peu de musique|Mets la musique à la moitié|Baisse le son de 50 %
oui, baisse le son|tu me coupes la musique|tu baisses le son|baisse plus le son|la musique s'arrête|10 % de volume|coupe le son à 20|volume 10|volume 20 30|mets la musique à 30|ouvre Notes après
Don't stop the music|Turn the lights down|Turn the volume down on the TV|The volume is down|Play some music|play music|Skip the intro|Open the pull request from Paul|Raise the price to 30|Mute this conversation|Mute my audio
start recording|start shutdown|open the door|open it|go to bed|go to Safari|go back|set it up|set up the sound|set up the system sound|back up the music|bring up the music|make it up|set the sound up|set the music up|turn it off|turn it up to eleven|turn the volume up to eleven
lower the volume by 50 percent|turn the volume all the way|put the volume back|turn that down|turn it to 20|turn down the invitation|last song|read it louder|the next song is good|no sound|Is the music on?|Why is the volume so low?|Set the timer to 30|pause the recording|stop|take a pause|turn the music
Baja la página|Más tarde baja el volumen|El volumen baja solo|No bajes el volumen|bajas el volumen|Súbelo|Bájalo un poco|más alto|más bajo|Habla más bajo|para|Para la reunión|Silencia el micrófono|siguiente tema|sin sonido
pon música|la música|abre una nota nueva|no abras Notas|abre el enlace|si baja el volumen|sube el archivo|¿Más volumen?
Mach das Fenster leiser|Der Ton ist aus|Mach die Tür auf|Mach weiter|Mach das Video leiser als die Musik|Stell den Wecker auf 30|Mach Pause|Mach mal Pause|Mach eine Pause|Sprich leiser|Leiser bitte sprechen|weiter|mach auf
Mach jetzt Pause|Mach bitte Pause|Mach schnell Pause|Mach bitte mal Pause|Machst du jetzt Pause?|Kannst du mal Pause machen?|Kannst du Pause machen?|Pause machen
le plus fort|la plus forte|Le moins fort.|le son le plus fort|La musique la plus forte|mets le son le plus fort|the louder|the quieter|der lauter|den leiser|lauter Musik|leiser Ton|Ein hoher Ton|louder music
le volume maximum|the maximum volume|the full volume|el volumen máximo|die volle Lautstärke|die halbe Lautstärke|le volume 30|The volume 30|el volumen 30|die Lautstärke 30
on the sound|off the sound|on the volume|ein Ton|an dem Ton|aus dem Ton|an der Lautstärke|désactive couper le son|Désactiver le coupe-son|turn off the sound system|the sound system is too loud|coupe le système son
Son volume est trop fort|baisse son volume|Coupe son son|Baisse son
turn the volume down at eleven|crank the volume to eleven|Baja el volumen a las once|Baja el volumen a las doce|baja el volumen a las 20|sube el volumen a las doce|baja el volumen en 30
dreh um elf den Ton leiser|Kannst du um zwölf die Lautstärke runterdrehen?|Tu coupes le son|Turn that song off|coupe cette vidéo
Mach Musik an|anhalten|stell den Ton ein|stell den Ton um|Das ist zu laut|Musik aus dem Film|Ton aus dem Video|Öffne Notizen nicht|öffne die Notizen vom Meeting|letztes Lied|Nächste Seite|Schalte das Mikrofon stumm|nicht so laut|mach die Musik nicht aus|Lautstärke 5
"""
# Nor these, for a user of that language only.
NEVER_FOR = {"es": "son 30|volume 30", "fr": "volume up|next song|turn it down|louder|Ton aus|pausa"}


# Written after the tables, by someone thinking of a room, a call, a colleague: thirty sentences a language, half of them traps.
# They say how the tables do on words nobody prepared. What was missed at first and could be added without a doubt was added.
FRESH = {
    "fr": [
        (A_BIT_DOWN, "Attends, baisse un peu le son, j'entends plus rien|Un petit peu moins fort, merci|Rebaisse un peu le son"), (PLAY, "Tu veux bien me remettre la musique ?"),
        (to(60), "Mets-moi le volume à soixante"), (MUTE, "Coupe-moi ce son s'il te plaît"), (by(-25), "Le volume est beaucoup trop fort"), (to(100), "Allez, monte le son à fond"),
        (site("gmail"), "Ouvre-moi vite Gmail"), (site("spotify"), "Tu pourrais me lancer Spotify ?"), (app("safari"), "Rouvre Safari"), (NEXT, "On peut passer à la chanson d'après ?"),
        (PAUSE, "Stop, coupe la musique"), (to(45), "Remonte le volume à quarante-cinq"), (page("bluetooth"), "Emmène-moi dans les réglages Bluetooth"),
        (None, "Paul a baissé le son de son micro|Il faut pas couper la musique|Dis-lui de baisser le son|Le son de la vidéo est trop fort|Baisse le son dès que Marie appelle|Elle adore la chanson suivante"
               "|Ouvre le son en pièce jointe|Monte le son de la piste deux|Mets la pause déjeuner à midi|C'est quoi le titre suivant ?|Coupe le son de la télé|Remets la musique d'hier"
               "|Baisse le volume des commandes|Ouvre-moi les photos de Rome|Le volume 35 est sorti"),
    ],
    "en": [
        (A_BIT_UP, "Hey, could you bring the volume up a touch?|A little bit louder, thanks"), (by(-25), "That's way too loud, turn it down"), (to(15), "Drop the volume to fifteen"),
        (PLAY, "Put the music back on please"), (NEXT, "Give me the next song"), (site("spotify"), "Can you open up Spotify for me"), (PAUSE, "Shut the music off"),
        (to(72), "Set the sound to seventy two percent"), (site("youtube"), "Take me to YouTube"), (PREVIOUS, "Go back one song"), (page("bluetooth"), "Pull up the Bluetooth settings"),
        (to(100), "Volume to max"), (BACK, "Could we have the sound back on?"), (MUTE, "Turn the sound all the way off"),
        (None, "Turn the volume down when she gets here|The music is louder in the kitchen|Don't turn the sound off|Open the volume I wrote last year|Can you turn down his offer?|Mute everyone in the call"
               "|Who turned the music off?|Pause for a second|Put the next song in my playlist|Start the next chapter|What's the volume at?|Stop playing around|Set the volume discount to 20 percent"
               "|Go to the settings tab in Slack|Skip the second song"),
    ],
    "es": [
        (A_BIT_DOWN, "Oye, ¿me puedes bajar un poco el volumen?"), (to(60), "Ponme el volumen a sesenta"), (MUTE, "Quítame el sonido"), (A_BIT_UP, "Súbeme un poquito el volumen"),
        (NEXT, "¿Puedes poner la siguiente canción?"), (PLAY, "Pon otra vez la música"), (PAUSE, "Venga, pausa la música|Párame la música"), (site("spotify"), "Ábreme Spotify, por favor"),
        (UP, "El volumen está demasiado bajo"), (site("youtube"), "Llévame a YouTube"), (BACK, "Devuélveme el sonido"), (to(85), "Volumen al ochenta y cinco por ciento"),
        (page("wifi"), "¿Podrías abrir los ajustes del wifi?"), (to(100), "Sube el volumen a tope"),
        (None, "Baja el volumen de ventas al 20|No quites el sonido|¿Quién ha bajado el volumen?|Para la música de la boda quiero jazz|Sube la canción a la carpeta|Dile que baje el volumen|Pausa la reunión"
               "|El sonido se ha ido|Abre la puerta|Quita la música del vídeo|Pon el volumen dos en la estantería|La siguiente canción es mi favorita|Baja el sonido cuando llegue Ana|Corta el sonido del vídeo"
               "|Me gusta la música más alta"),
    ],
    "de": [
        (A_BIT_DOWN, "Dreh mal bitte die Musik ein bisschen runter"), (MUTE, "Kannst du den Ton kurz ausmachen?"), (UP, "Mach den Sound lauter"), (to(45), "Stell die Lautstärke bitte auf fünfundvierzig"),
        (by(-25), "Das ist viel zu laut, mach leiser"), (NEXT, "Nächsten Song bitte"), (PLAY, "Könntest du die Musik wieder einschalten?"), (app("safari"), "Öffne mir bitte mal Safari"),
        (site("youtube"), "Geh mal auf YouTube"), (A_BIT_UP, "Mach die Musik bitte wieder etwas lauter"), (BACK, "Den Ton bitte wieder einschalten"), (PAUSE, "Musik bitte anhalten"), (to(100), "Dreh voll auf"),
        (page("bluetooth"), "Zeig mir die Bluetooth-Einstellungen"), (PREVIOUS, "Ein Lied zurück"),
        (None, "Mach die Musik nicht so laut|Der Ton im Video ist zu leise|Wer hat den Ton ausgemacht?|Stell den Ton auf Englisch|Das nächste Lied ist super|Schalte das Licht aus|Mach die Musik aus, wenn Anna kommt"
               "|Öffne das Fenster|Ich mache den Ton aus|Spiel das Lied noch einmal|Mach den Ton vom Fernseher aus|Pause in zehn Minuten|Halt die Musik bereit|Stopp die Zeit|Die Lautstärke auf Seite 30"),
    ],
}


def sentences(text):
    return [one.strip() for line in text.strip().splitlines() for one in line.split("|") if one.strip()]


def table(source):
    return [(lang, want, said) for lang, rows in source.items() for want, all_ in rows for said in sentences(all_)]


def does(g):
    """What really happens: nothing for a name that nobody has. An app named with an article is looked for on the screen first."""
    return None if g and "names" in g and not g["url"] and (not exact(g) or g["article"]) else g


@pytest.mark.parametrize("lang,want,said", table(PROMISED))
def test_the_promised_sentences(lang, want, said):
    assert same(parse(said, lang), want), parse(said, lang)


def test_other_ways_to_say_them_are_right_or_left_to_the_model():
    rows = [(lang, want, said, parse(said, lang)) for lang, want, said in table(ALSO)]
    missed = [f"{lang}: {said}" for lang, _, said, got in rows if got is None]
    print(f"\n{len(rows) - len(missed)} of {len(rows)} without the model; missed: {missed}")
    assert not [(lang, said, got) for lang, want, said, got in rows if got is not None and not same(got, want)]


def test_sentences_nobody_prepared():
    rows = [(lang, want, said, parse(said, lang)) for lang, want, said in table(FRESH)]
    wanted = [row for row in rows if row[1]]
    missed = [f"{lang}: {said}" for lang, _, said, got in wanted if got is None]
    print(f"\n{len(wanted) - len(missed)} of {len(wanted)} without the model; missed: {missed}")
    assert not [(lang, said, got) for lang, want, said, got in rows if (does(got) if want is None else got is not None and not same(got, want))]


@pytest.mark.parametrize("lang", ["fr", "en", "es", "de"])
def test_what_only_looks_like_a_gesture(lang):
    assert not [(said, parse(said, lang)) for said in sentences(NEVER) + sentences(NEVER_FOR.get(lang, "")) if does(parse(said, lang))]


# {} is the name of an app, of a site. A word more, and nothing opens by itself: neither what they name, nor what they do not.
MORE = {
    "fr": "ouvre {} et écris bonjour|ouvre {} écris bonjour|ouvre {}, écris bonjour|ouvre {} puis {}|ouvre {} ou {}|ouvre pas {}|n'ouvre pas {}|ouvre plus {}|ouvre surtout pas {}|ouvre {} demain matin|ouvre {} ce soir"
          "|ouvre {} dans dix minutes|ouvre {} quand j'ai fini|ouvre {} non attends|ouvre {}, non, plutôt|ouvre {} à gauche|ouvre {} en plein écran|ouvre {} dans Safari|ouvre {} de Paul|ouvre un {}|ouvre une {}|ouvre mon {}"
          "|ouvre mes {}|ouvre ce {}|ouvre le dossier {}|ouvre le fichier {}|ouvre l'onglet {}|ouvre un nouvel onglet {}|ferme {}|quitte {}|installe {}|cherche {}|{}|j'ai ouvert {}|je n'arrive pas à ouvrir {}|ouvre {} ?"
          "|pourquoi tu ouvres {} ?|quand j'ouvre {} ça plante|tu peux fermer {} ?|il faut que j'ouvre {}|comment on ouvre {} ?",
    "en": "open {} and write hello|open {} write hello|open {} then {}|open {} or {}|don't open {}|do not open {}|never open {}|open {} later|open {} tomorrow|open {} in ten minutes|open {} when I'm done|open {} no wait|open {} on the left"
          "|open {} in Safari|open {} full screen|open Paul's {}|open a {}|open my {}|open this {}|open the {} folder|open the {} tab|open a new {}|close {}|quit {}|find {}|{}|I opened {}|I can't open {}|why did you open {}?|how do I open {}?"
          "|when I open {} it crashes",
    "es": "abre {} y escribe hola|abre {} escribe hola|abre {} o {}|no abras {}|no abre {}|nunca abras {}|abre {} mañana|abre {} luego|abre {} en diez minutos|abre {} no espera|abre {} a la izquierda|abre {} en Safari|abre {} de Paul"
          "|abre un {}|abre una {}|abre mis {}|abre este {}|abre la carpeta {}|abre la pestaña {}|cierra {}|busca {}|{}|he abierto {}|no puedo abrir {}|por qué abres {}?|cómo abro {}?",
    "de": "öffne {} und schreib hallo|öffne {} schreib hallo|öffne {} oder {}|öffne {} nicht|öffne nicht {}|{} nicht öffnen|öffne nie {}|öffne {} morgen|öffne {} später|öffne {} in zehn Minuten|öffne {} nein warte|öffne {} links"
          "|öffne {} in Safari|öffne ein {}|öffne eine {}|öffne meine {}|öffne diese {}|öffne den Ordner {}|öffne den Tab {}|schließ {}|such {}|{}|ich habe {} geöffnet|ich kann {} nicht öffnen|warum öffnest du {}?|soll ich {} öffnen",
}


@pytest.mark.parametrize("lang", list(MORE))
def test_an_opening_with_one_more_word_is_nobodys(lang):
    """Whatever the language of the computer: the same letters as an app's name, or a known site, never come out of these."""
    here = {gestures.fold(name).replace(" ", "") for name in [*APPS, *gestures.known()]}
    names = [name for name in dict.fromkeys([*map(gestures.fold, APPS), *gestures.known()]) if name not in gestures.SETTINGS]
    assert len(names) > 80
    wrong = [(said, own, got) for how in MORE[lang].split("|") for name in names for said in [how.replace("{}", name)] for own in ("fr", "en", "es", "de")
             for got in [parse(said, own)] if got and got["do"] == "open" and (got.get("url") or "settings" in got or any(one.replace(" ", "") in here for one in got["names"]))]
    assert not wrong, wrong[:20]


def test_what_is_in_front_of_them_is_not_the_app_of_that_name():
    for lang, said in (("fr", "ouvre le mail"), ("fr", "ouvre l'aperçu"), ("en", "open the preview"), ("es", "abre la vista previa"), ("de", "öffne die Mail"), ("de", "öffne die Vorschau")):
        assert parse(said, lang) is None, said
    assert same(parse("ouvre Mail", "fr"), app("mail")) and same(parse("open the mail app", "en"), app("mail"))
    assert parse("ouvre les cartes", "fr")["names"] == ["cartes"]   # playing cards, bank cards: never Plans


def test_a_settings_page_by_the_name_macos_gives_it():
    for lang, said in (("fr", "ouvre les réglages des moniteurs"), ("fr", "ouvre les réglages des écrans"), ("en", "open the displays settings"), ("es", "abre los ajustes de pantallas")):
        assert parse(said, lang) == {"do": "open", "settings": "display"}, said


def test_a_language_without_a_table_and_strange_texts():
    assert parse("baisse le son", "fr-FR") == DOWN
    assert parse("turn the volume down", "pt") == DOWN and parse("louder", "pt") is None
    for text in ("", None, "   ", "?", "%", "…", "ouvre " * 400, "baisse le son " * 200, "à", "👍"):
        assert does(parse(text, "fr")) is None


# Words said just after a gesture: what they make of it. The gesture is the one to do now, from the value before for « change ».
LATER = [
    ("fr", "baisse le son", "si Paul appelle", "rest", None), ("es", "baja el volumen", "si llaman", "rest", None), ("es", "baja el volumen", "luego", "rest", None), ("fr", "coupe le son", "ensuite", "rest", None),
    ("fr", "coupe le son", "à 20", "rest", None), ("fr", "coupe le son", "non, à 20", "change", to(20)), ("fr", "remets le son", "à 20", "change", to(20)), ("es", "baja el volumen", "sí, envíalo", "", None),
    ("fr", "baisse le son", "s'il te plaît", "nothing", None), ("fr", "baisse le son", "merci", "nothing", None), ("fr", "baisse le son", "de l'ordinateur", "nothing", None),
    ("fr", "baisse le son", "encore", "again", DOWN), ("fr", "baisse le son", "encore plus bas", "again", DOWN), ("fr", "baisse le son", "baisse encore", "again", DOWN),
    ("fr", "baisse le son", "encore un peu", "again", A_BIT_DOWN), ("fr", "baisse le son", "encore moins fort", "again", DOWN), ("fr", "baisse le son", "plus bas", "again", DOWN),
    ("fr", "baisse un peu le son", "encore", "again", A_BIT_DOWN), ("fr", "baisse le son de 20 %", "encore", "again", just(-20)), ("fr", "monte le son", "encore un peu plus fort", "again", A_BIT_UP),
    ("fr", "chanson suivante", "encore", "again", NEXT), ("fr", "mets le son à 30", "encore plus bas", "again", DOWN),
    ("fr", "baisse le son", "un peu", "change", A_BIT_DOWN), ("fr", "baisse le son", "à 20 %", "change", to(20)), ("fr", "mets le son à vingt", "cinq", "change", to(25)),
    ("fr", "mets le son à 20", "5", "change", to(25)), ("fr", "mets le son à soixante", "quinze", "change", to(75)), ("fr", "mets le son à 30", "non, 40", "change", to(40)),
    ("fr", "mets le son à 30", "40", "change", to(40)), ("fr", "mets le son à 30", "non plutôt à 40 %", "change", to(40)), ("fr", "baisse le son de 30", "non, de 20", "change", just(-20)),
    ("fr", "baisse le son", "non, monte", "change", UP), ("fr", "baisse le son", "non, plus fort", "change", UP), ("fr", "baisse le son", "non, un peu", "change", A_BIT_DOWN),
    ("fr", "monte le son", "à fond", "change", to(100)),
    ("fr", "baisse le son", "non", "undo", None), ("fr", "coupe le son", "annule", "undo", None), ("fr", "baisse le son", "non non, merci", "undo", None), ("fr", "baisse le son", "non, annule ça", "undo", None), ("en", "mute the sound", "no, undo that", "undo", None),
    ("fr", "baisse le son", "remets comme avant", "undo", None), ("fr", "mets pause", "non", "undo", None), ("fr", "ouvre Notes", "annule", "undo", None), ("en", "mute the sound", "cancel", "undo", None),
    ("fr", "baisse le son", "et mets pause", "new", JUST_PAUSE), ("fr", "baisse le son", "plus fort", "new", UP), ("fr", "mets le son à 30", "mets le son à 40", "new", to(40)),
    ("fr", "mets en pause", "la musique", "new", PAUSE), ("fr", "ouvre les réglages", "du son", "new", page("sound")), ("fr", "ouvre Notes", "baisse le son", "new", DOWN),
    ("en", "mute the sound", "on my mic", "rest", None), ("fr", "mets en pause", "la vidéo", "rest", None), ("fr", "coupe le son", "quand la réunion commence", "rest", None),
    ("fr", "coupe le son", "ce soir", "rest", None), ("fr", "baisse le son", "Spotify", "rest", None), ("fr", "baisse le son", "de la vidéo", "rest", None), ("fr", "mets pause", "dans cinq minutes", "rest", None),
    ("fr", "baisse le son", "non, la luminosité", "rest", None), ("fr", "baisse le son", "quelle heure est-il ?", "rest", None), ("fr", "baisse le son", "écris à Paul", "rest", None),
    ("fr", "baisse le son", "monte", "rest", None), ("fr", "mets le son à 30", "encore", "rest", None), ("fr", "coupe le son", "encore", "rest", None), ("fr", "mets la musique en pause", "encore", "rest", None),
    ("fr", "chanson suivante", "la suivante", "rest", None), ("fr", "chanson suivante", "non, celle d'avant", "rest", None), ("fr", "ouvre Notes", "et crée une note", "rest", None),
    ("fr", "ouvre YouTube", "et cherche un film", "rest", None), ("fr", "ouvre Google", "Chrome", "rest", None), ("fr", "mets le son à 30", "non, 5", "rest", None), ("fr", "baisse le son", "un peu ?", "rest", None),
    # Thanks, and what approves: the sound stays as it is.
    *[(lang, first, new, "nothing", None) for lang, first, news in [
        ("fr", "monte le son", "merci bien|bien|c'est bon, merci|c'est mieux|c'est bien mieux|nickel|ça va|ça suffit|voilà, comme ça|allô"),
        ("en", "turn it up", "thanks a lot|thank you so much|thank you very much|perfect|much better|that's better|that's good, thanks|that's enough"),
        ("es", "sube el volumen", "mucho mejor|así está bien|ya está|muy bien, gracias"), ("de", "mach lauter", "viel besser|danke schön|danke sehr|das reicht|passt|so ist gut")]
      for new in news.split("|")],
    ("fr", "baisse le son", "c'est bon ?", "rest", None), ("fr", "baisse le son", "allô oui", "", None),
    # A no with a stop is a no, never silence.
    ("fr", "monte le son", "non, arrête !", "undo", None), ("en", "turn it up", "no, stop", "undo", None), ("en", "turn it up", "wait, stop", "undo", None), ("de", "mach lauter", "nein, stopp", "undo", None),
    ("es", "sube el volumen", "no, para", "undo", None), ("fr", "monte le son", "non, coupe", "change", MUTE), ("fr", "monte le son", "arrête", "rest", None),
    ("fr", "baisse le son", "nan", "undo", None), ("en", "turn it down", "nah", "undo", None), ("de", "mach leiser", "nee", "undo", None),
    # A time of day is no level.
    ("en", "turn it down", "at eleven", "rest", None), ("es", "baja el volumen", "a las 20", "rest", None), ("de", "mach leiser", "um elf", "rest", None),
    # The words again from the start, with more behind them: only what is new counts.
    ("fr", "baisse le son", "baisse le son un peu", "change", A_BIT_DOWN), ("fr", "mets le son à 30", "mets le son à 30 %", "nothing", None), ("fr", "plus fort", "plus fort encore", "again", UP),
    ("fr", "baisse le son", "Baisse le son de la vidéo", "rest", None), ("fr", "baisse le son", "baisse le son", "new", DOWN),
    # A yes answers a question that waits, never the gesture: today's path has it.
    ("fr", "baisse le son", "oui", "", None), ("fr", "baisse le son", "ok", "", None), ("de", "mach leiser", "ja", "", None),
    ("en", "turn the volume down", "a bit", "change", A_BIT_DOWN), ("en", "turn it down", "a bit more", "again", A_BIT_DOWN), ("en", "turn the volume up", "again", "again", UP), ("en", "set the volume to twenty", "five", "change", to(25)),
    ("en", "set the volume to 30", "I mean 40", "change", to(40)), ("en", "turn the volume down", "on the TV", "rest", None), ("fr", "turn the volume down", "a bit", "change", A_BIT_DOWN),
    ("es", "baja el volumen", "un poco más", "again", A_BIT_DOWN), ("es", "baja el volumen", "otra vez", "again", DOWN), ("es", "pon el volumen al treinta", "y cinco", "change", to(35)), ("es", "baja el volumen", "no", "undo", None),
    ("es", "silencia el sonido", "del micrófono", "rest", None),
    ("de", "mach leiser", "noch leiser", "again", DOWN), ("de", "mach leiser", "noch ein bisschen", "again", A_BIT_DOWN), ("de", "mach die Musik leiser", "nein", "undo", None), ("de", "mach die Musik leiser", "im Wohnzimmer", "rest", None),
    ("de", "mach den Ton aus", "vom Mikro", "rest", None), ("de", "stell den Ton auf 30", "nein, 40", "change", to(40)),
    # Dictation often adds « ? » to a pure repeat (« Encore? »); directional or state questions still go to the model.
    ("fr", "baisse le son", "Encore?", "again", DOWN), ("fr", "baisse le son", "Encore ? ", "again", DOWN),
    ("fr", "baisse le son", "Encore？", "again", DOWN), ("fr", "baisse le son un peu", "Encore?", "again", A_BIT_DOWN),
    ("fr", "baisse le son", "Encore un peu ?", "again", A_BIT_DOWN),
    ("fr", "baisse le son", "Encore, s'il te plaît ?", "again", DOWN), ("fr", "chanson suivante", "Encore?", "again", NEXT),
    ("en", "turn the volume down", "Again?", "again", DOWN), ("en", "turn the volume down", "A bit more?", "again", A_BIT_DOWN),
    ("es", "baja el volumen", "¿Otra vez?", "again", DOWN), ("es", "baja el volumen", "¿Un poco más?", "again", A_BIT_DOWN),
    ("de", "mach leiser", "Noch einmal?", "again", DOWN), ("de", "mach leiser", "Nochmal?", "again", DOWN),
    ("de", "mach leiser", "Noch ein bisschen?", "again", A_BIT_DOWN),
    ("fr", "baisse le son", "plus bas ?", "rest", None), ("fr", "baisse le son", "encore plus bas ?", "rest", None),
    ("fr", "baisse le son", "encore plus bas？", "rest", None), ("fr", "baisse le son", "le son est encore trop fort ?", "rest", None),
    ("fr", "baisse le son", "encore ? merci", "rest", None), ("fr", "baisse le son", "encore ? ?", "rest", None),
    ("fr", "baisse le son", "Baisse le son. Encore??", "rest", None), ("fr", "baisse le son", "Baisse le son. Encore ? merci", "rest", None),
    ("fr", "mets le son à 30", "Encore?", "rest", None), ("fr", "coupe le son", "Encore?", "rest", None),
    ("en", "turn the volume up", "Is it louder?", "rest", None), ("es", "sube el volumen", "¿Está más alto?", "rest", None),
    ("de", "mach lauter", "Noch lauter?", "rest", None),
]


@pytest.mark.parametrize("lang,first,new,then,gesture", LATER)
def test_words_said_just_after(lang, first, new, then, gesture):
    assert later(first, parse(first, lang), new, lang) == (then, gesture)


def test_how_long_the_later_words_count():
    down = parse("baisse le son", "fr")
    assert later("baisse le son", down, "non", "fr", since=2.4) == ("undo", None)
    assert later("baisse le son", down, "non", "fr", since=2.6) == ("", None)   # a no to something else
    assert later("baisse le son", down, "non, non", "fr", since=2.6) == ("", None)
    assert later("baisse le son", down, "non, arrête !", "fr", since=2.6) == ("", None)
    for lang, first, bare in (("fr", "baisse le son", "nan"), ("en", "turn the volume down", "no"),
                              ("es", "baja el volumen", "no"), ("de", "mach leiser", "nein")):
        assert later(first, parse(first, lang), bare, lang, since=2.6) == ("", None), (lang, bare)
    assert later("baisse le son", down, "un peu", "fr", since=2.6) == ("", None)
    assert later("baisse le son", down, "plus bas", "fr", since=2.6) == ("", None)   # the page, now
    assert later("baisse le son", down, "encore plus bas", "fr", since=9) == ("again", DOWN)
    assert later("baisse le son", down, "Encore?", "fr", since=9) == ("again", DOWN)
    assert later("baisse le son", down, "encore", "fr", since=11) == ("", None)
    for lang, first, undo in (("fr", "coupe le son", "annule"), ("fr", "coupe le son", "non, annule"),
                              ("fr", "baisse le son", "remets comme avant"), ("en", "mute the sound", "cancel"),
                              ("en", "mute the sound", "undo that"), ("es", "silencia el sonido", "cancela"),
                              ("de", "mach den Ton aus", "abbrechen")):
        done = parse(first, lang)
        assert later(first, done, undo, lang, since=9) == ("undo", None), undo
        assert later(first, done, undo, lang, since=11) == ("", None), undo
    assert later("baisse le son", down, "annule la réunion", "fr", since=5) == later("baisse le son", down, "annule ?", "fr", since=5) == ("", None)
    assert later("baisse le son", down, "coupe le son", "fr", since=60) == ("new", MUTE)
    assert later("baisse le son", down, "non", "fr", since=9, near=10) == ("undo", None)   # Windows and Linux: each sentence waits for its hand-over
    assert later("", None, "baisse le son", "fr") == ("new", DOWN) and later("", None, "merci", "fr") == ("", None)


def test_a_change_then_again():
    """« Baisse le son », « un peu », « encore »: the brain keeps the first words and the last gesture."""
    then, now = later("baisse le son", DOWN, "un peu", "fr")
    assert later("baisse le son", now, "encore", "fr") == ("again", A_BIT_DOWN)


@pytest.mark.parametrize("lang,first,now,new", [
    ("fr", "mets le son à 30", to(40), "pour cent"), ("fr", "mets le son à vingt", to(25), "pour cent"), ("fr", "baisse le son", A_BIT_DOWN, "de l'ordinateur"),
    ("en", "set the volume to 30", to(40), "percent"), ("es", "pon el volumen al 30", to(40), "por ciento"), ("de", "stell den Ton auf 30", to(40), "Prozent")])
def test_the_end_of_the_sentence_does_not_bring_back_what_was_corrected(lang, first, now, new):
    assert later(first, now, new, lang) == ("nothing", None)
    assert later("mets le son à trente", to(40), "non, trente", "fr") == ("change", to(30))   # this one asks for it


def test_words_with_a_verb_of_their_own_are_another_request():
    for lang, words in [("fr", "coupe la vidéo"), ("fr", "et mets ma playlist"), ("fr", "tu peux baisser Spotify ?"), ("en", "turn the lights off"), ("de", "mach das Fenster zu")]:
        assert gestures.has_verb(words, lang), words
    for lang, words in [("fr", "ce soir"), ("fr", "Spotify"), ("fr", "de la vidéo"), ("en", "on my mic"), ("es", "para la reunión"), ("fr", "")]:
        assert not gestures.has_verb(words, lang), words


# Where something is: no gesture, a frame around it. The names it may have there, and how sure these words are.
PLACES = [
    ("fr", "Montre-moi où est le bouton Exporter", "sure", "exporter|bouton exporter"), ("fr", "Où est le bouton Exporter ?", "sure", "exporter|bouton exporter"),
    ("fr", "Montre-moi où est le bouton Exporter, sans cliquer.", "sure", "exporter|bouton exporter"),
    ("fr", "Talaria, tu peux me montrer où se trouve l'onglet Affichage, s'il te plaît ?", "sure", "affichage|onglet affichage"),
    ("fr", "Entoure le bouton Exporter", "sure", "exporter|bouton exporter"), ("fr", "Montre-moi où est la recherche", "sure", "recherche"),
    ("fr", "Est-ce que tu peux leur montrer où sont les réglages ?", "sure", "reglages"), ("fr", "Et maintenant, montre-nous l'icône de partage", "sure", "partage|icone de partage"),
    ("fr", "Montre-moi où est Exporter", "sure", "exporter"), ("fr", "Montre-moi le bouton Envoyer", "sure", "envoyer|bouton envoyer"),
    ("fr", "Montre-moi le bouton « Ne pas enregistrer »", "sure", "ne pas enregistrer|bouton ne pas enregistrer"), ("fr", "Où est l'onglet Mon compte ?", "sure", "mon compte|onglet mon compte"),
    ("fr", "Il est où, le bouton Exporter ?", "sure", "exporter|bouton exporter"), ("fr", "Le bouton Exporter, il est où ?", "sure", "exporter|bouton exporter"),
    ("fr", "Montre-moi où est la case « Se souvenir de moi », là", "sure", "se souvenir de moi|case se souvenir de moi"),
    ("fr", "Où est le bouton Exporter dans cette fenêtre ?", "sure", "exporter|bouton exporter"),
    ("en", "Show me where the settings are", "sure", "settings"), ("en", "Show me where the Export button is", "sure", "export|export button"),
    ("en", "Can you point to the Export button, please?", "sure", "export|export button"), ("en", "Point to the Export button", "sure", "export|export button"),
    ("en", "Show me where the name of the Export tab is", "sure", "name of the export|name of the export tab"),
    ("en", "Where's the View tab?", "sure", "view|view tab"), ("en", "Where is the My Account button?", "sure", "my account|my account button"),
    ("es", "Muéstrame dónde está el botón Exportar", "sure", "exportar|boton exportar"), ("es", "¿Puedes mostrarme dónde están los ajustes?", "sure", "ajustes"),
    ("de", "Zeig mir, wo die Schaltfläche Exportieren ist", "sure", "exportieren|schaltflache exportieren"), ("de", "Kannst du mir bitte zeigen, wo die Suche ist?", "sure", "suche"),
    ("de", "Zeig mir, wo sich die Einstellungen befinden", "sure", "einstellungen"),
    ("de", "Kannst du mir den Exportieren-Button zeigen?", "sure", "exportieren|exportieren button"), ("de", "Zeig uns die Schaltfläche Jetzt nicht", "sure", "jetzt nicht|schaltflache jetzt nicht"),
    # Said otherwise, or before a room.
    *[("fr", said, "sure", "exporter|bouton exporter") for said in (
        "Dis-moi où est le bouton Exporter", "Tu peux me dire où est le bouton Exporter ?", "Tu sais où est le bouton Exporter ?", "Où je trouve le bouton Exporter ?", "Où trouver le bouton Exporter ?",
        "Où puis-je trouver le bouton Exporter ?", "Où est-ce qu'on trouve le bouton Exporter ?", "Où est-ce que je trouve le bouton Exporter ?", "Montre aux stagiaires où est le bouton Exporter",
        "Montre à tout le monde où est le bouton Exporter", "Montre au public le bouton Exporter", "Fais voir le bouton Exporter", "Fais-leur voir où est le bouton Exporter", "Remontre-moi le bouton Exporter",
        "Remontre-nous encore une fois où est le bouton Exporter", "Surligne le bouton Exporter")],
    ("fr", "Entoure la recherche", "maybe", "recherche"), ("fr", "Entoure Exporter", "exact", "exporter"), ("fr", "Dis-moi où est la recherche", "maybe", "recherche"),
    *[("en", said, "sure", "export|export button") for said in (
        "Tell me where the Export button is", "Do you know where the Export button is?", "Can you tell me where the Export button is?", "Where can I find the Export button?", "Show me where to find the Export button",
        "Show the class where the Export button is", "Show everybody the Export button", "Highlight the Export button", "Show me where the Export button is on the toolbar", "Show me the Export button again",
        "Show me where the Export button is located")],
    ("en", "Circle the search", "maybe", "search"),
    *[("es", said, "sure", "exportar|boton exportar") for said in (
        "Dime dónde está el botón Exportar", "¿Sabes dónde está el botón Exportar?", "¿Dónde puedo encontrar el botón Exportar?", "¿Dónde encuentro el botón Exportar?", "Muestra a todos dónde está el botón Exportar",
        "Muéstreme dónde está el botón Exportar", "Enséñeme el botón Exportar", "Muéstrame otra vez el botón Exportar")],
    *[("de", said, "sure", "exportieren|schaltflache exportieren") for said in (
        "Sag mir, wo die Schaltfläche Exportieren ist", "Kannst du mir sagen, wo die Schaltfläche Exportieren ist?", "Weißt du, wo die Schaltfläche Exportieren ist?", "Wo finde ich die Schaltfläche Exportieren?",
        "Wo kann ich die Schaltfläche Exportieren finden?", "Zeigen Sie mir bitte, wo die Schaltfläche Exportieren ist", "Zeig den Teilnehmern, wo die Schaltfläche Exportieren ist", "Zeig mir noch einmal die Schaltfläche Exportieren")],
    ("de", "Wo ist hier die Suche?", "maybe", "suche"),
    *[(lang, said, None, "") for lang, said in (("fr", "Dis-moi où est mon colis"), ("fr", "Tu sais comment exporter ?"), ("fr", "Dis-moi ce que fait le bouton Exporter"), ("fr", "Surligne la première phrase"), ("fr", "Encadre le titre"),
                                                ("fr", "Entoure mes fautes"), ("fr", "Fais voir mes mails"), ("fr", "Montre-moi où est-ce que tu as cliqué"), ("fr", "Trouve le bouton Exporter"),
                                                ("en", "Highlight the first sentence"), ("en", "Tell me what the Export button does"), ("en", "Where can I find my emails?"),
                                                ("es", "Dime qué hace el botón Exportar"), ("es", "No me muestre el botón Exportar"), ("de", "Sag mir, was die Schaltfläche Exportieren macht"))],
    ("fr", "Où est la recherche ?", "maybe", "recherche"), ("fr", "C'est où les réglages ?", "maybe", "reglages"), ("fr", "Montre-moi le menu Fichier", "maybe", "fichier|menu fichier"),
    ("fr", "Où est la gare ?", "maybe", "gare"), ("fr", "Où est la barre de recherche ?", "maybe", "recherche|barre de recherche"),
    ("en", "Where are the settings?", "maybe", "settings"), ("en", "Show me the File menu", "maybe", "file|file menu"),
    ("es", "¿Dónde está la búsqueda?", "maybe", "busqueda"), ("de", "Wo ist die Suche?", "maybe", "suche"),
    ("fr", "Où est Exporter ?", "exact", "exporter"), ("fr", "Où est Rechercher et remplacer ?", "exact", "rechercher et remplacer"), ("fr", "Où est le menu ?", "exact", "menu"),
    ("fr", "Montre-moi le bouton Exporter et clique dessus", "exact", "exporter et clique dessus|bouton exporter et clique dessus"),
    ("fr", "Montre-moi où est le bouton Exporter et clique dessus", "exact", "exporter et clique dessus|bouton exporter et clique dessus"),
    ("fr", "Où est le bouton Exporter ? Clique dessus.", "exact", "exporter clique dessus|bouton exporter clique dessus"),
    ("de", "Zeig mir die Schaltfläche Exportieren und klick darauf", "exact", "exportieren und klick darauf|schaltflache exportieren und klick darauf"),
    ("en", "Show me the contents of the Export tab", "exact", "contents of the export|contents of the export tab"),
    *[("fr", said, None, "") for said in ("Montre-moi mes mails", "Montre-moi comment exporter", "Montre-moi comment marche le bouton Exporter", "Montre-moi la météo", "Montre-moi où cliquer",
                                          "Où est mon colis ?", "Où en est le devis ?", "Ne me montre pas le bouton Exporter", "Montre pas le bouton Exporter", "Montre le Mont-Saint-Michel",
                                          "Montre-moi", "Où est ?", "Clique sur le bouton Exporter", "Le bouton Exporter ou le bouton Envoyer", "Ouvre Notes", "",
                                          "Montre-moi le bouton qui permet de tout envoyer d'un coup à toute mon équipe", "Montre-moi où est le bouton Exporter. " + "Bla " * 90)],
    *[("en", said, None, "") for said in ("Show me my emails", "Show me how to export", "Show me how to use the Export button", "Show me where to click the Export button", "Show me a button",
                                          "Don't show me the Export button", "Where is my parcel?")],
    *[("es", said, None, "") for said in ("Enséñame mis correos", "No me muestres el botón Exportar", "Muéstrame cómo exportar")],
    *[("de", said, None, "") for said in ("Zeig mir, wie ich exportiere", "Zeig mir nicht die Schaltfläche Exportieren", "Zeig mir die Schaltfläche Exportieren nicht", "Zeig mir meine Mails")],
]


@pytest.mark.parametrize("lang,said,how,names", PLACES)
def test_where_something_is(lang, said, how, names):
    want = how and {"names": names.split("|"), "how": how}
    assert gestures.place(said, lang) == want
    assert gestures.place(said, "pt") == want   # a language without a table: that of the words
    assert said == "Ouvre Notes" or parse(said, lang) is None   # and never a gesture
