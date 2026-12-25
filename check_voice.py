"""Optional offline smoke test with synthetic Windows voices. No microphone or cloud."""
import base64
import io
import subprocess
import wave

import actions
import models
import server
import voice


SYNTH = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$null=[Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$s=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::new()
$m=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
} | Select-Object -First 1
$v=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object Language -eq 'LANGUAGE' | Select-Object -Last 1
if(!$v){throw 'Windows voice unavailable.'}
$s.Voice=$v
$text=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('SAMPLE'))
$op=$s.SynthesizeTextToStreamAsync($text)
$t=$m.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null,@($op))
$t.Wait()
$stream=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($t.Result)
$wav=[IO.MemoryStream]::new()
$stream.CopyTo($wav)
[Convert]::ToBase64String($wav.ToArray())
"""


def synthetic(language, text):
    script = SYNTH.replace('LANGUAGE', language).replace('SAMPLE', base64.b64encode(text.encode()).decode())
    encoded = subprocess.check_output(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script], timeout=15)
    with wave.open(io.BytesIO(base64.b64decode(encoded))) as source:
        if source.getparams()[:3] != (1, 2, 16000):
            raise ValueError('Test requires a 16 kHz mono Windows speech voice.')
        pcm = source.readframes(source.getnframes())
    out = io.BytesIO()
    with wave.open(out, 'wb') as dest:
        dest.setparams((1, 2, 16000, 0, 'NONE', ''))
        dest.writeframes(pcm + bytes(10000))
    return base64.b64encode(out.getvalue()).decode()


def main():
    if not voice.engine():
        raise SystemExit('Whisper runtime or model missing. See README.md.')
    session = server.Session()
    cases = ('Nyx.', 'Nix.', 'Hello.', 'What time is it?', 'What is using the most memory?', 'Stop.')
    passed = 0
    for phrase in cases:
        try:
            audio = synthetic('en-US', phrase)
            version = session.dispatch('cancel', {})['version']
            result = session.dispatch('voice', dict(audio=audio, language='en', version=version))
            text = result['text']
            heard = text.rstrip('!?.').casefold()
            if phrase in cases[:2]:
                ok = heard in ('nyx','nix','niks','knicks')
            else:
                ok = heard == phrase.rstrip('!?.').casefold()
            if phrase == cases[4]:
                ok = ok and actions.parse(text) == ('memory', '')
            if phrase == cases[5]:
                ok = ok and actions.parse(text) == ('stop', '')
            print(phrase, 'PASS' if ok else 'MISMATCH', result['ms'], 'ms', ascii(text[:52]), flush=True)
            passed += int(ok)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(phrase, 'Could not test this voice.', type(error).__name__)
    print('Cloud calls:', models.count())
    return 0 if passed == len(cases) and not models.count() else 1


if __name__ == '__main__':
    raise SystemExit(main())
