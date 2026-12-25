"""Optional TLS pairing. Generate temporary credentials only on explicit request."""
from pathlib import Path
import ipaddress,ssl,secrets,threading,os,subprocess,sys,json,time,collections
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import actions
PORT=49605
BASE=Path.home()/'.nexus05'

def generate(root,address):
    from cryptography import x509
    from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from datetime import datetime,timezone,timedelta
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    now=datetime.now(timezone.utc)
    def issue(name,parent=None):
        key=ec.generate_private_key(ec.SECP256R1())
        subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,name)])
        cert=(x509.CertificateBuilder().subject_name(subject).issuer_name(parent[0].subject if parent else subject)
              .public_key(key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now-timedelta(minutes=2)).not_valid_after(now+timedelta(days=7))
              .add_extension(x509.BasicConstraints(ca=not parent,path_length=None),critical=True))
        if parent:
            role=ExtendedKeyUsageOID.SERVER_AUTH if name=='host' else ExtendedKeyUsageOID.CLIENT_AUTH
            cert=cert.add_extension(x509.ExtendedKeyUsage([role]),critical=False)
        if name=='host':
            cert=cert.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]),critical=False)
        return cert.sign(parent[1] if parent else key,hashes.SHA256()),key
    ca=issue('NEXUS temporary pairing')
    for role in ('host','guest'):
        cert,key=issue(role,ca)
        d=root/role
        d.mkdir(mode=0o700)
        pem=serialization.Encoding.PEM
        (d/'identity.pem').write_bytes(key.private_bytes(pem,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())+cert.public_bytes(pem))
        (d/'identity.pem').chmod(0o600)
        (d/'trust.pem').write_bytes(ca[0].public_bytes(pem))
        (d/'address').write_text(address)

def context(d,host):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if host else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_3
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.load_cert_chain(str(d/'identity.pem'))
    ctx.load_verify_locations(cafile=str(d/'trust.pem'))
    return ctx

class Guest:
    def __init__(self,session):
        self.session=session
        self.revoked=False
        self.used=set()
        self.lock=threading.RLock()
    def call(self,op,b,nonce):
        with self.lock:
            if self.revoked or type(nonce)!=str or len(nonce)!=32 or nonce in self.used or len(self.used)>=100000:
                raise ValueError('Pairing invalid or expired.')
            self.used.add(nonce)
            if op=='status':
                import telemetry,models
                data=telemetry.snapshot()
                rows=[{k:v for k,v in row.items() if k not in ('title','hw')} for row in data['apps']]
                return dict(data,apps=rows,guest=True,cloud=models.count(),paired=True)
            if op!='command':raise ValueError('Windows approval required.')
            kind=b.get('kind')
            v=b.get('value','')
            if kind=='text' and isinstance(v,str):
                import intent
                level=intent.volume(v)
                kind,v=('volume',level) if level is not None else actions.parse(v) or ('unknown','')
            if kind=='memory' or kind=='focus' or (kind=='launch' and v in ('Chrome','Files','Notepad','Edge','Task Manager')):
                return dict(message=actions.perform(kind,v))
            if kind in ('lock','disconnect','reconnect','volume','close','force'):
                if self.session.pending:raise ValueError('Request pending on Windows.')
                self.session.review(kind,v,self.session.version,guest=True)
                return dict(message='Request sent. Approve on Windows within 60 seconds.')
            raise ValueError('Use the Windows dashboard for that command.')

def vmnet():
    cmd=['powershell.exe','-NoProfile','-NonInteractive','-Command',
        "Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.InterfaceAlias -match 'VMnet1$'} | Select-Object -ExpandProperty IPAddress"]
    address=subprocess.check_output(cmd,text=True,timeout=12).strip()
    ip=ipaddress.IPv4Address(address)
    if not ip.is_private or ip.is_loopback or ip.is_link_local:raise ValueError('No private VMnet1 address.')
    return address

def start(session):
    d=BASE/'host'
    addr=vmnet()
    if addr!=(d/'address').read_text() or (d/'revoked').exists():raise ValueError('Create a fresh pairing.')
    ctx=context(d,True)
    guest=Guest(session)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_POST(self):
            try:
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=8192:raise ValueError()
                data=json.loads(self.rfile.read(n))
                result=guest.call(self.path[1:],data['body'],data['nonce'])
            except Exception:
                result=dict(error='Request declined. Use your Windows panel.')
            body=json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    class TLS(ThreadingHTTPServer):
        def get_request(self):
            sock,client=super().get_request()
            sock.settimeout(4)
            return ctx.wrap_socket(sock,server_side=True,do_handshake_on_connect=False),client
    server=TLS((addr,PORT),Handler)
    def revoke():
        with guest.lock:
            guest.revoked=True
            session.cancel()
            (d/'revoked').touch()
        server.shutdown()
        server.server_close()
        session.peer=None
    session.peer=revoke
    threading.Thread(target=server.serve_forever,daemon=True).start()

if __name__=='__main__':
    generate(BASE,vmnet())
    print('Pair created for seven days. Transfer only the guest directory privately:',BASE/'guest')
