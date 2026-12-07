# Privacy: what My AI Assistant does with your data

**In short:** your questions go to Google Gemini to get an answer. Everything else stays on your PC.
There is no account, no server of ours, no tracking and no analytics.

## What goes to Google
To answer you, the assistant sends Google Gemini:
- your question (typed or spoken; voice is turned into text by Gemini),
- the text you selected, or the picture of your screen, **only** when you attach it or approve it,
- the content of files, **only** when it reads a file for your question. In private folders, and for files that look personal (passport, bank, contract…, IBAN or BSN numbers), it asks you first.

It uses **your own** Gemini key, so this is between you and Google. On the free tier, Google's terms say Google may use what you send to improve its products, and people at Google may review it. For users in the EU/EEA, the UK and Switzerland, Google says it does not. Check [Google's current terms](https://ai.google.dev/gemini-api/terms), and don't share anything you wouldn't want Google to see.

Web searches and web pages the assistant opens are fetched from those websites, like a normal browser does.

## What stays on your PC
All of it is in `%LOCALAPPDATA%\MyAgent`, for your Windows user only:
- chats (if "Save chats" is on; deleted automatically after the time you choose),
- tasks and reminders, settings and your folder rules,
- the activity log (what the assistant did) and backups of files it changed.

Your Gemini key is kept in **Windows Credential Manager**, locked to your Windows account. It is not stored in a file, not shown in full and not sent anywhere except to Google.

## Removing everything
Uninstall it from Windows Settings > Apps. Choose **Yes** when asked whether to delete your data too:
this deletes the folder above and the saved key.
