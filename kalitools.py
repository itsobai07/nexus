"""The tools of the Kali page in plain words. Every exercise is a fixed command that stays inside the Kali machine: its own address 127.0.0.1,
the practice site NEXUS makes there, practice files, or a file he brought in himself. There is no place to put another target."""

GROUPS={'network':'Look at a network','web':'Check a website','file':'Look inside files','hash':'Passwords and secrets','program':'Take programs apart','radio':'Wi-Fi','guard':'Watch and protect','big':'Big workbenches','linux':'Linux basics'}
SITE='http://127.0.0.1:8088'
TOOLS={}
def tool(name,group,say,guard='',tries=(),package='',program='',window=''):
    """say: what it is for. guard: how somebody protects himself against it, or uses it to protect. window: it opens on the screen of the Kali machine."""
    TOOLS[name]=dict(name=name,group=group,say=say,guard=guard,package=package or name,program=program or name.split()[0],window=window,
        tries={k:dict(id=k,goal=goal,parts=parts,read=read) for k,goal,parts,read in tries})
def line(t):return ' '.join(p for p,_ in t['parts'])

# Every part of a command stands beside what it means. {file} is his file, or the practice file behind it.
ME=('127.0.0.1','the address of this machine itself. "Localhost" is the same')
tool('nmap','network','Knocks on the doors (ports) of a computer and says which ones are open and which program answers there. The most important tool to learn first.',
    'Close every service you do not use, keep the rest updated, and let the firewall drop the knocking.',[
    ('ports','Which doors are open here?',[('nmap','the program'),ME],'Every line is one door: its number, "open", and the service that usually lives there. No lines means that nothing listens to the outside.'),
    ('versions','Which programs answer there?',[('nmap','the program'),('-sV','ask every open door for its program and version'),ME],'The column VERSION matters. An old version is what an attacker looks for, so this is your list of things to update.'),
    ('page','What does the practice site say about itself?',[('nmap','the program'),('-p 8088','only this door'),('--script http-title,http-headers','two small helpers: read the title and the headers'),ME],'The helpers print below the door. "Server:" tells everybody which program runs there.')])
tool('netcat','network','Opens a plain line to a door of a computer, like a telephone for programs. Good to see what a service says first.','A service should not tell strangers its name and version.',[
    ('knock','Is the practice site there?',[('nc','netcat'),('-zv','only knock, and talk about it'),ME,('8088','the door of the practice site')],'"succeeded" or "open" means that somebody listens there.')],package='netcat-traditional',program='nc')
tool('ping','network','Asks a computer "are you there?" and measures how long the answer takes.','',[
    ('self','Does the network of this machine work?',[('ping','the program'),('-c 4','four times, then stop'),ME],'"0% packet loss" is good. The time in ms says how far away the other one is. To itself it is almost zero.')],package='iputils-ping')
tool('ip','network','Shows the network cards and addresses of this machine.','',[
    ('address','Which address do I have?',[('ip','the program'),('-br','short, one line for each card'),('address','show the addresses')],'lo is the machine itself, eth0 is the network card. 192.168... is an address at home, not one on the internet.'),
    ('route','Where do my packets go first?',[('ip','the program'),('route','show the ways')],'"default via" is the router. Everything that is not at home goes there.')],package='iproute2')
tool('ss','guard','Lists which programs of this machine listen or talk right now.','Look here first when you wonder whether something strange runs.',[
    ('listen','Who waits for visitors on this machine?',[('ss','the program'),('-tuln','t TCP, u UDP, l only listening, n numbers instead of names')],'127.0.0.1:8088 can only be reached from inside. 0.0.0.0 or [::] means that everybody in the network can knock there.')],package='iproute2')
tool('dig','network','Asks the phone book of the internet (DNS) which address belongs to a name.','',[
    ('name','Which address has example.com?',[('dig','the program'),('+short','only the answer'),('example.com','a name made for practice')],'These numbers are what your browser really connects to.'),
    ('mail','Who takes the mail for example.com?',[('dig','the program'),('example.com','the name'),('MX','the kind of entry: mail')],'The part ANSWER SECTION holds the entry. "0 ." means that this name takes no mail at all.')],package='bind9-dnsutils')
