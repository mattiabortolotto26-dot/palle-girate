-- =====================================================================
--  Palle Girate — schema PostgreSQL (>= 13, testato su 16)
--  Tutti i timestamp sono ora locale della struttura (Europe/Rome),
--  "timestamp without time zone": l'impianto è uno solo, in un solo fuso.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS btree_gist;   -- per il vincolo EXCLUDE (court_id =, intervallo &&)
CREATE EXTENSION IF NOT EXISTS citext;       -- email case-insensitive

CREATE TYPE user_role       AS ENUM ('admin', 'socio');
CREATE TYPE booking_status  AS ENUM ('da_pagare', 'pagata', 'no_show', 'cancellata', 'interna');
CREATE TYPE booking_kind    AS ENUM ('socio', 'interna');
CREATE TYPE penalty_status  AS ENUM ('aperta', 'saldata', 'giustificata');
CREATE TYPE token_purpose   AS ENUM ('attivazione', 'reset');

-- ---------------------------------------------------------------------
-- Utenti (soci e amministratori)
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id                    bigserial PRIMARY KEY,
    role                  user_role   NOT NULL DEFAULT 'socio',
    first_name            text        NOT NULL CHECK (length(trim(first_name)) > 0),
    last_name             text        NOT NULL CHECK (length(trim(last_name)) > 0),
    email                 citext      NOT NULL UNIQUE,
    phone                 text,
    password_hash         text,                 -- Argon2id (formato PHC). NULL finché non attivato
    activated_at          timestamp,
    is_disabled           boolean     NOT NULL DEFAULT false,
    expiry_notice_ack_at  timestamp,            -- ultima volta che il socio ha chiuso l'avviso scadenza
    created_at            timestamp   NOT NULL DEFAULT (now() AT TIME ZONE 'Europe/Rome'),
    CHECK ((password_hash IS NULL) = (activated_at IS NULL))
);

-- ---------------------------------------------------------------------
-- Tessere. Numero progressivo da sequenza: un numero non viene MAI riassegnato.
-- expires_on = primo giorno in cui la tessera NON è più valida.
-- Valida nei giorni d tali che issued_on <= d < expires_on.
-- ---------------------------------------------------------------------
CREATE SEQUENCE card_number_seq START WITH 101;

CREATE TABLE memberships (
    id             bigserial PRIMARY KEY,
    card_number    integer   NOT NULL UNIQUE DEFAULT nextval('card_number_seq'),
    user_id        bigint    NOT NULL REFERENCES users(id),
    issued_on      date      NOT NULL,
    expires_on     date      NOT NULL,
    fee_cents      integer   NOT NULL DEFAULT 1000 CHECK (fee_cents >= 0),  -- solo registrazione, nessun incasso online
    superseded_at  timestamp,                   -- valorizzato quando una nuova tessera sostituisce questa (tessera scaduta)
    created_by     bigint    REFERENCES users(id),
    created_at     timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'Europe/Rome'),
    CHECK (expires_on > issued_on)
);
ALTER SEQUENCE card_number_seq OWNED BY memberships.card_number;
-- al massimo una tessera "corrente" per socio
CREATE UNIQUE INDEX memberships_one_current ON memberships(user_id) WHERE superseded_at IS NULL;

CREATE TABLE membership_renewals (
    id                   bigserial PRIMARY KEY,
    membership_id        bigint    NOT NULL REFERENCES memberships(id),
    previous_expires_on  date      NOT NULL,
    new_expires_on       date      NOT NULL CHECK (new_expires_on > previous_expires_on),
    fee_cents            integer   NOT NULL DEFAULT 1000,
    renewed_by           bigint    REFERENCES users(id),
    renewed_at           timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'Europe/Rome')
);

-- ---------------------------------------------------------------------
-- Link monouso (attivazione account / reimpostazione password). Si salva solo l'hash SHA-256.
-- ---------------------------------------------------------------------
CREATE TABLE activation_tokens (
    id          bigserial PRIMARY KEY,
    user_id     bigint        NOT NULL REFERENCES users(id),
    purpose     token_purpose NOT NULL,
    token_hash  char(64)      NOT NULL UNIQUE,
    created_by  bigint        REFERENCES users(id),
    created_at  timestamp     NOT NULL,
    expires_at  timestamp     NOT NULL,
    used_at     timestamp,
    revoked_at  timestamp
);
CREATE INDEX activation_tokens_user ON activation_tokens(user_id);

CREATE TABLE sessions (
    token_hash  char(64)  PRIMARY KEY,
    user_id     bigint    NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  timestamp NOT NULL,
    expires_at  timestamp NOT NULL
);
CREATE INDEX sessions_user ON sessions(user_id);

-- ---------------------------------------------------------------------
-- Sport e campi (dati di configurazione)
-- ---------------------------------------------------------------------
CREATE TABLE sports (
    code          text     PRIMARY KEY,
    name          text     NOT NULL,
    duration_min  integer  NOT NULL CHECK (duration_min > 0 AND duration_min % 15 = 0),
    last_start    time     NOT NULL CHECK (extract(minute FROM last_start)::int % 15 = 0),
    price_cents   integer  NOT NULL CHECK (price_cents >= 0),
    sort_order    integer  NOT NULL DEFAULT 0,
    CHECK (last_start + make_interval(mins => duration_min) <= time '23:00')
);

CREATE TABLE courts (
    id          serial  PRIMARY KEY,
    sport_code  text    NOT NULL REFERENCES sports(code),
    slug        text    NOT NULL UNIQUE,
    name        text    NOT NULL,
    sort_order  integer NOT NULL DEFAULT 0
);

