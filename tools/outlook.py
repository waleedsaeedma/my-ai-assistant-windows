"""Email drafts in classic Outlook (Office). The assistant can NEVER send email.

save_outlook_draft: makes a new email in Outlook's Drafts folder (with your normal
signature) and opens it, so you can check it and press Send yourself.
There is no send function anywhere in this code, and "send_email" is on the
never-given list in config/safety.json.
Attachments go through the same file guards (protected places are blocked, personal
files are pointed out on the approval card).
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re

from langchain_core.tools import tool

log = logging.getLogger("assistant.outlook")
OL_MAIL_ITEM = 0
OL_FOLDER_DRAFTS = 16


class OutlookProblem(Exception):
    pass


def _outlook():
    """Connect to classic Outlook. If it isn't open, start it with its main window MINIMISED:
    Outlook started without a main window closes itself when the draft window closes."""
    import time

    import win32com.client
    app = win32com.client.Dispatch("Outlook.Application")
    ns = app.GetNamespace("MAPI")
    ns.Logon("", "", False, False)              # your default Outlook profile, no prompts
    if app.Explorers.Count == 0:
        ns.GetDefaultFolder(6).Display()        # 6 = Inbox
        time.sleep(1.5)
        try:
            app.ActiveExplorer().WindowState = 1    # minimised
        except Exception:  # noqa: BLE001
            pass
    try:
        caption = app.ActiveExplorer().Caption or ""
    except Exception:  # noqa: BLE001
        caption = ""
    if "unlicensed" in caption.lower():
        raise OutlookProblem("Office/Outlook is not activated ('Unlicensed Product'), so Outlook can only read "
                             "mail and refuses to create drafts. Reactivating the Office account fixes this.")
    return app


def _to_html(text: str) -> str:
    """Plain text -> simple HTML paragraphs (keeps the user's normal Outlook font)."""
    paras = re.split(r"\n\s*\n", str(text).strip())
    out = []
    for p in paras:
        lines = [html.escape(line) for line in p.splitlines()]
        out.append("<p>" + "<br>".join(lines) + "</p>")
    return "<div>" + "".join(out) + "</div>"


def _save_draft(to: str, subject: str, body: str, cc: str, attachments: list[str]) -> str:
    import pythoncom
    pythoncom.CoInitialize()          # (worker threads keep COM ready; no CoUninitialize while objects live)
    app = _outlook()
    mail = app.CreateItem(OL_MAIL_ITEM)
    mail.To = to or ""
    mail.CC = cc or ""
    mail.Subject = subject or ""
    added = []
    for path in attachments or []:
        p = os.path.normpath(os.path.expandvars(str(path)))
        if os.path.isfile(p):
            mail.Attachments.Add(p)
            added.append(os.path.basename(p))
        else:
            log.warning("Attachment not found: %s", p)
    mail.Display(False)                     # opening it first adds your normal signature
    signature = mail.HTMLBody or ""
    mail.HTMLBody = _to_html(body) + signature
    mail.Save()                             # -> Drafts folder. (Never .Send(): you send it.)
    try:
        mail.GetInspector.Activate()        # bring the draft window to the front
    except Exception:  # noqa: BLE001
        pass
    missing = [a for a in attachments or [] if os.path.basename(os.path.normpath(str(a))) not in added]
    note = f" Attached: {', '.join(added)}." if added else ""
    if missing:
        note += f" NOT found (not attached): {', '.join(missing)}."
    return (f"Draft saved in Outlook's Drafts folder and opened for the user.{note} "
            "It is NOT sent: the user checks it and presses Send themselves.")


@tool
async def save_outlook_draft(to: str, subject: str, body: str, cc: str = "", attachments: list[str] | None = None) -> str:
    """Write an email as a DRAFT in the user's classic Outlook and open it for them.
    You can NEVER send email: the user reviews the draft and presses Send.
    to / cc: email addresses separated by ";" (leave "to" empty if you don't know the address;
    never invent addresses). body: plain text, the user's signature is added automatically.
    attachments: optional full file paths."""
    try:
        return await asyncio.to_thread(_save_draft, to, subject, body, cc, list(attachments or []))
    except OutlookProblem as exc:
        log.warning("Outlook draft not possible: %s", exc)
        return (f"Could not save the draft: {exc} Give the user the full email text (to, subject, body) "
                "in your answer so they can copy it.")
    except Exception as exc:  # noqa: BLE001
        log.exception("Saving the Outlook draft failed")
        return (f"Could not save the draft in Outlook ({type(exc).__name__}). Is classic Outlook installed "
                "and set up? The user can also copy the text from this chat.")


OUTLOOK_TOOLS = [save_outlook_draft]
