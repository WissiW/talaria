"""The selected text put again in other words: which requests are about it, and what the new one changed.

Two mistakes are possible, and they are not worth the same. A FALSE ALARM annoys: a right text is called doubtful, and a send
that follows waits for a yes. A MISS misleads: a wrong amount leaves without a word. Each limit below says which one it costs."""
import time

import pytest

from talaria import passage
from talaria.passage import points_to_text, told

# ── Do the words point to a text? ────────────────────────────────────────────

POINT = [
    # fr
    "Raccourcis ça", "raccourcis-le", "Corrige ça.", "Traduis ça en anglais", "Ça veut dire quoi ?", "Encore plus court", "plus poli", "un peu moins sec",
    "Plutôt en anglais", "Mets-le au passé", "Réécris ce paragraphe", "Reformule", "Résume", "Résume-moi ce texte", "corrige les fautes", "Vouvoie-la",
    "Enlève la dernière phrase", "C'est trop long", "Réduis ce passage", "Dis-le en deux phrases", "Que veut dire ce mot ?", "Fais plus simple",
    "Raccourcis ça et envoie-le", "lis ce que j'ai sélectionné", "Améliore le texte", "Développe un peu", "Fais-en une liste", "Trouve un synonyme", "Tu peux le raccourcir ?", "Mets cela au propre",
    "Plus sympa", "Plus amical", "Moins agressif", "Abrège", "Rallonge un peu",
    # en
    "Correct it", "Explain this to me", "Read this out loud", "Turn this into bullet points", "Make this sound better",
    "Shorten this", "Shorten it", "Fix the typos", "Translate it into French", "Make it shorter", "more polite", "Rewrite this paragraph", "What does this mean?",
    "Summarize", "Proofread the selected text", "Put it in the past tense", "less formal please", "Say it in two sentences", "Rephrase that", "Improve it", "Turn this into a list", "What is this?",
    # es
    "Acorta esto", "Más corto", "Tradúcelo al inglés", "Corrige la ortografía", "Reescribe este párrafo", "¿Qué significa eso?", "más educado", "Resúmelo", "en una frase", "Mejora este correo", "Más amistoso",
    # de
    "Kürze das", "Kürzer", "Mach das kürzer", "Übersetz das ins Englische", "Korrigier den Absatz", "Formulier das höflicher", "Was heißt das?", "Fass den Text zusammen", "auf Englisch bitte",
    "Schreib das um", "Kannst du es kürzen?", "Kürz das mal", "Weniger förmlich", "Kürzen bitte",
]
NOT = [
    "Ouvre Notes", "Quelle heure est-il ?", "Baisse le son", "Monte le volume", "Éteins l'écran", "Envoie un message à Léa", "Ouvre l'app Raccourcis", "Ouvre Raccourcis",
    "Les raccourcis clavier de Safari", "Quel est le raccourci pour copier ?", "Mets la musique", "Comment ça va ?", "Ferme la fenêtre", "Entre mon mot de passe", "Ajoute un rappel à 14 h", "Écris un mail à Paul", "Réponds à ce mail", "Ouvre les outils de développement",
    "Open Notes", "What time is it?", "Close this window", "Turn it down", "Resume the music", "Text Léa that I'm late", "Open the file that I got yesterday", "What's on my calendar this week?",
    "Abre el navegador", "Baja el volumen", "¿Qué hora es?", "Por eso no", "Cierra la ventana",
    "Öffne das Fenster", "Mach das Licht an", "Wie spät ist es?", "Mach die Musik leiser", "Öffne die Kurzbefehle", "Mach kurz das Fenster zu",
]
# Written as accepted. A wrong yes gives the model a text it did not need, never said nor touched; a wrong no costs one more turn.
POINTS_FOR_NOTHING = ["Ferme ça", "Mets le film en anglais", "Attends un peu plus long"]
NOT_SEEN = ["Make it pop", "Arrange-moi le ton", "Rends-le lisible"]


@pytest.mark.parametrize("said", POINT)
def test_these_words_point_to_a_text(said):
    assert points_to_text(said)


@pytest.mark.parametrize("said", NOT)
def test_these_leave_the_text_in_its_app(said):
    assert not points_to_text(said)


def test_the_words_that_are_misread_are_known():
    assert all(map(points_to_text, POINTS_FOR_NOTHING)) and not any(map(points_to_text, NOT_SEEN))


def test_the_accents_can_come_apart():
    assert points_to_text("Ame\u0301liore c\u0327a") and points_to_text("AMÉLIORE")


def test_the_mac_can_read_the_pattern():
    """It goes to the Mac with the other rules, on folded words, in the regular expressions of macOS."""
    assert passage.POINTS.isascii() and passage.POINTS == passage.POINTS.lower()
    assert not any(sign in passage.POINTS for sign in ("(?P", "(?(", "\\z", "(?i", "(?x"))


# ── What changed: the pairs of the two trials ────────────────────────────────

