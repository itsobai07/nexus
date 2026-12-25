"""Files for Word, Excel and PowerPoint. Nothing is opened."""
import io,tempfile,unittest,zipfile
from pathlib import Path
import office

class Office(unittest.TestCase):
    def back(self,kind,text):
        data,said=office.make(kind,text)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/('x'+kind);p.write_bytes(data);return office.read(p),said
    def test_word_keeps_every_word_and_its_shape(self):
        text,said=self.back('.docx','size: 14\n# Robots & <co>\nA **strong** arm.\n- one\n2. two\n| A | B |\n|---|---|\n| 1 | \u0645\u0631\u062d\u0628\u0627 |\n')
        self.assertEqual(text.split('\n'),['Robots & <co>','A strong arm.','one','2. two','A','B','1','\u0645\u0631\u062d\u0628\u0627']);self.assertIn('words',said)
        with zipfile.ZipFile(io.BytesIO(office.make('.docx','size: 14\nx')[0])) as z:self.assertIn('w:val="28"',z.read('word/styles.xml').decode())
    def test_the_table_of_the_live_test_is_put_right_and_adds_up(self):
        items=[('MG996R servo',4,8.5),('PCA9685 driver',1,6),('ESP32 board',1,9),('12V 5A power supply',1,14),('608 bearings',12,1.2),('PLA filament 1kg',1,22),('M3 screws kit',1,7.5),('Jumper wires',1,3)]
        wrong='Item\tQty\tPrice\tCost\n'+'\n'.join(f'{n}\t{q}\t{p}\t=ROUND(B{i}*C{i},2)' for i,(n,q,p) in enumerate(items,1))+'\nTOTAL\t\t\t=SUM(D1:D8)'
        # Every formula was one row too high. That is put right, and the total is the real one.
        text,said=self.back('.xlsx',wrong);self.assertIn('D10 is 109.90',said);self.assertIn('D2: 34 (=ROUND(B2*C2,2))',text);self.assertIn('=SUM(D2:D9)',text)
        with self.assertRaisesRegex(ValueError,'Your rows are: 1 Item'):office.make('.xlsx','Item\tQty\tCost\nServo\t4\t=B1*2\nArm\t2\t=B1*3')
        self.assertIn('C5 is 30',self.back('.xlsx','My costs\n\nItem\tQty\tCost\nServo\t3\t=B4*10\nTotal\t\t=SUM(C4:C4)')[1])
        text,said=self.back('.xlsx','Item\tQty\tPrice\tCost\n'+'\n'.join(f'{n}\t{q}\t\u20ac{p}\t=ROUND(B{{r}}*C{{r}},2)' for n,q,p in items)+'\nTOTAL\t\t\t=SUM(D2:D9)')
        self.assertIn('D10 is 109.90',said);self.assertIn('A2: MG996R servo  B2: 4  C2: 8.5  D2: 34',text);self.assertIn('(=SUM(D2:D9))',text)
    def test_formulas_that_can_not_work_are_named(self):
        for table,why in (('A\tB\n1\t=SUM(B1:B9)','adds itself'),('A\tB\nx\t=A2*2','stands "x"'),('A\tB\n1\t=B2+1','uses itself'),('A\n5\n6','only one cell')):
            with self.subTest(table),self.assertRaisesRegex(ValueError,why):office.make('.xlsx',table)
        # What NEXUS does not know, Excel works out itself. Nothing dangerous is ever run.
        for f in ('=VLOOKUP(A2,A2:A3,1)','=IF(A2>3,1,0)','=__import__("os")','=9^9^9^9'):self.assertNotIn(' is ',office.make('.xlsx','A\tB\n1\t2\n2\t'+f)[1])
    def test_other_ways_to_write_a_table(self):
        for t in ('A,B\n1,2','A;B\n1;2','| A | B |\n|---|---|\n| 1 | 2 |'):self.assertIn('B2: 2',self.back('.xlsx',t)[0],t)
        self.assertIn('B2: 1200.5',self.back('.xlsx','A\tB\nx\t$1,200.50')[0]);self.assertIn('B2: 0.19',self.back('.xlsx','A\tB\nx\t19%')[0]);self.assertIn('B2: 0044',self.back('.xlsx','A\tB\nx\t0044')[0])
    def test_a_table_he_fills_in_later(self):
        # The live test of 25 December: sixteen tries were refused, because empty rows are nothing wrong.
        text,said=self.back('.xlsx','## Cost tracker\n\nItem\tCategory\tQty\tPrice\tCost\n'+'\t\t\t\t=C{r}*D{r}\n'*9+'Total\t\t\t\t=SUM(E4:E12)')
        self.assertIn('E13 is 0',said);self.assertIn('A1: Cost tracker',text);self.assertIn('E4: 0 (=C4*D4)',text)
    def test_drop_downs_charts_and_sheets(self):
        body='Item\tKind\tCost\t\tKind\tTotal\nServo\tParts\t8.5\t\tParts\t=SUMIF(B2:B3,E2,C2:C3)\nBus\tTravel\t3\t\tTravel\t=SUMIF(B2:B3,E3,C2:C3)\ndropdown: B2:B40 = Parts, Travel, Other\nchart: pie Costs by kind, E2:E3, F2:F3\nchart: column | Each | A2:A3 | C2:C3\nsheet: Summary\nWhat\tValue\nAll\t=SUM(Sheet1!C2:C3)'
        data,said=office.make('.xlsx',body);self.assertIn('1 drop downs, 2 charts',said);self.assertIn('Summary: 2 rows',said)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIn('<formula1>"Parts,Travel,Other"</formula1>',z.read('xl/worksheets/sheet1.xml').decode());self.assertIn("'Sheet1'!$F$2:$F$3",z.read('xl/charts/chart1.xml').decode())
            named=set(z.namelist());kinds=z.read('[Content_Types].xml').decode()
            for n in named-{'[Content_Types].xml'}:self.assertTrue(n.endswith('.rels') or 'PartName="/'+n+'"' in kinds,n)
        for bad,why in (('A\n1\nchart: cake A1:A2','do not understand'),('A\tB\n1\t=Other!B2','none with that name'),('sheet: X\nA\n1\nsheet: x\nB\n2','Two sheets')):
            with self.assertRaisesRegex(ValueError,why):office.make('.xlsx',bad)
    def test_what_excel_would_show_as_an_error_is_refused(self):
        body='Item\tKind\tCost\nServo\tParts\t8\nBus\tTravel\t3\n'
        for more,why in (('Sum\t\t=SUMIF(Categories,B2,Amounts)','name "Categories"'),('Sum\t\t=SUMIF(B2:B3,D9,C2:C3)','looks for what stands in D9'),('chart: pie X, D2:D3, C2:C3','nothing stands there'),('chart: pie X, A1:A3, C1:C3','stands "Cost"')):
            with self.subTest(more),self.assertRaisesRegex(ValueError,why):office.make('.xlsx',body+more)
        self.assertIn('C4 is 8',office.make('.xlsx',body+'Total\t\t=SUMIF(B2:B3,B2,C2:C3)')[1])
        for fine in ('=IF(C2>5,"Big one","Small")','=TODAY()','=SUMIFS(C2:C3,B2:B3,"Parts")','=ROUND(PI()*C2,2)','=IF(TRUE,C2,C3)'):office.make('.xlsx',body+'Total\t\t'+fine)
    def test_everything_above_needs_no_counting(self):
        text,_=self.back('.xlsx','Item\tCost\nServos\t34\nESP32\t9\nSupply\t14\nShipping\t=0.1*SUM([Cost above])\ntotal: Cost');self.assertIn('62.7',text);self.assertIn('SUM(B2:B4)',text)
    def test_many_cells_in_one_order(self):
        from types import SimpleNamespace as N
        from unittest.mock import patch
        import hands
        said=[]
        with patch.object(hands,'find',lambda app:dict(name='EXCEL',title='x')),patch.object(office,'ask',lambda n,op,v:said.append(v) or dict(said='Set.')):hands.change(N(stopped=lambda:False),'Excel','cell: B2 = 5\nC2 = =B2*2; cell: D2 = ');self.assertEqual([s.strip() for s in said],['B2 = 5','C2 = =B2*2','D2 ='])
    def test_an_empty_table_to_fill_in(self):
        data,said=office.make('.xlsx','Date\tExercise\tWeight\nempty: 30\nchart: line Weight by Date')
        with zipfile.ZipFile(io.BytesIO(data)) as z:self.assertTrue(any('charts/chart' in n for n in z.namelist()));self.assertIn('$C$2:$C$31',''.join(z.read(n).decode() for n in z.namelist() if 'charts/chart' in n))
    def test_he_names_columns_and_nexus_finds_the_cells(self):
        text,said=self.back('.xlsx','## Costs\nPick a category.\n\nItem\tCategory\tQty\tPrice\tCost\nServo\tParts\t4\t€8.50\t=[Qty]*[Price]\nBus\tTravel\t2\t€3\t=[Qty]*[Price]\nESP32\tParts\t1\t€9\t=[qty]*[price]\nempty: 5\ntotal: Cost\ndropdown: Category = Parts, Travel, Other\nchart: pie Cost by Category\nchart: column count by Category, How many\nsheet: Summary\nWhat\tValue\nAll\t=SUM([Sheet1.Cost])')
        self.assertIn('E13 is 49',said);self.assertIn('2 charts',said);self.assertIn('E5: 34 (=C5*D5)',text);self.assertIn('E12: 0 (=C12*D12)',text);self.assertIn('G5: Parts  H5: 43 (=SUMIF($B$5:$B$12,G5,$E$5:$E$12))',text);self.assertIn('K5: 2 (=COUNTIF($B$5:$B$12,J5))',text);self.assertIn("(=SUM('Sheet1'!$E$5:$E$12))",text)
    def test_names_that_stand_once_go_straight_into_the_chart(self):
        data,said=office.make('.xlsx','Month\tIncome\tSpent\tLeft\nJan\t900\t400\t=[Income]-[Spent]\nFeb\t900\t700\t=[Income]-[Spent]\nTotal\t=SUM([Income])\t=SUM([Spent])\t=SUM([Left])\nchart: line Left by Month, What is left');self.assertIn('D4 is 700',said)
        with zipfile.ZipFile(io.BytesIO(data)) as z:self.assertIn("'Sheet1'!$D$2:$D$3",z.read('xl/charts/chart1.xml').decode())
        for bad,why in (('Item\tCost\nA\t1\ntotal: Price','no column "Price". The columns are: Item, Cost'),('Item\tCost\nA\t=[Qty]*2','no column "Qty"'),('Item\tCost\nchart: pie Cost by Item','nothing in Item yet')):
            with self.assertRaisesRegex(ValueError,why):office.make('.xlsx',bad)
    def test_every_slide_has_text(self):
        text,said=self.back('.pptx','# My Robot\nBuilt on an ESP32\n# What it does\n- Moves\n- Grips\n# The build\n- 5 servos')
        self.assertEqual(text.split('\n'),['Slide 1','My Robot','Built on an ESP32','Slide 2','What it does','Moves','Grips','Slide 3','The build','5 servos']);self.assertTrue(said.startswith('3 slides'))
        with self.assertRaisesRegex(ValueError,'nothing else: Two, Three'):office.make('.pptx','# One\n# Two\n# Three')
    def test_nothing_empty_and_no_strange_signs(self):
        for k in office.KINDS:
            with self.assertRaises(ValueError):office.make(k,'  \n')
        self.assertEqual(self.back('.docx','a\x00b\x1bc')[0],'abc')
if __name__=='__main__':unittest.main()
