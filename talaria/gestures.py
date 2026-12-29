"""Everyday gestures understood without a model: the sound, the music, openings. Words in, meaning out: nothing is done here.

A sentence is a gesture only when every word of it is known, in one language, and they have one meaning. One word nobody
listed (« pas », « demain », « micro ») and the model decides, as before: a missed sentence costs three seconds, a wrong
gesture costs the user's trust. So a doubtful word is left out of the tables on purpose.

parse() gives one of these, or None:
  {"do": "sound", "by": -12}, {"do": "sound", "to": 30} (points out of 100), {"do": "sound", "act": "mute" or "unmute"}
  {"do": "sound", "by": -30, "exact": True} when the user said the number
  {"do": "music", "act": "pause", "play", "next" or "previous", "named": False when no music word was said}
  {"do": "open", "names": ["notes", …], "article": True for « ouvre les photos », "url": "" or a known site's}
  {"do": "open", "settings": "" or a key of PAGES}

place() is apart: « Montre-moi où est le bouton Exporter » is no gesture, it does nothing but show where something is.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Optional

Gesture = dict[str, Any]
Tag = tuple[str, Any, str]   # what a phrase is, what it says, the phrase

# The kinds a tester has seen work on a real machine, by sys.platform. One that is not here is never offered.
# The sound: after one `python -m talaria.sound --try`. "open": what the Mac app opens itself, by its exact name, in a conversation.
PROVEN: dict[str, tuple[str, ...]] = {"darwin": ("sound", "open"), "win32": ("sound",), "linux": ()}
STEP = {"small": 6, "": 12, "big": 25}   # points out of 100
NEAR, AGAIN = 2.5, 10.0                  # seconds during which later words, or « encore », still speak of the last gesture

# a|b separates words or phrases, folded: no capital, no accent. What each row is:
#   before: a greeting or a reaction, before a request; polite: anywhere; asks: a request put as a question
#   hears: a request only with its « ? » (« tu me baisses le son ? »): without it, it tells what happens
#   verb: before its thing (« le son baisse » is no order); free: on either side; late: after it only
#   here: the computer's own sound, said in full; more: « encore »
#   state: « le son est trop fort »; with it_is, « c'est trop fort », it says something only beside an order
#   never: patterns of what looks like a gesture and is not (« stell den Ton ein »: adjust it)
#   shown: with an article, what is in front of them, not the app of that name (« ouvre le mail », « open the preview »)
T: dict[str, dict[str, Any]] = {
    "fr": dict(
        before="salut|bonjour|bonsoir|coucou|hello|hey|he|eh|oh|ah|oups|allo|ok|okay|d accord|mais|bon|bien|ben|bah|alors|allez|vas y|voila|du coup|super|parfait|nickel|top|genial|tiens",
        polite="talaria|stp|svp|s il te plait|s il vous plait|merci|merci beaucoup|merci bien|euh|heu|hum|juste|maintenant|tout de suite|vite|vite fait|me|m|moi|pour moi",
        asks="est ce que tu peux|est ce que tu pourrais|tu peux|tu pourrais|peux tu|pourrais tu|vous pouvez|vous pourriez|pouvez vous|pourriez vous|je veux que tu|je voudrais que tu"
             "|j aimerais que tu|j aimerais bien que tu|tu veux bien|merci de",
        hears="tu me|tu m|on peut|on pourrait|tu baisses|tu montes|tu coupes", art="le|la|l|les",
        verb=dict(
            down="baisse|baisse cette|baisses|tu baisses|baissez|baisser|diminue|diminuer|reduis|reduire|descends|descendre|rebaisse|rebaisser", up="monte|monte cette|montes|tu montes|montez|monter|augmente|augmentes|augmentez|augmenter|hausse|remonte|remonter",
            off="coupe|coupe cette|coupes|tu coupes|coupez|couper|eteins|eteint|eteindre|desactive|desactiver", stop="arrete|arrete cette|arretes|arretez|arreter|stoppe|stopper|stop", on="reactive|reactiver|retablis|allume|allumer|rallume|rallumer|active|activer",
            back="remets|remet|remettez|remettes|remettre", set="mets|met|mettez|mettes|mettre|regle|regler|passe|passer", play="relance|relancer", resume="reprends|reprendre|continue|continuer",
            go="passe a|passe au|passer a|passer au|reviens a|reviens au|revenir a|retourne a|retourne au", change="change de|changer de", skip="zappe|zappe cette|zapper"),
        free=dict(quiet="moins fort|moins forte|trop fort baisse|c est trop fort baisse", loud="plus fort|plus forte", low="plus bas|plus basse", high="plus haut", mute="en sourdine|en mode muet", pause="en pause|sur pause|pause",
                  next="suivant|suivante|prochaine", prev="precedent|precedente"),
        late=dict(next="d apres", prev="d avant"),
        things=dict(sound="son|volume|volume sonore", music="musique", song="chanson|morceau", track="titre|piste"),
        here="de l ordinateur|de mon ordinateur|sur l ordinateur|du mac|de mon mac|sur le mac|du pc|de mon pc|de la musique|du systeme|systeme",
        small="un peu|un petit peu|un tout petit peu|un poil|legerement|un cran|d un cran", small_more="un peu plus|encore un peu|encore un peu plus", big="beaucoup|vachement|nettement",
        full="a fond|au maximum|au max|maximum|max", half="a la moitie|a moitie", to="a|sur|jusqu a", by="de",
        state=dict(be="est", it_is="c est|il est|elle est", down="trop fort|trop forte|vraiment trop fort|super fort|trop haut|trop eleve", down_small="un peu fort|un peu forte|un peu trop fort|un peu trop forte",
                   down_big="beaucoup trop fort|beaucoup trop forte", up="trop bas|trop basse|trop faible|pas assez fort", up_small="un peu bas|un peu basse|un peu faible|un peu trop bas"),
        more="encore|encore plus|davantage", once_more="de nouveau|encore une fois", never="desactive[rsz]? (?:le )?coupe[rsz]?|systeme son|son volume"
              "|(?:baisse|diminue|reduis|monte|remonte|augmente|coupe|eteins|arrete|desactive|reactive|active|allume|remets|mets)[rsz]? son",   # « baisse son… prix »
        open="ouvre|ouvres|ouvrez|ouvrir|rouvre|rouvrir", start="lance|lances|lancez|lancer|demarre|demarres|demarrer", goes="va sur|vas sur|aller sur|va dans|vas dans|aller dans|emmene moi sur|emmene moi dans",
        shown="mail|courrier|apercu", settings="reglages|parametres|reglages systeme|parametres systeme|preferences systeme"),
    "en": dict(
        before="hi|hello|hey|hey there|good morning|oh|oops|ok|okay|alright|all right|but|so|well|great|cool|nice|perfect",
        polite="talaria|thanks|thanks a lot|thanks so much|thank you|thank you so much|thank you very much|please|um|uh|er|just|now|right now|for me|real quick",
        asks="can you|could you|would you|will you|can we|could we|can we have|could we have|i want you to|i d like you to", hears="", art="the",
        verb=dict(down="lower|decrease|reduce", up="raise|increase", mute="mute", on="unmute", off="kill|cut|shut", set="set|turn|turn that|put|make|switch|bring|crank", pause="pause", stop="stop",
                  play="play the", resume="resume|continue", go="play|go to|go back to|skip to|jump to|give me", prev="go back a|go back one", skip="skip|skip this|skip that"),
        free=dict(down="down", up="up", quiet="quieter|turn it down|turn it back down", loud="louder|turn it up|turn it back up|crank it up", high="higher", off="off|all the way off", on="on", pause="on pause", next="next", prev="previous"),
        late=dict(back="back on", up="back up", down="back down|lower"),
        things=dict(sound="sound|volume", music="music", song="song|track"),
        here="on my computer|on the computer|on this computer|on my mac|on my laptop|on my pc|of my computer|of the computer|of the music|computer|system|my computer s|computer s|my mac s", it="it",
        small="a bit|a little|a little bit|a tiny bit|slightly|a tad|a touch|a notch", small_more="a bit more|a little more|a little bit more|some more", big="a lot|much|way",
        full="all the way up|to max|to the max|to maximum|at maximum|full|max|maximum", half="to half|at half|halfway|half way", none="all the way down", to="to|at|up to|down to", by="by",
        state=dict(be="is|s", it_is="it is|it s|that s", down="too loud|really too loud|so loud|really loud|too high", down_small="a bit loud|a bit too loud|a little loud|a little too loud", down_big="way too loud|much too loud",
                   up="too low|too quiet|not loud enough", up_small="a bit low|a bit too low|a bit quiet|a bit too quiet|a little low|a little quiet"),
        more="more|even|even more", once_more="again|once more", never="(?:set|make) (?:.* )?up|(?:put|bring) up|up to (?:eleven|11)|sound system",
        open="open|open up|launch|fire up|pull up", start="start", goes="go to|go into|take me to", shown="preview", settings="settings|system settings|system preferences"),
    "es": dict(
        before="hola|buenas|buenos dias|buenas tardes|oye|ay|ok|okay|vale|pero|bueno|pues|genial|perfecto|venga",
        polite="talaria|por favor|porfa|gracias|muchas gracias|eh|em|ahora|ahora mismo|me|para mi",
        asks="puedes|podrias|puede|podria|quiero que|quisiera que|me gustaria que", hears="bajas|subes|quitas|pones|paras|pausas|abres", art="el|la|los|las",
        verb=dict(down="baja|bajas|bajes|bajame|bajar|bajarme|reduce|reducir|disminuye|disminuir|bajale al|bajale el", up="sube|subes|subas|subeme|subir|subirme|aumenta|aumentar|subele al|subele el",
                  off="quita|quitale el|quitame|quitas|quites|quitar|corta|cortar|apaga|apagar", mute="silencia|silenciar", halt="para|parame|paras|parar", stop="deten|detener", pause="pausa|pausas|pausar", on="reactiva|reactivar|activa|activar",
                  set="pon|pones|pongas|ponme|poner|ponerme|ajusta|ajustar|deja", back="vuelve a poner|volver a poner|pon otra vez|devuelveme", resume="reanuda|reanudar|sigue con|continua|continuar|continua con",
                  go="pasa a|pasar a|ve a|vuelve a|volver a|salta a", change="cambia de|cambiar de|pasa de", skip="salta|saltar|salta esta|saltar esta|saltate esta"),
        free=dict(low="mas bajo|mas baja", high="mas alto|mas alta|mas fuerte", loud="mas volumen", quiet="menos volumen", pause="en pausa", next="siguiente|proxima", prev="anterior"), late={},
        things=dict(sound="volumen|sonido|volumen en", music="musica", song="cancion"),
        here="del ordenador|de mi ordenador|en el ordenador|del mac|de mi mac|del pc|del portatil|de la computadora|de mi computadora|de la musica|del sistema",
        small="un poco|un poquito|ligeramente", small_more="un poco mas|un poquito mas", big="mucho|bastante",
        full="al maximo|a tope|maximo", half="a la mitad", to="a|al|hasta|hasta el|a un", by="un|en un",
        state=dict(be="esta", it_is="", down="muy alto|muy alta|demasiado alto|demasiado alta|muy fuerte|demasiado fuerte", down_small="un poco alto|un poco alta|un poco fuerte",
                   up="muy bajo|muy baja|demasiado bajo|demasiado baja", up_small="un poco bajo|un poco baja"),
        more="mas|aun mas|todavia mas", once_more="otra vez|de nuevo", never="a las",
        open="abre|abres|abras|abreme|abrir|abrirme|lanza|lanzar", start="inicia|iniciar", goes="ve a|entra en|ir a|llevame a", shown="vista previa", settings="ajustes|configuracion|ajustes del sistema|preferencias del sistema"),
    "de": dict(
        before="hallo|hi|hey|ey|ach|oh|guten morgen|guten tag|ok|okay|aber|gut|also|super|perfekt|so",
        polite="talaria|danke|vielen dank|danke schon|danke sehr|doch|ah|ahm|bitte|mal|jetzt|sofort|schnell|mir|fur mich",
        asks="kannst du|konntest du|konnen sie|konnten sie|wurdest du", hears="machst du|drehst du|stellst du|schaltest du|offnest du", art="den|die|das|der|dem", it="es|s",
        verb=dict(down="verringere|reduziere|senke", up="erhohe", set="mach|mache|stell|stelle|dreh|drehe|schalt|schalte|setz|setze|machst du|drehst du|stellst du|schaltest du", pause="pausiere", stop="stoppe",
                  hold="halt|halte", go="spiel|spiele|geh zu|geh zum|zuruck zu|zuruck zum|zum", skip="uberspring|uberspringe"),
        free=dict(set="machen|stellen|drehen|schalten|setzen", down="runter|herunter|runterdrehen|herunterdrehen|verringern|reduzieren|senken", up="hoch|hochdrehen|erhohen", quiet="leiser", loud="lauter",
                  low="niedriger", high="hoher", mute="stumm|stummschalten", off="aus|ausschalten|ausmachen", on="an|ein|einschalten|anmachen", back="wieder an|wieder ein|wieder anmachen|wieder einschalten",
                  pause="auf pause|pause|pausieren", stop="stopp|stoppen|anhalten", resume="weiter|weiterspielen|fortsetzen|fort", go="spielen", skip="uberspringen",
                  next="nachstes|nachste|nachsten|nachster", prev="voriges|vorige|vorigen|voriger|vorheriges|vorherige|vorherigen|vorheriger"), late={},
        things=dict(sound="ton|sound|lautstarke|musiklautstarke", music="musik", song="lied|song|dieses lied|diesen song", track="titel|diesen titel"),
        here="vom computer|am computer|des computers|vom mac|am mac|vom rechner|am rechner|vom laptop|am laptop|vom pc|am pc|von der musik",
        small="ein bisschen|bisschen|ein wenig|etwas|ein klein wenig|ein stuck", small_more="ein bisschen mehr|etwas mehr|noch ein bisschen|noch etwas|noch ein wenig", big="viel|deutlich",
        full="auf maximum|volle", half="auf die halfte|halbe", to="auf|bis auf", by="um",
        state=dict(be="ist", it_is="es ist|das ist", down="zu laut|mir zu laut|sehr laut", down_small="etwas zu laut|ein bisschen zu laut|ein bisschen laut|etwas laut", down_big="viel zu laut",
                   up="zu leise|nicht laut genug", up_small="etwas zu leise|ein bisschen zu leise|ein bisschen leise|etwas leise"),
        more="noch|mehr|noch mehr", once_more="nochmal|noch mal|noch einmal|wieder", never="mach\\w*(?: (?!auf )\\w+){0,3} pause|(?<!auf )pause machen|(?:stell|dreh|setz)\\w* .*ein(?! (?:klein|bisschen|wenig|stuck))",
        open="offne|offnen|offnest du|aufmachen", start="starte|starten", goes="geh auf|geh zu|geh in|geh mal auf", shown="mail|vorschau", settings="einstellungen|systemeinstellungen"),
}
# The settings app, under all of its names.
SETTINGS = [name for words in T.values() for name in words["settings"].split("|")]
PERCENT = "pour cent|pourcent|percent|per cent|por ciento|prozent"
# The names one app has from one computer to the next. Common nouns that name no app (« le navigateur ») are left to the model.
NAMES = """calculatrice|calculette|calculator|calculadora|rechner|taschenrechner;calendrier|calendar|agenda|calendario|kalender;plans|maps|mapas|karten;musique|music|musica|musik
contacts|contactos|kontakte;rappels|reminders|recordatorios|erinnerungen;notes|notas|notizen;apercu|preview|vista previa|vorschau;textedit|editeur de texte|editor de texto|texteditor;chrome|google chrome
edge|microsoft edge;firefox|firefox web browser;vs code|visual studio code
word|microsoft word;excel|microsoft excel;powerpoint|microsoft powerpoint;outlook|microsoft outlook;teams|microsoft teams;moniteur d activite|activity monitor|monitor de actividad|aktivitatsanzeige
photos|fotos;messages|mensajes|nachrichten;mail|courrier|correo;app store;terminal;facetime"""
# The settings pages worth a direct way.
PAGES = {"sound": "son|sound|sonido|ton|volume|volumen", "wifi": "wifi|wi fi|wlan", "bluetooth": "bluetooth",
         "display": "ecran|ecrans|moniteurs|affichage|display|displays|screen|pantalla|pantallas|bildschirm|anzeige"}
SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com", "netflix": "https://www.netflix.com",
         "google maps": "https://www.google.com/maps", "google agenda": "https://calendar.google.com", "google calendar": "https://calendar.google.com",
         "google drive": "https://drive.google.com", "wikipedia": "https://www.wikipedia.org", "linkedin": "https://www.linkedin.com", "instagram": "https://www.instagram.com",
         "facebook": "https://www.facebook.com", "reddit": "https://www.reddit.com", "github": "https://github.com", "chatgpt": "https://chatgpt.com",
         "deezer": "https://www.deezer.com", "spotify": "https://open.spotify.com", "whatsapp": "https://web.whatsapp.com", "twitch": "https://www.twitch.tv",
         "x": "https://x.com", "twitter": "https://x.com"}

# Later words, in any language: a no that corrects, what puts back and says so, a no that puts back too, what is one just after a no, what
# approves, a please, a yes (it answers something else), a link.
NO = "non|nan|no|nope|nah|nein|nee|plutot|enfin|pardon|je veux dire|i mean|sorry|rather|actually|make that|wait|mejor|perdon|digo|lieber|besser|ich meine"
BACK = "annule|annule ca|annuler|remets comme avant|comme avant|cancel|cancel that|undo|undo that|cancela|anula|deshaz|deshazlo|abbrechen|ruckgangig|mach das ruckgangig"
UNDO = "non|nan|no|nope|nah|nein|nee|" + BACK
STOP = "arrete|arrete ca|stoppe|stop|stop it|stop that|stopp|halt|para"
GOOD = ("c est bon|c est bien|c est mieux|c est bien mieux|c est beaucoup mieux|bien mieux|beaucoup mieux|c est parfait|ca va|ca suffit|comme ca"
        "|that s good|that s fine|that s better|that s much better|that s perfect|that s enough|much better|better"
        "|asi|asi esta bien|esta bien|muy bien|ya esta|mejor|mucho mejor|passt|das passt|das reicht|so ist gut|so ist es gut|sehr gut|besser|viel besser")
PLEASE = "s il te plait|s il vous plait|stp|svp|please|por favor|porfa|bitte"
YES = "oui|ouais|ok|okay|d accord|vas y|yes|yeah|yep|sure|go ahead|si|vale|claro|venga|ja|klar|genau|bien sur"
CONDITION = re.compile(r"\W*si\W+\w", re.I)   # « si Paul appelle », without the accent of « sí, envíalo »
LATER_ON = "ensuite|luego"                   # alone, they say when: « baja el volumen… luego »
JOIN = "et|puis|et puis|ensuite|and|then|and then|y|luego|y luego|und|dann|und dann"

# Where something is, for place(). Folded too, so « où » reads as « ou » (or): it counts only just before or after its verb. What each row is:
#   tell: before « où est »; verb: asks to show; last: the same, at the end; draws: can only mean a drawing, whatever is named
#   to: whom, around the verb; where: patterns, what is looked for in the group
#   sure: says that it is a control; maybe: often does; after: that word comes last (« the Export button »); of: between it and the name
#   no: what is not to be shown; own: what is no name on a screen (theirs, « comment », « un »); acts: another request inside; end: says nothing more
PLACE: dict[str, dict[str, Any]] = {
    "fr": dict(
        tell="dis moi|dis nous|dis leur|dites moi|dites nous|me dire|nous dire|leur dire|tu sais|sais tu|est ce que tu sais|vous savez|savez vous", draws="entoure|entoures|entourez|entourer",
        verb="montre|montres|montrez|montrer|remontre|remontres|remontrez|remontrer|fais voir|fais moi voir|fais nous voir|fais leur voir|faites voir|faites nous voir|encadre|encadres|encadrez|encadrer|surligne|surlignes|surlignez"
             "|designe|designes|designez|designer|pointe|pointes|pointez|pointer|indique|indiques|indiquez|indiquer",
        to=r"moi|me|nous|leur|lui|a tous|a toutes|a tout le monde|au public|au groupe|a la classe|a la salle|a l equipe|aux \w+|a mes \w+|encore une fois|encore",
        where=r"ou (?:est ce qu |est ce que )?(?:puis je |peut on |(?:je|on|tu|nous) (?:peux |peut )?)?(?:trouve t on|trouves|trouver|trouve) (.+)"
              r"|ou (?:est ce que? )?(?:est|sont|se trouve|se trouvent) (?!ce qu)(.+)|(?:c|il|elle|ils|elles) (?:est|sont) ou (.+)|(.+?)(?: (?:c|il|elle|ils|elles))? (?:est|sont|se trouve|se trouvent) ou",
        sure="bouton|boutons|onglet|onglets|icone|icones", maybe="menu|menus|lien|liens|case a cocher|case|cases|champ|champs|barre|option|section|rubrique", of="de la|de l|de|du|des|d|pour",
        no="pas|plus|jamais", own="mon|ma|mes|ton|ta|tes|son|sa|ses|notre|nos|votre|vos|leur|leurs|comment|pourquoi|un|une",
        acts="clique|cliques|cliquez|appuie|appuies|appuyez|ouvre|ouvres|ouvrez|ferme|fermes|fermez|envoie|envoies|envoyez|supprime|supprimes|supprimez|efface|effaces|tape|tapes|tapez|ecris|ecrivez|coche|coches|cochez|decoche"
             "|selectionne|selectionnes|copie|copies|colle|colles|lance|lances|lancez|valide|valides|telecharge|telecharges|enregistre|enregistres|remplis|mets|change|va|fais|dis|lis|explique|active|desactive|utilise",
        end="sans cliquer|sans cliquer dessus|sans le cliquer|sans clic|sans rien toucher|ici|a l ecran|sur l ecran|sur mon ecran|dans cette fenetre|dans la fenetre|sur cette page|dans cette page|sur la page|dans la page|encore|encore une fois|de nouveau"),
    "en": dict(
        tell="tell me|tell us|do you know|let me know", draws="circle", verb="show|point|indicate|highlight",
        to="me|us|them|everyone|everybody|to|at|out|again|the class|the group|the room|the team|the audience|the students|the trainees", after=True,
        where=r"where (?:(?:can|could|do) (?:i|we|you) |(?:i|we) can |to )find (.+)|where (?:is|are|s|re) (.+)|where (.+?) (?:is|are)(?: located)?(?: (?:on|in|at) .+)?",
        sure="button|buttons|tab|tabs|icon|icons", maybe="menu|menus|link|links|checkbox|check box|box|field|fields|bar|option|section", of="of|for",
        no="not|never", own="my|your|his|her|our|their|how|why|what|which|who|when|where|if|whether|a|an",
        acts="click|press|tap|hit|open|close|send|delete|remove|type|write|tick|select|copy|paste|launch|run|submit|download|save|fill|put|change|go|do|tell|read|explain|use",
        end="without clicking|without clicking it|without clicking on it|here|on screen|on the screen|on my screen|in this window|in the window|on this page|on the page|again|once more|one more time"),
    "es": dict(
        tell="dime|dinos|digame|diganos|decirme|decirnos|sabes|sabe usted", draws="rodea|rodear|rodee",
        verb="muestra|muestras|muestrame|muestranos|muestrales|muestre|muestreme|muestrenos|muestreles|mostrar|mostrarme|mostrarnos|mostrarles|ensena|ensenas|ensename|ensenanos|ensenales|ensene|enseneme|ensenenos|enseneles"
             "|ensenar|ensenarme|ensenarnos|ensenarles|senala|senalame|senalanos|senale|senaleme|senalenos|senalar|indica|indicame|indicanos|indique|indiqueme|indiquenos|indicar|resalta|resaltar",
        to=r"me|nos|les|le|a todos|a todas|a todo el mundo|al publico|al grupo|a la clase|al equipo|a los \w+|a las \w+|a mis \w+|otra vez|de nuevo",
        where=r"donde (?:puedo|podemos|se puede) encontrar (.+)|donde encuentro (.+)|donde (?:esta|estan|se encuentra|se encuentran) (.+)|(.+) donde (?:esta|estan)",
        sure="boton|botones|pestana|pestanas|icono|iconos", maybe="menu|menus|enlace|enlaces|casilla|casillas|campo|campos|barra|opcion|seccion", of="de la|del|de|para",
        no="no|nunca", own="mi|mis|tu|tus|su|sus|nuestro|nuestra|nuestros|nuestras|como|un|una",
        acts="haz|pulsa|pincha|presiona|toca|abre|cierra|envia|borra|elimina|escribe|marca|selecciona|copia|pega|lanza|descarga|guarda|rellena|pon|cambia|ve|dime|lee|explica|activa|usa",
        end="sin hacer clic|sin pulsar|sin pinchar|aqui|en pantalla|en la pantalla|en mi pantalla|en esta ventana|en la ventana|en esta pagina|en la pagina|otra vez|de nuevo"),
    "de": dict(
        tell="sag mir|sag uns|sagen sie mir|sagen sie uns|mir sagen|uns sagen|weisst du|wissen sie", draws="umkreise|umkreisen", verb="zeig|zeige|zeigen sie|zeigen|zeigst du|umrande", last="zeigen",
        to="mir|uns|ihnen|allen|der klasse|der gruppe|dem publikum|dem team|den teilnehmern|den teilnehmerinnen|den schulern|den studenten|den leuten|den anderen|noch einmal|nochmal",
        where=r"wo (?:finde ich|finden wir|findet man) (.+)|wo (?:kann|konnen) (?:ich|wir|man) (.+) finden|wo (?:ist|sind|befindet sich|befinden sich) (?:(?:hier|denn) )*(.+)|wo (?:sich )?(.+?) (?:sich )?(?:ist|sind|befindet|befinden)", after=True,
        sure="schaltflache|schaltflachen|button|buttons|knopf|knopfe|symbol|symbole|icon|icons|registerkarte|registerkarten|reiter|tab|tabs", maybe="menu|menus|link|links|kontrollkastchen|kastchen|feld|felder|leiste|option|bereich",
        of="vom|von|fur|zum|zur", no="nicht|nie", own="mein|meine|meinen|dein|deine|deinen|sein|seine|ihr|ihre|ihren|unser|unsere|unseren|wie|warum|was|welche|wer|wann|wo|ob|ein|eine|einen",
        acts="klick|klicke|druck|drucke|offne|schliess|schliesse|sende|schick|schicke|losch|losche|tipp|tippe|schreib|schreibe|wahl|wahle|kopiere|starte|speichere|lade|full|fulle|setz|setze|andere|geh|mach|sag|lies|erklar|erklare",
        end="ohne zu klicken|ohne klicken|ohne klick|hier|auf dem bildschirm|auf meinem bildschirm|in diesem fenster|im fenster|auf dieser seite|auf der seite|noch einmal|nochmal"),
}


def fold(text: Any) -> str:
    """Small letters without accents nor punctuation. A repeated word is said once (« le… le volume »)."""
    text = unicodedata.normalize("NFKD", str(text or "").replace("ß", "ss").replace("%", " pour cent ")).lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"(\d)[.,:/](\d)", r"\1x\2", re.sub(r"(?<!\w)[-+](?=\d)", " sign ", text))   # « 0,5 », « -20 »: words nobody knows
    words = re.findall(r"\w+", text)
    return " ".join(w for i, w in enumerate(words) if i == 0 or w != words[i - 1] or w.isdigit())


def _split(items: str) -> list[str]:
    return [one for one in re.split(r"[|;\n]", items) if one]


def _numbers() -> dict[str, dict[str, int]]:
    """« Trente-cinq », « fünfunddreißig »: 0 to 100, as they are said."""
    fr = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split() + ["dix sept", "dix huit", "dix neuf"]
    en = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    es = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres"
          " veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve").split()
    de = "null eins zwei drei vier funf sechs sieben acht neun zehn elf zwolf dreizehn vierzehn funfzehn sechzehn siebzehn achtzehn neunzehn".split()
    out = {code: {word: n for n, word in enumerate(words)} for code, words in (("fr", fr), ("en", en), ("es", es), ("de", de))}
    for ten, word, up_to in ((20, "vingt", 9), (30, "trente", 9), (40, "quarante", 9), (50, "cinquante", 9), (60, "soixante", 19), (80, "quatre vingt", 19),
                             (80, "quatre vingts", 0), (70, "septante", 9), (80, "huitante", 9), (90, "nonante", 9)):
        out["fr"].update({f"{word} {fr[n]}" if n else word: ten + n for n in range(up_to + 1)})
        out["fr"].update({f"{word} et {fr[n]}": ten + n for n in (1, 11) if n <= up_to})
    for i, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2):
        out["en"].update({f"{word} {en[n]}" if n else word: 10 * i + n for n in range(10)})
    for i, word in enumerate("treinta cuarenta cincuenta sesenta setenta ochenta noventa".split(), 3):
        out["es"].update({f"{word} y {es[n]}" if n else word: 10 * i + n for n in range(10)})
    for i, word in enumerate("zwanzig dreissig vierzig funfzig sechzig siebzig achtzig neunzig".split(), 2):
        out["de"].update({("ein" if n == 1 else de[n]) + "und" + word if n else word: 10 * i + n for n in range(10)})
    out["fr"]["cent"] = out["en"]["a hundred"] = out["en"]["one hundred"] = out["es"]["cien"] = out["de"]["hundert"] = 100
    return out


def _known(code: str, numbers: dict[str, int]) -> dict[str, tuple[str, Any]]:
    """Every phrase of a language, and what it is."""
    t, out = T[code], {}

    def add(items: str, *what: Any) -> None:
        out.update({one: what for one in _split(items) if one not in out})
    for kind in ("verb", "free", "things"):
        for value, items in t[kind].items():
            add(items, kind, value)
    for value, items in t["late"].items():
        add(items, "late", value)
    for way in ("down", "down_small", "down_big", "up", "up_small"):
        for kind, subject in (("state", "be"), ("remark", "it_is")):
            for be in _split(t["state"][subject]):
                add("|".join(f"{be} {how}" for how in _split(t["state"].get(way, ""))), kind, (way.partition("_")[0], way.partition("_")[2]))
    for kind in ("before", "polite", "asks", "hears", "art", "here", "it", "more", "once_more", "to", "by"):
        add(t.get(kind, ""), kind, "")
    for size in ("small", "small_more", "big", "full", "half", "none"):
        add(t.get(size, ""), "size", size)
    for word, n in numbers.items():
        add(word, "number", n)
    add(PERCENT, "percent", "")
    return out


KNOWN = {code: _known(code, numbers) for code, numbers in _numbers().items()}
_LATE = {code: {w: v for v, items in T[code]["late"].items() for w in _split(items)} for code in T}
_LONGEST = max(len(phrase.split()) for words in KNOWN.values() for phrase in words)
_NOTHING = {"before", "polite", "asks", "hears", "art"}   # kinds that change no meaning
_HOW_LOUD, _WHOLE = {"quiet", "loud", "low", "high"}, set("maximum max maximo full volle halbe".split())


def _tags(text: str, code: str) -> Optional[list[Tag]]:
    """The words as known phrases, the longest first; None as soon as one word is known in no way."""
    words, known = text.split(), KNOWN[code]
    ends: list[Optional[list[Tag]]] = [None] * len(words) + [[]]
    for i in range(len(words) - 1, -1, -1):
        for n in range(min(_LONGEST, len(words) - i), 0, -1):
            phrase, after = " ".join(words[i:i + n]), ends[i + n]
            what = ("number", int(phrase)) if re.fullmatch(r"[0-9]{1,3}", phrase) else known.get(phrase)
            if what and after is not None:
                ends[i] = [(what[0], what[1], phrase)] + after
                break
    return ends[0]


def _has(text: str, items: str) -> bool:
    return any(f" {one} " in f" {text} " for one in _split(items))


def _trim(text: str, start: str, end: str = "") -> str:
    """The text without these phrases around it."""
    for items, pattern in ((start, r"^(?:%s)(?: |$)"), (end, r"(?:^| )(?:%s)$")):
        around = re.compile(pattern % "|".join(sorted(_split(items), key=len, reverse=True)))
        while items and text and around.search(text):
            text = around.sub("", text).strip()
    return text


def _request(raw: str, code: str) -> bool:
    """« Plus fort ? » asks what happened; « tu peux monter le son ? » asks for it."""
    t = T[code]
    if t["hears"] and "?" not in raw and _has(fold(raw), t["hears"]) and not _has(fold(raw), t["asks"]):
        return False
    return all(_has(part, t["asks"] + "|" + t["hears"]) or all(kind in _NOTHING for kind, _, _ in _tags(part, code) or [("", "", "")]) for part in map(fold, raw.split("?")[:-1]) if part)


def _never(text: str, code: str) -> bool:
    return bool(re.search(rf"\b(?:{T[code].get('never', '$^')})\b", text))


def _in(raw: str, code: str, about: str = "", foreign: bool = False) -> Optional[Gesture]:
    """What a sentence asks for in this language. `about`: what it speaks of when it names nothing."""
    text = fold(raw)
    if not text or len(text.split()) > 30 or _never(text, code) or not _request(raw, code):
        return None
    tags = _tags(text, code)
    if tags is None:
        return _opening(text, code)
    if foreign and not {"verb", "things"} <= {kind for kind, _, _ in tags}:   # « son 30 » is Spanish too
        return None
    return _meaning(tags, code, about)


def _only_named(tags: list[Tag]) -> bool:
    """« Le plus fort », « le volume maximum », « on the sound », « lauter Musik » (nothing but music): something is named, nothing is asked."""
    said = [tag for tag in tags if tag[0] not in ("before", "polite")]
    ordered = any(kind in ("verb", "asks", "hears") or value == "set" for kind, value, _ in said)
    article, percent = any(kind == "art" for kind, _, _ in said), any(kind == "percent" for kind, _, _ in said)
    before: Tag = ("", "", "")
    thing = turned = False
    for tag in said:
        kind, value, phrase = tag
        loud = kind == "free" and value in _HOW_LOUD
        if loud and before[0] == "art" and (thing or not ordered):   # « mets-le plus fort » asks for it
            return True
        if not ordered and (kind == "things" and (turned or before[0] == "free" and before[1] in _HOW_LOUD)
                            or article and (phrase in _WHOLE or kind == "number" and before[0] not in ("to", "by") and not percent)):
            return True
        thing, turned, before = thing or kind == "things", turned or kind == "free" and value in ("on", "off", "back"), tag
    return False


def _meaning(tags: list[Tag], code: str, about: str = "") -> Optional[Gesture]:
    if _only_named(tags):
        return None
    acts: set[str] = set()
    things: set[str] = set()
    kinds: set[str] = set()
    size, number, prep, percent, last = "", None, "", False, ""
    for kind, value, phrase in tags:
        if things and phrase in _LATE[code]:   # « lower the volume », « make the volume lower »
            kind, value = "free", _LATE[code][phrase]
        if kind in _NOTHING:
            kinds.add(kind)
            continue
        if kind == "number" and not kinds - _NOTHING:   # « 3. Son » is a line of a list
            return None
        if prep and kind != "number" or kind == "percent" and last != "number" or kind == "late":
            return None
        if kind == "verb" and things and not kinds & {"state", "remark"}:   # « le son baisse » tells, it does not ask
            return None
        if kind in ("verb", "free"):
            acts.add(value)
        elif kind == "things":
            things.add(value)
        elif kind in ("state", "remark"):
            acts.add(value[0])
            value = value[1]
        elif kind in ("to", "by"):
            prep = kind
        elif kind == "number":
            if number:
                return None
            number, prep = (prep, value), ""
        if kind == "size" or kind in ("state", "remark") and value:
            if size and size != value:
                return None
            size = value
        percent, last = percent or kind == "percent", kind
        kinds.add(kind)
    placed = "set" in acts
    acts -= {"set"}
    if things == {"sound", "music"}:   # « le volume de la musique »
        things = {"sound"}
    if prep or len(things) > 1 or "here" in kinds and "sound" not in things or "remark" in kinds and not kinds & {"verb", "free"}:
        return None
    thing, step = next(iter(things), about), size.partition("_")[0]
    if not thing:
        if acts == {"pause"} and not kinds - _NOTHING - {"verb", "free"} and (placed or "art" not in kinds):   # « la pause » is a noun
            return {"do": "music", "act": "pause", "named": False}
        if not (acts <= {"quiet", "down"} and "quiet" in acts or acts <= {"loud", "up"} and "loud" in acts):
            return None
        thing = "sound"
    elif "it" in kinds:
        return None
    down, up = acts & {"down", "quiet", "low"}, acts & {"up", "loud", "high"}
    way, other = (1 if up else -1 if down else 0), acts - down - up
    if down and up:
        return None
    level = {"full": 100, "half": 50, "none": 0}.get(step)
    if thing == "sound" or thing == "music" and (way or number or step in ("full", "none")):
        if thing == "music" and (code == "es" and way and "state" not in kinds or number and not percent):   # « baja la música »: download it; « à 30 »: seconds
            return None
        if way or number or step:
            if other - {"back"}:
                return None
            if number:
                return None if step else _to_a_number(number[0], number[1], way, percent, code)
            if level is not None:   # « baisse le son à moitié »: to 50, or half of it?
                return None if way < 0 else {"do": "sound", "to": level}
            return {"do": "sound", "by": way * STEP[step]} if way else None
        if other in ({"off"}, {"mute"}, {"stop"}):
            return {"do": "sound", "act": "mute"}
        return {"do": "sound", "act": "unmute"} if other in ({"on"}, {"back"}) else None
    if way or number or step:
        return None
    act = ""
    if other & {"next", "prev"}:
        act = "" if other - {"next", "go", "play", "skip", "back"} and other - {"prev", "go", "play", "back"} else "next" if "next" in other else "previous"
    elif other == {"skip"} and thing != "music" or other == {"change"} and thing != "track":
        act = "next"
    elif thing != "track" and "more" not in kinds:
        if other in ({"pause"}, {"stop"}, {"halt"}, {"hold", "on"}) or other == {"off"} and thing == "music":
            act = "pause"
        elif other in ({"resume"}, {"resume", "go"}) or other in ({"play"}, {"back"}, {"back", "go"}) and thing == "music":   # « play the song » is another song
            act = "play"
    return {"do": "music", "act": act, "named": True} if act else None


def _to_a_number(how: str, n: int, way: int, percent: bool, code: str) -> Optional[Gesture]:
    hour = how == "to" or how == "by" and code == "de"   # « at eleven », « um elf »
    if n > 100 or 0 < n <= (12 if hour else 10) and not percent:   # out of ten, a title, a time
        return None
    if how == "by":
        return {"do": "sound", "by": way * n, "exact": True} if way and way * n > -50 else None   # « by fifty percent »: half of it, or silence?
    if not how and way or way > 0 and n == 0 or way < 0 and n == 100:   # « baisse le son 30 »: to, or by?
        return None
    return {"do": "sound", "to": n}


def _opening(text: str, code: str) -> Optional[Gesture]:
    """« Ouvre X ». The name is whatever was said: whoever opens it must find that very name."""
    t = T[code]
    text = _trim(text, "|".join((t["before"], t["polite"], t["asks"], "tu me|tu m")), t["polite"])
    verb = name = ""
    for said in sorted(_split("|".join((t["open"], t["start"], t["goes"]))), key=len, reverse=True):
        if text.startswith(said + " "):
            verb, name = said, text[len(said):]
        elif code == "de" and text.endswith(" " + said) and " " not in said:   # « Notizen öffnen »
            verb, name = said, text[:-len(said)]
        if verb:
            break
    else:
        apart = re.fullmatch(r"(?:mach|mache|machst du) (.+) auf", text) if code == "de" else None
        if not apart:
            return None
        verb, name = "offne", apart[1]
    name = _trim(name.strip(), t["polite"], t["polite"])
    if code == "fr":
        name = re.sub(r"(?<=.) la$", "", name)   # « ouvre Notes, là »
    bare = _trim(name, t["art"])
    article, goes, start = bare != name, verb in _split(t["goes"]), verb in _split(t["start"])
    known = {one: _split(group) for group in re.split(r"[;\n]", NAMES) for one in _split(group)}
    if bare in known["music"]:   # the app, or something to play
        return {"do": "music", "act": "play", "named": True} if start and article else None if start or article or goes else {"do": "open", "names": _names(bare, known), "article": False, "url": ""}
    for said in sorted(_split(t["settings"]), key=len, reverse=True):
        inner = re.fullmatch(rf"(?:(.*) )?{said}(?: (.*))?", bare) or code == "de" and re.fullmatch(rf"(\w+){said}()", bare)
        if inner:
            which = _trim(f"{inner[1] or ''} {inner[2] or ''}".strip(), t["here"] + "|mac|app|" + t["art"], t["here"])
            which = _trim(which, "du|de|des|d|del|of|for|von|vom|fur")
            which = _trim(which, t["art"])
            return {"do": "open", "settings": ""} if not which else next(({"do": "open", "settings": key} for key, words in PAGES.items() if which in _split(words)), None)
    site = re.sub(r"^(?:site|sitio|website|webseite) (?:web )?(?:(?:de|d|of|von) )?|(?: (?:point|dot|punto|punkt))? com$| (?:site|website)$", "", bare)
    if site in SITES:
        return {"do": "open", "names": _names(site, known), "article": article, "url": SITES[site]}
    if bare not in known:
        alone = _trim(bare, "appli|app|application|logiciel|programme|programa|aplicacion|programm|anwendung", "app|application|anwendung")
        if alone != bare:   # « l'appli Notes » says that it is one
            bare, article = _trim(alone, "de|d|of|von"), False
    if goes or not bare or len(bare.split()) > 5 or article and bare in _split(t["shown"]):   # « va sur X » is often a click in a page
        return None
    return {"do": "open", "names": _names(bare, known), "article": article, "url": ""}


def _names(said: str, known: dict[str, list[str]]) -> list[str]:
    """The name as it was said, then the ones the same app has elsewhere."""
    return [said] + [one for one in known.get(said, ()) if one != said]


# A name as it was heard. The dictation writes a word of its own for a name it does not know: « obsidienne » for Obsidian, « Metz » for what is left of
# Hermès after « ouvrir ». Both are written down by their sound, roughly, for the four languages at once, and compared. AppFinder.swift has the same
# rules, and tests/heard_cases.json is the table that both answer.
_SOUNDS = [(re.compile(what), to) for what, to in (
    ("ch(?=[rl])", "k"), ("t?sch|sh|t?ch", "C"), ("ph", "f"), ("g(?=[eiy])", "j"), ("h", ""), ("ck|qu(?=[aeiouy])|q", "k"), ("c(?=[eiy])", "s"), ("c", "k"), ("x", "ks"), ("t?z|ts", "s"),
    ("eau|au|aw", "o"), ("oo|ou|w", "u"), ("[ae][iy]|[ao]e", "e"), ("oi|oy", "ua"), ("y", "i"), ("(?<=[^aeiou])e$", ""))]
_CLOSE = "bp dt gk fv uv mn sC Cj sj lr".split()   # a dictation takes one for the other
# « Un mail », « my photos »: a thing, not a name. « Abrir sesión » is to log in.
_THING = re.compile(r"(?:une?|des|mon|ma|mes|ton|ta|tes|son|sa|ses|notre|nos|votre|vos|ce|cet|cette|ces|an?|my|your|our|this|that|these|those|some|una|unos|unas|mis?|tus?|sus?"
                    r"|est[aeo]s?|[md]?eine?[nmrs]?|unsere?[nmrs]?|diese[nmrs]?|sesion) ")
ASK, SURE, APART = 0.71, 0.92, 0.25   # how alike: to ask « Tu veux dire Hermes ? », to open without a word, and how far any other app must then be


def sounds(name: str) -> str:
    """« Obsidienne »: obsidien; « MMS », that is spelled out: emes. C is « ch »."""
    out = ""
    for word in fold(re.sub("(?<=[a-z])(?=[A-Z])", " ", re.sub("[çÇ]", "s", name))).split():
        if re.fullmatch("[b-df-hj-np-tv-xz]+", word):
            word = "".join("e" + c if c in "flmnrsx" else c + "e" for c in word)
        for what, to in _SOUNDS:
            word = what.sub(to, word)
        out += word
    return re.sub(r"([a-zC]+?)\1+", r"\1", out)   # a sound said twice is heard once


def _weights(sound: str) -> list[float]:
    """A vowel is heard half as well as a consonant, and so is a last « s »."""
    return [0.5 if c in "aeiou" or c == "s" and i == len(sound) - 1 else 1.0 for i, c in enumerate(sound)]


def alike(a: str, b: str) -> float:
    """How close two sounds are, 1 for the same: what must be changed in one to have the other, over the longer one."""
    ours, theirs = _weights(a), _weights(b)
    row = [sum(theirs[:j]) for j in range(len(b) + 1)]
    for x, gone in zip(a, ours):
        new = [row[0] + gone]
        for j, y in enumerate(b):
            vowels = (x in "aeiou") + (y in "aeiou")
            other = 0 if x == y else 0.25 if vowels == 2 else 0.5 if any(x in two and y in two for two in _CLOSE) else 1.25 if vowels else 1
            new.append(min(new[j] + theirs[j], row[j + 1] + gone, row[j] + other))
        row = new
    return 1 - row[-1] / max(sum(ours), sum(theirs), 1)


def heard(said: str, apps: dict[str, str], text: str = "") -> Optional[tuple[str, bool]]:
    """The app they named, when none is called what was written down, and whether it can be no other. `apps`: name → which app it is;
    `text`: the sentence, as the end of the verb may have taken the beginning of the name."""
    sound, bare = sounds(said), re.compile("[aeiou]")
    size = sum(_weights(sound))
    if size < 2 or _THING.match(fold(said) + " "):
        return None
    end = sounds(fold(text).rpartition(" " + fold(said))[0])[-2:]
    found = []
    for name in apps:
        whole, rest = sounds(name), sounds(name.partition(" ")[2])   # « crome », for Google Chrome
        same = alike(sound, whole)
        found.append((max(same, 0.8 * alike(end + sound, whole) if end else 0, 0.8 * alike(sound, rest) if rest else 0), same, name, whole))
    if not found or (best := max(found, key=lambda one: one[:2]))[0] < ASK:
        return None
    close, same, name, whole = best
    if sound != whole and any(f"{fold(said)} ".startswith(f"{fold(app)} ") or f" {fold(said)}".endswith(f" {fold(app)}") for app in apps):
        return None   # « donc Obsidian »: the name is there, and it is no doubt
    short, long = sorted((fold(said).replace(" ", ""), fold(name).replace(" ", "")), key=len)
    several = long.startswith(short) and re.fullmatch("e?[snr]?", long[len(short):])   # « photo » is not Photos
    exact = sound == whole and size >= 3 or same >= SURE and size >= 5.5 and bare.sub("", sound) == bare.sub("", whole)   # only a vowel in a long name
    return name, bool(same == close and exact and not several and all(other[1] < same - APART or apps[other[2]] == apps[name] for other in found))


def known() -> list[str]:
    """The names of sites, of apps that have several, and of the settings."""
    return [*SITES, *(name for group in re.split(r"[;\n]", NAMES) for name in _split(group)), *SETTINGS]


def _read(text: Any, language: str) -> tuple[Optional[Gesture], str]:
    """The gesture, and the language it was said in."""
    raw, own = str(text or ""), str(language or "")[:2].lower()
    if len(raw) > 300:
        return None, own
    if own in T:
        gesture = _in(raw, own)
        if gesture:
            return gesture, own
    found = [(gesture, code) for code in T if code != own for gesture in [_in(raw, code, foreign=True)] if gesture]
    return found[0] if found and all(gesture == found[0][0] for gesture, _ in found) else (None, own)


def parse(text: Any, language: str = "fr") -> Optional[Gesture]:
    """The one gesture a sentence asks for, or None: the model."""
    return _read(text, language)[0]


MINE = {"fr": "mon|ma|mes", "en": "my", "es": "mi|mis", "de": "mein|meine|meinen"}


def aside(text: Any, language: str = "fr") -> Optional[Gesture]:
    """What to open, when it is the end of a longer sentence: « Tiens, j'aimerais bien que tu ouvres ma calculatrice ». For whoever knows that they
    ask for nothing else, and that « mes notes » are the app: these words alone do not tell (« À quelle heure ouvre le musée »)."""
    said, own = fold(text), str(language or "")[:2].lower()
    for code in sorted(T, key=lambda one: one != own):
        verbs = [found.start() for found in re.finditer(rf"\b(?:{T[code]['open']}|{T[code]['start']}) ", said)]
        end = re.sub(rf"^(\w+) (?:{MINE[code]}) ", rf"\1 {T[code]['art'].split('|')[0]} ", said[verbs[-1]:]) if verbs else ""
        gesture = _opening(end, code) if end and not _never(said, code) else None
        if gesture and gesture["do"] == "open":
            more = {*_split(JOIN), *_split(PLACE[code]["acts"])} & {word for name in gesture.get("names", []) for word in name.split()}
            return None if more else gesture
    return None


def place(text: Any, language: str = "fr") -> Optional[dict[str, Any]]:
    """« Montre-moi où est le bouton Exporter »: what to look for in the window, or None: these words ask for something else.

    "names": the name without the word that says it is a button, then with it, folded. "how": "sure", they only want to see where it is;
    "maybe", they may (« où est la gare ? »); "exact", only when something has that very name (« Exporter et clique dessus »)."""
    raw, own = str(text or ""), str(language or "")[:2].lower()
    if len(raw) > 300:
        return None
    if own in T and (found := _place(fold(raw), own)):
        return found
    others = [one for code in T if code != own for one in [_place(fold(raw), code)] if one]
    return others[0] if others and all(one == others[0] for one in others) else None


def _place(text: str, code: str) -> Optional[dict[str, Any]]:
    t, p = T[code], PLACE[code]
    close = "|".join([p["end"], *(word for word in _split(t["polite"]) if word not in _split(p["to"])), *(["la"] if code == "fr" else [])])   # « se souvenir de moi » is a name
    text = _trim(text, "|".join((JOIN, t["before"], t["polite"], t["asks"], p["tell"], "tu me|tu nous|tu leur|tu lui", p["end"])), close)
    draws = re.match(rf"(?:(?:{p['to']}) )*(?:{p['draws']}) ", text)
    shows = re.fullmatch(rf"(?:(?:{p['to']}) )*(?:{p['draws']}|{p['verb']})(?: (?:{p['to']}))*(?: (.+))?", text) \
        or "last" in p and re.fullmatch(rf"(?:(?:{p['to']}) )*(.+) {p['last']}", text)
    text = _trim(shows[1] or "", t["polite"]) if shows else text
    where = re.fullmatch(p["where"], text)
    if where:
        text = _trim(next(filter(None, where.groups())), "", p["end"])
    whole = _trim(text, t["art"])
    if not (shows or where) or not whole or _trim(text, p["no"]) != text or code == "de" and re.search(r"(?<! jetzt) nicht$", text):
        return None
    article = whole != text
    if not article and _trim(whole, p["own"]) != whole:   # « mes mails », « comment exporter »; « l'onglet Mon compte » is one
        return None
    name, kind, last = _control(whole, p)
    if not (kind or where or draws) or len(name.split()) > 8:   # « montre-moi la météo »
        return None
    if kind and not last and (bare := _trim(name, p["of"])) != name:   # « l'icône de partage »
        name = _trim(bare, t["art"]) or name
    plain = shows and where   # « montre-moi où est … »: nothing else can be meant
    more = any(word in _split(JOIN) for word in name.split()) or any(word in _split(p["acts"]) for word in name.split()[1:])
    more = more or last and not plain and _has(name, f"{t['art']}|{p['of']}")   # « the contents of the Export tab »
    how = "exact" if more or not name or not article and not plain else "sure" if plain or kind == "sure" else "maybe"
    return {"names": list(dict.fromkeys(filter(None, (name, whole)))), "how": how}


def _control(said: str, p: dict[str, Any]) -> tuple[str, str, bool]:
    """The name without the word that says what it is, how much that word says ("" when there is none), and whether it came last."""
    for kind in ("sure", "maybe"):
        words = "|".join(sorted(_split(p[kind]), key=len, reverse=True))
        if p.get("after") and (found := re.fullmatch(rf"(?:(.+) )?(?:{words})", said)):
            return found[1] or "", kind, True
        if (found := re.fullmatch(rf"(?:{words})(?: (.+))?", said)):
            return found[1] or "", kind, False
    return said, "", False


def later(first: str, gesture: Optional[Gesture], new: str, language: str = "fr", since: float = 0.0, near: float = NEAR) -> tuple[str, Optional[Gesture]]:
    """What words that come `since` seconds after a gesture do to it. `first`: the sentence that began it; `gesture`: the last one done.

    "nothing": politeness, or they approve; "again", "change" and "new" come with the gesture to do now ("change": from the value before);
    "undo": put back what it changed; "rest": they change its meaning, or they are another request; "": they have nothing to do
    with it (a yes to a question, too late): as if there had been no gesture."""
    new = new.replace("？", "?")
    question = "?" in new
    one_q = new.count("?") == 1 and new.rstrip().endswith("?")
    if fold(new).startswith(fold(first) + " "):   # the sentence again from its start: only its end is new
        new = " ".join(fold(new).split()[len(fold(first).split()):]) + "?" * question
    own, _ = _read(re.sub(rf"^\W*(?:{JOIN})\b", "", new, flags=re.I), language)
    other = ("new", own) if own else ("", None)
    if not gesture or since > max(AGAIN, near):
        return other
    if since <= near and (CONDITION.match(new) or fold(new) in _split(LATER_ON)):
        return "rest", None
    code = _read(first, language)[1]
    code = code if code in T else "en"
    t, close = T[code], since <= near
    around = "|".join((t["before"], t["polite"]))
    left = _trim(fold(new), "|".join((JOIN.replace("|y|", "|"), around, YES)), t["polite"])
    if not left or not question and not _trim(fold(new), "|".join((GOOD, around, YES))):   # « merci », « c'est mieux »
        return ("" if _has(fold(new), YES) or not close else "nothing"), None
    if not question or one_q:
        again = _once_more(gesture, left, code, close and not own, question)
        if again:
            return "again", again
        if not question and not own and not _trim(left, UNDO) and _has(left, BACK):   # « annule » is for it, as late as « encore »; « non » may be for anything by then
            return "undo", None
    if own or not close:
        return other
    if not _trim(left, UNDO):   # « non, annule »
        return "undo", None
    said = _trim(left, "|".join((NO, around)), "|".join((NO, t["polite"])))
    corrected, encore = said != left, _has(said, t["more"] + "|" + t["once_more"])
    if corrected and said and not _trim(said, STOP):   # « non, arrête ! » wants the sound back, not silence
        return "undo", None
    whole = None if "?" in new or encore or not said else _read(f"{first} {said}", code)[0]
    if whole and whole["do"] == gesture["do"] == "sound":
        if whole != gesture:
            if _ends(said, code, _NOTHING) and whole == _read(first, code)[0]:   # « à 30 », « non, 40 », « pour cent »: the end of what was corrected
                return "nothing", None
            return "change", whole
        if not corrected:
            return "nothing", None
    if gesture["do"] == "sound" and "?" not in new and not _never(said, code):
        change = _other_number(gesture, said, code, corrected) or (_in(said, code, about="sound") if corrected else None)
        if change and change["do"] == "sound":
            return "change", change
    if whole and whole["do"] == gesture["do"]:
        if whole.get("act") == "pause" == gesture.get("act") and not corrected:   # « mets en pause », « la musique »
            return ("nothing", None) if whole == gesture else ("new", whole)
        if whole.get("settings") and gesture.get("settings") == "":   # « ouvre les réglages », « du son »
            return "new", whole
    return ("" if _trim(fold(new), YES) != fold(new) else "rest"), None


def _ends(words: str, code: str, beside: Iterable[str] = ()) -> bool:
    """« Pour cent », « sur le Mac »: the end of a level, that changes nothing to it."""
    return all(kind in ("percent", "here", "things", *beside) for kind, _, _ in _tags(words, code) or [("", "", "")])


def only_please(said: Any, after: tuple[str, ...], language: str = "fr") -> bool:
    """Nothing more than a « please » or the end of the same order was added to what was said: `after`, all that was heard since,
    each time with the sentence again from its start or not."""
    said = fold(said)
    added = [new[len(said):] if f"{new} ".startswith(f"{said} ") else new for new in map(fold, after)]
    left = _trim(" ".join(" ".join(added).split()), PLEASE, PLEASE)
    return not left or _ends(left, _read(said, language)[1])


def names_sound(words: Any, language: str = "fr") -> bool:
    """« Baisse le son », not « turn it down » nor « moins fort »: just after a question, those may answer it."""
    text, own = fold(words), str(language or "")[:2].lower()
    return any(kind == "things" for code in dict.fromkeys((own if own in T else "en", *T)) for kind, _, _ in _tags(text, code) or [])


def has_verb(words: Any, language: str = "fr") -> bool:
    """« Coupe la vidéo », just after a gesture: the words begin with a verb of their own. They are another request, not its end."""
    code = str(language or "")[:2].lower()
    t = T[code if code in T else "en"]
    text = _trim(fold(words), "|".join((JOIN, t["before"], t["polite"], t["asks"])))
    return any(f"{text} ".startswith(f"{verb} ") for kind, items in t["verb"].items() if kind != "halt" for verb in _split(items))   # « para la reunión »


def _once_more(gesture: Gesture, words: str, code: str, bare: bool, asked: bool = False) -> Optional[Gesture]:
    """« Encore », « encore plus bas », « baisse encore un peu »: one more step. `bare`: « plus bas » is enough; `asked`: pure repeats only."""
    tags = [tag for tag in _tags(words, code) or [] if tag[0] not in _NOTHING]
    kinds, size = {kind for kind, _, _ in tags}, next((value for kind, value, _ in tags if kind == "size"), "")
    more = bool(kinds & {"more", "once_more"}) or size == "small_more"
    if more and not kinds - {"more", "once_more"} and (gesture.get("act") in ("next", "previous") or "by" in gesture):
        return dict(gesture)
    if gesture["do"] != "sound" or "act" in gesture or not tags or "number" in kinds or not more and not bare:
        return None
    way = 1 if gesture.get("by", 0) > 0 else -1
    if not kinds - {"more", "once_more", "size"}:
        step = STEP.get(size.partition("_")[0])
        return {"do": "sound", "by": way * step} if more and step and "by" in gesture else None
    if asked:
        return None
    again = _meaning(tags, code, about="sound")
    return again if again and "by" in again and ("to" in gesture or again["by"] * way > 0) else None


def _other_number(gesture: Gesture, words: str, code: str, corrected: bool) -> Optional[Gesture]:
    """« Non, 40 » after « à 30 », « cinq » after « à vingt ». « Coupe le son », « à 20 »: a level, or a time?"""
    if "act" in gesture and not corrected:
        return None
    tags = [tag for tag in _tags(words, code) or [] if tag[0] not in _NOTHING]
    kinds = [kind for kind, _, _ in tags]
    if kinds.count("number") != 1 or set(kinds) - {"number", "percent", "to", "by"}:
        return None
    n, was = next(value for kind, value, _ in tags if kind == "number"), gesture.get("to", 0)
    if not corrected and kinds[0] == "number" and was >= 20 and was % 10 == 0:
        if 0 < n < 10 and was < 100:
            return {"do": "sound", "to": was + n}
        if code == "fr" and was in (60, 80) and 10 <= n < 20:   # « soixante », « quinze »: 75, or 15?
            return None
    how = kinds[0] if kinds[0] in ("to", "by") else "to" if "to" in gesture else ""
    way = 0 if "by" not in gesture else 1 if gesture["by"] > 0 else -1
    return _to_a_number(how, n, way, "percent" in kinds, code) if how else None