tool('traceroute','network','Shows every station a packet passes on its way.','',[],package='traceroute')
tool('whois','network','Asks who registered a name on the internet, and until when.','Registrars can hide your own name and address there. Say yes to that.',[],package='whois')
tool('wireshark','network','Records what goes over a network and shows every packet with all its layers. Here with its brother for the command line, tshark.',
    'Whatever is not encrypted can be read by everybody on the way. That is why https and a VPN matter.',[
    ('list','What is in the practice recording?',[('tshark','Wireshark without a window'),('-r {file}','read this recording'),('-c 25','the first 25 packets')],'Columns: number, time, from, to, protocol, what happens. [SYN], [SYN, ACK], [ACK] is how two computers shake hands before they talk.'),
    ('http','Which pages were asked for?',[('tshark','Wireshark without a window'),('-r {file}','read this recording'),('-Y http.request','a filter: only questions for web pages'),('-T fields -e http.host -e http.request.uri','print only the site and the page')],'You can read this because the practice site uses http. With https you would see only the name of the site.'),
    ('talks','Who talked with whom, and how much?',[('tshark','Wireshark without a window'),('-r {file}','read this recording'),('-q','no list of packets'),('-z conv,tcp','a table of conversations')],'Each line is one conversation. The most bytes are usually the most interesting one.')],package='wireshark',program='tshark',window='wireshark')
tool('tcpdump','network','Records packets in the terminal, small and quick. It is on nearly every Linux server.','',[
    ('read','Read the practice recording',[('tcpdump','the program'),('-n','numbers instead of names'),('-r {file}','read this recording'),('-c 12','only 12 packets')],'IP a > b: from a to b. Flags [S] is "hello", [P.] carries data, [F.] is "goodbye".')])
for name,say in (('netdiscover','Finds the devices in your own network with ARP questions.'),('arp-scan','Asks every address in your own network "who is there?" and shows the maker of each device.')):
    tool(name,'network',say,'A device you do not know in this list is worth a look at your router.')
tool('masscan','network','The fastest port scanner. It is so loud that it disturbs networks, so learn with nmap instead.','Many knocks from one address in a second: every firewall can see and block that.')
tool('dnsrecon','network','Collects everything the DNS of a domain says about it.','Do not leave names of old or secret servers in your DNS.')
tool('theHarvester','network','Shows which mail addresses and servers of a domain can be found in public.','Run it for your own domain to see what strangers can see.',package='theharvester')

U=(SITE,'the practice site on this machine')
tool('curl','web','Fetches a page without a browser. With it you see exactly what a server answers.','',[
    ('head','What does the server say before the page?',[('curl','the program'),('-sI','s no progress bar, I only the headers'),U],'200 is fine, 301 moved, 403 forbidden, 404 not there, 500 the server broke. "Server:" is its program.'),
    ('robots','What should search machines not look at?',[('curl','the program'),('-s','no progress bar'),(SITE+'/robots.txt','a file that many sites have')],'Everybody can read this file. So a secret folder must never stand in it.')])
tool('whatweb','web','Says what a website is made with.','Hide version numbers and keep the site updated.',[
    ('look','What is the practice site made with?',[('whatweb','the program'),('--color=never','plain text'),U],'It names the server program, its version, the title and more. For your own sites this is the list to keep updated.')])
tool('nikto','web','Tests a website for thousands of known mistakes: forgotten files, missing protection, old programs.','Run it on your own site before somebody else does. It is loud and stands in every log.',[
    ('check','Which mistakes has the practice site?',[('nikto','the program'),('-h '+SITE,'h for host: the site to test'),('-maxtime 25s','stop after about 25 seconds'),('-nointeractive','do not ask anything')],'Every line with + is a finding. Missing headers are small things. A forgotten folder or a backup is a real one.')])
tool('gobuster','web','Tries names from a list to find pages that nobody links to.','A page is not safe because nobody knows its address. Protect it with a login or delete it.',[
    ('folders','Does the practice site hide a folder?',[('gobuster','the program'),('dir','look for folders'),('-u '+SITE,'the site'),('-w /usr/share/wordlists/dirb/common.txt','the list of 4600 usual names'),('-q --no-color','only what it finds')],'Every line is a page that exists. Status 301 is a folder. One of them was "forgotten" there for you.')])
