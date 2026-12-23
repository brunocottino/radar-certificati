"""Glossario dei certificati: docs/glossario/index.html (indice A-Z) e una pagina per voce.

Ogni voce: slug, termine, definizione (testo semplice), esempio numerico facoltativo,
voci collegate (slug del glossario) e link a raccolte o pagine del sito.
Testi informativi e prudenti: niente parole da consiglio.
"""
import unicodedata

from seo import DOCS, SITE, WARN, esc, page

OUT = DOCS / "glossario"
G = "/guida-certificati"
C = "/certificati/"

# (slug, termine, definizione, esempio, collegate, [(href, etichetta)])
VOCI = [
    ("airbag", "Airbag",
     "Meccanismo che attenua la perdita a scadenza quando il sottostante chiude sotto la barriera: invece di seguire per intero il calo, "
     "il rimborso viene calcolato rispetto al livello della barriera (o con un fattore di correzione), così la perdita cresce più lentamente. "
     "In cambio, di solito, la cedola o il premio sono più bassi rispetto a un certificato simile senza airbag. L'airbag riduce la perdita ma "
     "non la elimina: se il sottostante scende molto si può perdere gran parte del capitale.",
     "Barriera al 60%, sottostante a scadenza al 45% dello strike. Senza airbag il rimborso sarebbe circa 45 euro su 100; con airbag "
     "il rapporto si calcola sulla barriera: 45 / 60 × 100 = 75 euro (secondo le formule tipiche, da verificare nel prospetto).",
     ["barriera-capitale", "rimborso-a-scadenza", "valutazione-finale"], [(C + "airbag", "Certificati Airbag nel radar")]),
    ("autocall", "Autocall (rimborso anticipato)",
     "Clausola per cui il certificato si chiude prima della scadenza se, a una data di osservazione, il sottostante è pari o superiore al "
     "livello di rimborso anticipato (spesso il 100% dello strike). In quel caso si riceve il nominale più l'eventuale cedola del periodo e il "
     "certificato smette di esistere. Il rimborso anticipato non è certo: dipende dall'andamento del sottostante. Dopo un autocall il capitale "
     "torna disponibile, ma non è detto che si trovino condizioni simili sul mercato.",
     "Nominale 100 euro, livello di autocall 100%. Alla prima osservazione semestrale il sottostante è al 103% dello strike: il certificato "
     "rimborsa 100 euro più la cedola e si chiude.",
     ["step-down", "data-di-osservazione", "express", "strike"], [(C + "express-autocallable", "Certificati Express (Autocallable)"), (G, "Guida ai certificati")]),
    ("barriera-capitale", "Barriera capitale",
     "Livello del sottostante, espresso di solito in percentuale dello strike (per esempio 60%), che separa due scenari a scadenza. Se alla "
     "valutazione finale il sottostante è sopra la barriera, il certificato rimborsa il nominale; se è sotto, il rimborso segue la performance "
     "del sottostante e si subisce una perdita in conto capitale, che può arrivare a tutto il capitale. La barriera può essere osservata solo a "
     "scadenza (europea), in modo continuo o in date stabilite (discreta): il prospetto indica quale.",
     "Strike 10 euro, barriera 60%: livello di barriera 6 euro. A scadenza il sottostante vale 7 euro: rimborso del nominale (100 euro). "
     "Se vale 5 euro (-50%): rimborso di circa 50 euro.",
     ["barriera-europea", "barriera-continua", "barriera-discreta", "trigger-cedola", "probabilita-di-tenuta"],
     [(C + "barriera-bassa", "Certificati con barriera bassa"), (C + "low-barrier", "Certificati Low Barrier"), ("/statistiche/barriere", "Statistiche sulle barriere")]),
    ("barriera-continua", "Barriera continua (americana)",
     "Barriera osservata in ogni momento della vita del certificato, spesso su ogni prezzo di chiusura giornaliero o anche durante la "
     "seduta, secondo quanto scritto nel prospetto. Basta un solo tocco sotto il livello per far scattare l'evento barriera, anche se poi il "
     "sottostante risale. Per questo, a parità di livello, una barriera continua è più facile da violare di una barriera osservata solo a "
     "scadenza. Dopo l'evento il certificato di solito resta in vita, ma il rimborso del nominale non è più protetto dalla barriera.",
     None, ["barriera-capitale", "barriera-europea", "barriera-discreta"], [(C + "barriera-bassa", "Certificati con barriera bassa")]),
    ("barriera-discreta", "Barriera discreta",
     "Barriera controllata solo in alcune date stabilite (per esempio ogni mese o ogni trimestre) e non ogni giorno. Ciò che succede al "
     "sottostante tra una data e l'altra non conta per la barriera. È un caso intermedio tra la barriera continua e quella europea, osservata "
     "solo alla valutazione finale. Il termine si usa anche per le barriere delle cedole: in ogni data di osservazione il sottostante deve "
     "trovarsi sopra il trigger perché la cedola venga pagata.",
     None, ["barriera-continua", "barriera-europea", "data-di-osservazione"], [(G, "Guida ai certificati")]),
    ("barriera-europea", "Barriera europea (a scadenza)",
     "Barriera osservata una sola volta, alla data di valutazione finale. Durante la vita del certificato il sottostante può scendere anche "
     "sotto il livello senza conseguenze sul rimborso: conta solo il prezzo di riferimento finale. È la forma più diffusa nei certificati "
     "Cash Collect e Phoenix quotati in Italia. Anche se le oscillazioni intermedie non fanno scattare la barriera, influenzano il prezzo di "
     "mercato del certificato, che può scendere molto sotto il nominale prima della scadenza.",
     "Barriera 60% a scadenza: il sottostante tocca il 55% a metà vita e chiude al 70% alla valutazione finale. Il certificato rimborsa il nominale.",
     ["barriera-capitale", "valutazione-finale", "barriera-continua"], [(C + "barriera-bassa", "Certificati con barriera bassa")]),
    ("basket", "Basket",
     "Paniere di più sottostanti (azioni, indici o materie prime) a cui è legato un certificato. Il modo in cui il paniere viene valutato "
     "cambia molto il rischio: in un basket \"worst of\" conta solo il titolo andato peggio, in un basket \"equipesato\" conta la media delle "
     "performance. Nei certificati quotati in Italia prevalgono i panieri worst of di due, tre o quattro titoli. Più titoli ci sono, a parità "
     "di altre condizioni, più è probabile che almeno uno scenda sotto la barriera.",
     None, ["worst-of", "correlazione", "volatilita"], [(G, "Guida ai certificati")]),
    ("bonus-cap", "Bonus Cap",
     "Certificato senza cedole periodiche che a scadenza paga un importo fisso (il bonus) se il sottostante non ha mai toccato la barriera "
     "(o non è sotto la barriera alla data finale, secondo il prospetto). Il guadagno è limitato dal cap: oltre il livello di cap non si "
     "partecipa ai rialzi. Se la barriera viene violata il bonus si perde e il rimborso segue la performance del sottostante, con possibile "
     "perdita del capitale. Spesso non dà diritto ai dividendi del sottostante.",
     "Nominale 100, bonus e cap a 120, barriera 70%. Sottostante a scadenza +5% senza eventi barriera: rimborso 120. Barriera toccata e "
     "sottostante a -40%: rimborso circa 60.",
     ["barriera-capitale", "barriera-continua", "rimborso-a-scadenza"], [(C + "bonus-cap", "Certificati Bonus Cap"), (C + "top-bonus", "Certificati Top Bonus")]),
    ("capitale-condizionatamente-protetto", "Capitale condizionatamente protetto",
     "Categoria di certificati in cui il rimborso del nominale a scadenza dipende da una condizione, di solito che il sottostante resti sopra "
     "la barriera capitale. Ne fanno parte, tra gli altri, Cash Collect, Phoenix, Express e Bonus Cap. La parola \"protetto\" va letta con "
     "attenzione: se la condizione non si verifica, il certificato si comporta come il sottostante e si può perdere anche tutto il capitale. "
     "Resta in ogni caso il rischio emittente.",
     None, ["capitale-protetto", "barriera-capitale", "rischio-emittente"], [(C + "cash-collect", "Certificati Cash Collect"), (C + "phoenix", "Certificati Phoenix")]),
    ("capitale-protetto", "Capitale protetto",
     "Certificati che a scadenza rimborsano almeno una percentuale prefissata del nominale (per esempio 90% o 100%), qualunque sia "
     "l'andamento del sottostante. La protezione vale solo a scadenza: prima, il prezzo di mercato può essere inferiore. Dipende inoltre "
     "dalla solidità dell'emittente: se l'emittente fallisce o è sottoposto a risoluzione, la protezione può venir meno. In cambio di questa "
     "caratteristica, cedole e partecipazione ai rialzi sono di solito più contenute.",
     "Protezione 95% su nominale 1.000 euro: anche se il sottostante perde il 40%, a scadenza il rimborso previsto è 950 euro, salvo default dell'emittente.",
     ["capitale-condizionatamente-protetto", "rischio-emittente", "rimborso-a-scadenza"], [(C + "capitale-protetto", "Certificati a capitale protetto")]),
    ("cash-collect", "Cash Collect",
     "Famiglia di certificati che pagano cedole periodiche condizionate: in ogni data di osservazione la cedola arriva se il sottostante è "
     "sopra il trigger cedola. Spesso hanno anche l'effetto memoria e la possibilità di rimborso anticipato (autocall). A scadenza rimborsano "
     "il nominale se il sottostante è sopra la barriera, altrimenti seguono la sua performance con perdita del capitale. Il nome è "
     "commerciale e varia da emittente a emittente: le regole vanno sempre lette nel KID e nei final terms.",
     None, ["cedola-condizionata", "trigger-cedola", "effetto-memoria", "phoenix", "autocall"],
     [(C + "cash-collect", "Certificati Cash Collect"), (C + "cedola-mensile", "Certificati con cedola mensile"), (C + "prossime-cedole", "Calendario cedole")]),
    ("cedola-condizionata", "Cedola condizionata",
     "Pagamento periodico che arriva solo se, alla data di osservazione, si verifica una condizione: di solito che il sottostante (o il "
     "peggiore del paniere) sia pari o superiore al trigger cedola. Se la condizione non si verifica, la cedola di quel periodo non viene "
     "pagata, salvo recupero successivo con l'effetto memoria. Il rendimento indicato nelle tabelle è quindi potenziale: le cedole future "
     "non sono certe.",
     "Cedola 0,80% mensile con trigger al 65%. A gennaio il sottostante è al 70% dello strike: cedola pagata. A febbraio è al 60%: nessuna cedola.",
     ["cedola-incondizionata", "trigger-cedola", "effetto-memoria"], [(C + "cash-collect", "Certificati Cash Collect"), ("/statistiche/cedole", "Statistiche sulle cedole")]),
    ("cedola-incondizionata", "Cedola incondizionata (fissa)",
     "Cedola pagata alla data prevista indipendentemente dall'andamento del sottostante. Alcuni certificati ne prevedono una o più, di solito "
     "nei primi periodi, seguite da cedole condizionate. La cedola fissa resta legata alla capacità dell'emittente di pagare e non protegge il "
     "capitale: a scadenza il rimborso può comunque essere inferiore al nominale se il sottostante è sotto la barriera. Nel valutare il rendimento è utile distinguere tra cedole già incassate e cedole future.",
     None, ["cedola-condizionata", "rischio-emittente", "nominale"], [(C + "cash-collect", "Certificati Cash Collect")]),
    ("correlazione", "Correlazione",
     "Misura, tra -1 e +1, di quanto due sottostanti tendono a muoversi insieme. Nei certificati worst of conta molto: se i titoli del "
     "paniere sono poco correlati è più facile che almeno uno vada male, quindi il rischio di violare la barriera aumenta (e di solito la "
     "cedola offerta è più alta). Se sono molto correlati il paniere si comporta quasi come un solo titolo. La correlazione cambia nel tempo e "
     "nelle crisi tende ad aumentare.",
     None, ["worst-of", "basket", "volatilita", "probabilita-di-tenuta"], [("/metodologia", "Metodologia: come il radar stima le correlazioni")]),
    ("credit-linked", "Credit Linked",
     "Certificati (o note) il cui rimborso dipende dal merito di credito di uno o più enti di riferimento, per esempio uno Stato o una "
     "società, oltre che dall'emittente. Pagano di solito cedole fisse o variabili finché non si verifica un evento di credito (come un "
     "fallimento o una ristrutturazione del debito) dell'ente di riferimento: in quel caso il rimborso si riduce, anche molto. Si sommano "
     "quindi due rischi di credito, quello dell'ente e quello dell'emittente. Anche la fiscalità può differire dagli altri certificati.",
     None, ["rischio-emittente", "rating", "tassazione"], [(C + "credit-linked", "Certificati Credit Linked")]),
    ("data-di-osservazione", "Data di osservazione",
     "Giorno in cui si rileva il prezzo del sottostante per verificare una condizione del certificato: pagamento della cedola, rimborso "
     "anticipato o, alla fine, livello di rimborso. Le date sono fissate nei final terms; il pagamento avviene di solito qualche giorno "
     "lavorativo dopo. Il prezzo di riferimento è quasi sempre quello di chiusura ufficiale. Nel radar la prossima data e il calendario delle "
     "cedole sono indicativi: fanno fede i documenti dell'emittente.",
     None, ["valutazione-finale", "trigger-cedola", "autocall"], [(C + "prossime-cedole", "Calendario cedole dei certificati")]),
    ("denaro-lettera", "Denaro e lettera",
     "Sono i due prezzi esposti in borsa. Il denaro (bid) è il prezzo a cui qualcuno, di solito il market maker, è disposto a comprare: è "
     "quello che si incassa vendendo. La lettera (ask) è il prezzo a cui qualcuno vende: è quello che si paga comprando. La differenza tra i "
     "due è lo spread. Nel radar rendimenti e distanze sono calcolati sui prezzi raccolti dalle fonti pubbliche, che possono essere in "
     "ritardo rispetto al book in tempo reale.",
     "Denaro 97,20 e lettera 97,60: comprando si pagano 97,60 euro, rivendendo subito se ne incasserebbero 97,20.",
     ["spread", "market-maker", "sotto-la-pari"], [(C + "sotto-la-pari", "Certificati sotto la pari")]),
    ("effetto-memoria", "Effetto memoria",
     "Meccanismo per cui le cedole non pagate perché il sottostante era sotto il trigger vengono recuperate in seguito, a una data in cui la "
     "condizione torna a verificarsi. Si recuperano solo se il sottostante risale sopra il trigger entro la scadenza: altrimenti restano perse. "
     "L'effetto memoria non riduce il rischio sul capitale. Le regole possono variare (per esempio memoria solo su alcune cedole), quindi vanno "
     "lette nei final terms.",
     "Cedola trimestrale 2%. A marzo e giugno il sottostante è sotto il trigger: nessun pagamento. A settembre torna sopra: si incassano 2% + 2% + 2% = 6%.",
     ["cedola-condizionata", "trigger-cedola", "cash-collect"], [(C + "effetto-memoria", "Certificati con effetto memoria")]),
    ("emittente", "Emittente",
     "La banca o la società finanziaria che crea il certificato e si impegna a pagare cedole e rimborso secondo le regole del prospetto. "
     "Il certificato è un titolo di debito dell'emittente: chi lo compra diventa suo creditore, senza garanzie reali. A volte esiste un garante "
     "(spesso la capogruppo) che risponde se l'emittente non paga. In Italia emettono certificati decine di banche italiane ed estere; il "
     "radar li raggruppa nelle raccolte per emittente.",
     None, ["rischio-emittente", "rating", "market-maker"], [(C, "Raccolte per emittente"), ("/statistiche/emittenti", "Statistiche sugli emittenti")]),
    ("express", "Express",
     "Certificato pensato per il rimborso anticipato: a ogni data di osservazione, se il sottostante è sopra il livello di autocall, rimborsa "
     "il nominale più un premio che cresce con il tempo (per esempio 5% il primo anno, 10% il secondo). Se non viene mai richiamato, a scadenza "
     "rimborsa il nominale se il sottostante è sopra la barriera, altrimenti segue la sua performance con perdita del capitale. Nella "
     "versione classica non paga cedole periodiche quando il sottostante è sotto il livello di autocall.",
     None, ["autocall", "barriera-capitale", "step-down"], [(C + "express-autocallable", "Certificati Express (Autocallable)")]),
    ("final-terms", "Prospetto e final terms",
     "Il prospetto di base è il documento approvato dall'autorità che descrive il programma di emissione dell'emittente e i rischi. I final "
     "terms (condizioni definitive) completano il prospetto per il singolo certificato: sottostanti, strike, barriere, cedole, date di "
     "osservazione, regole di rimborso. Sono i documenti che fanno fede: dati di siti, schede e screener, compreso questo, sono indicativi e "
     "possono contenere errori o semplificazioni.",
     None, ["kid", "emittente", "data-di-osservazione"], [("/note-legali", "Note legali e avvertenze")]),
    ("kid", "KID",
     "Key Information Document, il documento contenente le informazioni chiave previsto dal regolamento europeo PRIIPs. In tre pagine "
     "descrive che cos'è il prodotto, l'indicatore sintetico di rischio (da 1 a 7), gli scenari di performance, i costi e il periodo di "
     "detenzione raccomandato. L'intermediario deve metterlo a disposizione prima dell'acquisto. Gli scenari del KID sono stime e non "
     "indicano un risultato certo. Si trova sul sito dell'emittente cercando l'ISIN.",
     None, ["final-terms", "scenario-di-stress", "emittente"], [(G, "Guida ai certificati")]),
    ("leva-fissa", "Leva fissa",
     "Certificati che replicano ogni giorno un multiplo fisso (per esempio 3 volte, al rialzo o al ribasso) della variazione giornaliera di un "
     "indice o di un titolo. Poiché la leva si ricalcola ogni giorno, su periodi più lunghi il risultato può discostarsi molto dal multiplo "
     "della performance complessiva, soprattutto in mercati volatili e laterali (effetto compounding). Sono strumenti pensati per operatività "
     "di brevissimo periodo e possono perdere gran parte o tutto il valore.",
     "Leva 3: l'indice sale del 10% e poi scende del 9,1%, tornando al punto di partenza. Il certificato fa +30% e poi -27,3%: alla fine "
     "perde circa il 5,5%.",
     ["turbo", "volatilita"], [(C + "leva", "Certificati a leva nel radar")]),
    ("market-maker", "Market maker (liquidity provider)",
     "L'operatore, spesso l'emittente stesso o una società del suo gruppo, che espone in borsa prezzi in acquisto e in vendita per il "
     "certificato, rendendo possibile comprare e vendere durante la sua vita. Gli impegni (spread massimo, quantità, orari) sono fissati "
     "dalle regole del mercato e dall'emittente. In condizioni di mercato particolari le quotazioni possono essere sospese o allargarsi: la "
     "liquidità può mancare in alcuni momenti.",
     None, ["denaro-lettera", "spread", "sedex"], [("/metodologia", "Metodologia e fonti")]),
    ("nominale", "Nominale (valore di emissione)",
     "Il valore di riferimento del certificato, di solito 100 o 1.000 euro, su cui si calcolano cedole e rimborso. In borsa il certificato "
     "può valere più o meno del nominale: si dice sopra o sotto la pari. Comprare sotto la pari aumenta il rendimento potenziale se il "
     "certificato rimborsa il nominale, ma un prezzo basso spesso riflette un sottostante vicino alla barriera o altri rischi.",
     "Nominale 100 euro, prezzo lettera 92 euro: se a scadenza rimborsa 100 euro il guadagno in conto capitale è 8 euro (8,7%), oltre alle eventuali cedole.",
     ["sotto-la-pari", "denaro-lettera", "rimborso-a-scadenza"], [(C + "sotto-la-pari", "Certificati sotto la pari")]),
    ("open-end", "Open end",
     "Certificato senza una data di scadenza prefissata: resta in vita finché l'investitore non lo vende o finché l'emittente non decide di "
     "rimborsarlo, di solito con un preavviso previsto nel prospetto. È tipico di tracker e benchmark che replicano un indice o una materia "
     "prima, talvolta con una commissione di gestione annua che riduce il valore nel tempo. Senza scadenza mancano le distanze e i rendimenti "
     "\"a scadenza\" usati per gli altri certificati.",
     None, ["rimborso-a-scadenza", "quanto"], [(C + "tracker-benchmark", "Certificati Tracker e Benchmark")]),
    ("phoenix", "Phoenix",
     "Struttura che unisce cedole periodiche condizionate (spesso con effetto memoria), rimborso anticipato automatico e barriera capitale "
     "a scadenza. In pratica è molto simile a un Cash Collect autocallable: il nome dipende dall'emittente. La cedola si incassa se il "
     "sottostante è sopra il trigger; il richiamo anticipato avviene se è sopra il livello di autocall; a scadenza, sotto la barriera, si "
     "subisce la perdita del sottostante.",
     None, ["cash-collect", "effetto-memoria", "autocall", "barriera-capitale"], [(C + "phoenix", "Certificati Phoenix")]),
    ("probabilita-di-tenuta", "Probabilità di tenuta (stima)",
     "Nel radar è la stima statistica della probabilità che il sottostante peggiore sia sopra la barriera alla scadenza. Si ottiene con una "
     "simulazione Monte Carlo basata sulla volatilità e sulle correlazioni storiche dei sottostanti. È una stima, non una previsione: il "
     "futuro può essere molto diverso dal passato, i salti improvvisi di prezzo e le crisi sono rappresentati in modo imperfetto, e "
     "non tiene conto del rischio emittente. Va letta come una misura di confronto, non come promessa.",
     "Stima del 90%: in circa 9 simulazioni su 10 il sottostante è sopra la barriera a scadenza. Nella realtà l'esito è uno solo e può essere sfavorevole.",
     ["volatilita", "correlazione", "scenario-di-stress", "barriera-capitale"], [("/metodologia", "Metodologia: come si calcola la probabilità"), (G, "Guida ai certificati")]),
    ("quanto", "Quanto",
     "Opzione che neutralizza il rischio di cambio quando il sottostante è quotato in una valuta diversa dall'euro (per esempio un titolo "
     "americano in dollari). Con la clausola quanto, le performance del sottostante si applicano direttamente al nominale in euro, senza "
     "conversione. La copertura ha un costo, incorporato nelle condizioni del certificato. Senza quanto (certificato \"composite\"), il "
     "rimborso risente anche dell'andamento del cambio.",
     None, ["basket", "open-end"], [(G, "Guida ai certificati")]),
    ("rating", "Rating",
     "Giudizio sul merito di credito di un emittente espresso da agenzie come S&P, Moody's e Fitch, con una scala che va da AAA (massimo) a "
     "D (insolvenza). Sopra BBB- si parla di investment grade. Il rating è un'opinione, può cambiare nel tempo e non elimina il rischio di "
     "perdita: anche emittenti con buon rating possono andare in difficoltà. Per valutare il rischio emittente si guardano anche gli spread "
     "dei CDS e i bilanci.",
     None, ["rischio-emittente", "emittente", "credit-linked"], [("/statistiche/emittenti", "Statistiche sugli emittenti")]),
    ("rimborso-a-scadenza", "Rimborso a scadenza",
     "Importo pagato alla fine della vita del certificato se non c'è stato un rimborso anticipato. Nei certificati a capitale "
     "condizionatamente protetto è il nominale (più l'eventuale ultima cedola) se il sottostante è sopra la barriera; altrimenti è il "
     "nominale moltiplicato per la performance del sottostante peggiore. Nei certificati a capitale protetto non scende sotto la soglia di "
     "protezione. Il pagamento arriva qualche giorno dopo la valutazione finale.",
     "Nominale 100, barriera 60%. Sottostante finale al 75% dello strike: rimborso 100. Al 50%: rimborso 100 × 0,50 = 50 euro.",
     ["valutazione-finale", "barriera-capitale", "airbag"], [(C + "in-scadenza", "Certificati in scadenza"), ("/statistiche/scadenze", "Statistiche sulle scadenze")]),
    ("rischio-emittente", "Rischio emittente",
     "Rischio che l'emittente (o il garante) non sia in grado di pagare cedole e rimborso, per esempio per insolvenza. I certificati non sono "
     "coperti dal Fondo interbancario di tutela dei depositi e, per le banche europee, sono soggetti alla disciplina del bail-in: in caso di "
     "risoluzione il loro valore può essere ridotto o convertito. Questo rischio esiste anche nei certificati a capitale protetto e si somma "
     "a quello di mercato del sottostante.",
     None, ["emittente", "rating", "capitale-protetto", "credit-linked"], [(C, "Raccolte per emittente"), ("/note-legali", "Note legali e avvertenze")]),
    ("scenario-di-stress", "Scenario di stress",
     "Lo scenario più sfavorevole tra quelli riportati nel KID: mostra quanto si potrebbe ottenere in condizioni di mercato estreme, su "
     "diversi periodi di detenzione. Si calcola con metodi stabiliti dalla normativa PRIIPs e non indica la perdita massima possibile, che "
     "nei certificati a capitale non protetto può essere l'intero investimento. Più in generale, \"stress test\" indica il calcolo del "
     "valore del certificato ipotizzando forti cali del sottostante.",
     None, ["kid", "probabilita-di-tenuta", "volatilita"], [(G, "Guida ai certificati")]),
    ("sedex", "SeDeX",
     "Securitised Derivatives Exchange, il mercato di Borsa Italiana (gruppo Euronext) dedicato a certificati e covered warrant. Vi sono "
     "quotati migliaia di certificati di decine di emittenti, con un market maker che espone prezzi in acquisto e vendita durante gli orari "
     "di negoziazione. Si compra e si vende tramite la propria banca o un broker, indicando l'ISIN. Il radar raccoglie i certificati quotati "
     "su SeDeX e su Cert-X.",
     None, ["cert-x", "vorvel", "market-maker", "denaro-lettera"], [("/statistiche/", "Statistiche del mercato")]),
    ("cert-x", "Cert-X (EuroTLX)",
     "Segmento di Euronext EuroTLX, sistema multilaterale di negoziazione del gruppo Euronext, dedicato ai certificati. Insieme al SeDeX è "
     "uno dei due principali mercati italiani dei certificati: molti emittenti quotano qui le loro emissioni, con un liquidity provider che "
     "espone i prezzi negli orari previsti. Le regole di negoziazione sono simili a quelle di un mercato regolamentato, ma possono "
     "differire per orari e impegni di quotazione.",
     None, ["sedex", "vorvel", "market-maker"], [("/statistiche/", "Statistiche del mercato")]),
    ("vorvel", "Vorvel",
     "Sistema multilaterale di negoziazione italiano (in passato Hi-MTF) su cui sono quotati anche certificati, in particolare di alcuni "
     "emittenti e collocatori italiani. Funziona con market maker o liquidity provider come gli altri mercati. Non tutti gli intermediari "
     "permettono di operare su ogni sede: prima di un acquisto è utile verificare dove è quotato il certificato e se la propria banca vi "
     "accede. Il radar si concentra sui certificati quotati su SeDeX e Cert-X.",
     None, ["sedex", "cert-x", "market-maker"], [("/metodologia", "Metodologia e fonti")]),
    ("sotto-la-pari", "Sotto la pari",
     "Si dice di un certificato il cui prezzo di mercato è inferiore al nominale (per esempio 94 euro con nominale 100). Comprarlo sotto la "
     "pari aumenta il guadagno potenziale se a scadenza rimborsa il nominale, ma un prezzo basso è spesso il segnale che il sottostante è "
     "sceso vicino alla barriera, che le cedole sono a rischio o che il mercato chiede un compenso per altri rischi. Sopra la pari, invece, si "
     "paga più del nominale e lo scarto si perde a scadenza.",
     None, ["nominale", "denaro-lettera", "barriera-capitale"], [(C + "sotto-la-pari", "Certificati sotto la pari")]),
    ("spread", "Spread denaro-lettera",
     "Differenza tra prezzo lettera e prezzo denaro, espressa in euro o in percentuale. È un costo implicito: chi compra in lettera e rivende "
     "subito in denaro perde lo spread. Spread stretti indicano di solito un mercato più liquido; spread larghi sono frequenti su certificati "
     "poco scambiati, vicini alla barriera o in momenti di forte volatilità. Il radar lo mostra quando la fonte riporta entrambi i prezzi.",
     "Denaro 99,00, lettera 99,50: spread 0,50 euro, cioè circa lo 0,5% del prezzo.",
     ["denaro-lettera", "market-maker"], [(C + "sotto-la-pari", "Certificati sotto la pari")]),
    ("step-down", "Step down",
     "Meccanismo per cui il livello di rimborso anticipato (autocall) scende nel tempo, per esempio dal 100% al 95% al 90% dello strike nelle "
     "date successive. Così il richiamo anticipato diventa possibile anche se il sottostante non è tornato al livello iniziale. Lo step down "
     "non modifica di solito la barriera capitale a scadenza, che resta la soglia rilevante per il rimborso del nominale.",
     "Autocall al 100% il primo anno, 95% il secondo, 90% il terzo. Al secondo anno il sottostante è al 96%: il certificato viene rimborsato.",
     ["autocall", "express", "barriera-capitale"], [(C + "step-down", "Certificati Step Down")]),
    ("strike", "Strike (livello iniziale)",
     "Prezzo del sottostante rilevato alla data di emissione (o in una data iniziale stabilita), da cui si calcolano barriere, trigger e "
     "livelli di autocall. Se lo strike di un titolo è 20 euro e la barriera è al 60%, il livello di barriera è 12 euro. Chi compra un "
     "certificato già quotato non ha lo stesso punto di partenza dell'emissione: conta la distanza attuale del sottostante dalla barriera, "
     "che il radar calcola per ogni certificato.",
     "Strike 50 euro, trigger cedola 70% (35 euro), barriera 60% (30 euro). Con il titolo oggi a 40 euro la distanza dalla barriera è del 25%.",
     ["barriera-capitale", "trigger-cedola", "autocall"], [(C + "barriera-bassa", "Certificati con barriera bassa")]),
    ("tassazione", "Tassazione dei certificati",
     "In Italia, secondo l'interpretazione prevalente, i proventi dei certificati (cedole, premi, plusvalenze) sono redditi diversi tassati "
     "al 26%. Rientrando nei redditi diversi, possono essere compensati con minusvalenze pregresse, nei limiti e nei tempi previsti dalla "
     "legge (in genere entro il quarto anno successivo) e secondo il regime adottato (amministrato o dichiarativo). Alcune strutture possono "
     "avere un trattamento diverso. Sono indicazioni generali: per il caso concreto fanno fede l'intermediario e un professionista.",
     "Minusvalenza di 1.000 euro da un'azione venduta in perdita e cedole di certificati per 600 euro nello stesso periodo: in regime "
     "amministrato, di norma, le cedole si compensano con la minusvalenza e restano 400 euro di perdita da usare in seguito.",
     ["cedola-condizionata", "credit-linked"], [(G, "Guida ai certificati")]),
    ("trigger-cedola", "Trigger cedola (barriera cedolare)",
     "Livello del sottostante, in percentuale dello strike, sopra il quale la cedola condizionata viene pagata in una data di osservazione. "
     "Può coincidere con la barriera capitale o essere più alto (per esempio trigger al 70% e barriera al 60%). Se il sottostante è sotto il "
     "trigger la cedola salta, salvo recupero con l'effetto memoria. Il trigger riguarda solo le cedole: il rimborso del capitale dipende "
     "dalla barriera a scadenza.",
     None, ["cedola-condizionata", "effetto-memoria", "barriera-capitale", "data-di-osservazione"], [(C + "cash-collect", "Certificati Cash Collect")]),
    ("turbo", "Turbo e Mini Future",
     "Certificati a leva che amplificano i movimenti del sottostante (al rialzo per i long, al ribasso per gli short) e hanno un livello di "
     "knock-out: se il sottostante lo tocca, il certificato si estingue e si perde quasi tutto o tutto il capitale. Sono strumenti di "
     "trading di breve periodo. Il radar è costruito per i certificati d'investimento con cedole e barriere: i certificati a leva compaiono "
     "solo in parte e per loro distanze, cedole e probabilità non hanno lo stesso significato.",
     None, ["leva-fissa", "volatilita"], [(C + "leva", "Certificati a leva (Turbo, Mini Future)")]),
    ("twin-win", "Twin Win",
     "Certificato che a scadenza, se la barriera non è stata violata, guadagna sia dai rialzi sia dai ribassi del sottostante: un calo del "
     "10% diventa un guadagno del 10%. Se invece la barriera viene toccata, il meccanismo si perde e il certificato segue la performance del "
     "sottostante, con possibile perdita del capitale. Spesso c'è un cap al guadagno e non ci sono cedole periodiche.",
     "Barriera 70% osservata a scadenza. Sottostante finale a -15%: rimborso 115. Sottostante a -35%: rimborso 65.",
     ["barriera-capitale", "bonus-cap"], [(C + "twin-win", "Certificati Twin Win")]),
    ("valutazione-finale", "Valutazione finale",
     "La data, poco prima della scadenza, in cui si rileva il prezzo di riferimento del sottostante per stabilire l'importo del rimborso. "
     "In certi certificati la valutazione finale è una media di più rilevazioni negli ultimi giorni o mesi. È anche la data in cui si osserva "
     "la barriera europea. Tra la valutazione finale e il pagamento passano di solito pochi giorni lavorativi; dopo un certo giorno il "
     "certificato non è più negoziabile.",
     None, ["rimborso-a-scadenza", "barriera-europea", "data-di-osservazione"], [(C + "in-scadenza", "Certificati in scadenza")]),
    ("volatilita", "Volatilità",
     "Misura di quanto oscilla il prezzo di un sottostante, di solito espressa come deviazione standard annua dei rendimenti. La volatilità "
     "storica si calcola sui prezzi passati, quella implicita si ricava dai prezzi delle opzioni. Più è alta, più è probabile che il "
     "sottostante si avvicini alla barriera, e più l'emittente può offrire cedole elevate: una cedola alta è spesso il compenso per un "
     "rischio alto. Il radar usa la volatilità storica nelle sue stime.",
     "Volatilità annua 30%: su un anno, in condizioni normali, oscillazioni del 30% in più o in meno rispetto al prezzo iniziale non sono rare.",
     ["probabilita-di-tenuta", "correlazione", "scenario-di-stress"], [("/metodologia", "Metodologia: volatilità e simulazioni")]),
    ("worst-of", "Worst of",
     "Struttura su più sottostanti in cui cedole, rimborso anticipato e rimborso finale dipendono solo dal titolo che si è comportato peggio "
     "rispetto al proprio strike. Basta che uno dei titoli scenda sotto la barriera perché il rimborso sia ridotto, anche se gli altri sono "
     "saliti. Per questo un certificato worst of paga di solito cedole più alte di uno su un solo sottostante, a fronte di un rischio più alto. "
     "Nel radar la distanza dalla barriera è sempre quella del sottostante peggiore.",
     "Paniere di tre titoli: +20%, +5%, -45%, barriera 60%. Conta il -45%: il peggiore è al 55% dello strike, sotto la barriera, e il rimborso è circa 55.",
     ["basket", "correlazione", "barriera-capitale"], [(C + "barriera-bassa", "Certificati con barriera bassa"), (C + "difensivi", "Certificati con barriera lontana")]),
    ("reverse-convertible", "Reverse Convertible",
     "Certificato che paga cedole di solito incondizionate e a scadenza rimborsa il nominale se il sottostante è sopra lo strike (o sopra "
     "una barriera, nella versione con barriera). Altrimenti il rimborso avviene con la consegna del sottostante o con il suo controvalore, "
     "inferiore al nominale. In pratica chi lo compra vende un'opzione put sul sottostante e incassa il premio sotto forma di cedola.",
     None, ["cedola-incondizionata", "strike", "barriera-capitale"], [(C + "reverse-convertible", "Certificati Reverse Convertible")]),
    ("isin", "ISIN",
     "International Securities Identification Number: il codice di 12 caratteri che identifica in modo univoco un titolo, certificati "
     "compresi. Le prime due lettere indicano il paese (per esempio IT, DE, XS, NL), poi nove caratteri e una cifra di controllo. Con l'ISIN "
     "si cercano il KID, i final terms e le quotazioni, e si inserisce l'ordine presso la propria banca. Nel radar ogni certificato ha una "
     "scheda all'indirizzo /certificato/ seguito dall'ISIN.",
     None, ["kid", "final-terms", "sedex"], [("/", "Cerca un ISIN nel radar")]),
]

