# GitHub 업로드 스크립트 (gh 로그인 후 실행)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "GitHub 로그인이 필요합니다. 브라우저에서 인증합니다..."
    gh auth login --hostname github.com --git-protocol https --web
}

$repo = "furss123/universal-macro"
$exists = gh repo view $repo 2>$null
if ($LASTEXITCODE -ne 0) {
    gh repo create universal-macro --public --source=. --remote=origin --description "Windows keyboard/mouse macro (Python)"
} else {
    if (-not (git remote get-url origin 2>$null)) {
        git remote add origin "https://github.com/$repo.git"
    }
    git push -u origin main
}

Write-Host ""
Write-Host "저장소 주소: https://github.com/$repo"
Write-Host "Actions:     https://github.com/$repo/actions"
