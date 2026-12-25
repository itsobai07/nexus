"""Show a card for every request, so the cancel, replay, Stop and expiry rules can be tested on harmless ones."""
from unittest.mock import patch

def always_ask(case):
    guard=patch('commands.level',return_value='ask')
    guard.start()
    case.addCleanup(guard.stop)
