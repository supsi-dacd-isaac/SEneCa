# SEneCa — modello SURE per la transizione energetica in Ticino

Webapp Streamlit costruita sul modello di system dynamics **SURE**, che simula la
transizione energetica del Canton Ticino dal 2011 al 2050: adozione del
fotovoltaico e delle batterie residenziali, risanamento degli edifici e
sostituzione dei sistemi di riscaldamento, elettrificazione della mobilita',
bilancio orario del sistema elettrico e ricadute sul prezzo dell'elettricita'.

Il modello è sviluppato in Vensim (`Vensim/SURE.mdl`, con la calibrazione
dell'11 novembre 2026). La webapp usa una traduzione diretta Vensim → Julia
(`sure_native`), senza PySD: il build `sure_native/generated` è nel
repository con i suoi checksum ed è validato contro Vensim DSS su 76 scenari.
I dati `data-v4.0.0` contengono 14.193 simulazioni distinte per 14.201
configurazioni delle pagine (PV e batterie 648, riscaldamento 225, veicoli 144,
elettricità 384) e 12.800 combinazioni di policy mix e incertezza con nove KPI.
Il backend Python/PySD e il build `sure_julia/generated` restano selezionabili
con `SURE_BACKEND` e `SURE_JULIA_MODEL`. Procedura: [sure_native/README.md](sure_native/README.md);
staging su Elettra: [deploy/STAGING.md](deploy/STAGING.md).

La release precedente (`v0.6.0`, dati `data-v3.0.0`) usava la traduzione PySD
di SURE v8 (`sure-v8-nr-calendar-2`), verificata con 427 confronti
Python–Julia ma senza equivalenza con Vensim nativo: vedi il
[rapporto v8](docs/validation/v8-release.md) e la [guida Julia](docs/julia-production.md).
La linea EMS è un progetto separato, con modello, dati e release dedicati.


## Documentazione tecnica

Dalla Home si accede al manuale online e al PDF nella lingua selezionata.
I [sorgenti Quarto e le istruzioni di modifica](documentation/README.md)
sono comuni alle due edizioni. È disponibile anche il [PDF italiano](SEneCa_documentation.pdf).

## Contesto e finanziamenti

Il modello SEneCa e questa applicazione sono stati sviluppati dalla SUPSI
nell'ambito del [caso di studio del Canton Ticino](https://sweet-sure.ch/case-studies/)
del progetto [SWEET SURE – Sustainable and Resilient Energy for Switzerland](https://sweet-sure.ch/).
Il progetto è coordinato dal Paul Scherrer Institut e finanziato dall'Ufficio
federale dell'energia (UFE) attraverso il programma SWEET (contratto n. SI/502266-01).

Lo sviluppo ha inoltre beneficiato del sostegno della Fondazione Aldo e Cele Daccò
attraverso il finanziamento dell'[Area strategica transdisciplinare LowCarbon della SUPSI](https://www.supsi.ch/tlcs).

## Licenza

Questo repository è distribuito con licenza MIT; vedi [LICENSE](LICENSE).

## Requisiti

- Docker per l'ambiente completo, con Python 3.11.8 e Julia 1.10.12 bloccati
- Python 3.11.8 per l'esecuzione da sorgenti con il backend Python
- I dati binari sono distribuiti nella [release dati pinata](data-release.json),
  non nel checkout Git corrente; Git LFS non serve per i nuovi cloni
- Vensim DSS con `vendll64.dll` serve solo per i confronti con il motore
  Vensim e la relativa estrazione delle costanti; il batch Julia non lo richiede

## Installazione

```bash
git clone https://github.com/supsi-dacd-isaac/SEneCa.git
cd SEneCa

python scripts/data_release.py fetch
python scripts/data_release.py verify
python -m venv .venv
.venv\Scripts\activate        # su Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

## Avvio della webapp

```bash
SURE_BACKEND=python streamlit run server.py
```

Questo comando usa l'ambiente Python installato sopra. Per Julia usare
l'immagine Docker, che contiene già runtime, dipendenze e modello tradotto.
`SURE_BACKEND=julia` è il default nell'immagine; `SURE_BACKEND=python` seleziona
esplicitamente l'altro motore. Errori Julia non provocano un cambio automatico
di backend. Preparazione, validazione e batch sono descritti nella
[guida Julia](docs/julia-production.md).

La cartella di progetto deve essere sul `PYTHONPATH`; da Windows PowerShell:

```powershell
$env:PYTHONPATH = $PWD
$env:SURE_BACKEND = "python"
.venv\Scripts\python.exe -m streamlit run server.py
```

Se il download dei dati fallisce o un checksum non corrisponde, l'avvio va
interrotto: non utilizzare vecchi file LFS come alternativa. Per versioni e
aggiornamenti dei dati vedi [la guida alle release dati](docs/data-releases.md).

## Docker

Per provare le modifiche dell'interfaccia con il runtime Julia e i dati della
release `v0.7.1`, senza ricompilare il modello:

```bash
docker compose -f docker-compose.local.yml up -d
```

L'app è disponibile su `http://localhost:8502` (solo sul computer locale).
`SENECA_LOCAL_PORT` cambia la porta. Il container `seneca-streamlit-local`
legge le pagine, i renderer e i contenuti dal checkout corrente, in sola
lettura; le equazioni, il modello Julia compilato e i dati restano quelli
dell'immagine. Questa modalità serve per modifiche all'interfaccia: per
cambiamenti alle equazioni o alle dipendenze usare la build completa sotto.

Le pagine live e precalcolate condividono KPI e radar; gli indici di equità
live usano gli stessi limiti di riferimento dei precalcolati. I grafici
compatibili permettono di scegliere valori annui/cumulati e mostrare i dati
storici. Per la potenza FV, il punto annuo `t` rappresenta l'incremento da
`t` a `t+1`: il 2050 resta senza incremento perché manca il punto 2051.
I cumulati di flussi sommano gli anni visibili, incluso quello indicato;
non sostituiscono gli stock del modello né i KPI esistenti. Le adozioni
storiche in numero di edifici hanno un confronto dedicato, separato dai MW.

Per lo sviluppo locale, dopo `python scripts/data_release.py fetch`, il Compose
principale costruisce l'immagine dal codice corrente:

```bash
docker compose up --build -d
```

Per la produzione, il Compose dedicato usa l'immagine pubblica su GHCR e non
richiede i dati nel checkout locale. Il tag predefinito è `latest`:

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

Una nuova release non aggiorna da sola il container in esecuzione: l'operatore
esegue questi comandi quando decide di distribuire la versione. Per fissare
una versione o fare rollback, impostare `SENECA_IMAGE_TAG=v0.6.0` (o un altro
tag pubblicato) prima dei comandi. Per ripristinare `v0.1.1` impostare anche
`SURE_VARIANT=v3` e `SURE_BACKEND=python`; v0.2.0–v0.3.1 usano `SURE_VARIANT=v6`;
v0.4.0–v0.5.0 usano v7 e v0.6.0 usa v8. Anche un override di variante
presente nel file ambiente deve corrispondere all'immagine scelta.
`SENECA_PORT` cambia la porta host, che di
default è 8501. Entrambi i Compose leggono la chiave CARTO solo a runtime.

### Controlli PR e pubblicazione

Le PR eseguono i test unitari e dell'interfaccia con Python e dati bloccati,
senza costruire le immagini o compilare Julia. Un nuovo push annulla il
controllo della versione precedente della stessa PR.

Le candidate `vX.Y.Z-rc.N` si pubblicano come prerelease dal ramo
`release-X.Y.Z` aggiornato con `main`. Solo una versione stabile da `main`
aggiorna il tag `latest`. Per entrambe le pubblicazioni occorre
[allegare i manuali verificati](documentation/README.md#pubblicare-una-nuova-edizione).

Le release codice costruiscono e verificano le immagini AMD64 e ARM64 una sola
volta, inclusi confronto numerico Python–Julia, invarianti fisici, interfaccia
e avvio reale del server. Vengono pubblicate esattamente le immagini verificate.
Per modifiche a modello, runtime, dipendenze o Docker, eseguire anche il workflow
`Build and publish SEneCa image` manualmente sul branch prima del merge:

```bash
gh workflow run docker-release.yml --ref NOME_BRANCH
```

Questo controllo manuale non pubblica immagini. La cache delle dipendenze e del
modello è condivisa su GHCR per architettura; soltanto release e controlli su
`main` possono aggiornarla. Il primo ciclo deve popolarla; i successivi la
riutilizzano. Le pagine dell'app vengono copiate dopo la traduzione, così una
modifica a una pagina non invalida la costruzione del modello.

### Contatti e segnalazioni

Il pulsante nella barra laterale apre un modulo in italiano, inglese, francese
o tedesco. Rimane nascosto se la configurazione è assente o incompleta.
Ogni segnalazione di bug include automaticamente pagina, lingua, versioni,
data e ora e i parametri disponibili dello scenario corrente. L’utente può
consultare il riepilogo prima dell’invio. Le altre richieste escludono
questi dettagli.

Fornire le variabili elencate in [.env.example](.env.example) al processo
Streamlit. I Compose caricano `.env` all’avvio. Conservare i segreti fuori
dal repository e dalle immagini. Per aggiornare i destinatari riavviare il
processo con il nuovo ambiente o ricreare il container.

- `CONTACT_RECIPIENTS` accetta indirizzi separati da virgole.
  `BUG_REPORT_RECIPIENTS` può specificare una lista diversa per i bug.
  Se è vuota, tutti i messaggi usano la lista generale.
- `CONTACT_SMTP_SENDER` richiede l’indirizzo autorizzato dal server SMTP.
  La risposta va all’indirizzo dell’utente tramite `Reply-To`. La lista dei
  destinatari resta fuori dalle intestazioni. Usare `starttls` per TLS
  esplicito o `ssl` per TLS implicito.
- Usare una [chiave web reCAPTCHA a punteggio](https://docs.cloud.google.com/recaptcha/docs/create-key-website)
  distinta per ambiente con verifica del dominio attiva. `RECAPTCHA_HOSTNAME`
  è il nome host esatto, senza schema, porta o percorso. La chiave API del
  server va limitata alla reCAPTCHA Enterprise API. Solo la chiave del sito
  è pubblica.
- Lo script di Google viene caricato al primo invio valido. Il server verifica
  token, dominio, azione `contact_submit` e punteggio (soglia predefinita 0,5).
  La richiesta di verifica non contiene il testo né l’indirizzo email del modulo.
  Un errore di verifica o una quota esaurita blocca l’invio.
- Per processo, in dieci minuti sono consentiti cinque tentativi per indirizzo IP
  visto da Streamlit e sessanta complessivi. Il controllo dei duplicati usa
  impronte temporanee in memoria. Verificare l’indirizzo visto dietro un proxy
  prima della pubblicazione. L’app non salva un archivio delle segnalazioni.

I test in `tests/test_contact.py` simulano Google e SMTP. Una prova completa
richiede un browser sul dominio autorizzato e una casella di prova.

### Mappa CARTO

La mappa nella pagina "Approccio System Dynamics" usa una chiave CARTO
Basemaps. Copia `.env.example` in `.env` nella cartella del progetto e inserisci
la tua `CARTO_API_KEY`, oppure imposta la stessa variabile nell'ambiente prima
di avviare Streamlit. `.env` è escluso da Git. La chiave viene aggiunta alle
richieste delle tile effettuate dal browser, quindi resta visibile a chi usa la
pagina: limita il suo utilizzo nel pannello CARTO.

## Struttura

| Percorso | Contenuto |
| --- | --- |
| `app.py`, `pages/` | Router multipagina e le sette pagine Streamlit |
| `contact/` | Modulo di contatto, verifica antispam e invio SMTP |
| `pv_batteries/` | Renderer, configurazioni e lettura degli store |
| `precomputed/` | Store Parquet installati dalla release dati pinata |
| `sure_julia/` | Traduttore SURE, runtime persistente, validazione e batch |
| `Vensim/` | Modello corretto, sorgenti upstream necessari alla verifica e input |
| `model_checks/`, `tests/` | Casi sintetici e test del modello e dell’app attuali |
| `docs/validation/` | Prove della correzione FV e della generazione dei dati |
| `content/system_dynamics/` | Testi, immagini e dati della pagina divulgativa |

## Le pagine

Le quattro pagine di risultati (`PV e Batterie`, `Riscaldamento e Risanamento`,
`Veicoli`, `Elettricita'`) servono all'istante combinazioni gia' simulate: si
scelgono le leve di policy con gli slider e il confronto con lo scenario Base e'
immediato. `Simulazione in tempo reale` lancia invece una simulazione live su
tutte le leve disponibili. All'avvio del server Julia esegue una simulazione
di riscaldamento, prima che l'app accetti connessioni. Lo stesso processo
rimane disponibile alle sessioni degli utenti e riusa il codice compilato;
ogni scenario ricostruisce gli stati iniziali. Il costo iniziale di compilazione
si paga quindi al riavvio del servizio. Un errore nel riscaldamento interrompe
l'avvio, senza passare automaticamente a Python. Il controllo di salute diventa
disponibile solo dopo questa preparazione (il container concede fino a cinque
minuti di avvio). Usare `server.py` anche fuori da Docker; `app.py` resta lo
script dell'interfaccia e, avviato direttamente, carica il worker alla prima richiesta.

La simulazione live mostra le fasi di preparazione, calcolo, estrazione e
verifica dei risultati. La barra segnala le fasi effettive, senza stimare il
tempo rimanente. L'anteprima dello scenario scelto carica gli indicatori
annuali solo quando viene aperta. Entrambi i download vengono generati solo
su richiesta e conservano i risultati completi, comprese le serie orarie,
e i parametri dell'ultima simulazione eseguita. Modificare i controlli senza
rilanciare la simulazione non cambia i dati scaricati.

- **Excel** contiene due fogli. Nei risultati ogni variabile occupa una riga
  e ogni anno una colonna, perché il numero di variabili supera il limite di
  colonne di Excel. Il foglio dei parametri riporta i controlli con i valori
  di base e scelti, le unità e tutti i valori passati al modello.
- **ZIP** contiene `scenario_scelto.csv` nel formato originale e
  `parametri.json`. La chiave `parameters` contiene i parametri nelle unità del
  modello, `controls` i valori visualizzati e `results.sha256` il digest del CSV.
  Le chiavi tecniche sono indipendenti dalla lingua dell'interfaccia.

Nelle pagine PV e batterie, Riscaldamento e risanamento e Veicoli, i due
formati esportano le traiettorie complete e i parametri della combinazione
precalcolata selezionata. Per i policy mix, entrambi includono l'intera
classifica con i pesi impostati e quelli normalizzati usati per lo score.

L'icona della scheda è la [favicon ufficiale SUPSI](https://www.supsi.ch/o/supsi-v2-theme/images/favicon.ico),
inclusa in `content/supsi.ico`.

La pagina `Policy mix e incertezza` confronta 128 mix su 100
campioni comuni: tutti i nove KPI sono disponibili nei grafici e nella
classifica pesata. Il nuovo KPI mostra la domanda elettrica coperta dal FV
autoconsumato al 2050. Definizioni e campionamento sono descritti nella
[guida dedicata](docs/policy-mix-100.md).

## Rigenerare gli store pre-calcolati

Il batch di produzione usa 32 processi Julia persistenti, con validazione
Python–Julia obbligatoria e checkpoint verificati. Seguire la
[procedura di rigenerazione](docs/julia-production.md).

Gli esperimenti e i generatori Vensim delle vecchie versioni sono recuperabili
nel tag `v0.3.1`. Non usarli per rigenerare gli store del modello corretto.

## Sorgenti del modello e manutenzione

Il sorgente canonico è `Vensim/SURE.mdl`; `SURE_pysd_v8.mdl` e `.py`
sono i derivati usati per il runtime `sure-v8-nr-calendar-2`. Le quattro
calibrazioni originali sono conservate in `Vensim/calibration/`, con manifest
e checksum; `constants_ref_v8.pkl` contiene 30 gruppi in Float64 derivati da
53 assegnazioni. I vecchi modelli eseguibili sono rimossi dal checkout.

I controlli riproducibili del budget PV e della calibrazione sono:

```bash
python -m sure_julia.pv_budget --check
python scripts/import_calibration.py --check
```

La pipeline `retranslate_sure_pipeline.py` e i relativi script preparano un
nuovo sorgente upstream da Vensim: non producono da soli un modello validato
per l’app. Una modifica alle equazioni richiede la procedura completa nella
[guida Julia](docs/julia-production.md), inclusa la rigenerazione dei dati.
Senza `SURE_VARIANT` viene selezionata la base supportata `v8`.

La [mappa del repository](docs/repository-inventory.md) distingue file necessari,
strumenti di manutenzione e materiale storico rimosso. Le vecchie versioni e
le diagnosi restano recuperabili in Git; non vengono mescolate con il modello
supportato nel checkout corrente.
