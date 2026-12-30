"""Files for Word, Excel and PowerPoint. Nothing is opened."""
import io,re,tempfile,unittest,zipfile
from pathlib import Path
import office

class Office(unittest.TestCase):
    def back(self,kind,text):
        data,said=office.make(kind,text)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/('x'+kind);p.write_bytes(data);return office.read(p),said
    def test_word_keeps_every_word_and_its_shape(self):
        text,said=self.back('.docx','size: 14\n# Robots & <co>\nA **strong** arm.\n- one\n2. two\n| A | B |\n|---|---|\n| 1 | \u0645\u0631\u062d\u0628\u0627 |\n')
        self.assertEqual(text.split('\n'),['Robots & <co>','A strong arm.','one','two','A','B','1','\u0645\u0631\u062d\u0628\u0627']);self.assertIn('words',said)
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
class Changing(__import__('test_brain').Base):
    def test_a_word_file_is_never_written_over_as_text(self):
        f=self.pc.home/'NEXUS'/'Desktop'/'Cv.docx';make=('files',dict(action='new_file',path='NEXUS/Desktop/Cv.docx',text='# Nitro\nI build robots.'))
        r=self.say('hey put that into a nice document for me',make,('files',dict(action='edit',path='NEXUS/Desktop/Cv.docx',text='I build robots.\n=>\nI build robot arms.')),'[calm] Ok.');self.assertEqual([s['state'] for s in r['steps']],['done','done','done'],r['steps']);self.assertIn('I build robot arms.',office.read(f))
        # He changed it himself, or it is not from NYX: it stays as it is.
        other=self.pc.home/'NEXUS'/'Desktop'/'His.docx';other.write_bytes(office.make('.docx','his words')[0]);before=other.read_bytes();r=self.say('hey change that other document',('files',dict(action='edit',path='NEXUS/Desktop/His.docx',text='his words\n=>\nx')),'[worried] No.');self.assertEqual((r['steps'][0]['state'],other.read_bytes()),('failed',before))
class Invoice(unittest.TestCase):
    TEXT='# Invoice\nFrom:\tBoltArm\nBill to:\tClient name\n\nService\tHours\tRate\tAmount\nPage\t10\t€40.00\t=[Hours]*[Rate]\nLogo\t5\t€30.00\t=[Hours]*[Rate]\n\t\tSubtotal\t=SUM([Amount above])\n\t\tVAT 23%\t=[Subtotal]*0.23\n\t\tTotal due\t=[Subtotal]+[VAT 23%]\nempty: 3\nformat: Amount = euro, Subtotal = euro'
    def test_the_sums_stand_below_the_empty_rows_and_know_each_other(self):
        for text in (self.TEXT,self.TEXT.replace('\t\tSubtotal','\n\t\tSubtotal')):
            data,said=office.make('.xlsx',text);self.assertIn('676.50',said)
            x=zipfile.ZipFile(io.BytesIO(data)).read('xl/worksheets/sheet1.xml').decode();self.assertIn('<f>SUM($D$6:$D$10)</f>',x);self.assertIn('<v>126.5</v>',x)
    def test_one_cell_with_a_name_is_the_setting_of_the_whole_book(self):
        text='sheet: Overview\n# Overview\nkpi: To pay = [Invoice.Total due] | with tax\n\nsheet: Invoice\n'+self.TEXT.replace('Bill to:\tClient name','Tax rate:\t23%').replace('VAT 23%','Tax').replace('[Subtotal]*0.23','[Subtotal]*[Tax rate]')
        z=zipfile.ZipFile(io.BytesIO(office.make('.xlsx',text)[0]));one,two=(z.read(f'xl/worksheets/sheet{n}.xml').decode() for n in (1,2))
        self.assertIn('<f>$D$11*$B$3</f>',two);self.assertIn('<v>126.5</v>',two);self.assertRegex(one,r"Invoice(?:'|&#x27;|&apos;)?!\$D\$13")
    def test_a_name_that_is_nowhere_is_still_a_mistake(self):
        with self.assertRaises(ValueError):office.make('.xlsx',self.TEXT.replace('[Subtotal]*0.23','[Discount]*0.23'))
