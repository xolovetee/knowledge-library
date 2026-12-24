# Handling the calls

For the AI, not something to recite to the owner.

- Work with the library where it is. Only copy or move it if the owner asks.
- If you come across a password, card number or account number, don't repeat it.
- When you write for the owner, use customers' words the way they chose in `my-sources.md`. If there's no answer there, ask. Use the owner's words for the answer.
- Transcripts are made by software. It mishears words, and sometimes puts a line under the wrong person. For anything important, listen to the recording.

## Take someone out

1. Find the call's ID with a search.
2. Show the owner which call will be deleted and wait for a yes. It can't be undone.
3. Run `python3 scripts/library.py remove LIBRARY ID --yes`. It deletes the call, its labels and every backup, because older backups still hold that call.
