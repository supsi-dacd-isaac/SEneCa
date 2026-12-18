# Documentazione tecnica di SEneCa

Il manuale è un libro Quarto in italiano, inglese, francese e tedesco. I capitoli italiani si trovano in questa cartella e le traduzioni in `en/`, `fr/` e `de/` con gli stessi nomi. I file `.qmd` sono la sorgente comune del sito e del PDF. L'ordine dei capitoli, il titolo, l'autore e la data di edizione sono in `_quarto.yml`.

## Versione dell’applicazione

Prima di generare una nuova edizione imposta `app-version` in `_quarto.yml` sul valore di `SENECA_VERSION` dell’applicazione documentata. Per un’anteprima conserva anche il suffisso completo riportato negli export. La data di edizione del libro resta indipendente dalla versione dell’applicazione. La stessa etichetta compare sotto i titoli delle pagine web, sul frontespizio e nel piè di pagina del PDF.

## Come modificare il libro

- Modifica il capitolo corrispondente in tutte le lingue. Per i nomi delle pagine e dei controlli usa le traduzioni dell’applicazione in `locales/`. Le formule usano la sintassi matematica di LaTeX all'interno del Markdown.
- Per la nomenclatura modifica `nomenclatura.qmd`. Le nove figure originali sono in `figures/`. Per le scritte incorporate nelle immagini aggiorna `figure-labels.txt`, con una voce per riga nell’ordine IT, EN, FR e DE. Il sito mostra la traduzione sotto la figura e i PDF tradotti la riportano in appendice.
- Per le citazioni aggiungi la fonte a `references.bib` e usa la relativa chiave in Markdown. Il capitolo `bibliografia.qmd` raccoglie le sole fonti citate.
- Mantieni stabili gli identificatori di sezioni, figure, tabelle ed equazioni per conservare i collegamenti diretti.
- Se cambia l'ordine dei capitoli aggiorna anche l'indice in `index.qmd`. Verifica la data sulla pagina iniziale quando cambi la data di edizione.
- La grafica del sito è in `style/seneca.scss`. Il frontespizio e le intestazioni del PDF sono in `style/before-body.tex` e `style/header.tex`.

## Generare sito e PDF

La compilazione è stata verificata con Quarto 1.11.9, Python 3.12 e TeX Live 2025 con pdfLaTeX. Servono le classi KOMA-Script, le font Latin Modern e Source Sans Pro e i pacchetti indicati in `style/header.tex`. Quarto include Pandoc. La bibliografia viene elaborata da Citeproc.

Dalla cartella `documentation/` prepara un ambiente Python isolato.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Per compilare e verificare le quattro lingue, con l'ambiente attivo, esegui

```sh
python build.py
```

Le copie di lavoro sono in `_build/<lingua>/`. Per ricompilare solo il francese, ad esempio, esegui `python build.py --language fr` e poi `python build.py --assemble`. Il secondo comando richiede le quattro compilazioni aggiornate. Se cambiano i file condivisi, ricompila tutte le lingue.

Alla prima compilazione di ogni lingua `style/assets.py` scarica MathJax e Source Sans 3 dal registro npm, verifica le impronte SHA-256 e conserva le licenze insieme ai file. Per una compilazione offline puoi predisporre le risorse in `style/vendor/` eseguendo `python style/assets.py` mentre hai accesso alla rete.

`style/site.py` uniforma la numerazione bibliografica tra i capitoli HTML, l'indice di ricerca e il PDF. `verify.py` controlla i rimandi, le risorse, la presenza del PDF, l'ordine delle fonti e la corrispondenza delle strutture, dei riferimenti e delle formule tra le lingue. Il file TeX intermedio resta disponibile nella cartella di lavoro.

## Consultare il risultato

- `_site/index.html` apre l'edizione italiana. Il selettore di lingua in ogni pagina mantiene il capitolo corrente.
- Per provare anche la ricerca avvia `python -m http.server 8080 --bind 127.0.0.1 --directory _site` e apri [la copia locale](http://127.0.0.1:8080/).
- Ogni cartella in `_site/` contiene il manuale HTML e il PDF corrispondente, ad esempio `en/SEneCa_documentation_EN.pdf`.

Il server dell’applicazione pubblica la cartella `documentation/_site/` sotto `/docs/` se è presente all'avvio. La Home apre il manuale e scarica il PDF nella lingua selezionata. In assenza del sito resta disponibile il PDF nella radice del progetto. La compilazione dei manuali è indipendente dalla costruzione dell'immagine dell'applicazione.

## Pubblicare una nuova edizione

Per una correzione editoriale basta proporre una pull request con le modifiche ai sorgenti. La pubblicazione avviene insieme alla versione dell’app e spetta a chi prepara il rilascio.

1. Aggiorna `app-version` al tag previsto, compreso l’eventuale suffisso `-rc.1`. Dalla cartella `documentation/` esegui `python build.py` e controlla le quattro edizioni.
2. Esegui `python package_site.py`. Il comando ricontrolla e assembla le edizioni, aggiorna il PDF italiano nella radice del repository e scrive `documentation/site.sha256` e `dist/SEneCa-docs-<tag>.zip`.
3. Includi nel commit della versione i sorgenti, il PDF italiano e `documentation/site.sha256`. Allega lo ZIP alla release GitHub prima di pubblicarla. Per una candidata usa un tag `vX.Y.Z-rc.N` del ramo `release-X.Y.Z`, seleziona la modalità prerelease e lascia invariata la versione stabile.
4. Il workflow di pubblicazione verifica l’impronta dello ZIP, la versione dei manuali e la corrispondenza del PDF italiano. Include il sito verificato nelle due immagini dell’app. I file intermedi e lo ZIP restano fuori da Git.