for name,say,guard in (('ffuf','Like gobuster, but it can put its list into any place of a question.','Limit how many questions one visitor may ask.'),('dirb','The older brother of gobuster.',''),
    ('sqlmap','Tests whether a form of a website passes its text into the database (SQL injection).','Never build database questions by joining text. Use prepared statements. Then this tool finds nothing.'),
    ('wpscan','Looks for old plugins and weak settings of a WordPress site.','Keep WordPress and every plugin updated, and delete the ones you do not use.'),
    ('wafw00f','Says whether a shield (web application firewall) stands in front of a site.','')):tool(name,'web',say,guard)
tool('sslscan','web','Shows how well the encryption of a server is set up.','Switch TLS 1.0 and 1.1 off. 1.2 and 1.3 are good.')
tool('burpsuite','big','Stands between your browser and a site and shows every question and answer. The standard tool to learn web security with PortSwigger\'s free Web Security Academy.','The browser is in the hands of the visitor. So the server has to check everything again.',window='burpsuite')

F=lambda why:('{file}',why)
tool('file','file','Says what a file really is. It looks at the first bytes, not at the name.','"invoice.pdf.exe" can not fool this one.',[
    ('kind','What is this file really?',[('file','the program'),F('the file')],'Compare it with the ending of the name. When they do not fit, be careful.')])
tool('exiftool','file','Reads what a photo or document says about itself: camera, date, place, author.','Photos from a phone can hold the exact place. Remove it before you publish them.',[
    ('all','What does this picture tell about itself?',[('exiftool','the program'),F('the picture')],'Look for GPS, Author, Create Date and Software. The practice picture was "taken" at a famous place in Jordan.')],package='libimage-exiftool-perl')
tool('strings','file','Prints all readable text inside any file.','Never write a password into a program. Everybody can read it like this.',[
    ('text','Which readable words are inside?',[('strings','the program'),('-n 8','only words with 8 signs or more'),F('the file')],'Look for addresses, file names and messages. Most of the rest is noise.')],package='binutils')
tool('xxd','file','Shows the raw bytes of a file as numbers and as text.','',[
    ('start','The first bytes of this file',[('xxd','the program'),('-l 160','only 160 bytes'),F('the file')],'Left is the place, in the middle the bytes, on the right the same as text. 89 50 4e 47 is always a PNG, 50 4b a ZIP, 4d 5a a Windows program.')])
tool('binwalk','file','Finds files that are hidden inside another file. Made for the firmware of routers and gadgets.','',[
    ('inside','Is there something hidden in this file?',[('binwalk','the program'),F('the file')],'Each line is something it recognized and where it begins. The practice picture has more in it than a picture.')])
tool('sha256sum','file','Makes the fingerprint of a file. One changed letter gives a completely different one.','Compare the fingerprint of a download with the one on the website of the maker.',[
    ('print','The fingerprint of this file',[('sha256sum','the program'),F('the file')],'64 signs. The same file gives the same fingerprint on every computer in the world.')],package='coreutils')
tool('pdfid','file','Counts the risky things in a PDF, such as scripts and actions that start by themselves.','Look at a strange PDF here before you open it.',[
    ('risk','Has this PDF something active in it?',[('pdfid','the program'),F('the PDF')],'/JS, /JavaScript, /OpenAction and /Launch should be 0 in a normal letter.')])
for name,say,package in (('steghide','Hides a file inside a picture or a sound, and takes it out again.','steghide'),('fls','Lists the files in a disk image, also deleted ones. Part of The Sleuth Kit.','sleuthkit'),('testdisk','Repairs partitions and brings deleted files back.','testdisk'),('scalpel','Finds files in raw data by how they begin and end.','scalpel'),('bulk_extractor','Collects addresses, links and numbers from a whole disk image.','bulk-extractor')):tool(name,'file',say,'',package=package)
tool('autopsy','big','A workbench to investigate a disk image: timeline, deleted files, searches. It opens in the browser of Kali.','')

tool('openssl','hash','The toolbox of encryption: keys, certificates, fingerprints, random numbers.','',[
    ('random','Make a really random password',[('openssl','the program'),('rand -base64 18','18 random bytes, written as letters')],'24 signs nobody can guess. This is what a password manager does for you.'),
    ('speed','How quickly can it make fingerprints?',[('openssl','the program'),('speed -seconds 1 sha256','measure SHA-256 for one second each')],'This is why SHA-256 alone is wrong for passwords: it is far too quick. bcrypt and argon2 are slow on purpose.')])
