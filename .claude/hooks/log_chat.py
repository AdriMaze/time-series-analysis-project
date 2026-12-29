#!/usr/bin/env python3
"""Append the readable part of Claude Code conversations to AI_CHAT_LOG.md.

Runs as a hook (see .claude/settings.json) and reads the hook's JSON on stdin.
Kept: what the user typed and every text answer from Claude, in full.
Dropped: thinking, tool calls (code, commands), tool results, subagents, system messages.

* Stop / SessionEnd: log the current session.
* SessionStart: also catch up on this project's earlier sessions (e.g. interrupted ones).

Each entry carries an HTML comment with its message id, so nothing is logged twice.
Entries are only ever appended: editing or trimming the log by hand is safe as long as
the id comments of removed entries are kept.
"""
import fcntl
import glob
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG = os.path.join(ROOT, "AI_CHAT_LOG.md")
HEADER = (
    "# AI chat log\n\n"
    "Conversations with Claude Code in this project, recorded automatically by "
    "`.claude/hooks/log_chat.py`. Code, commands and tool output are left out.\n"
)
# Context that the editor or the harness adds around what the user typed.
INJECTED = re.compile(
    r"<(system-reminder|ide_selection|ide_opened_file|ide_diagnostics|local-command-caveat|"
    r"local-command-stdout|local-command-stderr|command-message)\b[^>]*>.*?</\1>",
    re.S,
)


def clean_prompt(text):
    text = INJECTED.sub("", text)
    name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if name:  # slash command
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        text = name.group(1).strip() + " " + (args.group(1).strip() if args else "")
    return text.strip()


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n\n".join(b.get("text", "") for b in content or []
                       if isinstance(b, dict) and b.get("type") == "text")


def entries(transcript):
    """Yield (id, timestamp, speaker, text) for each readable message of a transcript."""
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue  # e.g. a line still being written
            if not isinstance(d, dict) or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            kind, msg, uid = d.get("type"), d.get("message"), d.get("uuid")
            if not uid:
                continue
            if kind == "assistant" and isinstance(msg, dict):
                who, text = "Claude", text_of(msg.get("content")).strip()
            elif kind == "user" and isinstance(msg, dict):
                if (d.get("origin") or {}).get("kind", "human") != "human":
                    continue
                who, text = "User", clean_prompt(text_of(msg.get("content")))
            else:
                continue
            if text:
                yield uid, d.get("timestamp", ""), who, text


def text_key(session, text):
    return "text-" + hashlib.sha1((session + text.strip()).encode()).hexdigest()[:16]


def local_time(stamp):
    try:
        t = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()
    except ValueError:
        t = datetime.now()
    return t.strftime("%Y-%m-%d %H:%M")


def main():
    data = json.load(sys.stdin)
    current = data.get("transcript_path") or ""
    event = data.get("hook_event_name")
    last = (data.get("last_assistant_message") or "").strip() if event == "Stop" else ""

    # The final answer can reach the transcript slightly after the hook starts.
    if last:
        for _ in range(15):
            if os.path.exists(current) and any(w == "Claude" and t == last for _, _, w, t in entries(current)):
                break
            time.sleep(0.2)

    files = [current] if os.path.exists(current) else []
    if event == "SessionStart" and current:
        files = sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(current)), "*.jsonl")), key=os.path.getmtime)

    with open(LOG, "a+", encoding="utf-8") as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        log.seek(0)
        old = log.read()
        seen = set(re.findall(r"^<!-- id:(\S+) -->$", old, re.M))
        sessions = re.findall(r"^<!-- session:(\S+) -->$", old, re.M)
        active = sessions[-1] if sessions else None
        out = [] if old else [HEADER]

        def add(session, uid, stamp, who, text):
            nonlocal active
            if session != active:
                out.append(f"\n---\n\n<!-- session:{session} -->\n## Conversation of {local_time(stamp)}\n")
                active = session
            out.append(f"\n<!-- id:{uid} -->\n### {who} ({local_time(stamp)})\n\n{text}\n")
            seen.add(uid)

        for path in files:
            session, texts = os.path.splitext(os.path.basename(path))[0], set()
            for uid, stamp, who, text in entries(path):
                texts.add(text)
                if uid not in seen and not (who == "Claude" and text_key(session, text) in seen):
                    add(session, uid, stamp, who, text)
            if path == current and last and last not in texts and text_key(session, last) not in seen:
                add(session, text_key(session, last), "", "Claude", last)
        log.write("".join(out))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never disturb the conversation; the message shows with `claude --debug`
        print(f"log_chat: {e!r}", file=sys.stderr)
        sys.exit(1)
