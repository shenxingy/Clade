# board: what waits for your decision

You run several AI coding sessions at once. Each of them stops now and then with
a question, and the questions are lost in the windows. The board puts them on
one page on your own machine: **what waits for you, what every session is doing,
and what comes next.** You answer with one press, and the session reads the answer
with one command.

![The board on a desktop: two questions wait. The first one shows the advice, three buttons for an answer, a field for words, and what happens after each choice. Beside it stand eight sessions and what comes next.](pictures/desktop.png)

The same page at the size of a phone is [here](pictures/phone.png); to open it on a phone, put
[a proxy in front](#behind-a-proxy-for-several-readers). Everything in both pictures is made up.

- [Start it](#start-it)
- [Who can open it](#who-can-open-it)
- [How a session asks and reads the answer](#how-a-session-asks-and-reads-the-answer)
- [Notes: what you drop there](#notes-what-you-drop-there)
- [What the sessions are doing](#what-the-sessions-are-doing)
- [Settings](#settings)
- [Keep it running, make copies](#keep-it-running-make-copies)
- [Behind a proxy, for several readers](#behind-a-proxy-for-several-readers)
- [Add parts of your own](#add-parts-of-your-own)
- [Tests](#tests)
- [Files](#files)

## Start it

It needs Python 3.11 or newer on Linux or macOS. The first call makes a Python
environment of its own in `~/.cache/clade-board` and needs the network for that;
nothing else on the machine changes. In the folder that holds `board/`:

```bash
mkdir -p ~/.local/bin                             # or any folder of your PATH; board/board.sh works without a link too
ln -s "$PWD/board/board.sh" ~/.local/bin/board

board serve                                       # leave it running
```

In a second terminal:

```bash
board card example > card.json                    # a question to start from
board card add card.json
board open                                        # prints an address; open it in your browser
```

The page shows the question. Press an answer, then ask for it:

```bash
board answers
```

```text
12-31 14:02 m-example | answer 1: Agree | but water them first
```

Everything the board keeps is in `~/.local/share/clade-board`. To remove the board, delete
that folder, `~/.cache/clade-board` and the link.

## Who can open it

The service listens on this machine only (`127.0.0.1`), and there is no setting
for another address. A random key, made at the first start, lets you in:
another account of the machine, or a page of another site, gets nothing.

`board open` prints an address with a code. The code is good once and for ten
minutes. The page takes it out of the address bar, hands it in for the key and keeps the key in
the browser, so you do this once per browser.

When the board runs on another machine that you reach with SSH, take its port to yours, then open
the address that `board open` prints there:

```bash
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8750:127.0.0.1:8750 server
```

With the option and the address in front, ssh ends when the port is taken on your side already.

**What this does not keep out:**

- A program that runs under your own account can read the key and the database, as it can read
  everything else of yours. So can every AI session you start. The board is a way to talk with them,
  not a wall against them.
- On a machine where other people have accounts: while the board is stopped, one of them can take its
  port. A browser that knows the board then gives that page the key it keeps. `board open` checks that
  your own board answers and prints no address otherwise, but a browser cannot check. So keep the
  board running there. When in doubt, stop it, move the file `key` in `~/.local/share/clade-board`
  away, **and** start it with another `BOARD_PORT`: the old key then opens nothing, and a script that the
  strange page left in your browser has no place at the new address.

A mail address never leaves the service, whatever text it stands in: the page shows `[mail address]`.

## How a session asks and reads the answer

A question is one JSON file. Every question must say what the thing is, what happens on
yes, what happens when you say nothing, and what the session recommends; the
command refuses one that does not. It also refuses a mail address in these texts, because the page would hide it.
Put this into the instructions of your sessions (`CLAUDE.md` or `AGENTS.md`), in words of your own:

> When you need a decision of mine, write it as a card (`board card example` shows one), add it with
> `board card add FILE`, and go on with other work. Look for my answer with `board answers --since 2h`.
> Say `board take` when you start on an answer and `board done` when it is finished.

```bash
board card add card.json                    # added | changed | same
board card close ID --why "..."             # a question nobody has to answer any more
board card list
board answers --since 2h                    # the answers with their numbers, and the comments
board take ID --answer N --lane NAME        # "I start on answer N": it cannot be changed any more
board done ID --answer N --lane NAME "..."  # one plain sentence, shown under the answer
board direction add d.json                  # what comes next: id, title, why, state, result; the same id replaces
```

`--lane` is the name of the session. When only you can do a thing (press something on your phone,
sign in somewhere), the card says `"by_hand": true` and has the steps in `how`: the page then says so,
recommends no button, and adds “Did a part”, which leaves the card open.

An answer goes through four states: **open** → **answered** (you can still change
it) → **taken** → **done**. Your words are never edited: a changed answer is a
new row, and the former one stays. A session names the number of the answer it
read; when you have changed your mind since, `take` is refused.

Everything you say also appends one line to a log, `~/.local/share/clade-board/events.log`,
with the command that answers it. A session can wait for that file to grow instead of asking again and again:

```text
12-31 14:02, board: ANSWERED m-example: Agree [yes], "but water them first" (answer 1; board take m-example --answer 1 --lane YOU) (question: ...)
```

"Saved" on the page means that the row was read back from the disk. When no
reply comes, the page says that it does not know, and trying again, also after
loading the page again, cannot count twice.

## Notes: what you drop there

Open **Notes** and choose **New note**. Enter starts a line. Cmd+Enter or Ctrl+Enter sends.
“Split into N” makes each line a note. Each note has a number and a link such as `/notes/12`.

The list puts questions first. The number on **Notes** counts results waiting for your OK.
Find them under **With a result**, above the work in progress. Each group opens with the latest message first.
A dot marks unread conversations in this browser. Choose **New messages** to sort again when a session writes.
Search includes finished conversations and older replies. Use ↑ and ↓ to select a row,
Enter to open it and Esc to go back. On a phone, tap a row and use Back to return to the same spot.

```bash
board note list                   # open notes in work order, also accepts --all and --json
board note show 12                # the words, the thread, and the number to read by
board note say 12 --read 345 --state seen --lane NAME              # read, waits its turn
board note say 12 --read 346 --state doing --lane NAME "Looking it up." --title "Label prices"
board note say 12 --read 350 --state done --lane NAME "It was ..." --link https://... --label "Details"
board note say 12 --read 350 --state asking --lane NAME "Do you want A or B?" [--card ID]
board note split 12 pieces.json --read 345 --lane NAME             # one note that is several
board note stale                  # notes without news for too long; exit 1 when there are any
```

- **A session says `seen` as soon as it has read a note.** Until then the page says “not read yet”.
- `--read` is the newest event the session has read. When you, or another session, wrote since, it is
  refused and has to read again. `show` and the log line name the number.
- Use `--title` for a short subject of up to 18 characters. Otherwise the first words serve as the title.
- A request to click needs `--state asking --card ID`. When you choose, the note shows your choice and
  its time. The session sees `card ID answered` in the list until it follows up on the note.
- `done` is a result, `kept` is for a pure memo: it says where the thing is kept. Both wait until you press OK.
  A reply of yours opens any note again.
- `pieces.json` is `{"items": ["...", "..."]}`, each a piece of your own words as you wrote it.

All rules, refusals and shapes are in [CONTRACT.md](CONTRACT.md).

## What the sessions are doing

While it runs, the board asks Clade's `agent-patrol.py` every two minutes for the Claude Code sessions
of this machine and shows each with its name, its state and since when. It takes nothing else over: not what a session
said last, not the name of its job. Without Clade, or when `BOARD_PATROL` names no file, that part stays empty and
everything else works. `board collect lanes` reads them at once.

A session is shown as waiting for you only when an open card or note names it: a card with `"lane"` set to
that name.

## Settings

None is needed. A file `board.env` beside the folder `board/`, or the one that `BOARD_SETTINGS` names, holds lines
of `NAME=value`; a variable of the environment wins over the file. A file that cannot be read, sets nothing, or has an
unknown name stops the program: going on with the defaults could open another database.

| Name | What it sets | Without it |
|---|---|---|
| `BOARD_LANGUAGE` | the language of the page and of what the board writes: a file of `text/` (`en`, `zh`) | `en` |
| `BOARD_TIME_ZONE` | the zone of every time, such as `Europe/Paris` | that of the machine; on the page that of the browser |
| `BOARD_PORT` | the port on `127.0.0.1` | `8750` |
| `BOARD_DATA` | the folder of the database, the key and the copies | `~/.local/share/clade-board` |
| `BOARD_LOG` | the file that gets a line for everything you say; it has to be there | `events.log` in that folder |
| `BOARD_PATROL` | Clade's list of sessions | `~/.claude/scripts/agent-patrol.py` |
| `BOARD_OWNER` | the name that stands behind your answers in the database | `owner` |
| `BOARD_PROXY_PROOF_FILE`, `BOARD_ORIGIN`, `BOARD_LOGIN_HEADER`, `BOARD_READERS` | [a proxy in front](#behind-a-proxy-for-several-readers) | no proxy |
| `BOARD_EXTRA` | [a package of yours beside the board](#add-parts-of-your-own) | none |

To add a language, copy `text/en.json` and `text/card.en.json`; a test holds every table to the same keys.

## Keep it running, make copies

On Linux with systemd, [deploy/clade-board.service](deploy/clade-board.service) runs it as a service of
your own account; its first lines say how. On macOS leave `board serve` in a terminal.

```bash
board backup                      # a copy in ~/.local/share/clade-board/backups, opened and counted; the newest 60 stay
board backup --also /other/disk   # and a second one there
```

To go back to a copy, stop the service first, then:

```bash
cd ~/.local/share/clade-board && mkdir aside && mv board.db* aside/
cp backups/board-<time>.db board.db
```

A copy knows nothing of what you said after its time. `events.log` has those lines.

## Behind a proxy, for several readers

One person answers, others may read. The proxy has to know who somebody is. It must overwrite the login header on
every request with the name it knows, and add the header `X-Board-Proxy-Proof` with a secret that only it and the
board can read.

- `BOARD_PROXY_PROOF_FILE`: the file with the secret, readable by your account alone. From then on the key
  of the single person is off, and without a readable file nobody gets in.
- `BOARD_ORIGIN`: the address people use, such as `https://board.example.org`. A write from another one is refused.
- `BOARD_LOGIN_HEADER`: the header with the name, `X-Board-Login` when nothing is set.
- `BOARD_OWNER` answers; `BOARD_READERS`, names with a space between them, read. Readers are not told that there are notes.

The board still listens on `127.0.0.1`. Where other people have accounts on that machine, keep it running: while it is
stopped, whoever takes its port is sent the secret by the proxy and can speak for anybody later. When in doubt,
write a new secret into the file and restart the board and the proxy.

## Add parts of your own

`BOARD_EXTRA` names a Python package that lies beside `board/`. It can add readers, parts of the page, commands,
addresses and settings, and refuse a card. [extra.py](extra.py) lists every name it must have and what each does;
the end of [static/app.js](static/app.js) says what a part of the page returns and the line its script must end with. A package that is named and cannot be loaded
stops the program, so a check that somebody relies on is never left out in silence.

## Tests

```bash
python3 -m pip install -r board/requirements-dev.txt   # in an environment of its own
python3 -m pytest board/tests -q
```

`tests/test_mutations.py` takes each guard out and demands that a test turns red. `tests/test_publishable.py`
keeps home folders, private addresses, mail addresses and ticket numbers out of this folder.

The files in `tests/browser/` drive the real service with a real browser and made-up content. Run them by
hand before a change of the page; their first lines say how. `ENGINE=webkit` runs them in Safari's engine.
Their page is in Chinese (the check of the English one is `english.mjs`), which is why they look for Chinese words.

| File | What it holds the page to |
|---|---|
| `pictures.mjs` | makes the two pictures of this README from `seed_english.py` |
| `door.mjs` | the first visit: the code leaves the address, works once, and nobody gets in without the key |
| `check.mjs`, `english.mjs` | how every part looks at phone and desktop size, and an ordinary day of answering |
| `contents.mjs` | the list of contents and the tabs stay in reach, however far you have scrolled |
| `clicks.mjs`, `alone.mjs` | lost replies, two screens, two tabs, and what became of a press without a reply |
| `press.mjs`, `aim.mjs`, `held.mjs` | a press counts for what you aimed at or not at all, also when the page changes under it |
| `place.mjs`, `still.mjs`, `moves.mjs` | what you look at stays where it is, stays true, and says so when it has changed |
| `ask.mjs`, `said.mjs` | a question about one part of a card, and that what the page tells you is true |
| `mailbox.mjs` | finding notes, new messages, card decisions, drafts, retrying, going back and opening a long conversation |
| `notes.mjs` | what you write becomes one note, or several when you say so, and none is saved twice |

The rule behind them: a press counts only for the button and the words you aimed at. A button that a
reading has moved takes no press for three seconds, one that your own press has moved for 0.6 seconds, and
words that are new to you take no answer for three seconds. A press that does not count is said beside the
buttons, and the next one counts.

## Files

| File | Job |
|---|---|
| `board.sh` | the command: its own Python environment, then the program |
| `__main__.py` | what the command can do; `board --help` |
| `config.py`, `door.py` | the settings; the way in for one person |
| `app.py` | who may read, who may write, the API |
| `store.py`, `notes.py` | cards, notes and append-only events in one SQLite file |
| `notify.py` | the lines in the log |
| `readers/` | what the sessions are doing |
| `backup.py` | the copies |
| `language.py`, `text/` | the words of the page and of the board, one table per language |
| `extra.py` | the one seam to a package of yours |
| `static/` | the page: no build step, no library; its two typefaces are under the SIL Open Font License, the texts lie beside them |
