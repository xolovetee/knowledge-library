---
name: knowledge-library
description: Turns someone's own call transcripts and social media videos into a private, searchable library with their words on one shelf and their customers' words on another. Use when they want to build a library from their calls, recordings, transcripts or videos, add this week's calls to it, find what they or their customers said about a topic, write from their real words, or check whether a draft matches what they really said.
---

# Knowledge Library

A Claude skill by [xolovetee](https://xolovetee.com/?utm_source=github&utm_medium=readme&utm_campaign=knowledge-library).

You are building one place every AI chat and agent can pull from: what this person really says, and what their customers really say, word for word.

## Before you start

They need at least one of these. If they have neither, say so kindly and stop.

- Recordings or transcripts of their calls
- Videos of themselves talking, on their social media or computer

Run the commands below from this skill's own folder, or use the full path to `scripts/library.py`. Check quietly that you can run Python 3.9 or newer and read their files. If you can't, use `one-page-version.md` instead.

## The four rules

1. **Exact words.** Never clean up, shorten, summarize or fix a transcript in the library. If a word looks misheard, tell them which moment to listen to.
2. **Their library, their place.** Keep it where they tell you. Read `references/handling-the-calls.md` before the first call goes in.
3. **Customers' words stay labeled.** Always show which words came from a customer, so they never pass for the owner's. How to use them is the owner's choice. Ask once during setup, save the answer in `my-sources.md`, and follow it.
4. **Ask who is who.** If you aren't sure which speaker is the owner, ask. One wrong guess puts a customer's words in the owner's mouth.

## Set it up (once)

Ask these, all together:

1. What name do you use on calls? Any other names, like a phone or a business name?
2. Which tool records or transcribes your calls?
3. Which social accounts have videos of you talking?
4. What kinds of calls do you have? For example: sales call, client call, group call.
5. Where should the library live? Suggest `my-library` in their Documents folder.
6. How do you want to use your customers' words when I write for you: quote them with names, quote them without names, or use them for ideas only?

Then run:

```
python3 scripts/library.py init ~/Documents/my-library --me "Their Name" --also "Other Name"
```

Create `my-sources.md` inside the library with their answers to 2, 3, 4 and 6, so nobody asks again.

## Add calls and videos

1. **Get the transcripts.** `references/getting-transcripts.md` covers note takers, call recorders, recordings with no transcript, and social videos.
2. **See who is talking.** `python3 scripts/library.py speakers FILE`. Read the names back to them if any of them is unclear.
3. **Add it.** Use the date the call happened, never today's date. If you can't tell the date, ask.

```
python3 scripts/library.py add LIBRARY FILE --date 2027-01-05 --kind "sales call" --title "Pricing call"
```

- Speaker names wrong or missing: `--is "Speaker 1=Their Name" --is "Speaker 2=Guest"`
- Only the owner talks, like a social video: `--solo`. Read the transcript first. If a second person talks and the file has no names, don't add it. Ask who said what, and put names in a copy of the file.
- It asks if something is a person: look at that line. For a person, add `--is "Name=Name"`. For words the owner said, like "Rule One:", add `--not-a-name "Rule One"`.

After each add, read the first few lines on both shelves and make sure the right person is on each one. If a call went in wrong, take it out with `remove LIBRARY ID --yes` and add it again. Tell the owner first, because `remove` also clears the backups.

Start with three to five calls and show them a search. Then draft `my-voice.md` from the owner's shelf, let them correct it, and add the rest.

The tool saves a backup, rebuilds both shelves, and counts every word it read against what it saved. If it says STOPPED, nothing on the shelves was changed. Fix what it names. Don't edit the shelves by hand, because the next build replaces them.

## Use it

**Find something.** `python3 scripts/library.py search LIBRARY raising prices`. One or two words work best. It finds passages with all of the words, so try "price" if "raising prices" finds nothing. It lists the owner's words and the customers' words separately. Open the moment, with both sides, using its ID:

```
python3 scripts/library.py show LIBRARY 2027-01-05-pricing-call#0012
```

**Write from it.**

1. Search their customers' words to learn how people describe the problem.
2. Search the owner's words for what they say about it, including stories and exact phrases.
3. Write. The problem comes from the customers, used the way the owner chose in setup. The answer comes from the owner.
4. Read `my-voice.md` last and adjust the sound.
5. Check it.

**Check a draft: "did I really say this?"** `python3 scripts/library.py check LIBRARY draft.md`

| Result | What to do |
|---|---|
| SAID | These are their exact words. Open the ID to be sure they mean the same thing in context. |
| CLOSE | Open the ID and compare. A changed number or a missing "not" still shows as CLOSE. |
| NOT FOUND | It isn't in the library. It may still be true. Ask them before it goes out as something they said. |
| CUSTOMER'S WORDS | A customer said it. Follow the owner's choice from setup, and make sure it doesn't read as the owner's own words. The check only catches wording close to theirs, so read for a customer's story in new words yourself. |
| OUTDATED | They said it, and it has changed since. Use what is true now. |

SAID means they said it. It doesn't mean it's correct, so still check facts, prices and dates.

**Mark something outdated**, like an old price: `python3 scripts/library.py label LIBRARY ID outdated --note "now 750 dollars"`. Searches hide it from then on. Use `unsure` for a claim nobody has confirmed, and `clear` to undo either one.

## Keep it fresh

Once a week, or whenever they ask:

```
python3 scripts/library.py pending LIBRARY FOLDER_WITH_TRANSCRIPTS
```

It lists every transcript that isn't in the library yet. Add each one, then tell them in one or two lines what went in and what you skipped. If their AI can run on a schedule, offer to set this up and wait for a yes.

## In the regular Claude app

Everything works the same, except files may not carry over to a new chat. So every time you add or change something:

1. Zip the whole library folder and give it to them as a download. Tell them to save it over the last one.
2. Next time, they add that zip to the chat first. Unzip it and use it. Never start a new library because you can't see the old one. Ask for the zip.

The library folder in "Set it up" is a folder in this chat, not their Documents. Claude Code is the easier home if they want every agent to read it.

## Connect other chats and agents

Give them this to paste into any AI that can read the folder:

> Before you write anything for me, search my knowledge library at [folder]. Use the search in scripts/library.py. My words are in my-words, and my customers' words are in their-words. For my customers' words, follow my choice in my-sources.md. Check the draft before you show it to me.
