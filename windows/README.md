# Avvio automatico di MEDUSA Detect su Windows

Il collector (`core/detect.py`) e' un processo separato dal widget: continua a
registrare eventi anche quando la finestra e' chiusa. Questi script lo avviano
a ogni accesso a Windows.

## Installare

Dalla cartella del progetto, in PowerShell:

```powershell
.\windows\Register-MedusaDetectTask.ps1 -Start
```

Crea l'attivita' pianificata **MEDUSA Detect - Login**. Usa `pythonw.exe`
della virtualenv `.venv` (oppure `venv`) del progetto, senza finestra.
Se la virtualenv ha un altro nome o posizione: `-PythonW <percorso>`.
Se l'attivita' esiste gia': `-Force` per sostituirla.

Se Windows risponde "Accesso negato", apri PowerShell come amministratore e
ripeti il comando.

## Verificare

```powershell
Get-ScheduledTask -TaskName "MEDUSA Detect - Login" | Select-Object State
```

Lo stato deve essere `Running`. Gli eventi finiscono in
`%USERPROFILE%\.medusa\detect.sqlite3` e compaiono nella scheda **Eventi**
(pulsante **Aggiorna**).

Dopo un aggiornamento del codice (`git pull`), riavvia l'attivita':

```powershell
Stop-ScheduledTask -TaskName "MEDUSA Detect - Login"
Start-ScheduledTask -TaskName "MEDUSA Detect - Login"
```

## Rimuovere

```powershell
.\windows\Unregister-MedusaDetectTask.ps1
```

Non cancella l'archivio degli eventi. Per cancellare anche quello: `-RemoveData`.

## Limiti

- Parte **dopo l'accesso** dell'utente, non prima. Un avvio prima del login
  richiede un servizio Windows: un primo tentativo (WinSW + eseguibile
  PyInstaller) e' stato bloccato da Smart App Control perche' l'eseguibile non
  e' firmato, e non e' incluso in questa repo.
- Gli script non sono ancora stati provati su una macchina diversa da quella di
  sviluppo.