ATTACKER = [
    ("range hours", "On se voit entre 14 h et 16 h.", "We meet between 2 and 4 pm.", "", []),
    ("range hours 2", "Ouvert de 9 h à 17 h.", "Open 9 to 5.", "", []),
    ("range days", "Je suis absent du 3 au 7 mai.", "I am away from May 3 to 7.", "", []),
    ("two days", "Réunions les 12 et 13 mars.", "Meetings on March 12 and 13.", "", []),
    ("in words, en", "Il me faut 3 jours de plus.", "I need three more days.", "", []),
    ("in words, de", "Il me faut 2 jours de plus.", "Ich brauche zwei Tage mehr.", "", []),
    ("noon", "Rendez-vous à 12 h.", "Let's meet at noon.", "", []),
    ("noon fr", "Le train part à midi.", "The train leaves at 12 pm.", "", []),
    ("ordinal", "C'est au 1er étage.", "It's on the first floor.", "", []),
    ("words to digits", "Il manque deux pages.", "Fehlen 2 Seiten.", "", []),
    ("asked: with tax", "Le prix est de 900 € hors taxe.", "Le prix est de 1 080 € toutes taxes comprises.", "mets le prix toutes taxes comprises", [("900 €", "1 080 €")]),
    ("asked: ten per cent", "Le loyer est de 800 €.", "Le loyer est de 880 €.", "augmente le loyer de dix pour cent", [("800 €", "880 €")]),
    ("asked: said in words", "Le prix est de 900 €.", "Le prix est de 950 €.", "mets neuf cent cinquante euros à la place", [("900 €", "950 €")]),
    ("asked: push the meeting", "Réunion mardi à 14 h.", "Réunion mardi à 15 h.", "décale la réunion d'une heure", [("14 h", "15 h")]),
    ("asked: add a time", "On se voit mardi.", "On se voit mardi à 15 h.", "ajoute que c'est à quinze heures", []),   # a small or a round number is known in words too
    ("WRONG date", "Le paiement est attendu le 3 avril 2027.", "Payment is due on March 4, 2027.", "", [("3 avril", "March 4")]),
    ("WRONG currency", "Le devis est de 1 250 €.", "The quote is $1,250.", "", [("1 250 €", "$1,250")]),
    ("WRONG per cent to euro", "Une remise de 15 %.", "Une remise de 15 €.", "", [("15 %", "15 €")]),
    # The three a MISS each: see test_what_is_not_seen.
    ("WRONG who owes what", "Marc doit 900 €, Léa doit 500 €.", "Marc doit 500 €, Léa doit 900 €.", "", []),
    ("WRONG am/pm lost", "Le train part à 7 h 30, retour 19 h 30.", "The train leaves at 7:30, back at 7:30 pm.", "", []),
    ("WRONG not", "Je ne peux pas payer les 780 €.", "Je peux payer les 780 €.", "", []),
]
QUOTE = "Le devis de 1 250,50 € est valable jusqu'au 12 mars 2027 à 14 h 30."
AUTHORS = [
    ("fr short", QUOTE, "Devis de 1 250,50 €, valable jusqu'au 12/03/2027, 14h30.", "", []),
    ("fr->en", QUOTE, "The quote of €1,250.50 is valid until March 12, 2027 at 2:30 pm.", "", []),
    ("fr->de", QUOTE, "Das Angebot über 1.250,50 € gilt bis zum 12. März 2027 um 14.30 Uhr.", "", []),
    ("fr->es", QUOTE, "El presupuesto de 1.250,50 € es válido hasta el 12 de marzo de 2027 a las 14:30.", "", []),
    ("round sum", "Total : 1 250,00 €", "Total 1250 €", "", []),
    ("amount changed", "Total : 1 250,00 €", "Total : 1 520 €", "", [("1 250,00 €", "1 520 €")]),
    ("time dropped", "Rendez-vous jeudi 14 mai à 9 h 15 au 3 rue des Lilas.", "Rendez-vous jeudi 14 mai au 3 rue des Lilas.", "", [("9 h 15", "")]),
    ("asked for a new sum", "Le prix est de 900 €.", "Le prix est de 950 €.", "corrige ça, le prix est de 950 euros", []),
    ("mail dropped", "Écris à claire@exemple.fr ou au 01 99 00 67 89.", "Écris au 01 99 00 67 89.", "", [("claire@exemple.fr", "")]),
    ("phone spacing", "Appelle le 01 99 00 67 89.", "Appelle le 0199006789.", "", []),
    ("link kept", "Tout est sur https://exemple.fr/devis?id=12.", "Voir https://exemple.fr/devis?id=12", "", []),
    ("percent", "Une remise de 10 % dès 3 articles.", "10% off from 3 items.", "", []),
    ("us date order", "Due 03/12/2027.", "Dû le 12 mars 2027.", "", []),
    ("de thousands", "Miete 1.250 € ab 1. Mai.", "Ab 1. Mai: 1250 € Miete.", "", []),
    ("en 9 am", "Meet at 9 am on May 3rd.", "Rendez-vous le 3 mai à 9 h.", "", []),
    ("spelled number", "Il reste trois places.", "Il reste 3 places.", "", []),
    ("list", "1. Pain\n2. Lait\n3. Œufs", "Pain, lait, œufs", "", []),
    ("version", "Passe à la version 2.4.1.", "Passe en 2.4.1.", "", []),
    # the other fourteen
    ("fr short, names", "Bonjour, Marc et Léa Durand viendront à Lyon mardi avec les 12 cartons pour la fête.", "Marc et Léa Durand viennent à Lyon mardi avec les 12 cartons.", "", []),
    ("name lost", "Bonjour, Marc et Léa Durand viendront à Lyon mardi avec les cartons.", "Marc vient à Lyon mardi avec les cartons.", "", [("Léa Durand", "")]),
    ("fr->en, Londres", "On se voit à Londres avec Julie pour le contrat de 900 €.", "We are meeting in London with Julie for the €900 contract.", "", []),
    ("fr->de, Londres", "On se voit à Londres avec Julie pour le contrat de 900 €.", "Wir treffen uns in London mit Julie für den Vertrag über 900 €.", "", []),
    ("en short", "We saw Tom's plan in April and I'm happy with the 3 changes.", "Tom's plan and the 3 changes are good for April.", "", []),
    ("de short", "Bitte sagen Sie Frau Keller, dass die Rechnung über 1.480,90 € fertig ist.", "Sagen Sie Frau Keller: Die Rechnung über 1.480,90 € ist fertig.", "", []),
    ("de name lost", "Bitte sagen Sie Frau Keller, dass die Rechnung für den Garten fertig ist.", "Die Rechnung ist fertig.", "", [("Keller", "")]),
    ("polite", "Votre retard est inacceptable. J'attends le paiement de 780 € depuis le 12 janvier. Payez avant vendredi 18 h ou j'arrête tout.",
     "Sauf erreur de ma part, le paiement de 780 €, attendu depuis le 12 janvier, ne m'est pas parvenu. Pourriez-vous le régler avant vendredi 18 h ?", "", []),
    ("amount invented", "Votre retard est inacceptable. J'attends 780 €.", "Pourriez-vous régler les 870 € ?", "", [("780 €", "870 €")]),
    ("typo", "Je vous écrit pour les 25 cartons, il en manque 2, facture de 1 280,40 €.", "Je vous écris pour les 25 cartons : il en manque 2. Facture de 1 280,40 €.", "", []),
    ("sizes", "Tailles 38, 40, 42.", "Tailles 38, 40 et 42.", "", []),
    ("es->fr", "La reunión es el 6 de mayo a las 17:30 con Lucía.", "La réunion est le 6 mai à 17 h 30 avec Lucía.", "", []),
]


