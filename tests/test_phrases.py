"""Whole sentences and what NYX does with them. Set NYX_WRITE_PHRASES=1 to record, then review every changed row."""
import os,unittest
from pathlib import Path
from world import World

TABLE=Path(__file__).with_name('phrases.tsv')

def rows():
    for line in TABLE.read_text(encoding='utf8').splitlines():
        if line and not line.startswith('#'):yield (line.split('\t')+['','',''])[:4]

class Phrases(unittest.TestCase):
    def test_every_sentence_has_its_recorded_result(self):
        pc=World()
        self.addCleanup(pc.close)
        if os.environ.get('NYX_WRITE_PHRASES'):
            out=[]
            for line in TABLE.read_text(encoding='utf8').splitlines():
                if not line or line.startswith('#'):out.append(line);continue
                text,_,_,note=(line.split('\t')+['','',''])[:4]
                out.append('\t'.join([text,*pc.outcome(text),*([note] if note else [])]))
            TABLE.write_text('\n'.join(out)+'\n',encoding='utf8',newline='\n')
            return
        wrong=[]
        for text,result,details,_ in rows():
            got=pc.outcome(text)
            if got!=(result,details):wrong.append(f'{text!r}\n    recorded {result} / {details}\n    now      {got[0]} / {got[1]}')
        self.assertFalse(wrong,f'\n{len(wrong)} changed:\n'+'\n'.join(wrong[:40]))