class Designers(unittest.TestCase):
    """The full forms: a talk, a report and a workbook as somebody would pay for them."""
    def parts(self,kind,text):
        data,said=office.make(kind,text);z=zipfile.ZipFile(io.BytesIO(data));return {n:z.read(n).decode('utf8','replace') for n in z.namelist()},said
    def test_a_talk_with_cards_charts_steps_and_notes(self):
        p,said=self.parts('.pptx','theme: night\n# Robots & people\nA talk\n# 4.66 million work already\nbig: 4.66 million | robots\nbig: 74% | in Asia\n- One\nnote: Say it slowly.\nsource: robostat.example\n# Asia leads\nchart: column New robots (thousand)\nAsia = 401 thousand\nEurope = 85\n- China\n# Grows\nchart: line Each year (Asia, Europe)\n2023 = 382, 92\n2024 = 401, 85\nsection: Part two\n# Table\n| A | B |\n|---|---|\n| x | 1 |\n# Do it\nsteps: Look | why > Try | how\n# Sides\nleft: Good\n- a\nright: Bad\n- b')
        self.assertIn('2 charts',said);self.assertIn('notes on 1',said);self.assertEqual(sum(n.startswith('ppt/slides/slide') for n in p),8);self.assertIn('Say it slowly.',p['ppt/notesSlides/notesSlide2.xml']);self.assertIn('ppt/embeddings/sheet2.xlsx',p);self.assertIn('<c:v>401</c:v>',p['ppt/charts/chart1.xml']);self.assertEqual(p['ppt/charts/chart2.xml'].count('<c:ser>'),2);self.assertIn('<a:tbl>',p['ppt/slides/slide6.xml'])
        for bad,why in (('# A\nchart: column X\nonly = 1','two lines'),('theme: pink\n# A','one of'),('# A\nimage: C:/Windows/x.png','path inside')):
            with self.assertRaisesRegex(ValueError,why):office.make('.pptx',bad)
    def test_a_report_with_a_first_page_chart_and_sources(self):
        p,said=self.parts('.docx','cover: Scooters\nauthor: NitroCrack\ntoc\n# Summary\nSee https://a.example/x?a=1&b=2 now.\nbox: Buy it.\n# Facts\n| Model | Price |\n|---|---|\n| Volt | 499 € |\nchart: bar Range in km\nVolt = 35\nKite = 48\n1. one\n2. two\nText\n1. new one\nsource: a.example')
        d=p['word/document.xml'];self.assertIn('1 charts',said);self.assertIn('w:titlePg',d);self.assertIn('Contents',d);self.assertIn('TargetMode="External"',p['word/_rels/document.xml.rels']);self.assertIn('a=1&amp;b=2',p['word/_rels/document.xml.rels']);self.assertIn('NUMPAGES',p['word/footer1.xml']);self.assertEqual(p['word/numbering.xml'].count('<w:startOverride'),2);self.assertIn('Buy it.',d)
    def test_a_workbook_with_a_dashboard(self):
        p,said=self.parts('.xlsx','sheet: Dashboard\n# Budget\nkpi: Spent = [Costs.Amount] | so far\nkpi: Used of the plan = SUM([Costs.Amount])/SUM([Plan.Year])\nchart: column Costs.Amount by Costs.Category, Where it goes\nsheet: Plan\nCategory\tMonth\tYear\tSpent\tLeft\nParts\t€10\t=[Month]*12\t=SUMIF([Costs.Category],[Category],[Costs.Amount])\t=[Year]-[Spent]\nRent\t€20\t=[Month]*12\t=SUMIF([Costs.Category],[Category],[Costs.Amount])\t=[Year]-[Spent]\nflag: Left < 0\nbars: Spent\nsheet: Costs\nItem\tCategory\tAmount\tStatus\nServo\tParts\t€8.50\tPaid\nHall\tRent\t€20\tLate\nempty: 10\ntotal: Amount\ndropdown: Status = Open, Paid, Late\ngood: Status = Paid')
        a,b,c=(p[f'xl/worksheets/sheet{n}.xml'] for n in (1,2,3));self.assertIn('a dashboard with 2 cards and 1 charts',said);self.assertIn("SUM('Costs'!$C$2:$C$13)",a.replace('&apos;',"'"));self.assertIn('<drawing',a);self.assertNotIn('<drawing',c);self.assertIn("'Costs'!",p['xl/charts/chart1.xml']);self.assertIn('dataBar',b);self.assertIn('$E2&lt;0',b);self.assertIn('autoFilter',c);self.assertIn('dataValidation',c);self.assertLess(c.index('conditionalFormatting'),c.index('dataValidations'))
        for bad,why in (('kpi: X = [Nope]\nsheet: A\nB\tC\n1\t2','no column "Nope"'),('Item\tCost\nA\t1\ntotal: Price','no column "Price"')):
            with self.assertRaisesRegex(ValueError,why):office.make('.xlsx',bad)
    def test_every_usual_way_to_add_shipping_has_its_number(self):
        # A total that only Excel could work out stood empty in every preview, and NYX could not see it.
        base='Item\tQty\tPrice\tCost\nServo\t4\t€8.50\t=[Qty]*[Price]\nESP32\t1\t€9.00\t=[Qty]*[Price]\nPower\t1\t€14.00\t=[Qty]*[Price]\n'
        for tail in ('Subtotal\t\t\t=SUM([Cost above])\nShipping\t\t\t=[Subtotal]*10%\nTotal\t\t\t=SUM([Subtotal],[Shipping])','Parts subtotal\t\t\t=SUM([Cost])\nShipping 10%\t\t\t=[Parts subtotal]*10%\nTotal\t\t\t=[Parts subtotal]+[Shipping 10%]','Total\t\t\t=SUM([Cost])\nShipping (10%)\t\t\t=SUM([Cost])*0.1\nGrand total\t\t\t=SUM([Cost])*1.1','\nSubtotal\t\t\t=SUM([Cost])\nShipping 10%\t\t\t=SUM([Cost])*10%\nTotal\t\t\t=SUM([Cost])*(1+10%)'):
            with self.subTest(tail):p,said=self.parts('.xlsx',base+tail);values=[round(float(v),2) for v in re.findall('<v>([\\d.]+)</v>',p['xl/worksheets/sheet1.xml'])];self.assertIn(62.7,values);self.assertIn(5.7,values);self.assertIn(57,values)
    def test_assumptions_are_found_by_the_name_of_their_row(self):
        plan='\nsheet: Plan\nMonth\tRent\tTax\nJan\t=[Assumptions.Monthly rent]\t=[Assumptions.Monthly rent]*[Assumptions.Tax rate]\nsheet: Dashboard\n# Overview\nkpi: Rent = [Assumptions.Monthly rent]'
        for a,cell in (('Monthly rent\t€800\nTax rate\t23%','$B$1'),('# Assumptions\nMonthly rent\t€800\tfor the workshop\nTax rate\t23%\tin Ireland','$B$2'),('Assumption\tValue\tNote\nMonthly rent\t€800\tfor the workshop\nTax rate\t23%\tin Ireland','$B$2'),('Name\tUnit\tValue\nMonthly rent (EUR)\teuro\t800\nTax rate\tpercent\t0.23','$C$2')):
            with self.subTest(a):p,said=self.parts('.xlsx','sheet: Assumptions\n'+a+plan);xml=p['xl/worksheets/sheet2.xml'].replace('&apos;',"'");self.assertIn("'Assumptions'!"+cell,xml);self.assertIn("'Assumptions'!"+cell,p['xl/worksheets/sheet3.xml'].replace('&apos;',"'"))
        with self.assertRaisesRegex(ValueError,'Nothing like that'):office.make('.xlsx','sheet: Assumptions\nMonthly rent\t€800\nTax rate\t23%'+plan.replace('Monthly rent','Nothing like that'))
    def test_rows_that_wait_for_him_do_not_hide_the_total(self):
        table='Item\tQty\tPrice\tCost\nServo\t4\t€8.50\t=IF([Qty]="","",[Qty]*[Price])\nESP32\t1\t€9.00\t=IF([Qty]="","",[Qty]*[Price])\nempty: 5\ntotal: Cost'
        p,said=self.parts('.xlsx',table);self.assertIn('is 43',said);xml=p['xl/worksheets/sheet1.xml'];self.assertEqual([float(v) for v in re.findall('</f><v>([\\d.]+)</v>',xml)],[34,9,43]);self.assertEqual(xml.count('IF('),7)
        for f,want in (('=IFERROR(B2/0,"")',None),('=IFERROR(B2*2,0)',8),('=IF(B2<>"",B2*C2,"")',34),('=IF(B2>3,"big","small")',None),('=IF(A9="","",1)',None)):
            sheet=office.worked([['Item','Qty','Price','X'],['Servo','4','8.5',f]]);self.assertEqual(sheet.known['D2'],want,f)
    def test_one_wrong_word_does_not_cost_the_whole_file(self):
        # Every one of these threw a finished workbook away on 30 December.
        table='sheet: Plan\nDay\tSubject\tHours\tDone\nMon\tMath\t1\tno\nTue\tPhysics\t2\tno\nWed\tMath\t1\tno\n'
        for more,left in (('format: percent complete = percent','percent complete'),('format: Hours = time','Hours = time'),('flag: Price < 0','flag: Price'),('bars: Nothing','bars: Nothing')):
            data,said=office.make('.xlsx',table+more);self.assertIn('Left out',said);self.assertIn(left,said);self.assertIn('4 rows',said)
        for more,want in (('chart: count by Subject, How often','1 charts'),('chart: pie count by Plan.Subject','1 charts'),('format: Plan.Hours = number','4 rows'),('kpi: Hours = SUM([Plan.Hours])','a dashboard with 1 cards'),('kpi: Hours = SUM([Studies.Hours])','a dashboard with 1 cards')):
            data,said=office.make('.xlsx',table+more);self.assertIn(want,said);self.assertNotIn('Left out',said)
        import proof,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as t:f=Path(t)/'x.xlsx';f.write_bytes(office.make('.xlsx',table+'kpi: Hours = SUM([Hours])\nchart: count by Subject')[0]);r=proof.look(f);self.assertTrue(r['ok'],r);self.assertEqual((r['facts']['sheets'],r['facts']['charts']),(2,1))
if __name__=='__main__':unittest.main()
