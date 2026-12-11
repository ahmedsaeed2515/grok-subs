# Record with: vhs docs/demo.tape   (run from the repository root; needs vhs, ttyd, ffmpeg)
# Everything shown is real command output. The dry run makes no network call and needs no key.
Output docs/demo.gif

Set Shell "powershell"
Set FontSize 16
Set Width 1150
Set Height 760
Set Padding 16
Set TypingSpeed 45ms

Hide
Type "$env:PATH = (Resolve-Path .venv\Scripts).Path + ';' + $env:PATH; $d = New-Item -ItemType Directory -Force (Join-Path $env:TEMP 'grok-subs-demo'); Set-Content (Join-Path $d 'clip.mp4') 'placeholder'; Copy-Item examples\sample-output\sample.en.srt $d; Set-Location $d; [Console]::OutputEncoding = [Text.Encoding]::UTF8; function prompt { '$ ' }; Clear-Host"
Enter
Sleep 2s
Show

Type "grok-subs --help"
Enter
Sleep 9s
Hide
Type "Clear-Host"
Enter
Show

Type "grok-subs transcribe clip.mp4 --lang ar-EG --dry-run"
Enter
Sleep 8s
Hide
Type "Clear-Host"
Enter
Show

Type "Get-Content sample.en.srt -Encoding UTF8"
Enter
Sleep 5s