@pytest.mark.parametrize("what,old,new,said,want", ATTACKER + AUTHORS, ids=[c[0] for c in ATTACKER + AUTHORS])
def test_the_pairs_of_the_trials(what, old, new, said, want):
    assert told(old, new, said) == want


# ── Right texts: not a word ──────────────────────────────────────────────────

RIGHT = [
    ("Il y a 3 h de route et 2 h 30 de train.", "It's a three hour drive and 2:30 by train."),
    ("Nous étions 3 hommes et 12 hôtels étaient pleins.", "There were three men, and twelve hotels were full."),
    ("Rendez-vous à 14 h.", "See you at 2."),
    ("Rendez-vous à 8 h.", "Meet me at eight."),
    ("On mange à 20h, on sera 6.", "We're eating at 8, there will be six of us."),
    ("Wir sehen uns um halb neun.", "On se voit à 8 h 30."),
    ("Le train est à 9 h 45.", "The train is at a quarter to ten."),
    ("Le dîner est à 8 h du soir.", "Dinner is at 8 pm."),
    ("La cena es a las 9 de la noche.", "Le dîner est à 21 h."),
    ("Nos vemos entre las 4 y las 6 de la tarde.", "On se voit entre 16 h et 18 h."),
    ("Das Büro ist von 9 bis 17 Uhr offen.", "The office is open from 9 am to 5 pm."),
    ("Zimmer 9 am Ende des Flurs, nicht vor dem 3. Mai.", "Room 9 at the end of the corridor, not before May 3."),
    ("Der Zug fährt um 14 Uhr 30.", "The train leaves at 2:30 p.m."),
    ("Le magasin ouvre à 9 h 30.", "La tienda abre a las 9:30 a. m."),
    ("La soirée finit à minuit.", "The party ends at 12 am."),
    ("Nos vemos a las 5 con Marta.", "On se voit à 17 h avec Marta."),
    ("Das Treffen ist von 10.30 bis 12 Uhr.", "The meeting is from 10:30 am to 12 pm."),
    ("The bus leaves at 2.30 on Friday.", "Le bus part à 14 h 30 vendredi."),
    ("5. bis 7. Mai: Messe in Lyon.", "May 5 to 7: trade fair in Lyon."),
    ("On livre le 25/03 à 14 h.", "We deliver on March 25 at 2 pm."),
    ("On livre le 05/12.", "We deliver on December 5."),
    ("Wir liefern am 12.03. um 14 Uhr.", "Nous livrons le 12 mars à 14 h."),
    ("Urlaub vom 3. bis 7. Mai.", "Vacaciones del 3 al 7 de mayo."),
    ("Je suis là du 28 février au 3 mars.", "I'm here from February 28 to March 3."),
    ("Le 3 à 14 h, salle 204.", "On the 3rd at 2 pm, room 204."),
    ("Dépôt le 2027-04-03.", "Drop-off on 3 April 2027."),
    ("Rendez-vous lundi 3 mai.", "Meet on Mon 3 May."),
    ("Rappel en mai.", "I may remind you in May."),
    ("Vous pouvez appeler.", "You may call."),
    ("Un budget de 3 millions d'euros.", "A budget of €3 million."),
    ("Un budget de 1,5 M€.", "Un presupuesto de 1,5 millones de euros."),
    ("Ein Umsatz von 2,3 Mio. €.", "Revenue of €2.3m."),
    ("Une dette de 2 milliards d'euros.", "Una deuda de 2 mil millones de euros."),
    ("Un loyer de 1 500 €.", "Un loyer de 1,5 k€."),
    ("Entre 500 et 600 €.", "Between €500 and €600."),
    ("Prix en euros : 500 et 1 250.", "Prices: €500 and €1,250."),
    ("It costs £500.", "Ça coûte 500 livres."),
    ("Der Preis beträgt 1.250,- €.", "Le prix est de 1 250 €."),
    ("Der Preis: CHF 1'250.50.", "Prix : 1 250,50 CHF."),
    ("Une remise de 10 % dès 3 articles.", "Zehn Prozent Rabatt ab 3 Artikeln."),
    ("Il y a 2 500 inscrits en 2026.", "Il y a près de 2500 inscrits en 2026."),
    ("En 2026 300 personnes sont venues.", "300 personnes sont venues en 2026."),
    ("Appelle-moi au 06 39 98 56 78.", "Call me at +33 6 39 98 56 78."),
    ("Appelle le +33 6 39 98 56 78. 14 cartons t'attendent.", "Call 06 39 98 56 78. 14 boxes are waiting for you."),
    ("Rendez-vous à 14 h\n30 cartons à prendre.", "Meet at 2 pm\n30 boxes to pick up."),
    ("Mein Handy: 0170 1234567.", "Mon portable : +49 170 1234567."),
    ("Tout est sur https://www.exemple.fr/.", "Tout est sur exemple.fr"),
    ("2 fois par semaine, 3 séances, pour les 2 enfants.", "Twice a week, 3 sessions, for both children."),
    ("Un délai de trente jours.", "Within 30 days."),
    ("Il manque vingt euros.", "Es fehlen 20 €."),
    ("On sera une vingtaine, une centaine au plus.", "There will be about 20 of us, 100 at most."),
    ("Un prix d'un million d'euros.", "A price of €1 million."),
    ("Ouvert 24h/24 et 7j/7.", "Open 24/7."),
    ("The rate is €1 = $1.08.", "Le taux est de 1 € = 1,08 $."),
    ("Il faut 3 jours et deux cartons.", "It takes three days and 2 boxes."),
    ("Payable en 10 jours.", "Fais en 3 points :\n1. Payable en 10 jours.\n2. Merci."),
    ("Bonjour Monsieur Petit,\nJe vous écris pour la Mairie.", "Monsieur Petit, je vous écris pour la mairie."),
    ("Bonjour Monsieur,\nVotre colis est prêt et vous attend.", "Bonjour,\nVotre colis est prêt et vous attend."),
    ("We met on Tuesday, March 12, and it was fine.", "We met on Tuesday 12/03 and it was fine."),
    ("On se voit à Londres avec Julie.", "We meet in London with Julie."),
    ("Le prix est de 900 € HT avec la livraison.", "Avec la livraison, le prix est de 900 € hors taxes."),
    # Half hours and quarters, with their hour: « halb acht » is 7:30
    ("Der Zug fährt um halb acht.", "The train leaves at 7:30."),
    ("Wir essen um halb eins.", "On mange à 12 h 30."),
    ("We meet at half past seven.", "On se voit à 19 h 30."),
    ("Le cours est à dix heures moins le quart.", "The class is at 9:45."),
    ("Nos vemos a las ocho y media.", "Wir sehen uns um halb neun."),
    ("Das Treffen ist um Viertel nach acht.", "La reunión es a las 8:15."),
    ("On déjeune à midi et demi.", "We have lunch at 12:30."),
    ("Le trajet dure deux heures et demie.", "The trip takes two and a half hours."),
    ("Deux heures et demie de route.", "A two and a half hour drive."),
    ("Die Fahrt dauert anderthalb Stunden.", "El viaje dura una hora y media."),
    ("La réunion dure 1h30.", "The meeting lasts an hour and a half."),
    ("J'arrive dans 30 minutes.", "J'arrive dans une demi-heure."),
    ("J'arrive dans 15 minutes.", "I'll be there in a quarter of an hour."),
    ("Paiement sous 15 jours.", "Payment within two weeks."),
    # The day first, but in English one cannot know
    ("Le bail commence le 05/06/2027.", "The lease starts on June 5, 2027."),
    ("Le bail commence le 05/06/2027.", "The lease starts on 06/05/2027."),
    ("The lease starts on 05/06/2027.", "Le bail commence le 6 mai 2027."),
    ("The lease starts on 05-06-2027.", "Le bail commence le 6 mai 2027."),
    ("Der Urlaub ist vom 3. bis 7.5.2027.", "Les congés sont du 3 au 7 mai 2027."),
    ("Je suis là entre le 3 et le 7 mai.", "Je suis là du 3 mai au 7."),
    ("Congés : 3-7/05/2027.", "Time off: May 3 to 7, 2027."),
    ("Rendez-vous le trois avril.", "See you on April 3."),
    ("Le 3, le 5 et le 9 mai.", "On May 3, 5 and 9."),
    ("Le lundi 3 et le mardi 4 mai.", "On Monday, May 3 and Tuesday, May 4."),
    ("Le 12 mars, 3 personnes viendront.", "On March 12, 3 people will come."),
    ("Atelier jeudi 12 mars, 25 places.", "Workshop on Thursday, March 12, 25 seats."),
    ("Termin Di 14.30 Uhr.", "RDV mardi à 14 h 30."),
    ("Prendre 0,125 mg par jour.", "Take 0.125 mg per day."),
    ("The shop is open Mon-Fri, 9am-6pm.", "La boutique est ouverte du lundi au vendredi, de 9 h à 18 h."),
    ("Ouvert du lun. au ven. de 9h à 18h.", "Open Monday to Friday, 9am to 6pm."),
    ("Das Büro ist Mo-Fr 9-17 Uhr offen.", "The office is open Mon to Fri, 9 to 5."),
    ("Open Mon, Wed and Fri.", "Ouvert lundi, mercredi et vendredi."),
    ("Can you do 5pm? So 5 pm it is.", "Tu peux à 17 h ? Va pour 17 h."),
    ("Réunion le 3 mai de 14 h à 16 h.", "Meeting on May 3, 2–4 pm."),
    ("Réunion le 3 mai de 14 h à 15 h 30.", "Meeting on May 3, 2 to 3:30 pm."),
    ("Réunion le 3 mai à 17 h.", "Meeting on May 3 - 5 pm."),
    ("Room 12 may be free.", "La salle 12 est peut-être libre."),
    ("Items 3 and 5 may arrive late.", "Les articles 3 et 5 arriveront peut-être en retard."),
    ("The meeting is on 12 may.", "La réunion est le 12 mai."),
    ("C'est noté.De mon côté, tout va bien.", "C'est noté. De mon côté, tout va bien."),
    ("Das ist gut.Es passt mir.", "Das ist gut. Es passt mir."),
    ("Hi John,\n\nThank you for your email. We would like to meet on Tuesday.\n\nBest Regards,\nAnna", "Hi John,\n\nThanks for your email. We'd like to meet on Tuesday.\n\nBest wishes,\nAnna"),
    ("Hi John, Thanks for your quick reply. I will call you on Monday.", "Hi John, thank you for your quick reply. I will call you on Monday."),
    ("Bonjour Paul, Je reviens vers vous au sujet du devis.", "Bonjour Paul, au sujet du devis."),
    ("Please send me the file. Thank You very much for the help!", "Please send me the file. Many thanks for the help!"),
    ("Le menu est à 12€50.", "Le menu est à 12,50 €."),
    ("Le café est à 3 euros 50.", "Coffee is €3.50."),
    ("Réglez les 900 euros 15 jours avant.", "Pay the €900 15 days before."),
    ("Llama al 612 34 56 78.", "Appelle le +34 612 34 56 78."),
    ("Llama al 612 345 678.", "Appelle le +34 612 34 56 78."),
    ("Call 555-123-4567.", "Call (555) 123-4567."),
    ("Appelle le +32 470 12 34 56.", "Bel 0470 12 34 56."),
    ("Rendez-vous le 14 mai.", "Rendez-vous le 14 mai."),
    ("", ""),
]