-- ---------------------------------------------------------------------
-- Prenotazioni
-- ---------------------------------------------------------------------
CREATE TABLE bookings (
    id                 bigserial PRIMARY KEY,
    court_id           integer        NOT NULL REFERENCES courts(id),
    kind               booking_kind   NOT NULL,
    user_id            bigint         REFERENCES users(id),   -- socio titolare (NULL per attività interne)
    label              text,                                   -- es. "Allenamento Pulcini" per le interne
    starts_at          timestamp      NOT NULL,
    ends_at            timestamp      NOT NULL,
    status             booking_status NOT NULL,
    price_cents        integer        NOT NULL DEFAULT 0 CHECK (price_cents >= 0),  -- tariffa congelata al momento della prenotazione
    created_by         bigint         NOT NULL REFERENCES users(id),
    created_at         timestamp      NOT NULL,
    status_changed_at  timestamp,
    status_changed_by  bigint         REFERENCES users(id),
    admin_note         text,

    CHECK (ends_at > starts_at),
    CHECK (ends_at::date = starts_at::date),
    -- scaglioni di 15 minuti, secondi a zero
    CHECK (extract(minute FROM starts_at)::int % 15 = 0 AND extract(second FROM starts_at) = 0),
    CHECK (extract(minute FROM ends_at)::int   % 15 = 0 AND extract(second FROM ends_at)   = 0),
    -- apertura 09:00, chiusura tassativa 23:00
    CHECK (starts_at::time >= time '09:00' AND ends_at::time <= time '23:00'),
    -- coerenza tipo / titolare / stato
    CHECK ((kind = 'socio') = (user_id IS NOT NULL)),
    CHECK ((kind = 'interna' AND status IN ('interna', 'cancellata'))
        OR (kind = 'socio'   AND status IN ('da_pagare', 'pagata', 'no_show', 'cancellata'))),
    CHECK (kind = 'socio' OR length(trim(coalesce(label, ''))) > 0),

    -- REGOLA CRITICA: nessuna sovrapposizione sullo stesso campo, garantita dal database.
    CONSTRAINT bookings_no_overlap EXCLUDE USING gist (
        court_id WITH =,
        tsrange(starts_at, ends_at, '[)') WITH &&
    ) WHERE (status <> 'cancellata')
);
CREATE INDEX bookings_user_start ON bookings(user_id, starts_at);
CREATE INDEX bookings_start      ON bookings(starts_at);

-- Durata fissa e orario limite per sport (solo prenotazioni dei soci): difesa in profondità.
CREATE FUNCTION bookings_check_sport_rules() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s sports%ROWTYPE;
BEGIN
    IF NEW.kind = 'socio' THEN
        SELECT sp.* INTO s FROM sports sp JOIN courts c ON c.sport_code = sp.code WHERE c.id = NEW.court_id;
        IF NEW.ends_at - NEW.starts_at <> make_interval(mins => s.duration_min) THEN
            RAISE EXCEPTION 'Durata non valida per %: attesi % minuti', s.name, s.duration_min
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.starts_at::time > s.last_start THEN
            RAISE EXCEPTION 'Orario di inizio oltre il limite per % (%)', s.name, s.last_start
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER bookings_sport_rules
    BEFORE INSERT OR UPDATE OF court_id, starts_at, ends_at, kind ON bookings
    FOR EACH ROW EXECUTE FUNCTION bookings_check_sport_rules();

-- ---------------------------------------------------------------------
-- Penalità (ammonizione / cartellino rosso). Una per prenotazione no-show.
-- ---------------------------------------------------------------------
CREATE TABLE penalties (
    id           bigserial PRIMARY KEY,
    user_id      bigint         NOT NULL REFERENCES users(id),
    booking_id   bigint         NOT NULL UNIQUE REFERENCES bookings(id),
    status       penalty_status NOT NULL DEFAULT 'aperta',
    amount_cents integer        NOT NULL DEFAULT 0,
    created_by   bigint         NOT NULL REFERENCES users(id),
    created_at   timestamp      NOT NULL,
    resolved_by  bigint         REFERENCES users(id),
    resolved_at  timestamp,
    note         text,
    CHECK ((status = 'aperta') = (resolved_at IS NULL))
);
CREATE INDEX penalties_user ON penalties(user_id);

-- ---------------------------------------------------------------------
-- Registro delle operazioni amministrative
-- ---------------------------------------------------------------------
CREATE TABLE audit_log (
    id         bigserial PRIMARY KEY,
    at         timestamp NOT NULL,
    actor_id   bigint    REFERENCES users(id),
    action     text      NOT NULL,
    entity     text      NOT NULL,
    entity_id  bigint,
    details    jsonb     NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX audit_log_at ON audit_log(at);

-- ---------------------------------------------------------------------
-- Dati di configurazione: 4 sport, 5 campi
-- ---------------------------------------------------------------------
INSERT INTO sports (code, name, duration_min, last_start, price_cents, sort_order) VALUES
    ('calcio', 'Calcio',  90, '21:30', 6000, 1),
    ('tennis', 'Tennis',  60, '22:00', 1800, 2),
    ('basket', 'Basket',  60, '22:00', 2500, 3),
    ('bocce',  'Bocce',   60, '22:00', 1000, 4);

INSERT INTO courts (sport_code, slug, name, sort_order) VALUES
    ('calcio', 'calcio',   'Campo da Calcio',   1),
    ('tennis', 'tennis-1', 'Campo da Tennis 1', 2),
    ('tennis', 'tennis-2', 'Campo da Tennis 2', 3),
    ('basket', 'basket',   'Campo da Basket',   4),
    ('bocce',  'bocce',    'Campo da Bocce',    5);
