# Getting the transcripts

The library reads `.vtt`, `.srt`, `.txt`, `.md` and `.json` files. Most note takers and call recorders can export at least one of these.

## Calls that already have a transcript

Try these in order:

1. **A connection.** If you're already connected to their tool, get the full transcript from it. A summary or "key points" isn't a transcript. Save the exact words with the speaker names and times.
2. **An export.** Ask them to export from their tool and drop the files in one folder. If they don't know where the button is, look up that tool's current help page. Don't guess at menu names, because they change.
3. **Copy and paste.** If the tool only shows the transcript on screen, they can copy it into a plain text file.

Choose the version with speaker names whenever there's a choice. Word files and PDFs need to be saved as plain text first.

If a transcript is cut short, leave it out and tell them.

## Recordings with no transcript

Transcribe first. Use whichever they already have:

- The transcription built into the tool that made the recording
- A transcription app on their computer or phone
- A free local tool, like Whisper, if you can run it. Ask before you install anything.

Say which one you used, and offer to spot check two minutes of the result against the recording. If the transcription doesn't separate speakers, ask the owner to say who's talking. Never guess from the topic.

## Social media videos

These are for the videos where the owner is the one talking.

1. Check their computer and cloud storage for the original files first. That's the best quality, with nothing to download.
2. If they don't have the originals, use the platform's own option to save your video or download your data.
3. If the platform doesn't allow it, or blocks you, stop. They can save the videos themselves. Never work around a block.

Transcribe each one, use the date it was posted, and add it with `--kind video --solo`. Don't use `--solo` if anyone else speaks, including in a clip playing in the background.

Leave out clips cut from calls that are already in the library, so the same words don't show up twice.

## Layouts the reader understands

```
Speaker Name: Hello there.               a name before the words
[00:01:05] Speaker Name: Hello there.    a time, then a name
Speaker Name  1:05                       a name and time, with the words underneath
Hello there.
```

Subtitle files and JSON exports with speaker and text fields work too. For anything else, change the layout to one of these. Move the words, but never change them.
