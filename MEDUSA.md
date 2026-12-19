# MEDUSA - regole e scelte di progetto

## Regola fissa: controllo di skill e plugin
Ogni volta che si implementa, installa o aggiorna una skill o un plugin, prima di usarlo
scansionalo con SkillSpector (repository ufficiale: https://github.com/NVIDIA/skillspector):

    skillspector scan <cartella> --recursive --no-llm

- Installalo in un ambiente isolato, solo dal repository ufficiale NVIDIA.
- `--no-llm` non invia nulla all'esterno. La modalita' con modello va usata solo se l'utente lo chiede.
- Riporta i risultati in modo onesto: un punteggio statico non prova che una skill sia sicura o malevola.
  Leggi nel contesto i riscontri HIGH/CRITICAL prima di concludere.
- Se emerge qualcosa di serio (invio di dati all'esterno, istruzioni nascoste), fermati e avvisa l'utente.

## Regola fissa: merge delle PR
Il proprietario autorizza sempre l'assistente a unire le PR di questa repo (merge commit, come finora), senza chiedere ogni volta.
Prima di unire:
- controlla che la PR sia unibile e che i test non-Qt passino;
- se c'e' un conflitto, risolvilo sul branch della PR tenendo il lavoro di entrambe le parti, ritesta, poi unisci;
- dopo, dì all'utente cosa e' stato unito e cosa deve fare sul PC (`git pull`, riavvio dell'attivita' o di MEDUSA).
Non fare force-push su `main` e non cancellare branch o PR senza richiesta.

## Scelte di progetto
- MEDUSA e' in modalita' **Detect**: osserva, registra e apre casi. Le azioni
  (chiudere connessioni, terminare processi) restano manuali e con conferma. Prevent e' rinviato.
- Nell'interfaccia la scheda si chiama **Eventi**; internamente i record sono "casi" (tabella `cases`, `core/case_view.py`).
- Il collector (`core/detect.py`) e' un processo indipendente dalla GUI e salva in SQLite
  (`~/.medusa/detect.sqlite3`). L'agente IA futuro leggera' dall'archivio, non dalla GUI.
- L'agente usa solo strumenti di **sola lettura**. Se il modello e' offline, Detect continua a raccogliere.
- VirusTotal e' opzionale e spento di default: invia solo l'indicatore necessario.
- Il monitor dei file (`core/file_monitor.py`) NON e' un antivirus: non giudica se un file e' malevolo. Registra fatti
  (SHA-256, firma digitale, provenienza da Internet, cartella) sui file nuovi di tipo interessante; il rilevamento resta a
  Microsoft Defender. Descrizione pubblica onesta: "monitor di rete e di sicurezza locale". Mai scrivere "antivirus",
  "come Avast" o "il primo open source" nei testi pubblici.
- L'inventario dei dispositivi di rete (`core/lan_devices.py`, tabella `devices`) elenca chi e' presente sulla rete locale
  (IP, MAC, nome, produttore, tipo stimato). Vede CHI c'e', non cosa fa ogni dispositivo. Sonda solo reti IPv4 private fino a
  1024 indirizzi, con un pacchetto UDP per indirizzo; il tipo e' una stima e l'utente puo' correggerlo (`custom_name`,
  `custom_kind`). La prima scansione e' solo la base di partenza; dopo, un MAC mai visto apre l'evento `new_device`.
  L'elenco produttori IEEE si scarica solo su richiesta (`python -m core.lan_devices --update-oui`, oppure si importa un file
  scaricato col browser con `--import-oui`). Mai disattivare la verifica dei certificati HTTPS per aggirare un errore.
- Obiettivo di prodotto (decisione dell'utente): una mappa grafica 3D/animata con il router al centro e i dispositivi
  intorno (TV, telefoni, PC), eventi di sicurezza come segnalazioni sui nodi. Si costruisce dopo che i dati funzionano.
  Ispirarsi a uno stile sobrio e tecnico, senza usare logo, colori o diciture di enti reali (es. ACN).
- Il restyling completo della UI si fa alla fine.
- L'utente vuole capire ogni passaggio: spiega cosa fa ogni modifica e tieni distinti codice su GitHub,
  modifiche locali, test simulati e prove sul PC Windows.
