"""Editable Windows launch actions compiled to the existing keyboard macro format."""
import os
from pathlib import Path
from urllib.parse import urlsplit

MODES={'url':'Webseite öffnen','app':'Programm starten','gimp':'GIMP-Vorlage öffnen'}
BROWSERS={'Standardbrowser':'','Google Chrome':'chrome.exe','Microsoft Edge':'msedge.exe','Mozilla Firefox':'firefox.exe','Eigener Browser':None}

COMMAND_RUNNERS=frozenset({'cmd','cmd.exe','python','python.exe','pythonw','pythonw.exe',
                             'py','py.exe','powershell','powershell.exe','pwsh','pwsh.exe',
                             'schtasks','schtasks.exe'})

def clean(value,label,required=True,allow_quotes=False):
    if not isinstance(value,str) or (required and not value.strip()):
        raise ValueError(f'Bitte {label} eingeben.')
    if any(ord(c)<32 for c in value) or (not allow_quotes and '"' in value):
        raise ValueError(f'{label} enthält ein unzulässiges Anführungs- oder Steuerzeichen.')
    return value.strip()

def quote(value):return '"'+value+'"'

def _is_command_line(target):
    parts=target.split(None,1)
    if len(parts)>1 and parts[0].lower() in COMMAND_RUNNERS:
        return True
    return '"' in target

def _app_command(target,arguments):
    if _is_command_line(target):
        head=target
    else:
        lower=target.lower()
        if lower.endswith('.py'):
            head='python '+quote(target)
        elif lower.endswith('.pyw'):
            head='pythonw '+quote(target)
        else:
            head=quote(target)
    return head+(' '+arguments.strip() if arguments.strip() else '')

def launcher_command(config):
    if not isinstance(config,dict) or config.get('version')!=1 or config.get('mode') not in MODES:
        raise ValueError('Unbekannte Öffnen-Aktion.')
    delay=config.get('wait_ms',800)
    if type(delay) is not int or not 200<=delay<=5000:
        raise ValueError('Die Wartezeit muss zwischen 200 und 5000 ms liegen.')
    mode=config['mode']
    target=clean(config.get('target'),'das Ziel',allow_quotes=(mode=='app'))
    if mode=='url':
        url=urlsplit(target)
        if url.scheme not in ('http','https') or not url.hostname or any(c.isspace() for c in target):
            raise ValueError('Bitte eine vollständige http://- oder https://-Adresse ohne Leerzeichen eingeben.')
        program=clean(config.get('program',''),'den Browser',required=False)
        return (quote(program)+' ' if program else '')+quote(target)
    if mode=='gimp':
        program=clean(config.get('program'),'das GIMP-Programm')
        as_new=config.get('as_new',True)
        if type(as_new) is not bool:raise ValueError('Ungültige Vorlagenoption.')
        return quote(program)+(' --as-new ' if as_new else ' ')+quote(target)
    arguments=config.get('arguments','')
    if not isinstance(arguments,str) or any(ord(c)<32 for c in arguments):
        raise ValueError('Programmparameter dürfen keine Zeilenumbrüche oder Steuerzeichen enthalten.')
    return _app_command(target,arguments)

def launcher_steps(config):
    from key_actions import text_key_steps
    command=launcher_command(config)
    # Win+R, wait for the Run window, select its previous contents, type the
    # reviewed command and confirm. No shell helper or companion is required.
    steps=[[1,0x0815],[4,config.get('wait_ms',800)],[1,0x0104],[4,80]]
    for char in command:steps.extend([list(step) for step in text_key_steps(char)])
    steps.append([1,40])
    return steps

def detected_gimp():
    for env in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
        directory=os.environ.get(env)
        if not directory:continue
        root=Path(directory)
        for pattern in ('GIMP*/bin/gimp-3.exe','GIMP*/bin/gimp-3.0.exe','GIMP*/bin/gimp-2.10.exe'):
            candidate=next(root.glob(pattern),None)
            if candidate:return str(candidate)
    return 'gimp-3.exe'

def launch_entry(identifier,name,config,storage='sd'):
    from key_actions import compile_entry
    entry={'id':identifier,'name':name,'kind':'macro','storage':storage,'launcher':dict(config),'steps':launcher_steps(config)}
    compile_entry(entry)
    return entry