tool('hashid','hash','Guesses which kind a password fingerprint (hash) is.','',[
    ('kind','Which kind is the practice hash?',[('hashid','the program'),('{file}','the file with the hash')],'Several kinds have the same length, so it gives a list. 32 signs are usually MD5, which nobody should use for passwords today.')])
tool('john','hash','John the Ripper tests how weak a password is: it makes the fingerprint of many words and compares.','A long password from a password manager and a slow hash (bcrypt, argon2) make this hopeless.',[
    ('test','How long does the practice password last?',[('john','the program'),('--format=raw-md5','the kind of the hash'),('--wordlist=/usr/share/wordlists/john.lst','the list with usual passwords'),('--pot=/tmp/practice.pot','where it notes the result'),('{file}','the practice hash')],'It takes less than a second, because the practice password is an ordinary word. That is the whole lesson: length wins.')])
tool('hashcat','hash','Like john, but it uses the graphics card.','A modern card tests billions of MD5 in a second. bcrypt only some thousands.')
tool('crunch','hash','Writes lists of all combinations of signs.','',[
    ('count','How many passwords has a 3 letter code?',[('crunch','the program'),('3 3','from 3 to 3 signs long'),('abc','only these letters')],'3 x 3 x 3 = 27. With 12 signs out of 70 it is a number with 22 digits. That is why long beats clever.')])
for name,say,guard in (('hydra','Tests whether a login accepts weak passwords.','A login must slow down or lock after some wrong tries, and a second factor stops it completely.'),('cewl','Makes a word list from the text of a website.','Do not use the name of your school, team or pet in a password.')):tool(name,'hash',say,guard)

tool('radare2','program','Takes a program apart down to its machine commands. Its helper rabin2 shows the overview.','',[
    ('info','What kind of program is this?',[('rabin2','the helper of radare2'),('-I','information'),F('the program')],'arch and bits: for which processor. canary, nx, pic: protections against attacks, true is good.'),
    ('imports','What does it ask the system for?',[('rabin2','the helper of radare2'),('-i','imports: functions it borrows'),F('the program')],'The borrowed functions show what it can do: files, network, other programs.')],program='rabin2',package='radare2')
tool('readelf','program','Shows how a Linux program is built.','',[
    ('head','The head of this program',[('readelf','the program'),('-h','only the head'),F('a Linux program')],'"Entry point" is the place where it starts.')],package='binutils')
tool('objdump','program','Shows the machine commands of a program.','',[
    ('parts','The parts of this program',[('objdump','the program'),('-h','the list of its sections'),F('a Linux program')],'.text is the code, .data the values, .rodata the fixed texts.')],package='binutils')
for name,say,package in (('gdb','Stops a running program and looks into it. For your own C++ programs it finds the line that crashes.','gdb'),('ghidra','Turns a program back into something like C. Made by the NSA, free for everybody.','ghidra')):tool(name,'program',say,'',package=package,window='ghidra' if name=='ghidra' else '')

for name,say,guard,package in (('aircrack-ng','Tests how strong the password of your own Wi-Fi is. It needs a special USB Wi-Fi stick, the virtual machine has none.','WPA3, or WPA2 with a password of 15 or more signs. WPS off.','aircrack-ng'),
    ('kismet','Listens which Wi-Fi networks and devices are around.','Devices tell the names of networks they know. Delete old ones from your phone.','kismet'),('reaver','Tests whether the WPS button of your own router is weak.','Switch WPS off in your router.','reaver')):tool(name,'radio',say,guard,package=package)

tool('journalctl','guard','Reads the diary of the system.','',[
    ('errors','Which errors were there today?',[('journalctl','the program'),('-p err','only errors and worse'),('--since today','since midnight'),('-n 25','the last 25'),('--no-pager','print it all at once')],'Time, machine, program, what happened. The same line again and again is where you look first.')],package='systemd')
tool('last','guard','Shows who logged in, when and from where.','A login at a time when you slept is a real warning.',[
    ('logins','Who was here lately?',[('last','the program'),('-n 12','the last 12')],'"tty7" or ":0" is the screen, "pts" a terminal. An address at the end shows where it came from. The one that ends with .1 is your own PC.')],package='wtmpdb')
tool('ps','guard','Lists what runs now.','',[
    ('top','What needs the most processor?',[('ps','the program'),('-eo pid,user,%cpu,%mem,comm','e all, o which columns'),('--sort=-%cpu','the hungriest first'),('| head -12','hand the list on, and keep only the first 12 lines')],'pid is the number of the process. comm is its name.')],package='procps')
