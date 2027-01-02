# What the page gets, and what a reader must return

All times are Unix seconds. The words in quotes are those of `text/en.json`; with another language set the page and the
board say them in that one. "Lane" is the name under which one of your AI sessions works, whatever it is given with `--lane`.
"The owner" is the one person who answers; "we" are the lanes.

## `GET /api/state`

```text
now, me {login, can_answer}, page (changes with every version of the page: one left open loads
           itself anew when nobody has touched it for ten minutes and nothing on it waits for the owner)
cards[]    open questions, the most urgent group first, each group in one piece, and in it the
           one that is due first. The card file as written (id, number, group, title, what,
           if_yes, if_nothing, recommend, recommended, options[{id,label}], sources[{label,url}],
           more[{title,text}] (long parts, folded), due, lane, how (the steps, when the owner
           does it), by_hand (true: only the owner can do it, so no button is a recommendation, and the page
           adds its own button “Did a part”, see `part` below))
           + state "open", rev, created_at, comments[], can_change, receipt {to, at, via}|null
decided[]  newest answer first. The same fields + state answered | taken | done,
           answer {id, kind, choice, label, text, actor, at, source, request_id, by_assistant}|null,
           changed_from[], comments[] (the same fields),
           taken {at, actor, text}|null, done {at, actor, text}|null, can_change
lanes, directions   {body, at, tried_at, error} or null; the same for each reading that the package beside
           the board names in SNAPSHOTS (see `extra.py`)
notes      the owner only, with from_notes on each card: see Notes below
work[]     the owner only, one row per open note for the existing In progress tab
```

`receipt` describes delivery of the most recent answer or comment. It stays null while delivery
is pending and for older events without a recorded recipient. `via` is `log` or `window`.
Only `taken` and `done` report action by the recipient.
A click counts even when it comes with words or a later comment. Until pickup the owner can
change it. When words accompany or follow the current answer, `board take` and direct
`board done` require `--read EVENT` naming the newest of those events. A missing or stale
number prints the words and the command to retry. After pickup the answer is locked and
the lane can still report what happened.

An optional package hook `deliver_card(store, cfg, event, data)` takes responsibility for one
card notification under the teller lock. It returns the recipient and channel after delivery,
or raises to keep the event queued. Call `store.begin_wake(event["id"])` before an external
wake. Only the first attempt on the current card revision can reserve it. On a retry, recover
an existing log entry or refer the event to the lead. Never repeat an uncertain wake.
The optional `pickup_lane(card, words)` hook sees all words on the current choice in order.
It returns a required lane name or `None`. This check uses the lane named on the command line.

A new or changed card with a mail address in title, what, how, if_yes, if_nothing, recommend,
group, more or a label of options or sources is refused: every address leaves the service as
[mail address], so the owner could not read which one is meant. A question carried over from elsewhere is kept as it is.

`by_assistant` is true when the words end with the line an assistant signs with, “(typed by the assistant …)”
(`typed_for_him` in `text/`): they tell what was done, not what the owner decided, and the page folds them under that name.
The owner's own sentence may name that line. `request_id` is the number of the click that made the event:
by it alone the page knows its own click again after a lost reply, because the same words can be
sent twice and a mail address in them comes back masked. `answer` is
null for a question taken back before it was answered.

`at` is when the source was last read well. `error` is set when a later try
failed; `body` is then still the old reading, or null with `at` 0 when there never was one.
It names a kind of error and a place in the code, never the error's own text. An `ETag` answers 304 when nothing changed.

## `POST /api/say`  (JSON, same origin, the owner only)

`{card, request_id, choice?, text?, seen, rev, after?}`: one click, one comment, or both.
`request_id` is new for each click and the same for a retry of it. `seen` is
the id of the answer the page showed for that card at the click (0 when none), `rev` the
card's version it showed. A retry repeats both as they were, so that an old click never wins
over an answer given later. `after` goes with words alone: a list of the numbers of the clicks before
them that had no reply. Had one of them arrived with these very words, nothing is saved again and
`saved` is that click.

On a card with `by_hand`, `choice: "part"` says that the owner has done a part of it; `text` is what is
left, if that was written. It is saved as a comment with `choice` "part" and `label` “Did a part”: nothing is
decided and the question stays open. It is refused wherever a click is, and always once an answer
stands. No option of such a card may be called `part`; on every other card `part` is an ordinary id.

