"""NEXUS's own certificate, so that his iPhone can talk to this laptop over the home Wi-Fi without any company in between.
An iPhone has to trust the root once. The key of that root is never written down: after make() nobody, not even NEXUS, can sign another certificate with it.
So a stolen laptop can not be used to fake other websites on his phone."""
import datetime,hashlib,os
DAYS=800        # an iPhone refuses own certificates that last longer than 825 days
def there():
    try:import cryptography
    except ImportError:raise ValueError('This needs the Python package "cryptography". Install it with: pip install cryptography') from None
def make(folder,names):
    """nexus.pem (key and certificate of the server) and nexus.crt (the root for the phone)."""
    there()
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization as s
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID
    now=datetime.datetime.now(datetime.timezone.utc);root,own=ec.generate_private_key(ec.SECP256R1()),ec.generate_private_key(ec.SECP256R1())
    name=lambda text:x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,text)])
    usage=lambda **on:x509.KeyUsage(**{k:k in on for k in ('digital_signature','content_commitment','key_encipherment','data_encipherment','key_agreement','key_cert_sign','crl_sign','encipher_only','decipher_only')})
    base=lambda who,key:x509.CertificateBuilder().subject_name(name(who)).issuer_name(name('NEXUS at home')).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=DAYS))
    above=x509.SubjectKeyIdentifier.from_public_key(root.public_key())
    top=base('NEXUS at home',root).add_extension(x509.BasicConstraints(True,0),True).add_extension(usage(key_cert_sign=1,crl_sign=1),True).add_extension(above,False).sign(root,hashes.SHA256())
    leaf=(base(names[0],own).add_extension(x509.BasicConstraints(False,None),True).add_extension(usage(digital_signature=1),True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False).add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]),False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(own.public_key()),False).add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(above),False).sign(root,hashes.SHA256()))
    folder.mkdir(parents=True,exist_ok=True)
    for file,raw in (('nexus.pem',own.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption())+leaf.public_bytes(s.Encoding.PEM)),('nexus.crt',top.public_bytes(s.Encoding.DER))):
        t=folder/(file+'.tmp');t.write_bytes(raw);os.replace(t,folder/file)
def fits(folder,name):
    """Is there a certificate for this name that still lasts a month?"""
    there()
    from cryptography import x509
    try:c=x509.load_pem_x509_certificate((folder/'nexus.pem').read_bytes());(folder/'nexus.crt').stat()
    except (OSError,ValueError):return False
    return name in c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName) and c.not_valid_after_utc>datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=30)
def mark(folder):
    """The fingerprint, as the iPhone shows it: with this he sees that he got the right one."""
    h=hashlib.sha256((folder/'nexus.crt').read_bytes()).hexdigest().upper();return ' '.join(h[i:i+2] for i in range(0,64,2))
