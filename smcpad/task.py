"""Scheduled task that starts the supervisor at sign-in and revives it if it dies."""
import subprocess
import sys
from pathlib import Path

from . import config

NAME = "SMC-PAD Shortcuts"

INSTALL = """
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute {python} -Argument '-m smcpad supervise' `
    -WorkingDirectory {home}
$everyMinute = New-ScheduledTaskTrigger -Once -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Minutes 1)
$atSignIn = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$task = @{{ TaskName = {name}; Action = $action; Settings = $settings; Principal = $principal
           Description = 'Keeps SMC-PAD Shortcuts running'; Force = $true }}
try {{
    Register-ScheduledTask @task -Trigger $atSignIn, $everyMinute | Out-Null
    'Installed: starts at sign-in.'
}} catch {{
    # Some accounts may not create sign-in triggers; the other one covers it.
    Register-ScheduledTask @task -Trigger $everyMinute | Out-Null
    'Installed: starts within one minute of signing in.'
}}
Start-ScheduledTask -TaskName {name}
"""


def quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def powershell(script):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "$ErrorActionPreference = 'Stop'\n" + script],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise SystemExit(result.stderr.strip() or "PowerShell failed")
    return result.stdout.strip()


def install():
    python = Path(sys.executable).with_name("pythonw.exe")
    return powershell(INSTALL.format(python=quote(python), home=quote(config.HOME),
                                     name=quote(NAME)))


def start():
    powershell(f"Enable-ScheduledTask -TaskName {quote(NAME)} | Out-Null\n"
               f"Start-ScheduledTask -TaskName {quote(NAME)}")
    return "Started."


def stop():
    # Disabled as well, or the task would bring it back within a minute.
    powershell(f"Disable-ScheduledTask -TaskName {quote(NAME)} | Out-Null\n"
               f"Stop-ScheduledTask -TaskName {quote(NAME)}")
    return 'Stopped, also for the next sign-in. Run "smcpad start" to turn it back on.'


def uninstall():
    powershell(f"Stop-ScheduledTask -TaskName {quote(NAME)}\n"
               f"Unregister-ScheduledTask -TaskName {quote(NAME)} -Confirm:$false")
    return "Uninstalled. Your settings were kept."


def state():
    return powershell(f"$t = Get-ScheduledTask -TaskName {quote(NAME)} -ErrorAction "
                      "SilentlyContinue; if ($t) { [string]$t.State } else { 'Not installed' }")
