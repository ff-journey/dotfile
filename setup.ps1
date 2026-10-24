# dotfiles setup script
# With Developer Mode enabled, symlinks work without admin.
# If Developer Mode is off, the script will auto-elevate via gsudo.
#
# Usage:
#   cd D:\dotfiles
#   .\setup.ps1

$dotfiles = Split-Path -Parent $MyInvocation.MyCommand.Path

# ── Check if we can create symlinks ─────────────────────────────────────────
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$devModePath = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
$devModeEnabled = (Get-ItemProperty -Path $devModePath -Name AllowDevelopmentWithoutDevLicense -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense -eq 1

if (-not $isAdmin -and -not $devModeEnabled) {
    Write-Host "Neither admin nor Developer Mode detected. Elevating via gsudo..." -ForegroundColor Yellow
    gsudo -- pwsh -File "$dotfiles\setup.ps1"
    exit $LASTEXITCODE
}

function New-Symlink($target, $link) {
    if (Test-Path $link -PathType Leaf) {
        $item = Get-Item $link -Force
        if ($item.LinkType -eq "SymbolicLink") {
            Write-Host "  already linked: $link" -ForegroundColor DarkGray
            return
        }
        $backup = "$link.bak"
        Move-Item $link $backup -Force
        Write-Host "  backed up: $link -> $backup" -ForegroundColor Yellow
    }
    $parentDir = Split-Path $link
    if (!(Test-Path $parentDir)) { New-Item -ItemType Directory -Path $parentDir -Force | Out-Null }
    New-Item -ItemType SymbolicLink -Path $link -Target $target -Force -ErrorAction Stop | Out-Null
    Write-Host "  linked: $link" -ForegroundColor Green
}

function New-DirSymlink($target, $link) {
    if (Test-Path $link) {
        $item = Get-Item $link -Force
        # Junction 也算已链接：目录联接（mklink /J）不需要 admin/Developer Mode，
        # 所以非提权环境下建立的链接是 Junction 而非 SymbolicLink。不认它会导致
        # 每次跑 setup.ps1 都"backed up"一次，制造一堆 .bak 噪音。
        if ($item.LinkType -in @("SymbolicLink", "Junction")) {
            Write-Host "  already linked: $link ($($item.LinkType))" -ForegroundColor DarkGray
            return
        }
        $backup = "$link.bak"
        Move-Item $link $backup -Force
        Write-Host "  backed up: $link -> $backup" -ForegroundColor Yellow
    }
    $parentDir = Split-Path $link
    if (!(Test-Path $parentDir)) { New-Item -ItemType Directory -Path $parentDir -Force | Out-Null }
    New-Item -ItemType SymbolicLink -Path $link -Target $target -Force -ErrorAction Stop | Out-Null
    Write-Host "  linked: $link" -ForegroundColor Green
}

Write-Host "`n=== dotfiles setup ===" -ForegroundColor Cyan

# PowerShell 7 profile
$psProfile = "$env:USERPROFILE\Documents\PowerShell\Microsoft.PowerShell_profile.ps1"
New-Symlink "$dotfiles\powershell\Microsoft.PowerShell_profile.ps1" $psProfile

# Windows Terminal settings
$wtSettings = "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
New-Symlink "$dotfiles\terminal\settings.json" $wtSettings

# Claude Code skills (user-created only)
$claudeSkillDotfiles = "$env:USERPROFILE\.claude\skills\dotfiles"
New-DirSymlink "$dotfiles\claude\skills\dotfiles" $claudeSkillDotfiles

$claudeSkillCreator = "$env:USERPROFILE\.claude\skills\skill-creator"
New-DirSymlink "$dotfiles\claude\skills\skill-creator" $claudeSkillCreator

$claudeSkillLearnerCreator = "$env:USERPROFILE\.claude\skills\project-learner-creator"
New-DirSymlink "$dotfiles\claude\skills\project-learner-creator" $claudeSkillLearnerCreator

$claudeSkillPreviewCreator = "$env:USERPROFILE\.claude\skills\project-preview-creator"
New-DirSymlink "$dotfiles\claude\skills\project-preview-creator" $claudeSkillPreviewCreator

$claudeSkillInterviewCreator = "$env:USERPROFILE\.claude\skills\interview-prep-creator"
New-DirSymlink "$dotfiles\claude\skills\interview-prep-creator" $claudeSkillInterviewCreator

$claudeSkillBootstrap = "$env:USERPROFILE\.claude\skills\bootstrap"
New-DirSymlink "$dotfiles\claude\skills\bootstrap" $claudeSkillBootstrap

$claudeSkillBilateralReview = "$env:USERPROFILE\.claude\skills\bilateral-review"
New-DirSymlink "$dotfiles\claude\skills\bilateral-review" $claudeSkillBilateralReview

# Claude Code user-level subagents + the hooks that gate them.
# 这两个目录原先是本机真目录、不在版本库、不在本脚本 —— 即"承保评审留痕的那套
# 机关自己无版本、无基线、无部署"（2026-10-14 第 1 轮双边评审的承重发现）。
# 现状（如实，勿写成"已纳管"）：**部署已闭**（即下方两行 + New-DirSymlink 容忍
# Junction）；**版本化未闭** —— `claude/agents/`、`claude/hooks/` 在 git 里仍是
# untracked（`git ls-files` 为空），需要一次 commit 才真有 diff 基线。
# 第 2 轮评审把"已纳管"判为 over-claim：披露在会话里、断言在产物里，留下来的
# 是产物。连带后果：新机 clone 后若尚未 commit，下方两行会对不存在的 target
# 建链（-ErrorAction Stop），评审方与它的两个闸一起缺席。
# 注意 agents/*.md 的 frontmatter 用 $HOME 引用 hooks/，故两者必须成对部署。
$claudeAgents = "$env:USERPROFILE\.claude\agents"
New-DirSymlink "$dotfiles\claude\agents" $claudeAgents

$claudeHooks = "$env:USERPROFILE\.claude\hooks"
New-DirSymlink "$dotfiles\claude\hooks" $claudeHooks

Write-Host "`nDone! Restart your terminal to apply changes.`n" -ForegroundColor Cyan
