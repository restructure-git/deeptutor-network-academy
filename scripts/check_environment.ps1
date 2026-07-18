# Prints the local environment state relevant to book_agent (and DeepTutor
# itself): Python, the book_agent venv, Ollama, and git status. Read-only --
# never installs or modifies anything.

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

Write-Host "=== Python ===" -ForegroundColor Cyan
python --version

Write-Host "`n=== book_agent venv (.venv) ===" -ForegroundColor Cyan
if (Test-Path ".venv\Scripts\python.exe") {
    & ".venv\Scripts\python.exe" -m pip list 2>$null | Select-String -Pattern "PyYAML|pytest"
} else {
    Write-Host "見つかりません。'python -m venv .venv' で作成し、"
    Write-Host "'.venv\Scripts\python.exe -m pip install -r requirements-dev.txt' を実行してください。"
}

Write-Host "`n=== deeptutor (pip) ===" -ForegroundColor Cyan
try {
    pip show deeptutor 2>$null
} catch {
    Write-Host "deeptutor はこのPython環境にインストールされていません（book_agent単体では不要です）。"
}

Write-Host "`n=== Ollama ===" -ForegroundColor Cyan
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
    ollama --version
    Write-Host "インストール済みモデル:"
    ollama list
} else {
    Write-Host "ollama コマンドが見つかりません。generateモードを使う場合は https://ollama.com からインストールしてください。"
}

Write-Host "`n=== git ===" -ForegroundColor Cyan
git branch --show-current
git status --short
