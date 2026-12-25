"""Local folder triage. Construct proposals without reading document contents."""
from dataclasses import dataclass
import os,re,stat,time
import nyx
from pathlib import Path

SAMPLE=Path(__file__).resolve().parent/"test-sandbox"/"Downloads"

DOCS={'.md','.pdf','.doc','.docx','.ppt','.pptx','.odt','.odp','.xlsx'}
CODE={'.py','.cpp','.hpp','.java','.c','.cs','.rs','.go','.js','.ts','.tsx','.jsx','.ino'}
STUDY=re.compile(r'\b(?:university|iust|lecture|lectures|math|mathematics|physics|discrete|calculus|cs2|coursework|homework|midterm|syllabus|محاضرات|فيزياء|رياضيات)\d*\b',re.I)
PROJECT=re.compile(r'\b(?:source code|programming project|github|arduino|react project|python project)\b',re.I)

MEDIA={
    'Images':{'.jpg','.jpeg','.png','.webp','.heic','.gif','.avif','.bmp','.tiff'},
    'Videos':{'.mp4','.mkv','.mov','.avi','.webm','.m4v'},
    'Audio':{'.mp3','.wav','.aac','.ogg','.flac','.m4a','.opus'},
    'Archives':{'.zip','.7z','.rar','.tar','.gz'},
    'Documents':DOCS|{'.txt','.rtf','.csv','.xls','.ods','.epub'},
    'Programming':CODE|{'.kt','.swift','.ipynb','.h','.cc','.php','.dart','.rb'},
}
TYPES={ext:group for group,extensions in MEDIA.items() for ext in extensions}
SUBJECTS={
    'Discrete Mathematics':r'discrete(?: mathematics| math)?|\u0645\u062a\u0642\u0637\u0639\u0629',
    'Computer Skills':r'cs ?[12]|computer skills|\u0645\u0647\u0627\u0631\u0627\u062a \u062d\u0627\u0633\u0648\u0628',
    'Physics':r'physics|\u0641\u064a\u0632\u064a\u0627\u0621',
    'Math':r'math(?:ematics)?|calculus|\u0631\u064a\u0627\u0636\u064a\u0627\u062a',
    'Engineering Drawing':r'engineering drawing',
}
SUBJECTS={name:re.compile(r'\b(?:'+pattern+r')\d*\b',re.I) for name,pattern in SUBJECTS.items()}
FINANCE=re.compile(r'\b(?:invoice|receipt|bank statement|pay[ -]?slip)s?\d*\b',re.I)
SCREENSHOT=re.compile(r'\b(?:screen ?shot|screen capture)\b',re.I)

@dataclass(frozen=True)
class SortOptions:
    mode:str='smart'
    only:tuple=()
    exclude:tuple=()
    preview:bool=False

def classify(path,options=SortOptions()):
    words=re.sub(r'[\W_]+',' ',path.stem)
    kind=path.suffix.lower()
    category=TYPES.get(kind)
    if not category:return None
    subject=next((name for name,pattern in SUBJECTS.items() if pattern.search(words)),None)
    study=bool(subject or STUDY.search(words))
    topic=None
    if category=='Documents':
        if study:topic='University'
        elif FINANCE.search(words):topic='Finance'
    elif category=='Programming':
        if not study:topic='Programming'
    elif category=='Archives' and PROJECT.search(words) and not study:topic='Programming'
    elif category=='Images' and SCREENSHOT.search(words):topic='Screenshots'
    elif category in ('Images','Audio','Videos'):topic=category
    tags={category,kind,topic}
    if topic=='Finance':
        tags.update(re.findall(r'\b(invoice|receipt)s?\d*\b',words.casefold()))
    if options.only and tags.isdisjoint(options.only) or not tags.isdisjoint(options.exclude):return None
    if options.mode=='subject':
        return (subject,'course name in document title') if subject and topic=='University' else None
    if options.mode=='type':return category,kind+' file'
    if options.mode=='extension':return kind[1:].upper(),'file extension'
    if options.mode=='month':
        # Derive the month from the verified file identity in propose().
        return 'month','last modified month'
    if topic:return topic,'filename and '+kind+' type'
    if options.only:return category,'selected '+kind+' type'
    return None

def identity(path,directory=False):
    data=path.lstat()
    correct=stat.S_ISDIR if directory else stat.S_ISREG
    if (not correct(data.st_mode) or
        getattr(data,'st_file_attributes',0)&(stat.FILE_ATTRIBUTE_REPARSE_POINT|stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM)
        or not data.st_ino or not directory and data.st_nlink!=1):
        raise ValueError('Unexpected link or protected item. Scan the folder again.')
    key=(data.st_dev,data.st_ino)
    return key if directory else (*key,data.st_size,data.st_mtime_ns)