for name,say in (('lynis','Checks a whole Linux for weak settings and gives a list of what to improve. The best tool to learn protecting.'),('ufw','A simple firewall: allow this, block that.'),('fail2ban-client','Locks addresses out that try wrong passwords again and again.'),('rkhunter','Looks for traces of hidden intruders.'),('suricata','Watches the network and warns when something looks like an attack.')):
    tool(name,'guard',say,'',package='fail2ban' if name=='fail2ban-client' else name)

for name,say,guard,package in (('msfconsole','Metasploit, the big collection to test whether known holes are open. Learn it with a practice machine such as Metasploitable, never with a real one.','Updates. Nearly everything in it is about holes that were closed long ago.','metasploit-framework'),
    ('searchsploit','Searches the public archive of known holes on this machine, without internet.','Look up the versions you use yourself. If one is in there, update it.','exploitdb')):tool(name,'big',say,guard,package=package)
tool('zaproxy','big','ZAP, the free workbench for testing your own websites. Easier to begin with than Burp.','',window='zaproxy')

HOME=('~/nexus/practice','the practice folder of NEXUS')
tool('ls','linux','Shows what is in a folder.','',[
    ('all','What is in the practice folder?',[('ls','list'),('-lah','l details, a also hidden ones, h sizes that people can read'),HOME],'First column: d is a folder, then the rights: r read, w write, x run, for you, your group and everybody.')],package='coreutils')
tool('grep','linux','Finds lines with a word in files.','',[
    ('find','Where does "Petra" stand?',[('grep','the program'),('-rin','r all folders, i big or small letters, n number of the line'),('Petra','the word'),HOME],'File, line, text. You will use this one every day.')])
tool('find','linux','Finds files by name, size or age.','',[
    ('new','Which files changed today?',[('find','the program'),HOME,('-type f','only files'),('-mtime -1','changed in the last day')],'One line for each file.')],package='findutils')
tool('df','linux','Shows how full the disks are.','',[('space','How much space is left?',[('df','disk free'),('-h','numbers that people can read')],'The line with / at the end is the disk of Kali.')],package='coreutils')
tool('uname','linux','Says which system this is.','',[('all','Which Linux is this?',[('uname','the program'),('-a','everything')],'The version of the kernel stands in the middle.')],package='coreutils')
tool('chmod','linux','Changes who may read, write or run a file.','',package='coreutils')
tool('nano','linux','A simple editor in the terminal. Ctrl+O saves, Ctrl+X leaves.')
tool('apt','linux','Installs and updates programs.','Update often: sudo apt update, then sudo apt full-upgrade.')
tool('ssh','linux','Works on another computer over an encrypted line. NEXUS itself talks to Kali like this.','Keys instead of passwords, and never let root in.',package='openssh-client')

# What a try looks at when he gave no file of his own.
SAMPLES={'wireshark':'practice.pcapng','tcpdump':'practice.pcapng','exiftool':'picture.png','binwalk':'picture.png','hashid':'practice.hash','john':'practice.hash','pdfid':'letter.pdf','radare2':'/usr/bin/ls','readelf':'/usr/bin/ls','objdump':'/usr/bin/ls','strings':'picture.png','file':'invoice.pdf','xxd':'invoice.pdf','sha256sum':'letter.txt'}
OWN_ONLY=('john','hashid')      # these stay with the practice file
# Small courses: one step after the other.
PATHS=[('Your first hour','Where am I, what is here, how do I find things?',['uname all','ls all','grep find','df space','ip address','ps top']),
 ('Understand a network','From "is somebody there" to reading real packets.',['ping self','ip route','dig name','nmap ports','nmap versions','wireshark list','wireshark http','wireshark talks']),
 ('Check a website of your own','The way a tester goes, on the practice site.',['curl head','curl robots','whatweb look','nmap page','gobuster folders','nikto check']),
 ('What a file does not tell you','Wrong names, hidden places and hidden files.',['file kind','xxd start','exiftool all','binwalk inside','strings text','sha256sum print']),
 ('Why passwords fall','And what makes one strong.',['hashid kind','john test','crunch count','openssl speed','openssl random']),
 ('Protect a Linux','What a defender looks at every morning.',['ss listen','last logins','journalctl errors','ps top','df space'])]