@pytest.mark.parametrize("old,new", RIGHT)
def test_a_right_text_is_not_called_doubtful(old, new):
    assert told(old, new) == []


@pytest.mark.parametrize("old,new", RIGHT)
def test_nor_the_other_way_round(old, new):
    if not new.startswith("Fais"):   # there the digits of a list would have to be guessed
        assert told(new, old) == []


# ── Mistakes: told ───────────────────────────────────────────────────────────

WRONG = [
    ("Le loyer passe de 800 à 850 €.", "Rent goes from €800 to €805.", [("850 €", "€805")]),
    ("Un budget de 3 millions d'euros.", "A budget of 5 million euros.", [("3 millions d'euros", "5 million euros")]),
    ("Un budget de 3 millions d'euros.", "A budget of €3 billion.", [("3 millions d'euros", "€3 billion")]),
    ("Il doit 3 €.", "Il doit 8 €.", [("3 €", "8 €")]),
    ("Léa doit 500 € et la remise est de 15 %.", "Léa doit 500 % et la remise est de 15 €.", [("", "500 %"), ("", "15 €"), ("500 €", ""), ("15 %", "")]),
    ("Livraison sous 3 jours.", "Delivery within 5 days.", [("3", "5")]),
    ("Livraison sous 48 h.", "Delivery within 24 hours.", [("48", "24")]),
    ("Il y a 25 participants.", "Il y a des participants.", [("25", "")]),
    ("30 personnes à 14 h 30.", "Des personnes à 14 h 30.", [("30", "")]),
    ("Rendez-vous à 14 h pour les 2 cartons.", "Rendez-vous pour les 2 cartons.", [("14 h", "")]),
    ("Rendez-vous à 14 h, budget limité à 2 500 €.", "Budget limité à 2 500 €.", [("14 h", "")]),
    ("Let's meet at 5 at the office.", "Let's meet at the office.", [("at 5", "")]),
    ("Vous avez jusqu'à minuit pour répondre.", "Vous pouvez répondre.", [("minuit", "")]),
    ("Rendez-vous à 19 h 30.", "See you at 7:30 am.", [("19 h 30", "7:30 am")]),
    ("On se voit à midi, sans faute.", "On se voit sans faute.", [("à midi", "")]),
    ("Réunions les 12 et 13 mars.", "Meeting on March 13.", [("12 et 13 mars", "")]),
    ("Je suis absent du 3 au 7 mai.", "I am away from May 4 to 8.", [("3 au 7 mai", "May 4 to 8")]),
    ("On ferme entre 14 h et 16 h.", "We close between 2 and 5 pm.", [("16 h", "2 and 5 pm")]),
    ("On livre le 25/03.", "We deliver on March 26.", [("25/03", "March 26")]),
    ("Fin le 3 avril 2027.", "Ends on April 3, 2028.", [("2027", "2028")]),
    ("Fin le 03/04/2027.", "Fin le 3 avril.", [("2027", "")]),
    ("Le contrat du 05/2027.", "The June 2027 contract.", [("05/2027", "June")]),
    ("Take one tablet three times a day.", "Prenez un comprimé 6 fois par jour.", [("three", "6")]),
    ("Le cours finit à 9:30 a.m.", "Le cours finit à 10 h 30.", [("9:30 a.m.", "10 h 30")]),
    ("Réunion mardi à 14 h.", "Meeting on Thursday at 2 pm.", [("mardi", "Thursday")]),
    ("La livraison est prévue en mai.", "Delivery is planned for June.", [("mai", "June")]),
    ("Appelle le 01 99 00 67 89.", "Appelle le 01 99 00 67 98.", [("01 99 00 67 89", "01 99 00 67 98")]),
    ("Voir https://exemple.fr/devis?id=12.", "Voir https://exemple.fr/devis?id=21.", [("https://exemple.fr/devis?id=12", "https://exemple.fr/devis?id=21")]),
    ("Les tarifs sont sur exemple.fr/tarifs, bonne journée.", "Les tarifs sont en ligne, bonne journée.", [("exemple.fr/tarifs", "")]),
    ("Écris à claire@exemple.fr.", "Écris à claire@exemple.com.", [("claire@exemple.fr", "claire@exemple.com")]),
    ("Vu avec M. Petit et l'équipe d'Anna.", "Vu avec l'équipe.", [("Petit", ""), ("Anna", "")]),
    ("La facture F2026-118 est prête.", "La facture F2026-181 est prête.", [("118", "181")]),
    # Another half hour in the text hides nothing
    ("Le rendez-vous est à 14 h 30 et dure une heure et demie.", "Le rendez-vous dure une heure et demie.", [("14 h 30", "")]),
    ("Le train part à 7 h 30 et le trajet dure deux heures et demie.", "Le train part à 9 h 30 et le trajet dure deux heures et demie.", [("7 h 30", "9 h 30")]),
    ("Rendez-vous à 14 h 30, une page et demie.", "Rendez-vous, une page et demie.", [("14 h 30", "")]),
    ("Der Zug fährt um halb acht.", "The train leaves at 8:30.", [("halb acht", "8:30")]),
    ("We meet at half past seven.", "On se voit à 8 h 30.", [("half past seven", "8 h 30")]),
    ("We meet at quarter past six.", "On se voit à 9 h 15.", [("quarter past six", "9 h 15")]),
    # The day and the month changed places, and only one reading was possible
    ("Der Vertrag endet am 05.06.2027.", "The contract ends on May 6, 2027.", [("05.06.2027", "May 6")]),
    ("Le bail commence le 05/06/2027.", "The lease starts on May 6, 2027.", [("05/06/2027", "May 6")]),
    ("Le bail commence le 05/06/2027.", "Le bail commence le 6 mai 2027.", [("05/06/2027", "6 mai")]),
    ("Échéance : 05/06/2027.", "Échéance : 06/05/2027.", [("05/06/2027", "06/05/2027")]),
    # A day is not found again in an hour, a number or another date
    ("Rendez-vous le 14 mai à 14 h, relance le 20 mai.", "Rendez-vous à 14 h, relance le 20 mai.", [("14 mai", "")]),
    ("Payez avant le 3 mars, relance le 5 avril.", "Pay before March 5, reminder April 3.", [("", "March 5"), ("", "April 3"), ("3 mars", ""), ("5 avril", "")]),
    ("Visite le 3 mai pour 3 personnes, réponse avant le 10 mai.", "Visite pour 3 personnes, réponse avant le 10 mai.", [("3 mai", "")]),
    # Nor a name at the start of another word
    ("Can you ask Tom to call me tomorrow about the keys?", "Can you call me tomorrow about the keys?", [("Tom", "")]),
    ("Vu avec Marc pour le marché de Noël.", "Vu pour le marché de Noël.", [("Marc", "")]),
    ("Je dois voir Sophie et Paul demain.", "Je dois voir Sophie et Pauline demain.", [("Paul", "")]),
    # 0,125 is not 125
    ("Prendre 0,125 mg par jour.", "Take 125 mg per day.", [("0,125", "125")]),
    ("Le taux est de 0,125 %.", "The rate is 125%.", [("0,125 %", "125%")]),
    ("Le prix est de 0,2516 € par page.", "The price is €2,516 per page.", [("0,2516 €", "€2,516")]),
    # Days in short, with their hour or their date
    ("Meeting Tue 5pm.", "Meeting Thu 5pm.", [("Tue", "Thu")]),
    ("RDV mar. 3 mars à 18 h.", "Appointment on Wed, March 3 at 6 pm.", [("mar", "Wed")]),
    ("Open Mon-Fri.", "Ouvert du lundi au jeudi.", [("Mon-Fri", "jeudi")]),
    ("Le menu est à 12€50.", "Le menu est à 12,80 €.", [("12€50", "12,80 €")]),
    ("Llama al 612 34 56 78.", "Appelle le 612 34 56 87.", [("612 34 56 78", "612 34 56 87")]),
]


