"""Whole conversations. What a short reply means depends on the action before it, so every line is checked in order.
Set NYX_WRITE_PHRASES=1 to record, then review every changed line."""
import os,unittest
from pathlib import Path
from world import World

TABLE=Path(__file__).with_name('talks.tsv')

def talks(text):
    """Blank lines separate conversations. Each line is the sentence, the kind of result and its details."""
    for block in text.split('\n\n'):
        lines=[(line.split('\t')+['',''])[:3] for line in block.splitlines() if line.strip() and not line.startswith('#')]
        if lines:yield lines

class Talks(unittest.TestCase):
    def setUp(self):
        self.pc=World()
        self.addCleanup(self.pc.close)

    def start(self):
        pc=self.pc.reset()
        for name in ('rsatool','school'):(pc.home/'Desktop'/name).mkdir()
        for name in ('my cv.docx','math notes.pdf'):(pc.home/'Documents'/name).write_text('x')
        return pc

    def test_every_conversation_goes_as_recorded(self):
        text=TABLE.read_text(encoding='utf8')
        if os.environ.get('NYX_WRITE_PHRASES'):
            out=[]
            for block in text.split('\n\n'):
                pc=self.start()
                out.append('\n'.join(line if line.startswith('#') or not line.strip() else '\t'.join([line.split('\t')[0],*pc.outcome(line.split('\t')[0],True)]) for line in block.splitlines()))
            TABLE.write_text('\n\n'.join(out)+'\n',encoding='utf8',newline='\n')
            return
        wrong=[]
        for talk in talks(text):
            pc=self.start()
            for said,kind,details in talk:
                got=pc.outcome(said,True)
                if got!=(kind,details):
                    wrong.append(' > '.join(line[0] for line in talk)+f'\n  {said!r}\n    recorded {kind} / {details}\n    now      {got[0]} / {got[1]}')
                    break
        self.assertFalse(wrong,f'\n{len(wrong)} changed:\n'+'\n'.join(wrong[:30]))