WORDS_MIN, WORDS_MAX = 50, 130


def _key(t):
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


def _title(term):
    for t in (f"{term}: cos'è nei certificati | Radar Certificati", f"{term}: cos'è nei certificati", f"{term} nei certificati"):
        if len(t) < 65:
            return t
    return term[:64]


def _crumbs(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def _entry_html(v, names, h="h2", link_title=True):
    slug, term, d, ex, rel, links = v
    head = f'<a href="/glossario/{slug}">{esc(term)}</a>' if link_title else esc(term)
    out = f'<section id="{slug}"><{h}>{head}</{h}><p>{esc(d)}</p>'
    if ex:
        out += f'<p><b>Esempio.</b> {esc(ex)}</p>'
    tags = [f'<a href="{u}">{esc(l)}</a>' for u, l in links] + [f'<a href="/glossario/{r}">{esc(names[r])}</a>' for r in rel if r in names]
    if tags:
        out += '<ul class="tags">' + "".join(f"<li>{t}</li>" for t in tags) + "</ul>"
    return out + "</section>"


def check():
    """Controlli: slug unici, voci collegate esistenti, lunghezza dei testi, link interni a file esistenti."""
    slugs = [v[0] for v in VOCI]
    assert len(slugs) == len(set(slugs)), "slug duplicati"
    bad = []
    for slug, term, d, ex, rel, links in VOCI:
        n = len(d.split())
        if not WORDS_MIN <= n <= WORDS_MAX:
            bad.append(f"{slug}: {n} parole")
        bad += [f"{slug}: voce collegata {r} inesistente" for r in rel if r not in slugs]
        for u, _ in links:
            p = u.strip("/")
            ok = (u == "/" or (DOCS / (p + ".html")).exists() or (DOCS / p / "index.html").exists()
                  or u in ("/guida-certificati", "/note-legali", "/metodologia"))
            if not ok:
                bad.append(f"{slug}: link {u} inesistente")
    return bad


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.html"):
        f.unlink()
    voci = sorted(VOCI, key=lambda v: _key(v[1]))
    names = {v[0]: v[1] for v in voci}
    for b in check():
        print(f"[glossario] attenzione: {b}")
    idx_url = f"{SITE}/glossario/"
    urls = [idx_url]

    # indice A-Z
    letters = {}
    for v in voci:
        letters.setdefault(_key(v[1])[0].upper(), []).append(v)
    az = '<p class="stnav">' + "".join(f'<a href="#lettera-{l.lower()}">{l}</a>' for l in letters) + "</p>"
    lst = "".join(f'<h2 id="lettera-{l.lower()}">{l}</h2><ul class="tags">' + "".join(
        f'<li><a href="#{v[0]}">{esc(v[1])}</a></li>' for v in vs) + "</ul>" for l, vs in letters.items())
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › Glossario</p><h1>Glossario dei certificati d\'investimento</h1>'
            f'<p class="lead">{len(voci)} termini spiegati in modo semplice, dalla barriera capitale all\'effetto memoria, dal worst of '
            'alla tassazione, con esempi numerici. Ogni voce ha una pagina propria e rimanda alle raccolte del radar e alla '
            '<a href="/guida-certificati">guida ai certificati</a>.</p>' + az + lst
            + '<h2 id="definizioni">Definizioni</h2>' + "".join(_entry_html(v, names, "h3") for v in voci)
            + '<div class="btns"><a class="btn primary" href="/">Cerca e filtra nel radar</a><a class="btn" href="/guida-certificati">Guida ai certificati</a>'
            '<a class="btn" href="/certificati/">Tutte le raccolte</a></div>' + WARN)
    ld = [{"@context": "https://schema.org", "@type": "DefinedTermSet", "@id": idx_url, "name": "Glossario dei certificati d'investimento",
           "url": idx_url, "inLanguage": "it",
           "hasDefinedTerm": [{"@type": "DefinedTerm", "name": v[1], "termCode": v[0], "url": f"{SITE}/glossario/{v[0]}", "description": v[2]} for v in voci]},
          _crumbs([("Radar Certificati", SITE + "/"), ("Glossario", idx_url)])]
    (OUT / "index.html").write_text(page("Glossario dei certificati: termini e definizioni | Radar Certificati",
                                         f"Glossario dei certificati d'investimento: {len(voci)} termini spiegati con esempi, da barriera ed effetto memoria a worst of, autocall, KID e tassazione.",
                                         idx_url, body, ld))

    # una pagina per voce
    for i, v in enumerate(voci):
        slug, term, d, ex, rel, links = v
        url = f"{SITE}/glossario/{slug}"
        q = f"Cos'è {term} nei certificati?" if not term.lower().startswith(("il ", "la ")) else f"Cosa significa {term} nei certificati?"
        prev_, next_ = voci[i - 1], voci[(i + 1) % len(voci)]
        body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › <a href="/glossario/">Glossario</a> › {esc(term)}</p>'
                f'<h1>{esc(term)}: cos\'è nei certificati</h1>' + _entry_html(v, names, "h2", False).replace(f"<h2>{esc(term)}</h2>", "<h2>Definizione</h2>", 1)
                + f'<p class="note">Voce precedente: <a href="/glossario/{prev_[0]}">{esc(prev_[1])}</a> · voce successiva: '
                f'<a href="/glossario/{next_[0]}">{esc(next_[1])}</a> · <a href="/glossario/">tutto il glossario</a></p>'
                '<div class="btns"><a class="btn primary" href="/">Cerca e filtra nel radar</a><a class="btn" href="/glossario/">Glossario</a>'
                '<a class="btn" href="/guida-certificati">Guida ai certificati</a></div>' + WARN)
        answer = d + (f" Esempio: {ex}" if ex else "")
        ld = [{"@context": "https://schema.org", "@type": "DefinedTerm", "@id": url, "name": term, "termCode": slug, "url": url,
               "description": d, "inLanguage": "it", "inDefinedTermSet": {"@type": "DefinedTermSet", "@id": idx_url, "name": "Glossario dei certificati d'investimento"}},
              _crumbs([("Radar Certificati", SITE + "/"), ("Glossario", idx_url), (term, url)]),
              {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                  {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": answer}}]}]
        desc = d if len(d) <= 158 else d[:d.rfind(" ", 0, 150)].rstrip(",;:") + "…"
        (OUT / f"{slug}.html").write_text(page(_title(term), desc, url, body, ld))
        urls.append(url)
    print(f"[glossario] {len(voci)} voci")
    return urls


if __name__ == "__main__":
    for b in check():
        print(b)