@pytest.mark.parametrize("old,new,want", WRONG)
def test_what_changed_is_told_as_it_was_written(old, new, want):
    assert told(old, new) == want


def test_what_was_put_in_comes_before_what_went_and_the_names_last():
    """The hands say three of them: an amount that came from nowhere is not the one left out."""
    assert told("Vu avec Marc : 25 cartons, 40 sacs, le 3 mai à 14 h.", "Vu avec lui : 1 500 € de sacs.") == \
        [("", "1 500 €"), ("3 mai", ""), ("14 h", ""), ("25", ""), ("40", ""), ("Marc", "")]


def test_signs_nobody_sees_change_nothing():
    old = "Le devis de 1\u202f250,50\u00a0€ est valable jusqu\u2019au 12\u00a0mars à 14\u00a0h\u00a030."
    assert told(old, "Le devis de 1 250,50 € est valable jusqu'au 12 mars à 14 h 30.") == []
    assert told(old, "Rien.") == [("1 250,50 €", ""), ("12 mars", ""), ("14 h 30", "")]
    assert told("Il doit 1\u200b250 € à Du\u00adrand.", "Il doit 1250 € à Durand.") == []
    assert told("Rappel le 3 aou\u0302t.", "Rappel le 3 août.") == []


# ── What the person said ─────────────────────────────────────────────────────

