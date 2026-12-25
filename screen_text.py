"""Read the text of one explicitly selected PNG with Windows OCR, entirely in memory."""
import base64,struct,subprocess,time
import actions,tasks

# Only this constant runs as PowerShell. The PNG is fed separately on stdin.
OCR=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$converter=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
} | Select-Object -First 1
function Read-WinRtResult($operation,[type]$kind) {
    $task=$converter.MakeGenericMethod($kind).Invoke($null,@($operation))
    return $task.GetAwaiter().GetResult()
}
$english=[Windows.Globalization.Language]::new('en-US')
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($english)
if (-not $engine) {$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}
if (-not $engine) {exit 3}
$bytes=[Convert]::FromBase64String([Console]::In.ReadToEnd())
$memory=[IO.MemoryStream]::new($bytes)
$stream=[IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
try {
    $decoder=Read-WinRtResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap=Read-WinRtResult ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result=Read-WinRtResult ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    foreach ($line in $result.Lines) {[Console]::WriteLine($line.Text)}
} finally {
    if ($bitmap) {$bitmap.Dispose()}
    $stream.Dispose()
    $memory.Dispose()
}
'''

def read(image,stopped):
    prefix='data:image/png;base64,'
    if not isinstance(image,str) or not image.startswith(prefix) or len(image)>600000:
        raise ValueError('Choose a smaller PNG snapshot.')
    data=image[len(prefix):]
    try:
        raw=base64.b64decode(data,validate=True)
        if not raw.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'):raise ValueError()
        width,height=struct.unpack('>II',raw[16:24])
        if not 0<width<=1600 or not 0<height<=1600:raise ValueError()
    except (ValueError,struct.error):raise ValueError('Invalid snapshot dimensions or format.') from None
    if not tasks.win:raise ValueError('Local screen text requires Windows.')
    if stopped():raise ValueError('Stopped.')
    program=actions.SYS/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    try:
        with subprocess.Popen([str(program),'-NoLogo','-NoProfile','-NonInteractive','-Command',OCR],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW) as child:
            end=time.monotonic()+14
            content=data.encode('ascii')
            while True:
                if stopped() or time.monotonic()>end:
                    child.kill()
                    child.communicate()
                    raise ValueError('Stopped.' if stopped() else 'Windows text recognition timed out.')
                try:
                    output=child.communicate(input=content,timeout=.25)[0]
                    break
                except subprocess.TimeoutExpired:content=None
    except OSError:raise ValueError('Windows text recognition could not start.') from None
    if child.returncode==3:raise ValueError('Windows has no supported OCR language available.')
    if child.returncode:raise ValueError('Windows could not read this snapshot. Try a smaller, clearer window.')
    text=output.decode('utf8',errors='replace').strip()
    if not text:raise ValueError('No readable text detected. Try a closer view.')
    return text if len(text)<=16000 else text[:16000]+'\n[Text truncated]'
