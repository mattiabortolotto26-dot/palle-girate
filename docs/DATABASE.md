# Schema del database

PostgreSQL ≥ 13 (testato su 16). Definizione completa ed eseguibile: [`db/schema.sql`](../db/schema.sql).
Tutti i timestamp sono ora locale della struttura (Europe/Rome), tipo `timestamp` senza fuso.

## Diagramma ER

```mermaid
erDiagram
    USERS ||--o{ MEMBERSHIPS : "ha (una corrente)"
    MEMBERSHIPS ||--o{ MEMBERSHIP_RENEWALS : "rinnovi"
    USERS ||--o{ ACTIVATION_TOKENS : "link monouso"
    USERS ||--o{ SESSIONS : "sessioni"
    SPORTS ||--|{ COURTS : "campi"
    COURTS ||--o{ BOOKINGS : "prenotazioni"
    USERS ||--o{ BOOKINGS : "titolare (socio)"
    BOOKINGS ||--o| PENALTIES : "no-show genera"
    USERS ||--o{ PENALTIES : "riceve"
    USERS ||--o{ AUDIT_LOG : "esegue"

    USERS {
        bigint id PK
        user_role role
        text first_name
        text last_name
        citext email UK
        text phone
        text password_hash
        timestamp activated_at
        bool is_disabled
        timestamp expiry_notice_ack_at
    }
    MEMBERSHIPS {
        bigint id PK
        int card_number UK
        bigint user_id FK
        date issued_on
        date expires_on
        int fee_cents
        timestamp superseded_at
    }
    MEMBERSHIP_RENEWALS {
        bigint id PK
        bigint membership_id FK
        date previous_expires_on
        date new_expires_on
        bigint renewed_by FK
    }
    ACTIVATION_TOKENS {
        bigint id PK
        bigint user_id FK
        token_purpose purpose
        char token_hash UK
        timestamp expires_at
        timestamp used_at
        timestamp revoked_at
    }
    SESSIONS {
        char token_hash PK
        bigint user_id FK
        timestamp expires_at
    }
    SPORTS {
        text code PK
        text name
        int duration_min
        time last_start
        int price_cents
    }
    COURTS {
        int id PK
        text sport_code FK
        text slug UK
        text name
    }
    BOOKINGS {
        bigint id PK
        int court_id FK
        booking_kind kind
        bigint user_id FK
        text label
        timestamp starts_at
        timestamp ends_at
        booking_status status
        int price_cents
        bigint created_by FK
    }
    PENALTIES {
        bigint id PK
        bigint user_id FK
        bigint booking_id FK "unique"
        penalty_status status
        int amount_cents
        timestamp resolved_at
    }
    AUDIT_LOG {
        bigint id PK
        timestamp at
        bigint actor_id FK
        text action
        text entity
        bigint entity_id
        jsonb details
    }
```

## Tabelle

### `users`
Soci e amministratori (`role` = `socio` | `admin`). `password_hash` (Argon2id, formato PHC) e `activated_at` sono entrambi NULL finché il link di attivazione non viene usato (CHECK di coerenza). `email` è `citext` UNIQUE (case-insensitive). `expiry_notice_ack_at` memorizza quando il socio ha chiuso l'avviso di scadenza, per decidere quando riproporlo.

### `memberships` — tessere
- `card_number` da sequenza `card_number_seq` (START 101): **mai riassegnato**, anche se la tessera scade.
- `expires_on` = primo giorno **non** valido. Valida nel giorno *g* se `issued_on ≤ g < expires_on`.
- `superseded_at` valorizzato quando una nuova tessera sostituisce una scaduta. Indice univoco parziale `memberships_one_current (user_id) WHERE superseded_at IS NULL`: al massimo una tessera corrente per socio.
- Il rinnovo aggiorna `expires_on` (+1 anno dalla vecchia scadenza) e scrive una riga in `membership_renewals`.

### `activation_tokens`
Link monouso per attivazione e reset password. Si salva solo `token_hash` (SHA-256). `used_at`, `revoked_at`, `expires_at` regolano la validità.