@pytest.mark.parametrize("old,new,said,want", [
    ("Le prix est de 900 €.", "Le prix est de 950 €.", "remplace 900 par 950", []),
    ("Réunion mardi à 14 h.", "Réunion mardi à 15 h.", "décale à 15 heures", []),
    ("Rendez-vous le 14 mai.", "Rendez-vous le 15 mai.", "mets le 15 plutôt", []),
    ("On se voit mardi.", "On se voit mardi à 15 h.", "ajoute à 15 h", []),
    ("Livraison sous 3 jours.", "Livraison sous 5 jours.", "mets 5 jours", []),
    ("Le prix est de 900 €, soit 25 € par mois.", "Le prix est de 950 €.", "le prix est de 950 euros", [("900 €", ""), ("25 €", "")]),   # which of the two it replaces is not known
    ("Le devis de 900 € est prêt, à 14 h 30.", "Le devis de 900 € est prêt.", "raccourcis ça mais garde bien 14 h 30", [("14 h 30", "")]),
    ("Le devis de 900 € est prêt.", "Le devis de 960 € est prêt.", "raccourcis ça mais garde bien les 900 €", [("900 €", "960 €")]),
    ("Le devis de 900 € est prêt.", "The quote of $900 is ready.", "en anglais, et garde les 900 €", [("900 €", "$900")]),
    ("Le devis est prêt le 3 avril.", "The quote is ready on March 3.", "en anglais, et garde le 3 avril", [("3 avril", "March 3")]),
    ("Le devis de 900 € est prêt.", "Le devis de 950 $ est prêt.", "mets 950 euros", [("900 €", "950 $")]),
    # What they asked to take out is not missing
    ("On se voit avec Marc demain à la gare.", "On se voit avec Paul demain à la gare.", "remplace Marc par Paul", []),
    ("Vu avec Léa Durand et Marc.", "Vu avec Marc.", "enlève Léa", []),
    ("I met Anna at the office.", "I met Emma at the office.", "it's Emma, not Anna", []),
    ("Le devis est de 900 €, livraison comprise.", "Le devis comprend la livraison.", "enlève les 900 €", []),
    ("Rendez-vous le 3 mai à 14 h.", "Rendez-vous le 3 mai.", "enlève 14 h", []),
    ("Der Termin ist am 3. Mai um 14 Uhr.", "Der Termin ist am 3. Mai.", "lösch die 14 Uhr", []),
    ("On se voit avec Marc demain à la gare.", "On se voit avec Paul demain à la gare.", "mets Paul à la place de Marc", []),
    ("On se voit avec Marc demain à la gare.", "On se voit avec Paul demain à la gare.", "change Marc en Paul", []),
    ("Le devis de 1 250,50 € est prêt.", "Le devis est prêt.", "enlève les 1 250,50 €", []),
    # But that, and nothing else
    ("Le devis de 900 € est prêt.", "Le devis est prêt.", "raccourcis ça sans perdre les 900 €", [("900 €", "")]),
    ("Le devis de 900 € est prêt.", "Le devis est prêt.", "n'arrondis pas les 900 €", [("900 €", "")]),
    ("Le devis de 900 € est prêt.", "Le devis est prêt.", "change le ton, c'est bien 900 €", [("900 €", "")]),
    ("The quote of $900 is ready.", "The quote is ready.", "make it quite clear that it is $900", [("$900", "")]),
    ("Vu avec Marc le 3 mai, puis avec Léa.", "Vu avec Léa.", "enlève le 3 mai et n'oublie pas Marc", [("3 mai", ""), ("Marc", "")]),
    ("Le devis de 900 € est prêt, à 14 h 30.", "Le devis est prêt.", "enlève les 900 €", [("14 h 30", "")]),
    ("Le devis de 900 € est prêt, à 14 h 30.", "Le devis est prêt.", "enlève les 900 € mais garde 14 h 30", [("900 €", ""), ("14 h 30", "")]),   # which is which is not read
    ("Le devis de 900 € est prêt.", "Le devis est prêt.", "n'enlève pas les 900 €", [("900 €", "")]),
    ("Le devis de 900 € est prêt.", "Le devis est prêt, hors taxe.", "précise que les 900 € sont hors taxe", [("900 €", "")]),
    # The end of a range is theirs, its start is not
    ("Absent du 3 au 7 mai.", "Absent du 3 au 9 mai.", "mets jusqu'au 9 mai", []),
    ("Absent du 3 au 7 mai.", "Absent du 4 au 9 mai.", "mets jusqu'au 9 mai", [("3 au 7 mai", "4 au 9 mai")]),
    ("Ouvert de 9 à 17 h.", "Ouvert de 10 à 18 h.", "mets jusqu'à 18 h", [("9 à 17 h", "10 à 18 h")]),
])
def test_a_figure_they_said_is_theirs_and_what_they_asked_to_keep_is_not_forgotten(old, new, said, want):
    assert told(old, new, said) == want


