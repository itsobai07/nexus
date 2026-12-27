$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8
$q=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:NYX_PHOTO))|ConvertFrom-Json
Add-Type -AssemblyName PresentationCore,WindowsBase,System.Runtime.WindowsRuntime
$o=[ordered]@{};$file=$q.file
try{
if($q.page){
 # One page of a PDF, drawn by Windows itself.
 $null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime];$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime];$null=[Windows.Data.Pdf.PdfPageRenderOptions,Windows.Data.Pdf,ContentType=WindowsRuntime]
 $tasks=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
 $as=@($tasks|Where-Object{$_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];$do=@($tasks|Where-Object{!$_.IsGenericMethod})[0]
 function Wait($x,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($x));$null=$k.Wait(20000);$k.Result}
 $f=Wait ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file)) ([Windows.Storage.StorageFile]);$d=Wait ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($f)) ([Windows.Data.Pdf.PdfDocument])
 $o.pages=[int]$d.PageCount;if($q.page -gt $d.PageCount){throw 'nopage'}
 $p=$d.GetPage([uint32]($q.page-1));$m=New-Object IO.MemoryStream;$ras=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($m);$r=New-Object Windows.Data.Pdf.PdfPageRenderOptions;$r.DestinationWidth=[uint32]$q.wide
 $k=$do.Invoke($null,@($p.RenderToStreamAsync($ras,$r)));$null=$k.Wait(20000);$m.Position=0;$s=$m
}else{$s=[IO.File]::OpenRead($file)}
$dec=[Windows.Media.Imaging.BitmapDecoder]::Create($s,'PreservePixelFormat','OnLoad');$b=$dec.Frames[0];$o.width=$b.PixelWidth;$o.height=$b.PixelHeight;$turn=1
$meta=$b.Metadata;function Ask($k){try{$meta.GetQuery($k)}catch{$null}}
if($meta -and !$q.page){
 try{$o.camera=(@($meta.CameraManufacturer,$meta.CameraModel)|Where-Object{$_}) -join ' '}catch{};try{$o.taken=$meta.DateTaken}catch{}
 $t=Ask '/app1/ifd/{ushort=274}';if($t){$turn=[int]$t}
 function Deg($a){$v=0.0;$k=1.0;foreach($x in $a){$u=[BitConverter]::GetBytes($x);$n=[double][BitConverter]::ToUInt32($u,0);$e=[double][BitConverter]::ToUInt32($u,4);if($e){$v+=$n/$e*$k};$k/=60};$v}
 $la=Ask '/app1/ifd/gps/{ushort=2}';$lo=Ask '/app1/ifd/gps/{ushort=4}'
 if($la -and $lo){$y=Deg $la;$x=Deg $lo;if((Ask '/app1/ifd/gps/{ushort=1}') -eq 'S'){$y=-$y};if((Ask '/app1/ifd/gps/{ushort=3}') -eq 'W'){$x=-$x};$c=[Globalization.CultureInfo]::InvariantCulture;$o.place=$y.ToString('0.00000',$c)+', '+$x.ToString('0.00000',$c)}
}
$src=$b
if($q.crop){$c=$q.crop;$w0=$b.PixelWidth;$h0=$b.PixelHeight;$rect=New-Object Windows.Int32Rect ([int][Math]::Floor($w0*$c[0]/1000)),([int][Math]::Floor($h0*$c[1]/1000)),([Math]::Max(1,[int][Math]::Floor($w0*($c[2]-$c[0])/1000))),([Math]::Max(1,[int][Math]::Floor($h0*($c[3]-$c[1])/1000)));$src=New-Object Windows.Media.Imaging.CroppedBitmap $src,$rect}
$z=[Math]::Min(1,$q.wide/[Math]::Max($src.PixelWidth,$src.PixelHeight));$g=New-Object Windows.Media.TransformGroup;$g.Children.Add((New-Object Windows.Media.ScaleTransform $z,$z));$a=@{3=180;6=90;8=270}[$turn];if($a){$g.Children.Add((New-Object Windows.Media.RotateTransform $a))}
$w=New-Object Windows.Media.Imaging.TransformedBitmap $src,$g
# What is see-through becomes white, otherwise a drawing would be black on black.
$v=New-Object Windows.Media.DrawingVisual;$x=$v.RenderOpen();$box=New-Object Windows.Rect 0,0,$w.PixelWidth,$w.PixelHeight;$x.DrawRectangle([Windows.Media.Brushes]::White,$null,$box);$x.DrawImage($w,$box);$x.Close()
$t=New-Object Windows.Media.Imaging.RenderTargetBitmap $w.PixelWidth,$w.PixelHeight,96,96,([Windows.Media.PixelFormats]::Pbgra32);$t.Render($v)
$e=New-Object Windows.Media.Imaging.JpegBitmapEncoder;$e.QualityLevel=82;$e.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($t));$out=[IO.File]::Create($q.to);$e.Save($out);$out.Close();$s.Close()
}catch{$o.failed=[string]$_.Exception.Message}
[Console]::Write((ConvertTo-Json $o -Compress))
