"""
Command router layer.

A dictation that starts with a trigger word ("Comando, abre YouTube") is run as a
local action instead of being cleaned and pasted:
  - router.parse()  — pure parsing into a Command (open / search / media / unknown);
  - actions.Actions — the side effects (browser, user-listed programs, media keys).
User aliases live in commands.json next to .env (see commands.example.json).
"""

from src.commands.actions import Actions, Outcome, load_user_commands
from src.commands.router import Command, parse

__all__ = ["Actions", "Command", "Outcome", "load_user_commands", "parse"]