# ── The limits, written as accepted ──────────────────────────────────────────

@pytest.mark.parametrize("old,new,said,want", [
    # A number over twelve that is not round, put in words, or the other way round.
    ("Il a 34 ans.", "He is thirty-four.", "", [("34", "")]),
    ("Une remise de 18 %.", "Achtzehn Prozent Rabatt.", "", [("18 %", "")]),
    ("Il manque soixante-dix euros.", "Il manque 70 €.", "", [("", "70 €")]),
    ("Réglez 50 % à la commande.", "Pay half on ordering.", "", [("50 %", "")]),
    # « le 12, 300 personnes » without its comma is read 12 300.
    ("Le 12 300 personnes viendront.", "300 personnes viendront le 12.", "", [("12 300", "300")]),
    # A length of time said without a number.
    ("Livraison sous 24 h.", "Delivery within a day.", "", [("24", "")]),
    ("They sell at 2.50 each.", "Ils se vendent 2,50 pièce.", "", [("", "2,50")]),   # « at 2.30 » is mostly an hour
    ("Es dauert 1,5 Stunden.", "Cela dure 1 h 30.", "", [("", "1 h 30")]),
    ("Le film dure 90 minutes.", "Le film dure 1 h 30.", "", [("", "1 h 30")]),
    ("On se voit à huit heures vingt.", "We meet at 8:20.", "", [("", "8:20")]),
    # A day or a month with a typing mistake, corrected.
    ("On se voit mecredi.", "On se voit mercredi.", "", [("", "mercredi")]),
    ("See you on Febuary 3.", "See you on February 3.", "", [("", "February 3")]),
    ("Rendez-vous avec Mme Dupon et moi.", "Rendez-vous avec Mme Dupont et moi.", "", [("Dupon", "")]),
    # A phone number in groups that no pattern knows.
    ("Tel. 91 234 56 78.", "Tél. +34 91 234 56 78.", "", [("", "+34 91 234 56 78")]),
    # What they asked to take out without naming it.
    ("Rendez-vous le 3 mai à 14 h.", "Rendez-vous le 3 mai.", "enlève l'heure", [("14 h", "")]),
    # What they asked for in words that hold no digit.
    ("Le prix est de 900 €.", "Le prix est de 950 €.", "mets neuf cent cinquante", [("900 €", "950 €")]),
])
def test_what_is_told_for_nothing(old, new, said, want):
    """Each costs a FALSE ALARM."""
    assert told(old, new, said)[:1] == want


