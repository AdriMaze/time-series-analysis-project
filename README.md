# Time Series Analysis project

M2 D4E, Université Paris Dauphine PSL.

| File | Content |
|---|---|
| `TSA_course_summary.ipynb` | Full course summary: clustering, change-points, HMM, anomaly detection. Maths, code and figures. |
| `.claude/settings.json`, `.claude/hooks/log_chat.py` | Hook that keeps a local log of the conversations with Claude Code |

The lecture PDFs and the project brief stay local and are not versioned (see `.gitignore`).

## Run the notebook

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Then open `TSA_course_summary.ipynb` in VS Code or Jupyter. It runs from top to bottom in under a minute.

## Chat log

After each answer, the hook appends your message and Claude's full text answer to `AI_CHAT_LOG.md`.
Code, commands, tool output and reasoning are left out. Opening a new conversation also catches up on earlier ones.
The log is private: it stays on the author's computer and is not versioned.
