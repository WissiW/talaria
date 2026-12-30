# Changelog

What changes for the person using Talaria, version by version. Dates are when the version was published.

## 0.19.1 — 2026-12-30

- Talaria no longer ticks "I'm not a robot" and the like: it leaves that box to you, when it recognises it by its name. By @WissiW
  (#35).
- Windows and Linux: after your yes, or after the three seconds, Talaria looks at the window again. If you moved to another tab or
  another app meanwhile, it does nothing and says so. By @WissiW (#36).
- Windows and Linux: right after it opens a new message, the address of someone you did not name is shown for three seconds, as it is
  elsewhere.

## 0.19.0 — 2026-12-30

- A new voice, “Turn by turn”: you speak, Talaria answers aloud, then it listens again. It uses the voice set in Hermes, your Nous
  subscription included, and needs no key for a live voice. It is what you get when no account or key opens a live one. If a live voice
  works for you today, nothing changes; you can pick this one on Talaria's page. It is slower than a live voice, and nobody has tried it
  with a real microphone on Windows or Linux yet: an issue is welcome.
- **Windows and Linux, one thing to do once:** Hermes now decides by itself whether Talaria may use the mouse and the keyboard. Copy the
  line shown on Talaria's page into Command Allowlist, in Hermes's settings. The capsule no longer asks this at each session.
- **Gemini Live on a Mac, one thing to do once:** put your key in Hermes, under Settings → Plugins → Talaria. The one kept in Talaria's own
  folder is no longer read. No restart is needed after you add a key.
- A yes is for the exact text shown, whole and to the letter: if the message changes after the question, nothing is sent.
- A command counts as yours only when it is word for word what you said; any other is shown for three seconds.
- The app works for one Hermes profile, with its keys, its history and its agent. Its page moves it to another one.
- With the key held, "well, I'd like you to open my calculator", said in the middle of other words, opens it without asking for a yes.
- Talaria no longer says that it turned the microphone off: only its button does that, and it now tells you so.
- Mac: headphones that leave your phone for the Mac as soon as Talaria listens no longer stop it: the microphone opens again on them.
- Windows: a page is opened without the keys Hermes holds, as was already so on a Mac and on Linux.
- Needs Hermes 1.0.8 or later.

## 0.18.5 — 2026-12-28

- Windows and Linux: Talaria looks whether the window changed before it says "Done" after a click, Enter, Esc or a closed tab. When
  nothing it can see moved, it checks the screen first, which takes a little longer. By @WissiW (#29).
- Windows and Linux: what acts on the screen gets ready as soon as you open Talaria, and not at your first request any more: that start
  took 2.8 seconds on a Windows 11 PC. By @WissiW (#30).
- Talaria stops sooner when the same step does nothing twice in a row, and goes on as long as the screen moves. By @WissiW (#28).
- Mac: when the app has to be built on your Mac, it builds with Xcode 16 again.

## 0.18.4 — 2026-12-28

- Mac and Windows: "turn the sound down", "mute", "a bit more", "again" and "undo" are done at once, without waiting for the model.
  Any other word in the sentence, and the model decides as before. Not on Linux yet: nobody has tried it on a real one.
- On a Mac, in a conversation, so are "go to YouTube" and "open the sound settings", and "open Notes" in Spanish and German too.
- Closing Talaria and opening it again no longer lets "again" or "undo" speak of the sound of the session before, and "Again?", with the
  question mark dictation often adds, is understood. Found on a real Windows 11 and fixed by @WissiW (#26).
- A card number or an IBAN given box after box is not completed any more, except in a spreadsheet.
- NordPass, Keeper, RoboForm, Strongbox and KeePass join the password managers Talaria never opens.

## 0.18.3 — 2026-12-27

- Less waiting with many more models. The effort chosen on the Talaria page now reaches OpenAI, xAI, Gemini, DeepSeek, Z.AI, Kimi,
  Groq, Cerebras, Fireworks, LM Studio and custom providers: many of them ignored it and thought at their usual length. “None” stops
  the thinking where the service allows it, and asks for the shortest elsewhere. Nothing changes with Nous and OpenRouter.
- DeepSeek and Kimi: Talaria now sends back what these services ask for between two steps, so a request can go on to its end.
- These services were tried on stand-ins that follow their documentation, not on the real ones yet: if one misbehaves, an issue is welcome.
- Hermes sees at once that what is to be done on the screen goes to Talaria, and how to ask for it.
- Windows: a text of several lines is pasted without the wait there was before.
- Mac: in a window with a long list, what comes after the list is found, and made ready sooner while you hold the key.
- Mac: keeping a conversation in Hermes no longer starts a second Hermes after each request, and the bubble no longer uses your
  Mac once it is put away.

## 0.18.2 — 2026-12-27

- Ask from your window where something is ("Show me where the Export button is") and Talaria draws a thin rainbow edge around it, as on
  its own capsule, with its name: no question first, and nothing is clicked. It goes after 15 seconds, with Esc, or when the window
  moves or changes. In a conversation, what Talaria points at has that edge too; on Windows and Linux, on your main screen only, and on
  Windows those you share your screen with do not see that one.
- Ask from your window for an app whose name was heard wrong (“Metz” for Hermes): when only one app can be meant it opens,
  and when in doubt Talaria asks at once, by its name, “Do you mean Hermes?”. Ask to open something else, and that question
  does not come back.
- Less waiting. An answer in one go that ends on a question is no longer thought over twice.
  - Mac: a request made just after another one starts at once, without waiting for Talaria to get ready again. From your window, what
    is ready shows after one second instead of three.
  - Windows and Linux: what writes your words down gets ready while you talk, and a conversation with the Gemini voice opens about a
    second sooner.

## 0.18.1 — 2026-12-26

- Ask from your window for an app, a site Talaria knows or the settings, and it opens right away, without a question first
  (while you type, it waits). If it does not find it, or if you ask for more than that, it still offers to do it in front of you.
- Mac: when you hold the key and talk, your Mac now listens with the names of your apps at hand, to hear them better. Your
  voice still does not leave it.
- Windows: a window that runs as administrator takes no click and no key from Talaria. Talaria tells you at once, instead
  of trying again (#22, WissiW).
- Windows and Linux: a screen reader can read what the capsule shows, and its buttons have their names in the four languages
  (#23, WissiW).

## 0.18.0 — 2026-12-26

- Windows and Linux: ask without leaving your window. Press Ctrl + Shift + Space, talk, press it again: the answer comes at
  the top of the screen. Talaria does not read or write in the page behind there yet: it offers to do it in front of you,
  or asks you to open it. Its page lets you pick other keys, or none.
- Mac, Windows and Linux: one press on Install, and Talaria is ready. A Mac no longer needs Apple's developer tools.
- The Talaria page shows each step of an install as it happens.
- A locked Mac does nothing more.
- Windows and Linux: Esc stops a drag that is on its way.
- A yes in the bubble answers the question it shows, never an older one.
- Fixes for updates and for web pages read in the background.
- Mac: after a question about your calendar, answers about something else are no longer hidden in the conversation.

## 0.17.1 — 2026-12-24

- Opening a session plays a soft sound, then Talaria says hello. You can talk over it. An errand handed by Hermes stays
  silent. On the Mac the sound comes when Talaria is really listening, so that your first word is not lost, and there is no
  hello over somebody who is already talking.
- No voice, no problem: on a network that lets no call through (a train, an office), without a microphone, or when the
  voice drops, the session goes on in writing instead of ending on an error. Talaria says so within 10 seconds, opens
  its field and writes its answers; the microphone button tries the voice again. Same on Windows and Linux,
  where the field stays under the words until the voice is back; click it to type.
- Mac: when that happens just after you open Talaria, the field already has the keyboard: you type without clicking. If
  you are already writing somewhere else, your keys stay there.
- Mac: help with macOS's permissions. Since macOS 27.3 an app no longer shows up by itself in the list that lets it click
  and type ("System & App Protection Override"). A small card now opens beside System Settings and says what to do there on
  your version of macOS: where the list no longer takes an icon dropped on it, how to find Talaria with "+". It moves on
  by itself once the permission is given.
  After an update it also says to remove Talaria from the list first: macOS keeps showing it switched on, but only for
  the previous version.
- Mac: Talaria Live has its own icon.
- Mac: calling Talaria, stopping it and calling it again before it has answered no longer opens two voice calls.
- Mac: after an errand handed by Hermes, the next session no longer starts with the microphone off.
- Mac: Talaria no longer closes by itself when a picture, the list of buttons and a gesture ask for the same page at once,
  and no longer freezes when macOS holds back its question to the browser.

**Its page in Hermes**

- The Talaria page in Hermes is new. It says how to talk to Talaria, what it asks before doing and what it never does,
  in English, French, Spanish and German.
- Every setting is on that page: voice, model, effort, greeting, colour, shortcut, opening with the computer, and the
  exchanges kept in Hermes. You can also update Talaria and quit it from there.
- You can add your own sites and apps to those Talaria must not touch. It counts at once, even during a session. It
  can only be removed when no session is open.
- A site or an app you protect while a countdown runs counts too: what was about to open or to be done there is not. A
  site you protected yourself is no longer called a bank.
- You can read and erase the exchanges kept on this computer, one by one or all at once. Erasing also clears Talaria's
  log.
- When something is missing (an access, the microphone, a shortcut that is taken, the Hermes quota, a new version),
  the page says it in a sentence or two, with the button to press. If Hermes's approvals are off, it says so even when
  Talaria is closed.
- Mac: Talaria now opens with your Mac, as it already does on Windows and Linux. It shows nothing, plays nothing and
  asks for nothing until you call it, and its brain only starts at your first call. It tells you once, in your first
  session. You can turn it off on the page or in System Settings, and it stays off, updates included.
- Windows and Linux: an update no longer puts Talaria back among the apps that open with the computer when you had
  removed it.
- If the voice you chose is refused, Talaria opens with Cedar and tells you.
- With Talaria on two computers, the page shows and sets the one you are at, whatever agent is on screen in Hermes. When Talaria
  is only on the other one, the page says so first, with that computer's name.
- When Hermes still runs the Talaria from before an update, a setting it does not know says what to do.

**You see what it does**

- For a request that takes several stages, the capsule shows them and ticks each one as it is really done. A stage
  that failed, was stopped or was not proven is never ticked: one Talaria could not check reads "not checked".
- Before a message leaves, the question says what leaves, and to whom when the screen confirms the name: "Shall I send this
  to Paul Martin: 'ok for tomorrow'?". It names one person only when nobody else gets it.
  A box that names somebody else than the window's title is believed, and words typed in another conversation are not said.
- Mac: what the question of a message shows is read on the screen, draft included. When Talaria cannot read who gets it, or
  the text, it says so. If either changes before your yes, nothing leaves.
- Correcting a message while its question is up does not send it, and words that only repeat the message ("Yes, Tuesday")
  do not either.
- When the model changes the sound's volume for you, the new level is shown and no longer said.
- A password Talaria types is shown as dots, never in clear.
- Mac: the stop button no longer slides away when the mouse comes on it. The keyboard and microphone buttons appear
  past it.
- Windows and Linux: the question of a send is shown whole, and an amount is never cut in the middle.

**Hold the key and talk, on a Mac**

- Hold the shortcut, say what you want, let go. Talaria does it in the background: the answer is written at the top of
  your screen and nothing is said aloud. It touches neither your mouse, nor your keyboard, nor your windows, except for a tab
  it brings back for a moment, as said below. A short press opens the capsule as before. Held a little too long but let go within a second without a word, it is still a short press; a
  quick "stop" is still heard.
- When it needs your screen, it says so and asks first. Your yes starts it in front, with the same questions as any request.
- "What does this mail say?" is about the window you have in front. Its picture only leaves your Mac for a request of that
  kind, and never when the window shows a protected app or site.
- "Reply that Tuesday suits me", "add this note": Talaria can now write in the page or the window you were looking at,
  behind what you are doing, even if you have changed app or tab since. It only fills empty boxes, and says when it is
  written. Before it presses a button, a card at the top shows the page, each text, what is already filled in or ticked
  beside it, the title or question above the button and its exact name; nothing is written before your yes. The card also
  comes first when you only asked something about the page, or when the text may hold a password, a code or a key. One yes
  is for those steps, once, and no longer counts ten minutes later.
- Behind, it presses a button only if its whole name says send, reply, publish, post, comment, save, add or search, with
  at most what it is about: "Send", "Publish my comment", "Add a note". "OK", "Confirm", "Continue" or "Submit" only right
  after writing in their own box. Any other button, one it could not see when you spoke, and any box to tick ask for your
  screen.
- Just before it presses, it reads the window again. If the title or question above the button is no longer the one you were
  shown, it does not press; for "OK" and the like, nothing the page says above it may have changed.
- It goes by the name the page gives a button. A page that shows one word and gives another can mislead it, and the card too.
- If you are typing in that same browser, it waits until you pause, and gives up after twenty seconds. If you have changed
  tab there, the page comes back for three seconds at most, then your tab.
- It then says what it saw, no more: that the page took the text when the button was pressed, or that nothing was sent.
  Whether the site then published it, only the page says. It never tries again by itself.
- It still needs your screen, and asks, to pay, delete or give an access, even when only the page says so and the button is
  just called "Send"; to add somebody or give an e-mail address outside a mail; for a password, a card number or an IBAN; for
  a box that wants a code, a key or an identity number; for more than the card can show; and in an ordinary form whose send
  button is always lit.
- For this, when your request is about your window, the model you chose also gets the names of the empty boxes of the whole
  page and of the few buttons it may press there, with its picture. Never those of a protected app or site.
- Your Mac writes down what you say: your voice does not leave it. macOS asks for the microphone and for Speech
  Recognition the first time, and Dictation must be on: Talaria says where to turn it on. If your Mac cannot do it in
  your language, you type the request instead.
- A long job can go to your Hermes agent, told to leave your screen alone. Talaria shows the order and waits for your yes,
  then says that the agent is at work, and when it is done. To stop it, hold the shortcut and say "stop": that
  stops all that runs in the background. "Cancel" only takes back the last thing you asked.
- Say yes the way you like: just say it, click, or hold the shortcut and say "yes". When a question comes up at the top,
  the microphone opens by itself, ten seconds at most, and the line under it says so (macOS 14.2 or later). Only a "yes"
  or a "no" on its own counts; anything else is thrown away, written down on your Mac and sent nowhere. While another
  app plays sound nothing is heard, and a microphone you cut stays cut. Somebody next to you who says "yes" counts too.
- If a conversation is open, it asks you itself, aloud and one question at a time, and a plain "yes" is enough (with the
  Gemini voice, click or hold the shortcut). "Yes, but…", there or with the shortcut held down, changes the order, and it
  asks again. While you hold the shortcut, an open conversation goes quiet.
- After your yes, it says at once that it is handing the job over. A text you open with a click stays there: the window no
  longer goes away for a moment. The first click on a button counts, even while you type in another app.
- A short press always opens or closes the conversation, whatever is being done in the background.
- An answer about a page shows by itself. One about you, a mail or a message waits for a click, in case somebody else
  sees your screen. What is done in the background is kept neither in Hermes nor in the history on your Mac. Once it takes
  your screen, or goes to your agent, it is kept like any other.
- Your calendar is only read in front of you: Talaria offers to do it there.
- Go on with something else as soon as you let go. The answer is about the page you had in front when you asked, even if you
  have changed app or tab since. If it comes while you are typing elsewhere, or if you hold the shortcut again before you could
  read it, a grey sphere stays at the top: click it to read the answer.
- A long answer stays long enough to be read. You can click on it: your keyboard stays with what you were writing.
- "Close the tab", then "Go ahead": it is done in the window and on the page you were on, or not at all, and Talaria says so.
  "Open Notes" and "read my mail" work even if you have closed that window since.
- When Talaria could not see your window, it says why: it is protected, or macOS does not allow it yet. When it was only too
  slow, it offers to use your screen. When only part of a page was visible, the model is asked to tell you.
- A list of ideas, or a post that ends with a question, comes back whole.
- If the model stops answering, stopping your request frees the next one at once.
- On a Mac with a notch, Talaria comes out from it: a rainbow lights up around the notch, and the sphere or the bar comes
  down from there. Drag it anywhere else and it stays where you put it.
- Without a notch, the capsule can stay at the top of the screen, below the menu bar: drag it there, or choose it on the
  Talaria page.

**Your day, on a Mac**

- With the GPT-Live voice, ask "What do I have this afternoon?", "What's on tomorrow?", "this week?" or "When is my next
  appointment?" and Talaria answers from the Mac's Calendar, without opening a window and without using a model request.
  On a long day it tells the first few and how many remain. (An idea of WissiW, #15.)
- Less simple questions ("Am I free on Friday?", "What about Monday, and Tuesday?") are answered from the Calendar
  too. The model only says which days to read.
- macOS asks for your permission at your first question about the calendar, never at launch. Talaria only reads it. If
  you refuse, or if there is no calendar on this Mac, it says so and offers to look at the screen.
- The titles of your events are shown to you and given to the voice service so it can say them. The model that works
  on your Mac is not given them for these answers, `trace.log` does not have them, and the conversation kept on your
  Mac and in Hermes says "(an answer about the calendar)" in their place.
- If you protect your calendar app, Talaria does not read your calendar, and says so.

**A real yes**

- Before sending, publishing, paying or deleting, Talaria asks and waits for your yes: a click on Yes, or a short yes said
  or typed after the question. No answer in a minute means no: nothing leaves, and your text stays where it was typed. A
  question at the top of the screen has no such limit: it folds into the sphere and waits.
- One yes is for one message, as shown. If the person, the text or the conversation changes, Talaria asks again.
- "Reply", "Post" or "Tweet" asks too when it sends what is written. Opening a reply asks nothing.
- With approvals off in Hermes, sending, publishing, paying, deleting, giving an access and starting your Hermes agent still
  wait for your yes. Off removes the three seconds and the questions about commands.
- Giving an access waits for your yes too: "Allow", "Always allow", "Trust", or the OK of a window that asks for one,
  with the mouse or the keyboard. The question says who asks and for what, in the window's own words ("Zoom would like
  to access the microphone. Shall I allow it?"), and your yes holds for that window only.
- "Yes, but…" followed by a pause sends nothing, even when the message has a "but" of its own.
- "Uh, no" and "no, later" are a no. "Let me read, ok?" and "wait a second" start nothing: a question at the top of the screen
  stays there, one in front is taken back.
- "Talaria, stop" is a stop, like "stop" alone.
- A command that copies, moves, links or downloads something onto a file of SSH keys or a file read at every start waits for
  your yes, like one that writes there. So does one that formats a volume of a disk group.
- Windows: the PowerShell that Talaria runs for the clipboard and the list of apps no longer gets the keys in Hermes's
  environment.
- A yes to a command, a payment or a deletion never covers an access asked by a window that came up meanwhile: that one
  has its own question.
- Mac: a click that was on its way when a question comes up under the mouse (to stop Talaria, say) is not a yes, nor is one made
  in its first eight tenths of a second.
- On the Mac, switching an app on in a privacy page is asked too; switching it off is not. Refusing, a cookie banner,
  a blocked video or an ordinary question asks nothing.
- Sending money is a payment: "Send $50", or "Send" in a transfer form, is asked as a payment.
- The question names the right thing, and your yes holds for that thing only: a yes to deleting one photo can no longer
  delete the next, "delete it" never pays, "pay it" never deletes, and an amount that is not the total is never said.
- Talaria deletes the line its question names, or nothing. If a list moves before or after your yes, if several
  buttons have the same name, or if two files are called the same, another line is never taken instead. Asking for two
  deletions at once removes the right two.
- Mac: emptying the bin with the keyboard in the Finder waits for a real yes.
- Windows and Linux: when nobody is at the computer, Ctrl+Delete is announced as a deletion, not as a send.
- The yes people really say counts ("ben oui", "absolutely", "genau"). One said too early makes the voice ask again. A
  notification that passes, or scrolling to check, no longer undoes it.
- A web page's own "delete for good?" dialog asks for your yes too. Everyday clicks (shop pages, signing out, a right
  click) no longer do.
- A command you dictate runs at once, and one Talaria wrote itself is shown for three seconds. One that erases, sends a
  file out, runs something downloaded, or was only read on the screen waits for your yes. So does a line that was edited,
  recalled from the history or left in another tab, whichever key or button runs it.
- A paste you did not ask for in a terminal shows what is copied and waits for your yes. What is copied is only shown, never
  read aloud. If you copy something else meanwhile, nothing is pasted.
- Your Hermes agent never starts without your yes, even when you asked for it: the capsule shows the whole order, also when
  Talaria writes it in your agent's own window. An app too old to show it starts no agent, and says to update it.
- Windows and Linux: when Hermes wants your approval for the mouse and keyboard, the capsule asks you, once a session.
  Talaria no longer answers for you.
- "Stop" (said, typed, the button or Esc) also stops the Hermes agent working in the background, even one that was just
  starting, and Talaria tells you once it has stopped.
- The Delete key on a file, a mail or a photo waits for your yes, and so does something dropped on the bin. If the list
  moved while you were answering, nothing is dropped: another file can no longer go in its place.
- The last button of an order ("Place your order", "Order now"...) waits for your yes, as a payment, even when the page
  also offers to remove an item. On a page with a button that pays, Talaria no longer presses Return in a field; on the
  Mac, a space or Return on a button counts as a click on it.
- "Don't save" waits three seconds. "Anyone with the link" waits for your yes, as a publication, whether it is clicked or
  taken with the keyboard.
- A message to ChatGPT or another assistant waits for your yes, like any other.
- A space or a line break typed right after Tab could press "Send". That text is not typed any more.
- A task handed by your Hermes agent asks for Hermes's own approval, and "always" covers that task only. When it needed your
  yes and did not get it, it comes back as not done. If nobody has touched the computer for two minutes, what is usually
  shown for three seconds waits for a yes too (not with approvals off).
- A task handed by Hermes is refused where nobody can say yes, whatever Hermes's approvals are set to: a scheduled job,
  `hermes chat -q`, a webhook or an API call, a helper of another agent.
- In a live conversation in Hermes, what the agent does itself on the screen is now judged as in the app: the button, the
  window around it, Return and Space, several steps sent in one call. "Always" on a payment, a deletion or an access is for
  that very window. A `computer_use` program is refused there, since it cannot be read before it runs.
- The background agent and the Windows and Linux app no longer inherit a "yes to everything" from the conversation that
  started them.
- In a Hermes conversation, an account linked in Hermes (mail, calendar, files) is read with nothing moving on screen. In
  a live conversation in Hermes Desktop, a send, a creation or a change through it first shows you the whole call and
  waits for your yes. A call that says it deletes, pays, shares or sends a file is refused (one whose name says it sends
  gets the card), as is what the card could not show whole (#16, #17, WissiW).

**Nothing half done**

- When the computer loses its network for a moment, your request waits and goes on by itself, for up to about a minute and a
  half each time. The capsule says so, and if the network does not come back Talaria tells you plainly what happened. On
  Windows and Linux, if another window came in front meanwhile, it looks again before doing anything.
- When a model's answer is cut short or the connection drops, nothing half-written is typed, half a sentence is never read
  out, and Talaria goes on from what is on the screen.
- A long task no longer stops because the model slipped a few times along the way. When the model refuses a request, Talaria
  says so once, and your next request is not refused because of it.
- More forgiving with local servers and strict providers. A thinking effort the model does not know is lowered instead of
  ending the request.
- Your memory is yours: a page or a mail that says "remember that…" cannot write in it or delete from it. Only you can, by
  asking, or by saying yes when Talaria offers. When something was not saved, Talaria does not say it was.
- "OK, sum up this page", after Talaria offered to hand something to your agent, is your next request, not a yes.
- Talaria knows what your Hermes agent answered: "open it" works on your next request.
- When a page, a list of controls or an answer is too long to be read whole, the model now knows that something is missing.
- In a Hermes conversation, live mode uses what you have connected first, then hands Talaria the whole errand.
- Opening an app or a site, or typing a text, when that is all you asked: Talaria says it is done as soon as it has
  checked it, without going back to the model first.
- "No" or "that's not it" no longer undoes things on its own: Talaria says what it changed and asks whether to put it
  back. "Undo" or "put it back" still does it at once.
- Talaria no longer says a text is written when there was no text to write.
- When the connection drops in the middle of an answer, Talaria no longer takes the first step for the whole request: it
  looks at the screen and goes on.
- Windows and Linux: Talaria watches for the window it opens instead of waiting a fixed time. When it sees that none came
  to the front, it looks at the screen before saying anything.

**A page cannot give orders**

- Windows and Linux: what a web page or a mail tells Talaria to do does not count as your words, by a side door either: a
  right click that pastes, the terminal of a code editor, a remote session, the address bar.
- An address you did not name, on another site than the one in front, is shown for three seconds with its end, and opens
  exactly as it was shown. So is a stranger's e-mail address before it goes into To, Cc, a share or an invitation.
- Mac: an address typed in Spotlight, Raycast, Alfred or LaunchBar is shown too. The terminal's Run button, something
  dropped in a terminal, "paste the selection" and a script in Script Editor are checked like a command.
- Mac: what you type yourself in the terminal counts: Talaria no longer takes the line for its own.
- Talaria refuses to send a code or an e-mail address read on your screen to a site you did not name.
- On every system, your Hermes agent gets your own words apart from what was read on the screen. With the Gemini voice,
  only what you really said counts as your words.
- More banks, payment and tax sites are off limits, and an arena or a song named after a bank no longer is. The apps, sites
  and words you add in the settings add to the built-in lists instead of replacing them.
- `trace.log` holds only the length of what is said, typed, searched, asked or answered, and of an order for your agent. An
  address is cut to its site and keys are taken out. The text of a field with no title no longer shows there nor in the
  history. The words of a session stay in its history, on your computer.
- Windows and Linux: only you can read `trace.log`, it stops at 1 MB with one previous file, and an old one that holds typed
  texts is deleted.

**Safer**

- The card numbers, IBANs, keys and passwords Talaria recognises are covered in what goes to a model or a voice: the picture,
  the names on the screen, the pages it reads, your agent's notes. They are covered in the conversation kept in Hermes too.
  A number that looks like one of them may be covered too. Nothing changes on your screen. A question shows the number when
  it is sure which one it is about; otherwise it says that the number is hidden. What you say or type to Talaria goes to the
  model as it is.
- On a Mac the picture is read on the Mac: very small or pale text may be missed, and so may a line that an edge hides in
  part. A password shown in a field is covered in the window in front; in a window behind, or the first times Talaria looks
  at an app, it may be missed. What there was no time to read is covered in plain grey, and a picture that could not be read
  does not leave. On the only Intel Mac it was tried on (a slow virtual one, macOS 15), a card number typed in four boxes was
  sometimes missed. For up to a minute after an install or a macOS update, Talaria works without a picture while the Mac gets
  ready to read it.
- On Windows and Linux, the picture is covered only in the window in front, and only where the app declares its text. While
  the title of a window holds such a number, no picture leaves, and the capsule says so.
- The mark that stands for a hidden number is never typed, nor put in an address.
- The websites of password managers are protected, like the apps. A request that names a protected site is not handed
  to your Hermes agent. The agent Talaria starts is refused a screen action on a protected app and a browser call that names
  a protected site; your own conversations are not held by that. Its runs are labelled `tool` in Hermes.
- Your Gemini key comes from Talaria's own file or from Hermes, never from another profile, and it does not follow a redirect
  to another address.
- What Talaria starts (the companion, the Mac app, your agent, your apps) no longer receives the keys in Hermes's environment.
- Mac: Talaria Live is signed with macOS's hardened runtime, so that no other program loads its code into it and uses its
  permissions.
- Mac: a text Talaria pastes for you is marked as temporary and for this Mac only, for clipboard managers and your other
  devices to leave alone.
- Mac: Hermes no longer opens again an app that is already running, which could open the microphone or end your session.
- Talaria's log no longer holds the value of a setting, only its name.
- Mac: a microphone you cut stays cut when you close Talaria and open it again. The capsule showed it cut while the new
  session was listening.
- Mac: when the screen locks, goes dark or another user takes the Mac, the session ends and nothing more is done. A task
  handed by Hermes behind a locked screen is refused, and says why.
- Windows and Linux: when a password app, or a page recognised as a bank, payment or tax site, is in front, Talaria
  neither shows it to the model nor acts in it.
- Windows and Linux: a message of several lines goes into a chat as one text, a line break no longer sends it in pieces;
  Enter in a chat app and a send button drawn as a plain icon wait for your yes, with the message about to leave shown.
- Mac: a message of several lines stays one message there too. A reply whose text is not found in its field is not sent:
  Talaria looks at the screen first. In a web chat (WhatsApp, Slack, Messenger...), Return waits for your yes.
- Mac: a bank, payment or tax site is recognised in Firefox and the other browsers too, by its address or its title. A
  card number or an IBAN is refused whatever the field is called. Emptying the Trash with the keyboard waits. Bank apps
  (Revolut, PayPal, Wise...) are off limits, not only their sites.
- Mac: if another window or app comes in front during the three seconds, nothing is done and Talaria looks again. Moving the
  mouse no longer cancels a command being shown.
- Mac: Return also waits in Google Chat, Instagram and LinkedIn messages. It stays free where it only starts a new line or
  a search.
- Mac: "submit" or "cut" said alone no longer presses Return or cuts what is selected: Talaria looks at the screen first.
- Mac: a shortcut that sends or deletes waits however it is written. In Mail and Outlook, Return only starts a new line and
  no longer counts as a send.
- Asked for "Save", Talaria never takes "Don't Save", nor "Unlock" for "Lock" or "Stop Sharing" for "Share". When the button
  you named is not there, it looks at the screen again.
- Mac: take an order back in the same breath ("Open Notes, no, Safari instead", "Click Send, hold on") and nothing is done
  at once: Talaria reads the whole sentence first.
- Buttons that send, pay, delete or publish are recognised in Spanish and German too. Accepting terms, an offer, an
  invitation or a contract waits for the countdown; a cookie banner does not.
- "To be confirmed", or "Confirm my choices" on a cookie panel, no longer waits; nor does writing in a field called
  "Confirm email" on the Mac.
- A page's title, a button's name or a text read on screen can no longer imitate your own words.
- Approvals turned back on in Hermes count without a restart: from the next request, or the next session with the Gemini
  voice on the Mac.

**What it does not look at**

- Mac: a password app or a bank's page open beside the window you work in is no longer in the pictures Talaria looks at. It
  is taken out and the rest of the screen stays visible, even when it opens while the picture is taken, moves, or shares a
  browser window with another page. Its buttons and texts are not read, and Talaria does not click there.
- Windows and Linux: while a password app or a bank's page is visible anywhere on the screen, no picture of the screen
  leaves. Talaria goes on with the list of buttons and fields of the window in front, and tells you once.
- An app whose name only begins like a protected one (Dash, Dashlane) is no longer taken for it once it is open.
- Not covered: a payment form inside an ordinary page, your browser's own page of saved passwords, and, on Windows and
  Linux, a bank whose window title does not name it.
- The Talaria page in Hermes says it as it is: the microphone is only needed to talk. The waiting line no longer says
  "almost ready" by the clock.

**Quicker**

- Talaria knows which apps are open and brings one to the front by its name, even when the voice heard it a little wrong. If
  the window shows something by that word, it no longer guesses. On the Mac it no longer starts by clicking the small windows
  at the edge of the screen or the Dock.
- Say "stop" or ask for something else while Talaria is thinking: it moves on at once, where it could stay deaf for up to
  45 seconds. Pause in the middle of a sentence and go on: it starts again with the whole sentence.
- With a ChatGPT or Claude subscription, the first request of a session no longer pays for two full replies, and one
  passing error no longer slows down the rest of the session.
- Windows and Linux: each step is done as soon as it is written, and each look at the screen is shorter.
- Mac: a request typed in the capsule starts as soon as the screen has been read: about a second on a laptop, a few seconds
  on a large screen full of text. When macOS refuses to open an app, Talaria says so at once, and it
  says an app is open only once its window is in front.
- Mac: a remark to somebody else during a task no longer stops it, and words said while Talaria is reading the screen are no
  longer lost.
- After a click that opens something, Talaria waits for the new screen and aims at its controls, no longer at the old ones.

**It says what is wrong**

- Talaria no longer reads your Nous sign-in. On your Nous account, Hermes opens the call itself, with the voice chosen in
  Hermes (through a Hermes function that is not part of its plugin API yet). If Hermes would use another account, Talaria opens nothing and says which setting
  to change. The call is closed when the voice drops, when the session ends or when the app quits, which can take up to
  25 seconds; without a network, it is closed once the network is back. Update the app too (`hermes talaria app`): on Nous,
  the voice does not start with an older one.
- An OpenAI key for the voice is read where Hermes keeps its keys: save it with
  `hermes config set VOICE_TOOLS_OPENAI_KEY <your key>`. One written only in `config.yaml` is no longer used, and Talaria
  says so.
- The thinking effort could not be changed from Talaria's page any more. It has its own line in the settings.
- With the Claude subscription plugin of Hermes, every request was refused ("the model turned the request down"). Talaria now
  speaks to it its own way.
- A model that is signed out, gone, outside your plan, or that cannot see the screen or use tools: Talaria says which, and
  what to do, instead of asking you to put it another way. A usage limit names the account that reached it.
- No Internet, or no access to GPT-Live with your key: said as such, in your language.
- Mac: an app older than its plugin says so during the session, and on the Talaria page.
- Mac: with the Gemini voice, a task handed by Hermes is refused at once instead of being lost.
- A sentence that starts with a negative number keeps its minus sign: "-12 °C" read "12 °C" (#13, WissiW).
- Windows with the display scaled (150 %, for example): clicks and the cursor land in the right place even when the window in
  front is narrow or empty (#14, WissiW).
- Mac: seven sentences that stayed in French for everyone, the update notice among them, are in your language.
- When Hermes has changed too much for this version, Talaria asks you to update it. The Talaria page says when the app is
  closed, when its shortcut is already taken, and when Hermes's tools are off, with the command to run.
- A task handed by a Hermes conversation that stops or fails is told to it at once, with the reason and what was really done.

**On all day**

- Mac: each time the shortcut is held, Talaria's log says how long and how it ended, never the words.
- A session you forgot ends by itself: two minutes after Talaria last said or did something, five when it was waiting for
  your answer. Never while it works or while you type to it.
- What you were typing on the Talaria page in Hermes is still there if the session ends meanwhile. A request typed while
  Talaria connects is sent as soon as it is ready.
- Mac: Talaria never answers from an old picture of your screen. When it cannot see the screen, it knows it, and "Screen
  access refused" is said only when it is refused.
- Mac: plug a screen in, remove it or resize it: the plan, the drawings and the capsule follow. The mark near the pointer
  redraws only its own corner instead of the whole screen.
- Mac: called right after waking, Talaria gives the network eight seconds before it goes on in writing. If another app comes
  to the front by itself, it looks again instead of typing into it.

**Windows and Linux**

- Esc works in your other apps again, and Esc or the stop button shows that the task stopped. "Stop, open Mail instead"
  is heard whole.
- Esc puts the numbered choices away.
- "Yes" right after Talaria asks you something is taken as your answer. A request typed while it connects is kept.
- The answer to a request you typed is no longer shown twice when the voice reads it.
- The capsule names the action under way, and the steps show which one failed and none that never ran.
- "Write this and paste what I copied" pastes what you copied, and an image or files you copied are no longer lost.
- An update closes the running app and opens the new one.
- Locking the computer ends the session, and a message about to be sent is not sent.
- With nothing open, Talaria no longer draws in the background.
- When your headset goes or the call drops, Talaria says so and writes the answer it was working on; the microphone button
  brings the voice back. Called right after the computer wakes, it waits a few seconds for the network.
- The conversation is saved after each request: a shutdown loses nothing already done.
- Starting Talaria twice no longer cuts it off from its page and its shortcut. A capsule closed or crashed comes back at
  the next call, and what Talaria draws follows your screens when you plug one in or take one away.
- No more error window when Hermes stops, or when you quit during a session.

## 0.17.0 — 2026-12-22

- Mac: Talaria leaves you the mouse when it can. A button, a box or a choice of a native app is pressed without moving
  your pointer; web pages, menus and anything the app refuses still get a real click. Guided mode keeps showing the
  pointer.
- Mac: opening an app or a page no longer waits for you to let go of the mouse, nor starts the whole plan again. It
  waits only while you are typing, so your words do not land in the new window.
- Mac: the capsule is dragged from anywhere on it, and opens when you click it, not while you move it.
- The sphere is alive: it breathes, its feathers beat, and it swells with your voice and its own, with waves around it
  on the Mac. It stays still when the system asks for less motion.
- A thin rainbow turns slowly around the capsule's glass, as on a soap bubble; copper when it is about to act.
- The words keep their distance from the edge of the glass whatever their length, no longer wrap again when the mouse
  brings the buttons, and never part a number from its unit.
- Windows and Linux: a long answer is shown whole, on several lines, instead of being cut after the first.
- Mac: what you hear is what you read. A short spoken line ("I'm looking at it") is written as it is said, not replaced
  by another one naming the app in front.
- Mac: the capsule is darker behind its words, to stay readable over a pale page, and the question above numbered
  choices lines up with its hint.

## 0.16.0 — released with 0.17.0

- The capsule folds into its sphere when there is nothing left to read, and the sphere stays where it is. The capsule
  opens from it, towards the middle of the screen, as soon as Talaria says, asks or does something, or when you point
  at it or click it; it folds again once its last words have had time to be read (4 to 12 s), and a question
  stays until you answer. On Linux it does not fold.
- The stop button stops the running task first, as Esc does, and the session once nothing runs.
- Errors stay in view: one that ends the session until you close it with its cross or start again, one from the brain
  (the Hermes quota, a refusal) until your next request. On Linux, one that ends the session still closes by itself
  after 4 s. « Reconnecting… » now shows in the capsule while it lasts.
- macOS: after an update, Talaria Live opens again even when the old version takes more than 10 s to close.
  If macOS still refuses, the update says to open it from Applications instead of saying it restarted.
- The Mac self-test reports its mouse check as inconclusive when the real mouse is moving, instead of failing.
- When the Hermes quota runs out, the capsule also says what else to pick on the Talaria page: another model for
  the brain, Gemini Live for the voice. The README says what runs on the subscription out of the box, and how to
  use a ChatGPT subscription, an OpenAI key or a Gemini key instead.

## 0.15.2 — 2026-12-21

- Windows and Linux: apps open faster. The list of installed apps is read once and kept, and waiting for an app's
  window no longer takes a screenshot each time (#9, WissiW).
- Windows and Linux: stopping a voice session right as it starts no longer leaves the microphone on. A late
  microphone is switched off at once, with no error and no stray connection to the voice service (#10, WissiW).
- Choices show up with the default model too. GPT-5.4 mini asked « Laquelle j'ouvre ? » with no choices on screen,
  in French to an English request. It now gets the numbered list: a list it writes in its sentence becomes the
  choices, and a question it asks in plain words is asked once more with a tool required. On the bench, 6 requests
  of 6 to pick a drawing app showed their choices, instead of none (WissiW).

## 0.15.1 — 2026-12-21

- The capsule says what a search looks for (« Je cherche « Mont-Saint-Michel » ») instead of the site's name.
- macOS asks for the permissions again after an update, by design: every build is signed for that Mac alone, so no
  other program can pass itself off as Talaria to inherit them. The README and the install message now say so; a
  prebuilt, notarized app is tracked in #8.
- The continuous integration builds Talaria Live on a fresh Mac and runs its self-tests at every change.

## 0.15.0 — 2026-12-21

### Added
- **Talaria asks which one instead of guessing.** When several things fit a request (two places with the same name,
  three apps that can draw), it asks a short question and shows the choices numbered: as cards above the capsule for
  two or three short ones, as a list inside it otherwise, with each app's icon on the Mac. Say « the second one » or
  its name, or click it; « none of them » puts them away. Only an answer that clearly picks one counts: « wait a
  second », « both » or « not Freeform » never do.
- One press installs everything: Install on the Talaria page in Hermes (or `hermes talaria app` on a first install)
  turns on the Hermes tools Talaria needs and gets what the system is missing.
- A system setting opens on its own pane in one move (Mac and Windows).

### Changed
- « Done » rests on what actually changed: a box, a switch or a choice is read before and after its click, and typed
  text must be found back on screen.
- A result read off the screen is never the echo of what was just typed.
- An order said as a question is an order (« tu peux ouvrir Notes ? »); a real question is still answered.
- A sentence said in pieces reaches the brain whole.
- The sphere moves with the real voices on GPT-Live, and the capsule's text no longer breaks words in two.
- Every error the user reads is in their language.

### Fixed
- Windows: sessions written into Hermes and text pasted by Talaria keep their accents and symbols (UTF-8), with no
  console flashing (#4, WissiW).
- Windows: a Git Bash path (`/c/Users/…`) no longer sends the app looking for itself in the wrong folder.

### Project
- Dependabot for the companion app and the workflows; GitHub Actions updated (#5, #6, #7); a code of conduct.

## 0.14.1 — 2026-12-21

### Security
- Safety guards hold however an action is phrased: a click into a send button, Enter after typing, any spelling of a
  sensitive site ([GHSA-mj5m-39jp-73vg](https://github.com/otsoa-dubief/talaria/security/advisories/GHSA-mj5m-39jp-73vg),
  reported by WissiW).

### Fixed
- Windows: clicks and typing no longer wait on a Hermes approval nobody sees.

### Changed
- Faster and surer: a plan acts while it is written, screenshots are half the size, the cursor moves like a hand.
- Never « done » when nothing was done, and no going round in circles: the same gesture failing twice hands back.
- No app-specific rules or tools left: Talaria is a general computer-use agent.
- License: GNU AGPL v3.0.

## 0.14.0 — 2026-12-20

- Three times faster: a whole plan in one model call.
- Talaria's own cursor (its sphere and wing) when it acts, on Mac, Windows and Linux.
- Steadier listening: half sentences wait, « ça marche » is a reaction, « no, stop » stops at once.

## 0.13.0 — 2026-12-20

- Talaria Live on Windows and Linux: a companion app with the capsule, Ctrl+Space and the GPT-Live voice.
- Confirmations follow Hermes's approvals setting.
- A click by position is checked against the control under the point.

## 0.12.0 — 2026-12-20

- Each Talaria session is written into a Hermes conversation of the profile.
- The brain runs Hermes tools itself and knows the profile's memory.
- The Talaria page in Hermes rebuilt around its settings.

## 0.11.0 — 2026-12-20

- `talaria_do`: a Hermes conversation hands an on-screen errand to Talaria Live in one call.

## 0.10.0 — 2026-12-19

- First version: the Hermes plugin, the Mac app and tests for the safety rails.