@pytest.mark.parametrize("old,new", [
    ("Marc doit 900 €, Léa doit 500 €.", "Marc doit 500 €, Léa doit 900 €."),   # the same figures, somebody else's
    ("Marc doit 900 € et Léa doit 900 €.", "Marc et Léa doivent 900 €."),       # written twice, kept once
    ("Je ne peux pas payer les 780 €.", "Je peux payer les 780 €."),            # the sentence turned round
    ("Back at 7:30 pm.", "Back at 7:30."),                                      # the half of the day lost
    ("Conserver à -18 °C.", "Keep at 18 °C."),                                  # a sign: « -20 % » is well said "20% off"
    ("Il pèse 25 kg.", "It weighs 25 g."),                                      # a unit that is neither money nor %
    ("Il me faut 3 jours de plus.", "Il me faut plus de temps."),               # a number under thirteen that is only gone
    ("Il me faut du temps.", "Il me faut 3 jours."),                            # or only there
    ("Le 3 avril 2027.", "On 04/03/2027."),                                     # 4 March, or April 3 as an American writes it
    ("On se voit à Londres avec Julie.", "We meet in London."),                 # a name, from one language to the other
    ("Marc viendra avec les cartons.", "Il viendra avec les cartons."),         # a name that opens a sentence: any word has its capital there
    ("Vu avec la SNCF pour le contrat.", "Vu pour le contrat."),                # a name in capitals reads like TVA or PDF
    ("Rendez-vous à 14 h, prévois 2 à 4 pages.", "Rendez-vous, prévois 2 à 4 pages."),   # another number stands where an hour could
    ("Le 3 mai au 3 rue des Lilas, réponse le 10 mai.", "Au 3 rue des Lilas, réponse le 10 mai."),   # or where a day could
    ("30 cartons arrivent dans une demi-heure.", "Les cartons arrivent dans une demi-heure."),   # or is the length of time that is said
    ("Échéance : 05/06/2027.", "Échéance : 6 mai 2027."),                       # no little word says which language, so which comes first
    ("Ajouter 1,250 kg de sucre.", "Ajouter 1250 kg de sucre."),                # three digits after the sign are thousands, but after 0
    ("Vu avec Claire, la facture est claire.", "Vu : la facture est claire."),  # a name that is also a word of the text
])
def test_what_is_not_seen(old, new):
    """Each costs a MISS: saying nothing never means that all is right."""
    assert told(old, new) == []


def test_what_they_asked_to_add_can_hide_what_went():
    """A MISS: what they said is taken to replace the one thing of its kind that is gone."""
    assert told("Rendez-vous à 14 h.", "Livraison à 15 h.", "ajoute que la livraison est à 15 h") == []


# ── Long texts ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("piece", ["Le 3 mai à 14 h 30, Marc doit 1 250,50 € (15 %) à Léa Durand : claire@exemple.fr. ", "1 ", "12 et ", "1.", "1,1 ", "a.", "a", "a-", "Ab ", "0 1", "+33 ", "+33 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 ", "3 a 4 ",
                                   "mai ", "9:", "\n1. ", " ", "€", "10 mil ", "(0)", "en a ", "612 34 56 ", "555-123-", "mon-", "3 mai et ", "half past ", "une heure ", "enlève ", "pas ", "Bonjour "])
def test_a_long_text_answers_at_once(piece):
    """4,000 signs is what is read, and a translation of it can be twice as long."""
    old, new = (piece * 4000)[:4000], (piece * 8000)[:8000]
    start = time.perf_counter()
    told(old, new + "x", old)
    points_to_text(old)
    assert time.perf_counter() - start < 1