@dataclass(frozen=True)
class Move:
    source:Path
    destination:Path
    root_id:tuple
    file_id:tuple
    reason:str
    destination_id:tuple|None=None

    def label(self):
        return f'{self.source.name}  ->  {self.destination.parent.name}/{self.destination.name} ({self.reason})'

    def verify_source(self):
        identity(self.source.parent.parent,True)
        if identity(self.source.parent,True)!=self.root_id or identity(self.source)!=self.file_id:
            raise ValueError('Source changed after review. Scan the folder again.')

    def apply(self,cancelled):
        if os.name!='nt':raise ValueError('Use Windows for non-overwriting moves.')
        dest=self.destination
        for attempt in range(3):
            if cancelled():raise ValueError('Stopped.')
            try:
                self.verify_source()
                if self.destination_id is None:dest.parent.mkdir(exist_ok=True)
                current=identity(dest.parent,True)
                if self.destination_id is not None and current!=self.destination_id:
                    raise ValueError('Destination folder changed after review. Scan again.')
                if os.path.lexists(dest):raise ValueError('Destination appeared after review. Scan the folder again.')
                self.verify_source()
                if cancelled():raise ValueError('Stopped.')
                # On Windows rename fails if another file takes the destination.
                os.rename(self.source,dest)
                break
            except FileNotFoundError:
                raise ValueError('Source or folder disappeared. Scan the folder again.') from None
            except OSError as exc:
                if getattr(exc,'winerror',0) in (32,33):
                    if attempt<2:
                        time.sleep(.2*(attempt+1))
                        continue
                    raise ValueError('File is still in use after three attempts. Close it and rescan.') from None
                if isinstance(exc,PermissionError):raise ValueError('Windows denied the move. Check folder permissions.') from None
                raise ValueError('Move failed. Check the destination and scan again.') from None
        try:
            if identity(dest)==self.file_id and not os.path.lexists(self.source):
                return 'Verified in '+str(dest)+(' after retry.' if attempt else '.')
        except (OSError,ValueError):pass
        raise ValueError('Move sent but verification failed. Inspect both locations before retrying.')

def project_report(root,entries):
    indicators={'.git','package.json','pyproject.toml','setup.py','requirements.txt','cargo.toml',
                'go.mod','pom.xml','cmakelists.txt','build','dist','node_modules','.venv','.idea',
                'makefile','build.gradle','yarn.lock','package-lock.json','pnpm-lock.yaml','composer.json',
                'dockerfile','platformio.ini','manage.py','__init__.py','tsconfig.json','pubspec.yaml'}
    markers=[p for p in entries if p.name.lower() in indicators or p.suffix.lower() in ('.spec','.sln','.csproj','.vcxproj')]
    if not markers:return None
    sources=sum(p.suffix.lower() in CODE for p in entries)
    return (f'No files moved. {root} looks like a software project. '
            f'Found {len(entries)} top-level entries, {sources} source file names and {len(markers)} project markers. '
            'Moving source files or build folders can break imports and builds. '
            'Use Find files to inspect the results without changing the project.')

def propose(root,limit,protect_project=True,options=SortOptions()):
    try:
        root_id=identity(root,True)
        entries=sorted(root.iterdir(),key=lambda p:p.name.casefold())
    except OSError:raise ValueError('Cannot read this folder. Check its name and location.') from None
    if protect_project:
        report=project_report(root,entries)
        if report:return [],report
    moves=[]
    reserved=set()
    skipped=eligible=0
    for path in entries:
        classification=classify(path,options)
        if not classification or path.name.startswith(('.','~')) or not path.name.isprintable():
            skipped+=1
            continue
        group,reason=classification
        try:
            nyx.safe_text(path.name)
            file_id=identity(path)
            if options.mode=='month':
                group=time.strftime('%Y-%m',time.localtime(file_id[-1]//1_000_000_000))
            folder=root/group
            destination_id=identity(folder,True) if os.path.lexists(folder) else None
        except (ValueError,OSError):
            skipped+=1
            continue
        target=folder/path.name
        for n in range(2,102):
            if not os.path.lexists(target) and target not in reserved:break
            target=folder/(path.stem+f' ({n})'+path.suffix)
        else:
            skipped+=1
            continue
        eligible+=1
        if len(moves)<limit:
            reserved.add(target)
            moves.append(Move(path,target,root_id,file_id,reason,destination_id))
    report=('No files moved. ' if not moves else '')+(f'Inspected {len(entries)} top-level entries in {root}. Proposed {len(moves)} moves. '
            f'Left {skipped} outside the filter, uncertain, protected or in folders. {eligible-len(moves)} more eligible for a later scan.')
    return moves,report
