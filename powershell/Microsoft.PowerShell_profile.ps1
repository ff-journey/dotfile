# Herdr uses a truecolor PTY even when its core inherited NO_COLOR.
if ($env:HC_TERMINAL_ID -and $env:TERM_PROGRAM -eq 'ghostty' -and $env:COLORTERM -eq 'truecolor') {
    Remove-Item Env:NO_COLOR -ErrorAction SilentlyContinue
}

Set-Alias ll Get-ChildItem
function which($cmd) { Get-Command $cmd | Select-Object -ExpandProperty Source }
function grep { Select-String @args }
function agyy { agy --dangerously-skip-permissions @args }

# Interactive-only UI setup (skip in redirected/non-interactive shells to avoid errors & startup overhead)
if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected) {
    Set-PSReadLineKeyHandler -Key Tab -Function MenuComplete
    Set-PSReadLineKeyHandler -Key UpArrow -Function HistorySearchBackward
    Set-PSReadLineKeyHandler -Key DownArrow -Function HistorySearchForward
    Set-PSReadLineOption -PredictionSource History
    Set-PSReadLineOption -PredictionViewStyle ListView  # 或者 InlineView
    Set-PSReadLineOption -HistoryNoDuplicates
    Set-PSReadLineOption -MaximumHistoryCount 10000
    Set-PSReadLineOption -Colors @{
        Command   = 'Cyan'
        Parameter = 'DarkCyan'
        String    = 'Green'
        Error     = 'Red'
    }
    # Single oh-my-posh init (add --config "$env:POSH_THEMES_PATH/paradox.omp.json" if you prefer paradox)
    oh-my-posh init pwsh | Invoke-Expression
}

# Lazy-load conda: keeps default base python on PATH with 0ms startup cost,
# and initializes full conda hook on first `conda` invocation.
$__condaRoot = "G:\tool\conda\py310"
if (Test-Path "$__condaRoot\Scripts\conda.exe") {
    if ($env:Path -notlike "*$__condaRoot*") {
        $env:Path = "$__condaRoot;$__condaRoot\Scripts;$__condaRoot\Library\bin;$env:Path"
    }
    function global:conda {
        Remove-Item Function:\conda -ErrorAction SilentlyContinue
        (& "G:\tool\conda\py310\Scripts\conda.exe" "shell.powershell" "hook") | Out-String | Where-Object { $_ } | Invoke-Expression
        conda @args
    }
}
