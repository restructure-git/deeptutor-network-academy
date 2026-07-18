# Convenience wrapper around `python -m book_agent build`.
#
# Usage:
#   .\scripts\build_book.ps1
#   .\scripts\build_book.ps1 -Project projects/network-beginner -Mode generate -Llm ollama -Overwrite
#
# Always sets the UTF-8 environment variables book_agent (and DeepTutor)
# need on a Japanese Windows locale before running anything.

param(
    [string]$Project = "projects/network-beginner",
    [ValidateSet("assemble", "generate")]
    [string]$Mode = "assemble",
    [ValidateSet("ollama", "mock")]
    [string]$Llm = "ollama",
    [switch]$Overwrite,
    [switch]$ReviewWithLlm
)

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }

$cliArgs = @("-m", "book_agent", "build", "--project", $Project, "--mode", $Mode, "--llm", $Llm)
if ($Overwrite) { $cliArgs += "--overwrite" }
if ($ReviewWithLlm) { $cliArgs += "--review-with-llm" }

& $python @cliArgs
exit $LASTEXITCODE
