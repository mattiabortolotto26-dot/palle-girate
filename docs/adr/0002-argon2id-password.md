# ADR 0002 — Password con Argon2id, salt e pepper

**Stato:** accettato · **Data:** dicembre 2026

## Contesto
Il committente chiede che nessuno, amministratori compresi, possa vedere le password. Se il database venisse copiato, le password non devono essere ricavabili.

## Decisione
- Algoritmo **Argon2id** (vincitore della Password Hashing Competition, raccomandato da OWASP e RFC 9106) tramite `argon2-cffi`.
- Parametri: memoria 64 MiB, 3 iterazioni, parallelismo 4, salt casuale di 16 byte per ogni password, hash di 32 byte. Il risultato è salvato in formato PHC (`$argon2id$v=19$m=65536,t=3,p=4$…`), che contiene salt e parametri: si possono aumentare i parametri in futuro senza migrazioni.
- **Pepper**: segreto lato server (`PASSWORD_PEPPER`, mai nel database) applicato con HMAC-SHA256 prima di Argon2. Un dump del solo database non basta per attacchi a dizionario.
- Password minima 8 caratteri, confermata due volte.
- Login che non rivela se l'utente esiste (stesso messaggio, lavoro fittizio sull'hash).

## Alternative
bcrypt (limite di 72 byte, non memory-hard), PBKDF2 (non memory-hard, vulnerabile a GPU), scrypt (valido, ma Argon2id è lo standard attuale).

## Conseguenze
- Ogni verifica costa ~50–100 ms e 64 MiB: accettabile per pochi login al minuto; dimensionare la RAM del server di conseguenza.
- Il pepper non va mai cambiato dopo il go-live (renderebbe invalide tutte le password) e va incluso nei backup dei segreti.
- Due password uguali producono hash diversi (testato).