* 200 `{saved: event, standing: answer|null, came: [event], receipt: {to, at, via}|null}`: it is on the disk. Only then may the page say
  "saved". When `standing.id` is not `saved.id` for a click, a later answer stands: show that one.
  `came` holds the events of the clicks in `after` that had arrived by then, oldest first. It is
  empty for a click. A receipt is returned only for a confirmed delivery of the current event.
* 409 `reworded`: a lane changed the words since; load again and let the owner look before the next click.
* 409 `changed` + `answer`: another screen answered since. 409 `taken` + `answer`: a lane works on that one. 409 `closed`.
* No reply, a 5xx or something that is not our JSON: nobody knows whether it was saved. The page
  says exactly that and keeps the try, so the same words sent again carry the same `request_id`.
* 400 `bad_request`, 500 `{error: "failed"}`.
* 403 `only_owner` | `foreign_origin` | `not_json`; 422 `bad_choice` | `empty`; 404 `no_card`; 413 `too_long`.

## Work in progress

Saving a note puts it in the work list with the same number. There is no second write to lose or repeat.
The owner sees `{note, title, group, stage, step, who, detail, since, reply_due, until, card}` on each row.
The title defaults to the first sentence. The row and the original thread link to each other.
An open question links directly to its `card`. Otherwise that field is null.
`since` is the receipt time until a first reply, then the stage or current assignment start.
The page marks a missing first response at `reply_due`, 30 minutes after receipt, even if the owner added more words.
At `until`, 24 hours after a `done` or `kept` result, the page hides its row. The conversation stays in Notes.
Both fields are null when inapplicable. A deadline passing changes the display without changing the ETag.
Questions come first, then work in progress, the waiting list and results. The note queue orders each group.
Sessions with no matching work follow the tasks. A session can have several tasks.

The stage follows the note's events. If its last question links to a card, an answer changes the row to
`answered`, taking that answer to `doing`, and a result to `reported`. This does not sign for the result or
close the note. Later replies and handoffs take precedence. Closing or withdrawing removes the row, and
reopening brings back the same number. Only a session name already on the board or an assignment on the
linked card can appear as `who`. No name is guessed from the words in a window. A missing patrol reading
leaves the work list usable. Other readers receive neither the list nor a change to their ETag.

Only an explicit `step` from a local typed message gives a task its step word. After
taking note 3 on the board, the same lane can report progress to its lead from a checkout.

```sh
echo 'Comparing two orders' | python3 configs/scripts/task-messages.py send \
  --project board --task note-3 --from shop --to lead --kind result --step checking
```