### `sessions`
Sessioni di login lato server; il cookie contiene un token casuale, il DB il suo hash.

### `sports`, `courts`
Configurazione: 4 sport con `duration_min`, `last_start`, `price_cents`; 5 campi. CHECK: durata multipla di 15', `last_start` a scaglione, `last_start + durata ≤ 23:00`.

| code | durata | ultimo inizio | prezzo | campi |
|---|---|---|---|---|
| calcio | 90 | 21:30 | 6000 | calcio |
| tennis | 60 | 22:00 | 1800 | tennis-1, tennis-2 |
| basket | 60 | 22:00 | 2500 | basket |
| bocce | 60 | 22:00 | 1000 | bocce |

### `bookings`
| Colonna | Note |
|---|---|
| `kind` | `socio` (con `user_id`) o `interna` (blocco admin, `user_id` NULL, `label` obbligatoria) |
| `starts_at`, `ends_at` | stesso giorno, a scaglioni di 15', tra 09:00 e 23:00 |
| `status` | socio: `da_pagare`, `pagata`, `no_show`, `cancellata`; interna: `interna`, `cancellata` |
| `price_cents` | tariffa congelata al momento della prenotazione (0 per le interne) |
| `created_by` | chi ha inserito (il socio o l'admin che ha prenotato per lui) |
| `status_changed_at/by`, `admin_note` | tracciamento dell'esito |

**Vincoli**
| Vincolo | Garantisce |
|---|---|
| `bookings_no_overlap` `EXCLUDE USING gist (court_id WITH =, tsrange(starts_at, ends_at,'[)') WITH &&) WHERE status <> 'cancellata'` | **nessuna sovrapposizione** sullo stesso campo, anche parziale, anche in concorrenza |
| CHECK minuti `% 15 = 0`, secondi = 0 | scaglioni di 15' |
| CHECK `starts_at::time ≥ 09:00`, `ends_at::time ≤ 23:00`, stesso giorno | orari di apertura |
| CHECK coerenza `kind` / `user_id` / `status` / `label` | stati ammessi per tipo |
| Trigger `bookings_sport_rules` | per i soci: durata = durata dello sport e inizio ≤ ultimo inizio (21:30 calcio, 22:00 altri) |

Indici: `(user_id, starts_at)` per il conteggio delle attive, `(starts_at)` per la bacheca; l'indice GiST del vincolo serve anche le ricerche di sovrapposizione.

### `penalties`
Una per prenotazione in no-show (`booking_id` UNIQUE). `status`: `aperta` → `saldata` | `giustificata` (`giustificata` anche da `saldata`). CHECK: `resolved_at` NULL se e solo se `aperta`.
Livello del socio (calcolato, non memorizzato): valide = aperte + saldate; **rosso** se valide ≥ 2 e aperte ≥ 1; **ammonizione** se valide ≥ 1; altrimenti nessuna.

### `audit_log`
Registro delle operazioni amministrative (creazione soci, rinnovi, nuove tessere, link, cambi di stato, prenotazioni per conto terzi, blocchi interni) con dettagli JSON.

## Query chiave

```sql
-- prenotazioni future attive di un socio (limite 3)
SELECT count(*) FROM bookings
WHERE user_id = $1 AND status IN ('da_pagare','pagata') AND starts_at > $now;

-- sovrapposizione su un campo
SELECT 1 FROM bookings
WHERE court_id = $1 AND status <> 'cancellata'
  AND tsrange(starts_at, ends_at, '[)') && tsrange($start, $end, '[)');
```

## Manutenzione
- Schema iniziale: `python -m app.cli ensure-db` (crea solo se assente). `init-db` / `seed` **cancellano** tutto.
- Dopo un `init-db`/`seed` con l'applicazione in esecuzione, riavviare l'applicazione (le connessioni del pool hanno piani di query in cache).
- Backup: vedi [RUNBOOK](RUNBOOK.md).
