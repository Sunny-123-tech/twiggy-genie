@echo off
setlocal
cd /d "%~dp0"
if not exist ".git\HEAD" goto missing
git --version || goto missing
gh --version || goto missing
git remote get-url origin >nul 2>&1
if not errorlevel 1 goto remote
git status --short
git log --oneline --max-count=10
echo Only the committed files in this history will be public.
echo Local edits need your own reviewed commits before publication.
gh auth status || gh auth login --web --git-protocol https
if errorlevel 1 goto failed
gh api user --jq .login
if errorlevel 1 goto failed
echo Create and push a new PUBLIC repository named twiggy-genie under this account?
choice /c YN /n /m "Y to publish, N to stop "
if errorlevel 2 exit /b 0
gh repo create twiggy-genie --public --source=. --remote=origin --push
if errorlevel 1 goto failed
:remote
git remote get-url origin
gh repo view --json url,visibility
echo Verify the URL and public visibility before submission.
pause
exit /b 0
:missing
echo Use an extracted copy with its .git directory, Git for Windows and GitHub CLI.
:failed
echo Check the message above. No existing repository will be overwritten by this launcher.
pause
exit /b 1