Use `editing`, `checking`, `on_dev` or `live`. The owner sees only the step, never the message.
The board and sender share one local account and its private orchestration inbox. The latest
declared message for that note from the current writer must follow the current doing or done
event (or a linked card's take or result). No field, a private report, a handoff or a missing
inbox leaves the step blank. A result alone never implies a release.

## Notes, one thread each

What the owner writes becomes one note with a number, a state and a thread; a pile of lines becomes several when they say so. A note is not a card: a
remark or an answer in words lives in the thread, a choice with consequences is a card and the note points at it.
Everything of this section is for the owner only. For every other reader `GET /api/state` has no key `notes`, no
card has the key `from_notes`, and their `ETag` does not move when a note does.

Notes and their events have two rows of numbers of their own: neither is the number of a card's event. All
writes append; the state is derived at each reading, and nothing in the answer depends on the clock but `now`.

### What `GET /api/state` gains for the owner

```text
notes      {count, items[]}
           count   what the tab Notes shows: the results the owner has not signed for, done and kept. One in asking
                   waits for an answer: the page counts and shows it with the open questions, once
           items[] all of them, closed ones too (the search runs in the page), already in this order:
                   asking           the longest waiting first (since, then id)
                   done, kept       the newest first (since downwards, then id downwards)
                   doing            the longest running first (since, then id)
                   new, seen        in one line, by place; before them those without a place
                   closed, withdrawn   the newest first (since downwards, then id downwards)
from_notes on every card in cards[] and decided[]: the numbers of the notes with an asking event that named it, ascending; [] for none
```

Each item has the following keys. Only `title` can be absent.

```text
id         int, shown as #12
title      optional short subject from the most recent update with --title
text       the owner's words in full, never edited; line breaks are kept
at         when it was left; for a note split off, when it was split
request_id the click that brought it: the items of one pile share it. null for one split off
from       number of the note it was split off from, or null
into       [] numbers of the notes split off from this one, ascending
state      new | seen | doing | asking | done | kept | closed | withdrawn
since      when it came into this state; a further event with the same state does not move it. For doing it is when the work
           began: a question in between does not move it either
unread     true: the owner said something, or chose on its card, and we have not written on this note since. Always true in new, always false
           in asking, done, kept, closed and withdrawn
place      1, 2, 3 ... its place in the line of new and seen together; null in every other state, and for a note in seen whose
           newest news is a choice of the owner that a lane has taken up on the card (taken or done there): it waits no more
say        our newest event that has a text, split left out; an event, or null
card       the card named by the newest asking event, {id, title, state: open|answered|taken|done|closed,
           label: the words of the answer to it or null}; null when that event named none or there is no such event
picks      [] every answer of the owner on a card that an asking event of this note named, {id, card, title, label, at}, the
           oldest first. id is the number of the card's event. The last one of a card stands
can        [] of first | drop | ok, what the owner may press now, in this order (table below)
last       number of the note's newest event, whoever made it. A press sends it back as seen
thread     [] every event but the first one (the owner's own words, which are text), oldest first
```

One event:

```text
id         int
kind       the owner's: reply | first | drop | ok      ours: seen | doing | asking | done | kept | split
by         "you" for the owner's four kinds, "us" for ours. No lane is named to the page
text       string; null for first, drop, ok, and for a seen without words
at         time
link       {url, label} or null, only on ours; url begins with https://
card       id of a card or null, on asking or a legacy reminder about that card
request_id of the owner's click; null on ours
```

### States

The mailbox shows one conversation at a time. A row shows its current state as messages arrive.
A new question keeps its place until the next sort. An answered or withdrawn question leaves the waiting
count immediately. Needs you also shows questions waiting for words, with a link to the same conversation.
The lane's work order and its place numbers are independent of the order in the mailbox.

| state | the word on it | how it gets there | `can` |
|---|---|---|---|
| `new` | not read yet, number N in line | it was left and we have written nothing yet | `first` when place > 1, `drop` |
| `seen` | seen, number N in line; without “seen” while `unread` | we wrote `seen`; or the owner replied on done, kept, closed or withdrawn; or it was split off | `first` when place > 1, `drop` |
| `doing` | In progress | we wrote `doing` | `drop` |
| `asking` | Waiting for your reply, with an open card Waiting for your choice | we wrote `asking`; with an open `card` the framed step is “Go and choose”, a link to it | `drop` |
| `done` | With a result | we wrote `done` | `ok` |
| `kept` | With a result | we wrote `kept`: a pure memo, and the text says where it is kept | `ok` |
| `closed` | Settled | the owner pressed OK (`ok`), or all its words were split off (`into` is then not empty) | none |
| `withdrawn` | Settled | the owner pressed “Drop it” (`drop`) | none |

* The owner can reply in every state. In `new`, `seen` and `doing` a reply leaves the state as it is. In `asking` it
  goes back to where it stood before we asked: `doing` if it stood there, else `seen` (also when we asked on a finished one).
  A second question in a row changes nothing about that. In the other four it becomes `seen`.
  After a reply `unread` is true (in `new` it was already).
* `asking` with a card also ends when that card is no longer open: it was answered, or taken back. Taken back without an
  answer, the state goes back in the same way and `unread` stays false. A comment on the card that decides nothing changes nothing here.
* Each answer of the owner on a card this note has asked with, the first one and every change of it (`picks`), counts like a reply at its
  own time: `unread` is true until we write on the note again, and `done`, `kept` and `closed` become `seen`. `asking` goes back only
  when it is the card that the newest question named: a choice on an older card does not answer a newer question. Only
  `withdrawn` stays: what the owner called off comes back by their words on the note alone.
* “Drop it” on the note, or an answer in words, does not take the card back: the lane does that (`board card close`). The log line and
  `board note stale` name the open card, unless the question of another note that asks with it still stands: that note is not
  over, and the owner has said nothing on it since it last asked with the card. On the card stands
  “Note #2: you pressed “Drop it”” or “Note #2: you have replied”.
* `unread` in `seen` or `doing` must be said, because the state alone would claim too much: “Your words have arrived; not read yet”, or,
  when the owner's newest choice is later than their newest reply, “You chose “…”; not read yet”. `unread` stays true when a lane writes only on the card
  (`board take`, `board done`), but there the choice was read: the page then says that somebody is on it, or that it is done, with a link to the card,
  and leaves out the number in line and “Do this first”: `place` is null.
* The line: a note with “Do this first” (`first`) pressed on it stands before all others, the last press first. The rest stand by number, the
  oldest first. A press counts until the note is next done, kept, closed or withdrawn. A note split off stands where the one it
  came from stood (by that one's number and its press at that moment), several of them by their own numbers.

### `POST /api/note`  (JSON, same origin, the owner only)

Refused at the door exactly like `/api/say`, in the same order and with the same bodies: 403 `only_owner` | `foreign_origin` |
`not_json`, then 413 `too_long` over 64 KB. `do` says what it is. `request_id` (8 to 64 letters, digits or dashes) is new for each
press and the same for a retry, and a retry repeats the whole body as it was. An unknown key is ignored.

```text
{do: "add",   request_id, items: [text, ...], after?: [request_id, ...]}
{do: "reply", request_id, note: 12, text,     after?: [request_id, ...]}
{do: "first" | "drop" | "ok", request_id, note: 12, seen: 345}
```

* `add`: one item for each text, in this order, all of them or none. The server cuts white space at both ends of a text and does nothing
  else to it; the page has split the pile (next part). At most 50 items, 4000 characters each and 16000 together. A character is
  one Unicode code point everywhere here (`[...text].length` in the page).
* `reply`: the owner's words, at most 4000 characters. They are never refused because somebody wrote since.
* `first` (“Do this first”), `drop` (“Drop it”), `ok` (“OK”): `seen` is the `last` of the note as the page showed it.
  Refused with `changed` when the state now is not one that has this press (`first`: new, seen, at any place; `drop`: new, seen,
  doing, asking; `ok`: done, kept); `ok` also when any event is newer than `seen`, so that nobody signs for a result they
  have not seen; `first` and `drop` also when an event of the owner is newer than `seen`, so that an old press never wins over a later one,
  or a `split`: the press was on the whole text, and a part of it now goes on as a note of its own. When the split has left nothing
  over, the note is `closed`, and the page still keeps the row of that press and names the new notes: “Split into #13, #14”.
  A `seen` that is no event of this note was never shown: `changed` too.
* `after`: the numbers of the presses of the same kind (`add`, or `reply` on this note) before this one that had no reply.
  A `reply` whose very words came with one of them is not saved again. In an `add` this is looked at item by item: a text
  that came with one of them is not made again, each earlier item standing for one text at most. So a pile
  that got one more line after a lost reply gives one more item and not all of them twice.
* A `request_id` seen before returns what it brought then, with the items as they are now, before any other rule is asked. With
  another `do`, `note`, `items` or `text` than then it is `bad_request`.

Replies. 200 only when it was read back from the disk; only then may the page say “Saved”.

```text
200 to add      {items: [item], already: [id], came: [item]}
                items    one for each text sent, in the order sent, as in GET /api/state
                already  the numbers among them that had come with a press in after; [] as a rule
                came     every item that the presses in after had brought, by number, also one whose line
                         was taken out since: the page shows it, with “Drop it”
200 to the rest {item, saved: event, came: [event]}
                saved    the event of this press, or for a reply the earlier one with the same words
                came     for a reply the events of the presses in after that had arrived, oldest first; else []
                when item.last is not saved.id something newer stands: show the item as it is
409 {error: "changed", detail, item}   nothing saved; item is as it stands now. When it is already where the press
                                       would have brought it (another tab), the page shows it and reports no error
400 {error: "bad_request", detail?}    no JSON object, a missing or wrong type (note and seen are whole numbers, true is
                                       none), an unknown do, a malformed or used request_id, a broken character
404 {error: "no_note", detail}
413 {error: "too_long", detail}        a text over 4000 characters, or the items over 16000 together
413 {error: "too_many", detail}        more than 50 items
422 {error: "empty", detail}           no items, or a text with nothing to see in it (then the whole pile is refused)
500 {error: "failed"}
```

Checked in this order: types, `request_id`, broken characters, `empty`, `too_many`, `too_long`, seen before, `no_note`, `after`, `changed`.
`detail` is English for us; the page has its own words for each code. No reply, a 5xx or something that is not our JSON: nobody knows, the
page says so and keeps the try with its number, as for a card. It knows its own press again in `GET /api/state` by `request_id`: of an
event in the thread, or of an item. A pile has arrived when each text of it is found among the items of the try and of its `after`;
where such an item holds [mail address] the page cannot compare and asks with the retry. As everywhere, a mail address
comes back as [mail address]; the store keeps the words as they were written.

In the browser the draft and the try of this part must not lie under `board.draft.` or `board.try.`: the page takes every key there for a
card. They lie under `board.note.`. Open `/notes` for the list, `/notes/new` to write and `/notes/12` for note 12.
Earlier links such as `#/notes/12` still work. All three paths return the same page as `/`. Only the owner gets notes in the state.

The mailbox groups questions first, then results awaiting OK (`done` and `kept`, counted on the Notes tab),
work in progress, and finished notes (`closed` and `withdrawn`). On entry or explicit refresh the latest message
or choice comes first in each group. New messages from a session and withdrawn cards offer a refresh.
The owner's own notes, choices and replies do not trigger this notice.
The dot tracks what this browser has seen, independently of the lane's `unread` flag. Search also looks in folded conversations.

### One pile, several items

What stands in the box is one item, trimmed at both ends and otherwise as written: a pasted text has lines too. When the owner
presses “Split into N” the page splits it by the rules below. The server saves each item as it comes, without the white space at its ends.

A text with nothing to see in it is no text, here and in every rule above: nothing is left of it without white space, control and
format characters (Unicode Cc, Cf, Zs, Zl, Zp). Inside other words these characters stay as they are.

1. Lines end at `\n` or `\r\n`. Lines with nothing to see in them are dropped. White space that all the others begin with does not count.
2. A line that still begins with white space (the wide one U+3000 too) belongs to the item above: it is added after a `\n`
   as written, without the white space at its end. Every other line begins an item.
3. Nothing is taken off the owner's words, no dash and no number: “1. buy A” stays “1. buy A”. A number can be one of the words (“2. and 3. shelf are empty”), and a
   rule that looks at the lines around it saves a line in two ways when the pile is changed after a lost reply. So the same line
   is always the same text, and `after` finds it.

With two lines or more the page shows “becomes 1 note” and the switch “Split into N”, and after that press “becomes N notes” and “Keep as one”. The choice holds
until the box is empty. One line needs no preview. The page itself refuses more than 50 items or too many characters before it
sends, and the box keeps the words.

### The lines in the shared log

One line for each event below, in the order of the event numbers, through an outbox of its own (after the cards' lines), with the words as
written, on one line and in quotes like a comment on a card. A pile gives one line for each new item. `ok` gives none, nor
does anything a lane writes, notes split off included.

```text
12-30 15:04, board: NOTED #12: "<words>" (board note say 12 --read 345 --state seen --lane YOU)
12-30 15:10, board: REPLIED #12: "<words>" (board note say 12 --read 351 --state STATE --lane YOU) (note: <title>)
12-30 15:12, board: PUT #12 FIRST (note: <title>)
12-30 15:15, board: DROPPED #12: not to be done any more, stop (note: <title>)
```

A card that this note asked with and that is still open is named at the end of `REPLIED` and `DROPPED`, because it still
asks: `(card c2 is still open: board card close c2 --why WHY)`; after a reply `(card c2 is still open, if the words answer it: ...)`.
When the question of other notes that asked with it still stands, or the owner said something on one of them that nobody has read yet, there is no command: `(card c2 is still open, for note #14 too: leave it open)`.
Only a card that the note had asked with before these words is named, also when the line is told late.
The card's own line `ANSWERED c2` names the notes that asked with it: `(from note #12: board note say N ... --answer 77)`.

`<title>` is the first 60 characters of the note's text on one line. `--read` is the number of the event the line tells of.

### `board note`, for the lanes

The commands show the owner's words in full, mail addresses too. Every refusal is `board: <detail>` on the error output with exit 1, and a
wrong option exit 2, as with the other commands. The codes are those of `Refused`.

```text
board note list [--all] [--json]
    without --all: everything but closed and withdrawn. The order is that of items[] above. One line each:
    <state> #<id> read <last> [answer <id>] [place <n>] <MM-DD HH:MM of since> [unread] [<lane that wrote last>] [card <id> answered] <title>
    What stands in [ ] is left out when there is none; the brackets are not printed.
    --json: one list of items as above, unmasked, each with lane (the lane that wrote last, or null), answer (below, or null) and
    in each event of thread actor (the owner's login or the lane)
board note show N [--json]
    the line of `list` without the title and card marker, the owner's words, then the thread with number, time, actor, kind, text, link and card of each event,
    the choices on its cards among them, and at the foot "read <last> [answer <id>]". --json: the one item, as in list
board note say N --read EVENT [--answer ID] --state seen|doing|asking|done|kept --lane NAME
              ["one or two plain sentences"] [--link URL --label TEXT] [--card ID] [--title TEXT]
    prints "<state> #<N>, event <id>"
board note split N FILE --read EVENT [--answer ID] --lane NAME
    FILE (or - for the standard input): {"items": ["...", "..."]}, one to 50. Prints "#12 -> #13 #14"
board note stale
    <why> <minutes> min #<id> <title> for each, then "<n> of <m> open notes wait for news from us" and, when there
    are any, "; <k> with a question left open"; exit 1 when n or k > 0, else 0
```

`say`: any of the five states may follow any state but `closed` and `withdrawn`. The text may be left out with `seen` only.
A request to click must name an open card with `--state asking --card ID`. The list marks a choice made since
the latest lane event with `card <id> answered`. For old reminders about a card without a link, the board can
use a single card already named in that thread. It leaves the stored event as it was.
An optional `--title` of up to 18 characters stays with the note until another update supplies a title.
Aim for 12 to 18 Chinese characters. The page uses the first words of the note if there is no title.

`--read` is the number of the newest event the lane has read (`last`, or the number in the log line). Refused with
`changed`, naming the newer events, when any event is newer, unless it is a `first` or the same lane's own. So the owner is
never written over, and a second lane that takes a note over has read that the first one has it.

`--answer` is the number of the owner's newest choice on a card of this note, as `show`, `list` and the log line name it. It is needed only while
none of us has written since that choice: without it, or with an older one, `changed` names the choice and the two numbers to use.

`split`: every new item is a piece of the owner's own words, in the note or in one of the replies, copied as it stands (runs of
white space count as one space): we never put words in the owner's mouth. It is cut out of the text, so its line breaks stay. It may
hold a mail address, as the owner's words may. The new notes are `seen` with `from`, and #12 gets one
event `split` that names them. A new note begins with its words and one `seen` without words from that lane. When nothing of the words is left over, #12 is `closed`. Otherwise it stays as it was (`new`
becomes `seen`), the command prints what is left on the error output, and a lane goes on with it. Left over is each
letter, figure or Chinese character of the words outside the pieces. The number in front of a line (“1.”, “(3)”, no figure behind
it) or its box (`[x]`) alone does not hold the note open: a lane whose piece needs the number, as in “(12) pots”, gives it with the piece.
Replies count, and so do the pieces of an earlier split, so that a note can be split in several steps.

`stale` counts a note with `unread` whose first unread words (or answer on its card) are more than 15 minutes old, `<why>` `unread`,
and a note in `doing` that is not `unread` whose newest event of ours is more than 4 hours old, `<why>` `doing`. Never one in
`asking`, `done` or `kept`; one that is `seen` and read only waits its turn. `<why>` `card` is a note that ended, or
that was answered in words, more than 15 minutes ago, while a card it asked with is still open. It is not named as long as the question of
another note with that card stands, or words of the owner on one of these notes are unread. The line ends with one command for each card to
close. When the words did not answer the question, the lane asks again (`--state asking --card ID`), and the card is needed again.

| code | when |
|---|---|
| `no_note` | there is no note with this number |
| `over` | it is `closed` or `withdrawn`; only a reply of the owner opens it again |
| `bad_read` | `--read` is no event of this note, or `--answer` no answer on a card of it |
| `changed` | somebody else wrote since, or the owner chose on a card of it |
| `bad_lane` | `--lane` is empty or the owner's login |
| `empty` | no text with `doing`, `asking`, `done` or `kept`; a text with nothing in it with any state; a split without items |
| `too_long`, `too_many` | a text over 4000 characters; more than 50 items |
| `bad_text` | the text or the label of the link holds a mail address (the owner would read [mail address]), or a broken character |
| `bad_link` | `--link` without `--label` or the other way round, no https, a mail address in it |
| `bad_card` | `--card` with a state other than `asking`, or a request to click without a card |
| `bad_title` | A blank, broken, multiline or overlong subject, or one containing a mail address or a request to click |
| `no_card`, `card_closed` | no such card; the card is not open |
| `not_his_words` | a piece of `split` does not stand in the owner's words |

Checked in this order: `no_note`, `over`, `bad_read`, `changed`, then the rest.

### Kept where

The tables `notes`, `note_events`, `note_titles` (a subject keyed by the lane event) and `note_requests` (each `request_id` with what was sent and the numbers
it brought, written in the same step) refuse UPDATE and DELETE by trigger; `note_outbox` is like `outbox`.
A test or a browser story makes its notes through `POST /api/note` and `board note` alone, so that it needs no name from the code.

## What a press on the page means

A press counts only for the button and the words it was aimed
at. The page keeps the question in front of the owner in its place. A button that a reading has
moved all the same takes no press for three seconds, one that the owner's own press has
moved for 0.6 seconds (also a row that an answer pushes down under Decided), and words that are new take no answer for three
seconds. After “Ask about this” pressed with a finger the answers rest for one second, and for
0.6 seconds when a phone's keyboard comes or goes or the page is zoomed: both move the page. A
press that does not count is said in a note next to the buttons, which moves
nothing and stands below them if there is room, so that the question stays
readable (next to “Ask about this” it lies on the lines below for up to six seconds); after
that note the next press on the button counts, but new words keep their three
seconds. A saved line leaves only out of sight.

The owner can ask about one part of a question: “Ask about this” beside a heading puts
`About “<heading>”: ` into the one comment box, and the question goes behind it. It is part of
the text: the store and the API know nothing of it, and the lane reads it in the
one log line of the comment. In the box a second part gets a line of its own.
`inBox()` in `app.js` is the one place that says what counts as the owner's words. The
headings it knows are those of that very question and those that the button has put
in the box. All of the page asks it, so such a heading with nothing behind it, or only
the next one, is not sent, kept or carried to another tab, whoever typed it. A line of
the same form that names no heading of this question is the owner's own and is sent. When
the words ask about a part and the answers are on offer, the button that sends them
reads “Ask this first”: no answer has to be chosen for that.

A tap on an answer that had no reply does not take that button away. The words go
out as a comment, with a number of their own and without the answer, and with the
numbers of all taps before them that had no reply. The server's reply names those
that had arrived, and the page says what became of that answer: it counts, it is
saved but another one counts, or it was not saved and the choice is open again. When
another answer counts, the same reply says which, so the page names it without
waiting for a reading. Words that had gone out with one of the taps are not saved a
second time. When the words have no reply either, the next reading decides. Words
with a mail address in them come back masked, so there only the next press decides:
the server has them as they were written. A button that would record the answer again
carries its name (“Try “Agree” again”), and only what was saved is green.

## What a reader returns (`readers/<name>.py`, `read(store, cfg) -> body`)

The body is kept with the time of its reading. A reader that raises an exception leaves the last good body in place.

```text
lanes     lanes[] {name, state working|idle|stuck|asks|resting|finished, doing, since|null}
          doing: one sentence. named true: the name stands in that sentence, so the page does not say it a second time.
          The rest is optional. why: a second sentence · doing_source: the original of doing, asks_source: the screen it
          stopped at; the page shows both under a fold, asks_source to the owner only ·
          his {card, title} | {note, title null} | null: made at each request, never by a reader. The open card, or the
          note that asks, whose lane is this one. Only then does the page say that a session waits for the owner, so such a
          question needs a card with `lane` set to that name
          incomplete true: not every session could be read, and the page says so
directions items[] {id, title, why, state choosing|started|finished|dropped, lane, result, at}
          finished: tried to its end, whatever came out; result says what. Finished and dropped ones stand folded, apart
```

The reader that comes with the board, `readers/lanes.py`, takes names, states and times from Clade's `agent-patrol.py`
and nothing else: what a session said last can hold a key or a private word.
